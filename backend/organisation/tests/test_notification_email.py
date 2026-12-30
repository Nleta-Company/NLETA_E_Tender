from datetime import timedelta
import smtplib
from io import StringIO
from unittest.mock import patch

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import PendingRegistration, User
from organisation.email_notifications import send_notification_email
from organisation.models import Corrigendum, OrganisationNotification, OrganisationProfile, Tender


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    DEFAULT_FROM_EMAIL='nleta@example.test',
    FRONTEND_ORIGINS=['https://portal.example.test'],
)
class NotificationEmailTests(TestCase):
    def setUp(self):
        self.organisation_user = User.objects.create_user(
            email='org-owner@example.test',
            full_name='Organisation Owner',
            password='S3cure!Organisation-2026',
            role=User.Role.ORGANISATION,
            is_active=True,
            is_email_verified=True,
        )
        self.investor = User.objects.create_user(
            email='investor@example.test',
            full_name='Investor User',
            password='S3cure!Investor-2026',
            role=User.Role.INVESTOR,
            is_active=True,
            is_email_verified=True,
        )
        self.admin = User.objects.create_user(
            email='admin@example.test',
            full_name='Admin User',
            password='S3cure!Admin-2026',
            role=User.Role.ADMIN,
            is_active=True,
            is_email_verified=True,
        )
        self.organisation = OrganisationProfile.objects.create(
            owner=self.organisation_user,
            organisation_name='Test Organisation',
            organisation_type=OrganisationProfile.OrganisationType.RWA,
        )
        self.tender = Tender.objects.create(
            organisation=self.organisation,
            created_by=self.organisation_user,
            tender_reference='NLETA/MAIL/0001',
            tender_title='Lift Service Tender',
            work_category='Lift AMC',
            tender_type='Open Tender',
            description='Lift maintenance work',
            project_name='Test lift service',
            project_location='Delhi',
            site_address='Test address',
            status=Tender.Status.PUBLISHED,
        )

    def create_notification(self, recipient, **overrides):
        defaults = {
            'organisation': self.organisation,
            'recipient': recipient,
            'tender': self.tender,
            'title': 'Tender status updated',
            'message': 'Your tender status has changed.',
        }
        defaults.update(overrides)
        with self.captureOnCommitCallbacks(execute=True):
            return OrganisationNotification.objects.create(**defaults)

    def test_organisation_notification_is_visible_and_emailed_to_organisation_owner(self):
        notification = self.create_notification(self.organisation_user)
        client = APIClient()
        client.force_authenticate(self.organisation_user)

        response = client.get('/api/organisation/notifications/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]['id'], notification.pk)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.organisation_user.email])
        self.assertIn('NLETA/MAIL/0001', mail.outbox[0].body)
        self.assertIn('https://portal.example.test/organisation/tenders', mail.outbox[0].body)
        self.assertIn('<html>', mail.outbox[0].alternatives[0][0])
        notification.refresh_from_db()
        self.assertEqual(notification.email_delivery_status, OrganisationNotification.EmailDeliveryStatus.SENT)

    def test_investor_notification_is_visible_and_emailed_only_to_its_recipient(self):
        notification = self.create_notification(self.investor, title='Bid evaluation updated')
        client = APIClient()
        client.force_authenticate(self.investor)

        response = client.get('/api/investor/notifications/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]['id'], notification.pk)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.investor.email])
        self.assertNotIn(self.organisation_user.email, mail.outbox[0].to)
        self.assertIn('https://portal.example.test/investor/tenders/', mail.outbox[0].body)

    def test_admin_corrigendum_notification_is_visible_and_emailed_to_admin(self):
        corrigendum = Corrigendum.objects.create(
            tender=self.tender,
            created_by=self.organisation_user,
            amendment_number=1,
            reason='Clarify scope',
            details='Updated scope details.',
        )
        notification = self.create_notification(
            self.admin,
            title='Corrigendum requires review',
            corrigendum=corrigendum,
        )
        client = APIClient()
        client.force_authenticate(self.admin)

        response = client.get('/api/admin/notifications/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['results'][0]['id'], notification.pk)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.admin.email])
        self.assertIn(
            'https://portal.example.test/admin/amendments/?corrigendum_id=',
            mail.outbox[0].body,
        )

    def test_failed_email_does_not_roll_back_notification_and_can_be_retried(self):
        with patch(
            'organisation.email_notifications.EmailMultiAlternatives.send',
            side_effect=[
                smtplib.SMTPAuthenticationError(535, b'authentication failed'),
                1,
            ],
        ) as send:
            notification = self.create_notification(self.investor)
            notification.refresh_from_db()
            self.assertTrue(OrganisationNotification.objects.filter(pk=notification.pk).exists())
            self.assertEqual(
                notification.email_delivery_status,
                OrganisationNotification.EmailDeliveryStatus.FAILED,
            )
            self.assertEqual(notification.email_last_error, 'smtp_535')
            self.assertEqual(len(mail.outbox), 0)
            client = APIClient()
            client.force_authenticate(self.investor)
            self.assertEqual(client.get('/api/investor/notifications/').data[0]['id'], notification.pk)
            notification.email_last_attempt_at = timezone.now() - timedelta(minutes=6)
            notification.save(update_fields=['email_last_attempt_at'])
            call_command('retry_notification_emails', stdout=StringIO())

        notification.refresh_from_db()
        self.assertEqual(notification.email_delivery_status, OrganisationNotification.EmailDeliveryStatus.SENT)
        self.assertEqual(notification.email_attempt_count, 2)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(send.call_count, 2)

    def test_repeated_delivery_attempt_does_not_send_duplicate_email_or_create_otp(self):
        notification = self.create_notification(self.investor)

        self.assertTrue(send_notification_email(notification.pk))

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.investor.email])
        self.assertFalse(PendingRegistration.objects.exists())

    @override_settings(
        DEBUG=False,
        FRONTEND_ORIGINS=['http://127.0.0.1:5173', 'https://nleta-e-tender.vercel.app'],
        PRODUCTION_FRONTEND_ORIGIN='https://nleta-e-tender.vercel.app',
    )
    def test_notification_url_skips_localhost_origin_in_production(self):
        notification = self.create_notification(self.organisation_user)
        self.assertIn('https://nleta-e-tender.vercel.app/organisation/tenders', mail.outbox[-1].body)
        self.assertNotIn('127.0.0.1', mail.outbox[-1].body)
        notification.refresh_from_db()
