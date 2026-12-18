import json
import re
import smtplib
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core import mail
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from nleta_backend.settings import _normalize_smtp_password

from .models import PendingRegistration, User
from .services import EmailDeliveryError, _build_otp_email, _email_delivery_error
from .views import _issue_otp_response


class SmtpPasswordNormalizationTests(SimpleTestCase):
    def test_gmail_app_password_grouping_whitespace_is_removed(self):
        password = ' abcd efgh ijkl mnop \r\n'

        self.assertEqual(
            _normalize_smtp_password('smtp.gmail.com', password),
            'abcdefghijklmnop',
        )

    def test_non_gmail_password_is_preserved(self):
        password = 'pass word'

        self.assertEqual(
            _normalize_smtp_password('smtp.example.test', password),
            password,
        )


class SmtpDeliveryErrorTests(SimpleTestCase):
    @override_settings(EMAIL_HOST='smtp.gmail.com')
    def test_gmail_authentication_failure_is_explained_without_server_details(self):
        delivery_error = _email_delivery_error(
            smtplib.SMTPAuthenticationError(535, b'authentication rejected'),
        )
        with patch('accounts.views.issue_email_otp', side_effect=delivery_error):
            response = _issue_otp_response(object(), 'user@example.test', 'Example User')

        message = json.loads(response.content)['detail']
        self.assertEqual(response.status_code, 503)
        self.assertIn('Gmail rejected SMTP authentication', message)
        self.assertIn('Google App Password', message)
        self.assertNotIn('535', message)

    @override_settings(EMAIL_HOST='smtp.example.test')
    def test_other_smtp_authentication_failure_has_provider_neutral_hint(self):
        delivery_error = _email_delivery_error(
            smtplib.SMTPAuthenticationError(535, b'authentication rejected'),
        )

        self.assertIn('SMTP server rejected authentication', str(delivery_error))
        self.assertNotIn('Google App Password', str(delivery_error))


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    DEFAULT_FROM_EMAIL='nleta@example.test',
)
class OtpEmailFormattingTests(SimpleTestCase):
    def test_email_has_copyable_code_in_text_and_html_and_escapes_name(self):
        email_message = _build_otp_email(
            'user@example.test',
            '<img src=x onerror=alert(1)>',
            '02854',
            10,
        )

        self.assertEqual(email_message.send(), 1)
        self.assertEqual(len(mail.outbox), 1)
        sent_message = mail.outbox[0]
        self.assertEqual(sent_message.subject, 'Your NLETA e-Tender verification code')
        self.assertEqual(sent_message.to, ['user@example.test'])
        self.assertEqual(sent_message.from_email, 'NLETA e-Tender <nleta@example.test>')
        self.assertIn('02854', sent_message.body)
        self.assertEqual(len(sent_message.alternatives), 1)
        html_message, content_type = sent_message.alternatives[0]
        self.assertEqual(content_type, 'text/html')
        self.assertIn('02854', html_message)
        self.assertIn('&lt;img src=x onerror=alert(1)&gt;', html_message)
        self.assertNotIn('<img src=x', html_message)
        self.assertIn('expires in <strong>10 minutes</strong>', html_message)


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    DEFAULT_FROM_EMAIL='nleta@example.test',
)
class RegistrationFlowTests(TestCase):
    def post_json(self, path, payload):
        return self.client.post(
            path,
            data=json.dumps(payload),
            content_type='application/json',
        )

    def create_verified_user(self, email, full_name, role, password):
        user = User(
            email=email,
            full_name=full_name,
            role=role,
            is_active=True,
            is_email_verified=True,
        )
        user.set_password(password)
        user.save()
        return user

    def registration_payload(self, **overrides):
        payload = {
            'fullName': 'Test Vendor',
            'email': 'vendor@example.com',
            'password': 'S3cure!Tangerine-9182',
            'role': User.Role.ORGANISATION,
        }
        payload.update(overrides)
        return payload

    def sent_code(self):
        match = re.search(r'\b\d{5}\b', str(mail.outbox[0].body))
        if match is None:
            raise AssertionError('The verification email did not contain a five-digit code.')
        return match.group()

    def register_and_get_code(self):
        response = self.post_json('/api/auth/register/', self.registration_payload())
        self.assertEqual(response.status_code, 202)
        self.assertEqual(len(mail.outbox), 1)
        return self.sent_code()

    def test_registration_sends_one_code_and_verification_starts_a_session(self):
        code = self.register_and_get_code()
        self.assertEqual(mail.outbox[0].to, ['vendor@example.com'])
        self.assertEqual(mail.outbox[0].from_email, 'NLETA e-Tender <nleta@example.test>')
        self.assertEqual(len(mail.outbox[0].alternatives), 1)
        html_message, content_type = mail.outbox[0].alternatives[0]
        self.assertEqual(content_type, 'text/html')
        self.assertIn(code, html_message)
        self.assertFalse(User.objects.filter(email='vendor@example.com').exists())
        pending = PendingRegistration.objects.get(email='vendor@example.com')
        self.assertEqual(pending.role, User.Role.ORGANISATION)
        self.assertNotEqual(pending.password_hash, 'S3cure!Tangerine-9182')
        self.assertTrue(pending.password_hash.startswith('pbkdf2_'))

        response = self.post_json(
            '/api/auth/verify-otp/',
            {'email': 'vendor@example.com', 'code': code},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['user']['role'] == User.Role.ORGANISATION)
        user = User.objects.get(email='vendor@example.com')
        self.assertTrue(user.is_active)
        self.assertTrue(user.is_email_verified)
        self.assertTrue(user.check_password('S3cure!Tangerine-9182'))
        self.assertFalse(PendingRegistration.objects.filter(email=user.email).exists())
        self.assertEqual(self.client.get('/api/auth/session/').status_code, 200)

        self.post_json('/api/auth/logout/', {})
        response = self.post_json(
            '/api/auth/login/',
            {
                'email': user.email,
                'password': 'S3cure!Tangerine-9182',
                'rememberMe': False,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.session.get('_session_expiry'), 0)
        self.assertEqual(len(mail.outbox), 1)

    def test_admin_role_cannot_be_selected_during_public_registration(self):
        response = self.post_json(
            '/api/auth/register/',
            self.registration_payload(role=User.Role.ADMIN),
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(email='vendor@example.com').exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_investor_role_is_saved_only_after_email_verification(self):
        response = self.post_json(
            '/api/auth/register/',
            self.registration_payload(role=User.Role.INVESTOR),
        )
        self.assertEqual(response.status_code, 202)
        code = self.sent_code()
        self.assertFalse(User.objects.filter(email='vendor@example.com').exists())

        response = self.post_json(
            '/api/auth/verify-otp/',
            {'email': 'vendor@example.com', 'code': code},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            User.objects.get(email='vendor@example.com').role,
            User.Role.INVESTOR,
        )

    @override_settings(OTP_EXPIRY_SECONDS=600)
    def test_expired_ten_minute_otp_is_rejected_without_creating_user(self):
        started_at = timezone.now()
        code = self.register_and_get_code()
        registration = PendingRegistration.objects.get(email='vendor@example.com')
        expires_at = registration.expires_at
        if expires_at is None:
            self.fail('The signup OTP must have an expiry timestamp.')
        self.assertGreaterEqual(
            expires_at,
            started_at + timedelta(seconds=600),
        )
        self.assertGreater(
            expires_at,
            started_at,
        )

        registration.expires_at = timezone.now() - timedelta(seconds=1)
        registration.save(update_fields=['expires_at', 'updated_at'])
        response = self.post_json(
            '/api/auth/verify-otp/',
            {'email': 'vendor@example.com', 'code': code},
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(email='vendor@example.com').exists())
        self.assertFalse(PendingRegistration.objects.filter(email='vendor@example.com').exists())

    def test_verified_email_cannot_register_a_second_account(self):
        self.create_verified_user(
            email='vendor@example.com',
            full_name='Existing Vendor',
            password='S3cure!Tangerine-9182',
            role=User.Role.ORGANISATION,
        )

        response = self.post_json(
            '/api/auth/register/',
            self.registration_payload(email='VENDOR@example.com'),
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(User.objects.filter(email='vendor@example.com').count(), 1)
        self.assertFalse(PendingRegistration.objects.filter(email='vendor@example.com').exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_resend_cooldown_does_not_send_a_second_email(self):
        self.register_and_get_code()
        response = self.post_json(
            '/api/auth/resend-otp/',
            {'email': 'vendor@example.com'},
        )
        self.assertEqual(response.status_code, 429)
        self.assertEqual(len(mail.outbox), 1)

    def test_duplicate_pending_signup_does_not_replace_original_details_or_password(self):
        self.register_and_get_code()
        registration = PendingRegistration.objects.get(email='vendor@example.com')
        original_password_hash = registration.password_hash

        response = self.post_json(
            '/api/auth/register/',
            self.registration_payload(
                fullName='Different Name',
                password='D1fferent!Password-774',
                role=User.Role.INVESTOR,
            ),
        )

        registration.refresh_from_db()
        self.assertEqual(response.status_code, 429)
        self.assertEqual(registration.full_name, 'Test Vendor')
        self.assertEqual(registration.role, User.Role.ORGANISATION)
        self.assertEqual(registration.password_hash, original_password_hash)
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(OTP_MAX_ATTEMPTS=2)
    def test_otp_attempt_limit_blocks_further_guesses(self):
        code = self.register_and_get_code()
        self.assertFalse(User.objects.filter(email='vendor@example.com').exists())
        first_wrong_code = f'{(int(code) + 1) % 100_000:05d}'
        second_wrong_code = f'{(int(code) + 2) % 100_000:05d}'
        first = self.post_json(
            '/api/auth/verify-otp/',
            {'email': 'vendor@example.com', 'code': first_wrong_code},
        )
        second = self.post_json(
            '/api/auth/verify-otp/',
            {'email': 'vendor@example.com', 'code': second_wrong_code},
        )
        third_wrong_code = f'{(int(code) + 3) % 100_000:05d}'
        third = self.post_json(
            '/api/auth/verify-otp/',
            {'email': 'vendor@example.com', 'code': third_wrong_code},
        )
        self.assertEqual(first.status_code, 400)
        self.assertEqual(second.status_code, 429)
        self.assertEqual(third.status_code, 429)
        self.assertFalse(User.objects.filter(email='vendor@example.com').exists())
        self.assertTrue(PendingRegistration.objects.filter(email='vendor@example.com').exists())

    def test_admin_bootstrap_is_idempotent_and_does_not_reset_password(self):
        environment = {
            'BOOTSTRAP_ADMIN_EMAIL': 'admin@example.com',
            'BOOTSTRAP_ADMIN_PASSWORD': 'Admin!Random-Password-2026',
            'BOOTSTRAP_ADMIN_FULL_NAME': 'Portal Admin',
        }
        output = StringIO()
        with patch.dict('os.environ', environment):
            call_command('bootstrap_admin', stdout=output)
            call_command('bootstrap_admin', stdout=output)

        admin_user = User.objects.get(email='admin@example.com')
        self.assertTrue(admin_user.is_superuser)
        self.assertTrue(admin_user.is_email_verified)
        self.assertEqual(admin_user.role, User.Role.ADMIN)
        self.assertTrue(admin_user.check_password(environment['BOOTSTRAP_ADMIN_PASSWORD']))

    def test_repeated_failed_logins_are_locked_out(self):
        user = self.create_verified_user(
            email='verified@example.com',
            full_name='Verified User',
            password='S3cure!Tangerine-9182',
            role=User.Role.INVESTOR,
        )

        for attempt in range(5):
            response = self.post_json(
                '/api/auth/login/',
                {'email': user.email, 'password': 'incorrect-password'},
            )
            self.assertEqual(response.status_code, 429 if attempt == 4 else 401)

        response = self.post_json(
            '/api/auth/login/',
            {'email': user.email, 'password': 'S3cure!Tangerine-9182'},
        )
        self.assertEqual(response.status_code, 429)
        self.assertIn('Wait 15 minutes', response.json()['detail'])

    def test_change_password_requires_an_authenticated_session(self):
        response = self.post_json('/api/auth/change-password/', {
            'current_password': 'current-password',
            'new_password': 'N3w!Grape-419X',
            'confirm_password': 'N3w!Grape-419X',
        })
        self.assertEqual(response.status_code, 401)

    def test_change_password_validates_current_password_confirmation_and_strength(self):
        user = self.create_verified_user(
            email='verified@example.com',
            full_name='Verified User',
            password='S3cure!Tangerine-9182',
            role=User.Role.ORGANISATION,
        )
        self.client.force_login(user)

        incorrect_current = self.post_json('/api/auth/change-password/', {
            'current_password': 'incorrect-password',
            'new_password': 'N3w!Grape-419X',
            'confirm_password': 'N3w!Grape-419X',
        })
        self.assertEqual(incorrect_current.status_code, 400)
        mismatch = self.post_json('/api/auth/change-password/', {
            'current_password': 'S3cure!Tangerine-9182',
            'new_password': 'N3w!Grape-419X',
            'confirm_password': 'N3w!Different-42X',
        })
        self.assertEqual(mismatch.status_code, 400)
        weak_password = self.post_json('/api/auth/change-password/', {
            'current_password': 'S3cure!Tangerine-9182',
            'new_password': '123',
            'confirm_password': '123',
        })
        self.assertEqual(weak_password.status_code, 400)

        user.refresh_from_db()
        self.assertTrue(user.check_password('S3cure!Tangerine-9182'))

    def test_change_password_updates_hash_and_preserves_current_session(self):
        user = self.create_verified_user(
            email='verified@example.com',
            full_name='Verified User',
            password='S3cure!Tangerine-9182',
            role=User.Role.ORGANISATION,
        )
        self.client.force_login(user)

        response = self.post_json('/api/auth/change-password/', {
            'current_password': 'S3cure!Tangerine-9182',
            'new_password': 'N3w!Grape-419X',
            'confirm_password': 'N3w!Grape-419X',
        })

        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.check_password('N3w!Grape-419X'))
        self.assertFalse(user.check_password('S3cure!Tangerine-9182'))
        session_response = self.client.get('/api/auth/session/')
        self.assertEqual(session_response.status_code, 200)
        self.assertEqual(session_response.json()['user']['email'], user.email)
        old_login = self.post_json('/api/auth/login/', {
            'email': user.email,
            'password': 'S3cure!Tangerine-9182',
        })
        self.assertEqual(old_login.status_code, 401)
        new_login = self.post_json('/api/auth/login/', {
            'email': user.email,
            'password': 'N3w!Grape-419X',
        })
        self.assertEqual(new_login.status_code, 200)
