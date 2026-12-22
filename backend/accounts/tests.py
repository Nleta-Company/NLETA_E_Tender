import json
import re
from datetime import timedelta
from io import StringIO
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.parse import urlparse

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from .models import PendingRegistration, User
from .services import (
    EmailConfigurationError,
    EmailDeliveryError,
    _build_otp_email,
    _email_delivery_error,
    issue_email_otp,
)
from .views import _issue_otp_response


class ResendDeliveryErrorTests(SimpleTestCase):
    def test_resend_http_failure_is_provider_neutral(self):
        delivery_error = _email_delivery_error(
            HTTPError(
                'https://api.resend.com/emails',
                401,
                'Unauthorized',
                {},
                None,
            ),
        )
        with patch('accounts.views.issue_email_otp', side_effect=delivery_error):
            response = _issue_otp_response(object(), 'user@example.test', 'Example User')

        message = json.loads(response.content)['detail']
        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            message,
            'The verification email could not be sent. Please try again later.',
        )
        self.assertNotIn('Bearer', message)
        self.assertNotIn('401', message)


@override_settings(
    DEFAULT_FROM_EMAIL='info@nleta.org.in',
)
class OtpEmailFormattingTests(SimpleTestCase):
    def test_email_has_copyable_code_in_text_and_html_and_escapes_name(self):
        with patch.dict('os.environ', {'DEFAULT_FROM_EMAIL': 'info@nleta.org.in'}):
            email_payload = _build_otp_email(
                'user@example.test',
                '<img src=x onerror=alert(1)>',
                '02854',
                10,
            )
        self.assertEqual(email_payload['subject'], 'Your NLETA e-Tender verification code')
        self.assertEqual(email_payload['to'], ['user@example.test'])
        self.assertEqual(email_payload['from'], 'NLETA <info@nleta.org.in>')
        self.assertIn('02854', email_payload['text'])
        html_message = email_payload['html']
        self.assertIn('02854', html_message)
        self.assertIn('&lt;img src=x onerror=alert(1)&gt;', html_message)
        self.assertNotIn('<img src=x', html_message)
        self.assertIn('expires in <strong>10 minutes</strong>', html_message)


@override_settings(
    DEFAULT_FROM_EMAIL='info@nleta.org.in',
    RESEND_API_KEY='re_test_key',
)
class RegistrationFlowTests(TestCase):
    def setUp(self):
        self.sender_environment = patch.dict(
            'os.environ',
            {'DEFAULT_FROM_EMAIL': 'info@nleta.org.in'},
        )
        self.sender_environment.start()
        self.addCleanup(self.sender_environment.stop)

        self.resend_response = MagicMock()
        self.resend_response.status = 200
        self.resend_response.getcode.return_value = 200
        self.resend_response.__enter__.return_value = self.resend_response
        self.resend_patcher = patch(
            'accounts.services.request.urlopen',
            return_value=self.resend_response,
        )
        self.resend_urlopen = self.resend_patcher.start()
        self.addCleanup(self.resend_patcher.stop)

    def post_json(self, path, payload):
        return self.client.post(
            path,
            data=json.dumps(payload),
            content_type='application/json',
        )

    def resend_request(self):
        self.resend_urlopen.assert_called()
        http_request = self.resend_urlopen.call_args.args[0]
        self.assertEqual(urlparse(http_request.full_url).scheme, 'https')
        self.assertEqual(http_request.full_url, 'https://api.resend.com/emails')
        self.assertEqual(http_request.method, 'POST')
        self.assertEqual(
            http_request.get_header('Authorization'),
            'Bearer re_test_key',
        )
        self.assertEqual(http_request.get_header('Content-type'), 'application/json')
        self.assertEqual(
            http_request.get_header('User-agent'),
            'NLETA-E-Tender/1.0',
        )
        return http_request, json.loads(http_request.data.decode('utf-8'))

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
        _, payload = self.resend_request()
        match = re.search(r'\b\d{5}\b', payload['text'])
        if match is None:
            raise AssertionError('The verification email did not contain a five-digit code.')
        return match.group()

    def register_and_get_code(self):
        response = self.post_json('/api/auth/register/', self.registration_payload())
        self.assertEqual(response.status_code, 202)
        self.assertEqual(self.resend_urlopen.call_count, 1)
        return self.sent_code()

    def test_registration_sends_one_code_and_verification_starts_a_session(self):
        code = self.register_and_get_code()
        _, payload = self.resend_request()
        self.assertEqual(payload['to'], ['vendor@example.com'])
        self.assertEqual(payload['from'], 'NLETA <info@nleta.org.in>')
        self.assertIn(code, payload['html'])
        self.assertIn(code, payload['text'])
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
        self.assertEqual(self.resend_urlopen.call_count, 1)

    def test_issue_email_otp_posts_configured_sender_and_gmail_recipient(self):
        challenge = PendingRegistration.objects.create(
            email='vendor@gmail.com',
            full_name='Test Vendor',
            role=User.Role.ORGANISATION,
            password_hash='test-hash',
        )

        with patch.dict('os.environ', {'DEFAULT_FROM_EMAIL': 'info@nleta.org.in'}):
            with self.assertLogs('accounts.services', level='INFO') as captured_logs:
                issue_email_otp(challenge, challenge.email, challenge.full_name)

        self.assertEqual(len(captured_logs.output), 1)
        self.assertIn('from=info@nleta.org.in', captured_logs.output[0])
        self.assertIn('domain=nleta.org.in', captured_logs.output[0])
        self.assertNotIn('vendor@gmail.com', captured_logs.output[0])

        http_request = self.resend_urlopen.call_args.args[0]
        outgoing_payload = json.loads(http_request.data.decode('utf-8'))
        code_match = re.search(r'\b\d{5}\b', outgoing_payload['text'])
        self.assertIsNotNone(code_match)
        self.assertNotIn(code_match.group(), captured_logs.output[0])
        self.assertEqual(outgoing_payload['from'], 'NLETA <info@nleta.org.in>')
        self.assertNotIn('gmail.com', outgoing_payload['from'])
        self.assertEqual(outgoing_payload['to'], ['vendor@gmail.com'])

    def test_issue_email_otp_rejects_gmail_default_from_email_fallback(self):
        challenge = PendingRegistration.objects.create(
            email='vendor@gmail.com',
            full_name='Test Vendor',
            role=User.Role.ORGANISATION,
            password_hash='test-hash',
        )

        with override_settings(
            DEFAULT_FROM_EMAIL='smtp-user@gmail.com',
            EMAIL_HOST_USER='smtp-user@gmail.com',
        ):
            with patch.dict('os.environ', {'DEFAULT_FROM_EMAIL': ''}):
                with self.assertRaisesMessage(
                    EmailConfigurationError,
                    'Signup email sender is missing or invalid',
                ):
                    issue_email_otp(challenge, challenge.email, challenge.full_name)

        self.resend_urlopen.assert_not_called()

    def test_admin_role_cannot_be_selected_during_public_registration(self):
        response = self.post_json(
            '/api/auth/register/',
            self.registration_payload(role=User.Role.ADMIN),
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(email='vendor@example.com').exists())
        self.resend_urlopen.assert_not_called()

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
        self.resend_urlopen.assert_not_called()

    def test_resend_cooldown_does_not_send_a_second_email(self):
        self.register_and_get_code()
        response = self.post_json(
            '/api/auth/resend-otp/',
            {'email': 'vendor@example.com'},
        )
        self.assertEqual(response.status_code, 429)
        self.assertEqual(self.resend_urlopen.call_count, 1)

    def test_resend_api_failure_does_not_mark_otp_as_sent(self):
        self.resend_urlopen.side_effect = HTTPError(
            'https://api.resend.com/emails',
            403,
            'Forbidden',
            {},
            None,
        )
        response = self.post_json(
            '/api/auth/register/',
            self.registration_payload(),
        )
        self.assertEqual(response.status_code, 503)
        pending = PendingRegistration.objects.get(email='vendor@example.com')
        self.assertFalse(pending.code_hash)
        self.assertIsNone(pending.expires_at)
        self.assertIsNone(pending.sent_at)
        self.assertFalse(User.objects.filter(email='vendor@example.com').exists())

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
        self.assertEqual(self.resend_urlopen.call_count, 1)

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
