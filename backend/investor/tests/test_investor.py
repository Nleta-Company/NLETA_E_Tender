from datetime import timedelta
from decimal import Decimal
from io import BytesIO, StringIO

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient
from unittest.mock import patch

from accounts.models import User
from admin_panel.models import TenderPaymentConfiguration
from investor.models import (
    BidSubmissionVersion,
    InvestorApplicationDraft,
    InvestorApplicationDraftDocument,
    InvestorCompanyProfile,
    InvestorDocument,
    InvestorFinancialBidDraft,
    InvestorSavedTender,
    InvestorSupportTicket,
    InvestorTenderRegistration,
)
from organisation.models import (
    Bid,
    BidClarification,
    Corrigendum,
    FinancialBid,
    OrganisationNotification,
    OrganisationProfile,
    Tender,
    TenderAward,
    TenderAttachment,
    TenderBOQ,
)
from organisation.boq import build_tender_boq_workbook


class InvestorPanelTests(TestCase):
    def setUp(self):
        self.investor = User.objects.create_user(
            email='investor@example.test',
            full_name='Test Investor',
            password='S3cure!Investor-2026',
            role=User.Role.INVESTOR,
            is_active=True,
            is_email_verified=True,
        )
        self.organisation_owner = User.objects.create_user(
            email='org@example.test',
            full_name='Test Organisation',
            password='S3cure!Organisation-2026',
            role=User.Role.ORGANISATION,
            is_active=True,
            is_email_verified=True,
        )
        self.profile = OrganisationProfile.objects.create(
            owner=self.organisation_owner,
            organisation_name='Test RWA',
            organisation_type='rwa',
        )
        self.tender = Tender.objects.create(
            organisation=self.profile,
            created_by=self.organisation_owner,
            tender_reference='NLETA/INV/0001',
            tender_title='Lift AMC',
            work_category='Lift AMC',
            tender_type='Open Tender',
            description='Lift maintenance',
            project_name='Lift AMC project',
            project_location='Delhi',
            site_address='Test address',
            status=Tender.Status.PUBLISHED,
        )

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def create_verified_company_profile(self, owner):
        profile = InvestorCompanyProfile.objects.create(
            owner=owner,
            legal_company_name='Lift Company Pvt Ltd',
            business_type='Private Limited Company',
            registration_number='CIN-123456',
            registered_address='10 Test Road',
            state='Delhi',
            district='New Delhi',
            city='New Delhi',
            pin_code='110001',
            authorised_representative='A Test',
            designation='Director',
            pan_number='ABCDE1234F',
            verification_status=InvestorCompanyProfile.VerificationStatus.VERIFIED,
        )
        for requirement in profile.required_documents_status():
            InvestorDocument.objects.create(
                profile=profile,
                document_type=requirement['document_type'],
                title=requirement['title'],
                file=f'investor/test/{requirement["document_type"]}.pdf',
                original_filename=f'{requirement["document_type"]}.pdf',
                status=InvestorDocument.Status.VERIFIED,
            )
        return profile

    def approve_tender_registration(self, investor=None, tender=None):
        return InvestorTenderRegistration.objects.update_or_create(
            investor=investor or self.investor,
            tender=tender or self.tender,
            defaults={
                'payment_status': InvestorTenderRegistration.PaymentStatus.APPROVED,
                'fee_amount': Decimal('125.00'),
            },
        )[0]

    @patch('investor.views.upload_supabase_private_file')
    def test_registration_request_requires_payment_approval_and_is_owner_scoped(self, store_file):
        self.tender.estimated_value = Decimal('500000.00')
        self.tender.bid_submission_start = timezone.now() + timedelta(days=2)
        self.tender.save(update_fields=['estimated_value', 'bid_submission_start'])
        TenderPaymentConfiguration.objects.update_or_create(
            pk=1,
            defaults={
                'enabled_methods': ['upi'],
                'upi_id': 'payments@example.test',
            },
        )
        client = self.client_for(self.investor)

        request = client.post(f'/api/investor/tenders/{self.tender.pk}/register/', {}, format='json')
        self.assertEqual(request.status_code, 201)
        self.assertEqual(request.data['payment_status'], InvestorTenderRegistration.PaymentStatus.PAYMENT_PENDING)
        self.assertTrue(request.data['fee_assigned'])
        self.assertEqual(request.data['fee_amount'], '2000.00')
        registration = InvestorTenderRegistration.objects.get(investor=self.investor, tender=self.tender)
        self.assertFalse(request.data['registered'])

        repeated_request = client.post(f'/api/investor/tenders/{self.tender.pk}/register/', {}, format='json')
        self.assertEqual(repeated_request.status_code, 200)
        self.assertEqual(
            OrganisationNotification.objects.filter(
                recipient=self.investor,
                title='Tender registration request received',
            ).count(),
            1,
        )

        admin = User.objects.create_user(
            email='registration-admin@example.test',
            full_name='Registration Admin',
            password='S3cure!Admin-2026',
            role=User.Role.ADMIN,
            is_active=True,
            is_email_verified=True,
        )
        admin_client = self.client_for(admin)
        assign_fee = admin_client.patch(
            f'/api/admin/investor-registration-payments/{registration.pk}/fee/',
            {'amount': '125.00'},
            format='json',
        )
        self.assertEqual(assign_fee.status_code, 409, assign_fee.data)
        registration.refresh_from_db()
        store_file.side_effect = [
            f'investor/registration-payments/{registration.pk}/screenshots/payment.png',
            f'investor/registration-payments/{registration.pk}/screenshots/payment-replacement.png',
        ]
        payment_details = client.get(f'/api/investor/tenders/{self.tender.pk}/registration-payment/')
        self.assertEqual(payment_details.status_code, 200)
        self.assertTrue(payment_details.data['fee_assigned'])
        self.assertEqual(payment_details.data['fee_amount'], '2000.00')
        self.assertEqual(payment_details.data['payment_configuration']['enabled_methods'], ['upi'])
        TenderAttachment.objects.create(
            tender=self.tender,
            title='Lift BOQ',
            category='BOQ',
            file='organisation/tenders/lift-boq.pdf',
        )
        payment_list = client.get('/api/investor/registration-payments/')
        self.assertEqual(payment_list.status_code, 200)
        self.assertEqual(len(payment_list.data), 1)
        self.assertEqual(payment_list.data[0]['payment_status'], InvestorTenderRegistration.PaymentStatus.PAYMENT_PENDING)
        self.assertFalse(payment_list.data[0]['has_applied'])
        self.assertFalse(payment_list.data[0]['has_application_draft'])
        self.assertEqual(payment_list.data[0]['attachments'][0]['title'], 'Lift BOQ')
        self.assertTrue(payment_list.data[0]['attachments'][0]['preview_url'].endswith('?inline=1'))
        self.assertTrue(payment_list.data[0]['attachments'][0]['download_url'].endswith('?download=1'))

        other_investor = User.objects.create_user(
            email='other-investor@example.test',
            full_name='Other Investor',
            password='S3cure!OtherInvestor-2026',
            role=User.Role.INVESTOR,
            is_active=True,
            is_email_verified=True,
        )
        other_client = self.client_for(other_investor)
        self.assertEqual(
            other_client.get(f'/api/investor/tenders/{self.tender.pk}/registration-payment/').status_code,
            404,
        )
        self.assertEqual(other_client.get('/api/investor/registration-payments/').data, [])
        self.assertEqual(
            other_client.get(
                f'/api/investor/registration-payments/{registration.pk}/file/?field=payment_screenshot',
            ).status_code,
            404,
        )

        screenshot = SimpleUploadedFile(
            'payment.png',
            b'\x89PNG\r\n\x1a\nproof',
            content_type='image/png',
        )
        submit = client.post(
            f'/api/investor/tenders/{self.tender.pk}/registration-payment/',
            {
                'payment_method': 'upi',
                'utr_reference': 'UTR-INVESTOR-REG-001',
                'payment_date': timezone.localdate().isoformat(),
                'paid_amount': '2000.00',
                'payment_screenshot': screenshot,
            },
            format='multipart',
        )
        self.assertEqual(submit.status_code, 202, submit.data)
        registration.refresh_from_db()
        self.assertEqual(
            registration.payment_status,
            InvestorTenderRegistration.PaymentStatus.VERIFICATION_PENDING,
        )
        self.assertEqual(
            registration.payment_screenshot.name,
            f'investor/registration-payments/{registration.pk}/screenshots/payment.png',
        )
        self.assertEqual(other_client.get(
            f'/api/investor/registration-payments/{registration.pk}/file/?field=payment_screenshot',
        ).status_code, 404)
        request_correction = admin_client.post(
            f'/api/admin/investor-registration-payments/{registration.pk}/action/',
            {'action': 'resubmission', 'remarks': 'Please attach a clear payment proof.'},
            format='json',
        )
        self.assertEqual(request_correction.status_code, 200, request_correction.data)
        payment_details = client.get(f'/api/investor/tenders/{self.tender.pk}/registration-payment/')
        self.assertEqual(
            payment_details.data['payment_status'],
            InvestorTenderRegistration.PaymentStatus.RESUBMISSION_REQUIRED,
        )
        self.assertEqual(payment_details.data['payment']['remarks'], 'Please attach a clear payment proof.')

        replacement = SimpleUploadedFile(
            'payment-replacement.png',
            b'\x89PNG\r\n\x1a\nreplacement',
            content_type='image/png',
        )
        resubmit = client.post(
            f'/api/investor/tenders/{self.tender.pk}/registration-payment/',
            {
                'payment_method': 'upi',
                'utr_reference': 'UTR-INVESTOR-REG-002',
                'payment_date': timezone.localdate().isoformat(),
                'paid_amount': '2000.00',
                'payment_screenshot': replacement,
            },
            format='multipart',
        )
        self.assertEqual(resubmit.status_code, 202, resubmit.data)
        approval = admin_client.post(
            f'/api/admin/investor-registration-payments/{registration.pk}/action/',
            {'action': 'approve', 'remarks': ''},
            format='json',
        )
        self.assertEqual(approval.status_code, 200, approval.data)
        registration.refresh_from_db()
        self.assertEqual(registration.payment_status, InvestorTenderRegistration.PaymentStatus.APPROVED)
        self.assertTrue(client.get('/api/investor/tenders/').data[0]['is_registered'])
        self.assertEqual(store_file.call_count, 2)

    def test_investor_role_is_required(self):
        organisation_client = self.client_for(self.organisation_owner)
        response = organisation_client.get('/api/investor/dashboard/')
        self.assertIn(response.status_code, {403, 404})

    def test_investor_profile_is_created_and_updated(self):
        client = self.client_for(self.investor)
        response = client.get('/api/investor/profile/')
        self.assertEqual(response.status_code, 200)
        update = client.patch('/api/investor/profile/', {
            'legal_company_name': 'Lift Company Pvt Ltd',
            'gst_number': '07AAACG0000A1Z1',
        }, format='json')
        self.assertEqual(update.status_code, 200)
        profile = InvestorCompanyProfile.objects.get(owner=self.investor)
        self.assertEqual(profile.legal_company_name, 'Lift Company Pvt Ltd')

    def test_profile_partial_update_preserves_saved_values_when_blank_is_sent(self):
        client = self.client_for(self.investor)
        first = client.patch('/api/investor/profile/', {
            'pan_number': 'abcde1234f',
            'gst_number': '07aaacg0000a1z1',
            'pin_code': '110001',
        }, format='json')
        self.assertEqual(first.status_code, 200)
        cleared = client.patch('/api/investor/profile/', {
            'pan_number': '',
            'gst_number': '',
            'pin_code': '',
        }, format='json')
        self.assertEqual(cleared.status_code, 200)
        self.assertEqual(cleared.data['pan_number'], 'ABCDE1234F')
        self.assertEqual(cleared.data['gst_number'], '07AAACG0000A1Z1')
        self.assertEqual(cleared.data['pin_code'], '110001')

    def test_profile_rejects_invalid_pan_gstin_and_pin_code(self):
        client = self.client_for(self.investor)
        invalid = client.patch('/api/investor/profile/', {
            'pan_number': 'INVALID',
            'gst_number': 'not-a-gstin',
            'pin_code': '12345',
        }, format='json')
        self.assertEqual(invalid.status_code, 400)
        self.assertIn('pan_number', invalid.data)
        self.assertIn('gst_number', invalid.data)
        self.assertIn('pin_code', invalid.data)

    @patch('investor.views.upload_supabase_private_file', return_value='investor/1/profile-image/avatar.png')
    def test_investor_profile_image_upload_persists_private_path(self, upload_image):
        response = self.client_for(self.investor).post('/api/investor/profile/image/', {
            'image': SimpleUploadedFile(
                'company-logo.png',
                b'\x89PNG\r\n\x1a\nimage-content',
                content_type='image/png',
            ),
        }, format='multipart')

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data['has_profile_image'])
        self.assertTrue(response.data['profile_image_url'].endswith('/api/investor/profile/image/'))
        profile = InvestorCompanyProfile.objects.get(owner=self.investor)
        self.assertEqual(profile.profile_image.name, 'investor/1/profile-image/avatar.png')
        upload_image.assert_called_once()

    @patch(
        'investor.views.upload_supabase_private_file',
        side_effect=OSError('Supabase upload failed'),
    )
    def test_profile_image_upload_error_preserves_existing_image(self, upload_image):
        profile = InvestorCompanyProfile.objects.create(
            owner=self.investor,
            legal_company_name='Lift Company Pvt Ltd',
            profile_image='investor/1/profile-image/existing.png',
        )

        response = self.client_for(self.investor).post('/api/investor/profile/image/', {
            'image': SimpleUploadedFile(
                'replacement.png',
                b'\x89PNG\r\n\x1a\nimage-content',
                content_type='image/png',
            ),
        }, format='multipart')

        self.assertEqual(response.status_code, 502)
        profile.refresh_from_db()
        self.assertEqual(profile.profile_image.name, 'investor/1/profile-image/existing.png')
        upload_image.assert_called_once()

    @override_settings(
        SUPABASE_URL='https://storage.example.test',
        SUPABASE_SERVICE_ROLE_KEY='test-service-key',
        SUPABASE_STORAGE_BUCKET='private-documents',
    )
    @patch(
        'investor.views.create_supabase_signed_url',
        side_effect=OSError('Supabase signing failed'),
    )
    def test_signed_profile_image_storage_error_returns_502(self, sign_image):
        InvestorCompanyProfile.objects.create(
            owner=self.investor,
            legal_company_name='Lift Company Pvt Ltd',
            profile_image='investor/1/profile-image/avatar.png',
        )

        response = self.client_for(self.investor).get(
            '/api/investor/profile/image/?signed=1',
        )

        self.assertEqual(response.status_code, 502)
        sign_image.assert_called_once_with('investor/1/profile-image/avatar.png')

    @patch('investor.views.upload_supabase_private_file')
    def test_investor_profile_image_rejects_non_image_upload(self, upload_image):
        response = self.client_for(self.investor).post('/api/investor/profile/image/', {
            'image': SimpleUploadedFile(
                'company-logo.jpg',
                b'not-an-image',
                content_type='image/jpeg',
            ),
        }, format='multipart')

        self.assertEqual(response.status_code, 400)
        self.assertIn('image', response.data)
        self.assertFalse(InvestorCompanyProfile.objects.get(owner=self.investor).profile_image)
        upload_image.assert_not_called()

    def test_investor_cannot_read_another_investors_profile_image(self):
        other_investor = User.objects.create_user(
            email='other-image-investor@example.test',
            full_name='Other Image Investor',
            password='S3cure!Other-2026',
            role=User.Role.INVESTOR,
            is_active=True,
            is_email_verified=True,
        )
        InvestorCompanyProfile.objects.create(
            owner=other_investor,
            legal_company_name='Private Company',
            profile_image='investor/private/profile.png',
        )

        response = self.client_for(self.investor).get(
            f'/api/investor/profile/image/?investor_id={other_investor.pk}&signed=1',
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data['has_image'])

    @override_settings(
        SUPABASE_URL='https://storage.example.test',
        SUPABASE_SERVICE_ROLE_KEY='test-service-key',
        SUPABASE_STORAGE_BUCKET='private-documents',
    )
    @patch(
        'investor.views.create_supabase_signed_url',
        return_value='https://storage.example.test/private-image?token=test',
    )
    def test_organisation_can_read_profile_image_only_for_its_own_bid(self, create_signed_url):
        profile = InvestorCompanyProfile.objects.create(
            owner=self.investor,
            legal_company_name='Lift Company Pvt Ltd',
            profile_image='investor/private/profile.png',
        )
        bid = Bid.objects.create(
            tender=self.tender,
            bidder=self.investor,
            bid_reference='BID/IMAGE/001',
        )
        endpoint = (
            f'/api/investor/profile/image/?investor_id={self.investor.pk}'
            f'&bid_id={bid.pk}&signed=1'
        )
        organisation_client = self.client_for(self.organisation_owner)
        allowed = organisation_client.get(endpoint)
        other_client = self.client_for(User.objects.create_user(
            email='unrelated-org@example.test',
            full_name='Unrelated Organisation',
            password='S3cure!Other-2026',
            role=User.Role.ORGANISATION,
            is_active=True,
            is_email_verified=True,
        ))
        denied = other_client.get(endpoint)

        self.assertEqual(allowed.status_code, 200)
        self.assertTrue(allowed.data['has_image'])
        self.assertEqual(denied.status_code, 404)
        create_signed_url.assert_called_once_with(profile.profile_image.name)

    @override_settings(
        SUPABASE_URL='https://storage.example.test',
        SUPABASE_SERVICE_ROLE_KEY='test-service-key',
        SUPABASE_STORAGE_BUCKET='private-documents',
    )
    @patch(
        'investor.views.create_supabase_signed_url',
        return_value='https://storage.example.test/private-image?token=test',
    )
    def test_admin_can_get_signed_investor_profile_image(self, create_signed_url):
        profile = InvestorCompanyProfile.objects.create(
            owner=self.investor,
            legal_company_name='Lift Company Pvt Ltd',
            profile_image='investor/private/profile.png',
        )
        admin = User.objects.create_user(
            email='admin-image@example.test',
            full_name='Image Admin',
            password='S3cure!Admin-2026',
            role=User.Role.ADMIN,
            is_active=True,
            is_email_verified=True,
        )

        response = self.client_for(admin).get(
            f'/api/investor/profile/image/?investor_id={self.investor.pk}&signed=1',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {
            'url': 'https://storage.example.test/private-image?token=test',
            'is_local': False,
            'has_image': True,
        })
        create_signed_url.assert_called_once_with(profile.profile_image.name)

    def test_profile_completion_and_missing_requirements_use_saved_details_and_documents(self):
        response = self.client_for(self.investor).get('/api/investor/profile/')
        self.assertEqual(response.status_code, 200)
        profile = InvestorCompanyProfile.objects.get(owner=self.investor)
        initial_completion = response.data['completion_percentage']
        self.assertTrue(response.data['missing_company_information'])
        self.assertTrue(response.data['missing_documents'])

        requirement = profile.required_documents_status()[0]
        InvestorDocument.objects.create(
            profile=profile,
            document_type=requirement['document_type'],
            title=requirement['title'],
            file='investor/test/company-document.pdf',
            status=InvestorDocument.Status.PENDING,
        )
        updated = self.client_for(self.investor).get('/api/investor/profile/')
        self.assertGreater(updated.data['completion_percentage'], initial_completion)
        self.assertTrue(updated.data['pending_documents'])

    def test_investor_document_upload_and_replacement_create_pending_versions(self):
        client = self.client_for(self.investor)
        uploads = [
            'investor/1/company-documents/registration-v1.pdf',
            'investor/1/company-documents/registration-v2.pdf',
        ]
        with patch('investor.views.upload_supabase_private_file', side_effect=uploads):
            first = client.post('/api/investor/documents/', {
                'document_type': 'company_registration',
                'title': 'Company Registration',
                'file': SimpleUploadedFile(
                    'registration.pdf',
                    b'%PDF-1.7 first version',
                    content_type='application/pdf',
                ),
            }, format='multipart')
            self.assertEqual(first.status_code, 201, first.data)
            original = InvestorDocument.objects.get(pk=first.data['id'])
            original.status = InvestorDocument.Status.VERIFIED
            original.save(update_fields=['status'])

            profile = original.profile
            profile.verification_status = InvestorCompanyProfile.VerificationStatus.VERIFIED
            profile.save(update_fields=['verification_status'])
            second = client.post('/api/investor/documents/', {
                'document_type': 'company_registration',
                'title': 'Company Registration',
                'file': SimpleUploadedFile(
                    'registration-updated.pdf',
                    b'%PDF-1.7 second version',
                    content_type='application/pdf',
                ),
            }, format='multipart')

        self.assertEqual(second.status_code, 201, second.data)
        original.refresh_from_db()
        replacement = InvestorDocument.objects.get(pk=second.data['id'])
        profile.refresh_from_db()
        self.assertFalse(original.is_current)
        self.assertEqual(replacement.replaces_id, original.pk)
        self.assertTrue(replacement.is_current)
        self.assertEqual(replacement.status, InvestorDocument.Status.PENDING)
        self.assertEqual(profile.verification_status, InvestorCompanyProfile.VerificationStatus.PENDING)

    @override_settings(SUPABASE_URL='', SUPABASE_SERVICE_ROLE_KEY='', SUPABASE_STORAGE_BUCKET='')
    @patch('investor.views.upload_supabase_private_file', return_value=None)
    def test_document_upload_fails_when_private_storage_is_unconfigured(self, upload_file):
        client = self.client_for(self.investor)
        response = client.post('/api/investor/documents/', {
            'document_type': 'company_registration',
            'title': 'Company Registration',
            'file': SimpleUploadedFile(
                'registration.pdf',
                b'%PDF-1.7 test',
                content_type='application/pdf',
            ),
        }, format='multipart')
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data['code'], 'document_storage_unavailable')
        self.assertFalse(InvestorDocument.objects.exists())
        upload_file.assert_called_once()

    @patch(
        'investor.views.upload_supabase_private_file',
        side_effect=OSError('Supabase upload failed'),
    )
    def test_document_storage_error_preserves_existing_document(self, upload_file):
        profile = InvestorCompanyProfile.objects.create(
            owner=self.investor,
            legal_company_name='Lift Company Pvt Ltd',
        )
        existing = InvestorDocument.objects.create(
            profile=profile,
            document_type='company_registration',
            title='Company Registration',
            file='investor/1/company-documents/existing.pdf',
            original_filename='existing.pdf',
            is_current=True,
        )

        response = self.client_for(self.investor).post('/api/investor/documents/', {
            'document_type': 'company_registration',
            'title': 'Company Registration',
            'file': SimpleUploadedFile(
                'replacement.pdf',
                b'%PDF-1.7 replacement',
                content_type='application/pdf',
            ),
        }, format='multipart')

        self.assertEqual(response.status_code, 502)
        existing.refresh_from_db()
        self.assertTrue(existing.is_current)
        self.assertEqual(existing.file.name, 'investor/1/company-documents/existing.pdf')
        self.assertEqual(InvestorDocument.objects.filter(profile=profile).count(), 1)
        upload_file.assert_called_once()

    @override_settings(
        SUPABASE_URL='https://storage.example.test',
        SUPABASE_SERVICE_ROLE_KEY='test-service-key',
        SUPABASE_STORAGE_BUCKET='private-documents',
    )
    @patch(
        'investor.views.create_supabase_signed_url',
        return_value='https://storage.example.test/private-document?token=test',
    )
    def test_investor_private_document_access_is_owner_scoped(self, create_signed_url):
        profile = InvestorCompanyProfile.objects.create(
            owner=self.investor,
            legal_company_name='Lift Company Pvt Ltd',
        )
        document = InvestorDocument.objects.create(
            profile=profile,
            document_type='company_registration',
            title='Company Registration',
            file='investor/private/registration.pdf',
        )
        owner_response = self.client_for(self.investor).get(
            f'/api/investor/documents/{document.pk}/file/?inline=1',
        )
        other_investor = User.objects.create_user(
            email='other-investor@example.test',
            full_name='Other Investor',
            password='S3cure!Other-2026',
            role=User.Role.INVESTOR,
            is_active=True,
            is_email_verified=True,
        )
        denied = self.client_for(other_investor).get(
            f'/api/investor/documents/{document.pk}/file/?inline=1',
        )
        self.assertEqual(owner_response.status_code, 302)
        self.assertEqual(denied.status_code, 404)
        create_signed_url.assert_called_once_with(document.file.name, download=False)

    @override_settings(
        SUPABASE_URL='https://storage.example.test',
        SUPABASE_SERVICE_ROLE_KEY='test-service-key',
        SUPABASE_STORAGE_BUCKET='private-documents',
    )
    @patch(
        'investor.views.create_supabase_signed_url',
        return_value='https://storage.example.test/private-document?token=test',
    )
    def test_signed_private_document_url_is_owner_scoped(self, create_signed_url):
        profile = InvestorCompanyProfile.objects.create(
            owner=self.investor,
            legal_company_name='Lift Company Pvt Ltd',
        )
        document = InvestorDocument.objects.create(
            profile=profile,
            document_type='pan',
            title='PAN',
            file='investor/private/pan.png',
        )
        endpoint = f'/api/investor/documents/{document.pk}/file/?inline=1&signed=1'
        owner_response = self.client_for(self.investor).get(endpoint)
        other_investor = User.objects.create_user(
            email='other-investor-preview@example.test',
            full_name='Other Investor',
            password='S3cure!Other-2026',
            role=User.Role.INVESTOR,
            is_active=True,
            is_email_verified=True,
        )
        denied = self.client_for(other_investor).get(endpoint)

        self.assertEqual(owner_response.status_code, 200)
        self.assertEqual(owner_response.data, {
            'url': 'https://storage.example.test/private-document?token=test',
            'is_local': False,
        })
        self.assertEqual(denied.status_code, 404)
        create_signed_url.assert_called_once_with(document.file.name, download=False)

    def test_published_tender_discovery_and_saved_tender(self):
        client = self.client_for(self.investor)
        listed = client.get('/api/investor/tenders/')
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data), 1)
        saved = client.post(f'/api/investor/saved-tenders/{self.tender.pk}/', {}, format='json')
        self.assertEqual(saved.status_code, 201)
        self.assertTrue(InvestorSavedTender.objects.filter(
            investor=self.investor,
            tender=self.tender,
        ).exists())

    def test_public_tender_browsing_keeps_expired_published_tenders_for_results(self):
        Tender.objects.create(
            organisation=self.profile,
            created_by=self.organisation_owner,
            tender_reference='NLETA/INV/DRAFT',
            tender_title='Draft Tender',
            work_category='Lift AMC',
            tender_type='Open Tender',
            status=Tender.Status.DRAFT,
        )
        cancelled = Tender.objects.create(
            organisation=self.profile,
            created_by=self.organisation_owner,
            tender_reference='NLETA/INV/CANCELLED',
            tender_title='Cancelled Tender',
            work_category='Lift AMC',
            tender_type='Open Tender',
            status=Tender.Status.CANCELLED,
        )
        expired = Tender.objects.create(
            organisation=self.profile,
            created_by=self.organisation_owner,
            tender_reference='NLETA/INV/EXPIRED',
            tender_title='Expired Tender',
            work_category='Lift AMC',
            tender_type='Open Tender',
            bid_submission_deadline=timezone.now() - timedelta(days=1),
            status=Tender.Status.PUBLISHED,
        )

        response = APIClient().get('/api/public/tenders/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 2)
        expired_row = next(row for row in response.data['results'] if row['id'] == expired.pk)
        self.assertEqual(expired_row['phase'], 'result_pending')
        self.assertEqual(expired_row['organisation_logo_url'], '')
        self.assertEqual(
            APIClient().get(f'/api/public/tenders/{cancelled.pk}/').status_code,
            404,
        )
        self.assertEqual(
            APIClient().get(f'/api/public/tenders/{expired.pk}/').status_code,
            200,
        )

    def test_tender_cards_expose_phases_and_register_before_opening(self):
        now = timezone.now()
        self.tender.bid_submission_start = now + timedelta(days=1)
        self.tender.bid_submission_deadline = now + timedelta(days=2)
        self.tender.save(update_fields=['bid_submission_start', 'bid_submission_deadline'])
        client = self.client_for(self.investor)

        upcoming = client.get('/api/investor/tenders/').data[0]
        self.assertEqual(upcoming['phase'], 'upcoming')
        self.assertFalse(upcoming['is_registered'])
        self.assertFalse(upcoming['has_applied'])

        registered = client.post(f'/api/investor/tenders/{self.tender.pk}/register/', {}, format='json')
        self.assertEqual(registered.status_code, 201)
        duplicate = client.post(f'/api/investor/tenders/{self.tender.pk}/register/', {}, format='json')
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(
            InvestorTenderRegistration.objects.filter(investor=self.investor, tender=self.tender).count(),
            1,
        )
        requested = client.get('/api/investor/tenders/').data[0]
        self.assertFalse(requested['is_registered'])
        self.assertEqual(
            requested['registration_payment_status'],
            InvestorTenderRegistration.PaymentStatus.PAYMENT_PENDING,
        )

        self.tender.bid_submission_start = now - timedelta(hours=1)
        self.tender.bid_submission_deadline = now + timedelta(days=1)
        self.tender.save(update_fields=['bid_submission_start', 'bid_submission_deadline'])
        self.assertEqual(client.get('/api/investor/tenders/').data[0]['phase'], 'open')
        late_registration = client.post(
            f'/api/investor/tenders/{self.tender.pk}/register/',
            {},
            format='json',
        )
        self.assertEqual(late_registration.status_code, 400)

        self.tender.bid_submission_deadline = now - timedelta(minutes=1)
        self.tender.status = Tender.Status.CLOSED
        self.tender.save(update_fields=['bid_submission_deadline', 'status'])
        self.assertEqual(client.get('/api/investor/tenders/').data[0]['phase'], 'result_pending')

        bid = Bid.objects.create(
            tender=self.tender,
            bidder=self.investor,
            bid_reference='NLETA/BID/RESULT-001',
        )
        TenderAward.objects.create(
            tender=self.tender,
            selected_bid=bid,
            award_amount=Decimal('125000.00'),
            award_date=timezone.localdate(),
            created_by=self.organisation_owner,
            status=TenderAward.Status.AWARD_APPROVED,
        )
        result = client.get(f'/api/investor/tenders/{self.tender.pk}/')
        self.assertEqual(result.data['tender']['phase'], 'result')
        self.assertEqual(result.data['result']['your_outcome'], 'awarded')

    def test_application_cannot_be_submitted_before_bid_opening(self):
        self.create_verified_company_profile(self.investor)
        self.approve_tender_registration()
        self.tender.bid_submission_start = timezone.now() + timedelta(days=1)
        self.tender.bid_submission_deadline = timezone.now() + timedelta(days=2)
        self.tender.save(update_fields=['bid_submission_start', 'bid_submission_deadline'])

        response = self.client_for(self.investor).post(
            f'/api/investor/tenders/{self.tender.pk}/apply/',
            {},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('have not opened', response.data['detail'])
        self.assertFalse(Bid.objects.filter(tender=self.tender, bidder=self.investor).exists())

    def test_open_tender_application_requires_approved_registration_payment(self):
        self.create_verified_company_profile(self.investor)
        now = timezone.now()
        self.tender.bid_submission_start = now - timedelta(hours=1)
        self.tender.bid_submission_deadline = now + timedelta(days=1)
        self.tender.save(update_fields=['bid_submission_start', 'bid_submission_deadline'])
        client = self.client_for(self.investor)

        pending = InvestorTenderRegistration.objects.create(
            investor=self.investor,
            tender=self.tender,
            payment_status=InvestorTenderRegistration.PaymentStatus.PAYMENT_PENDING,
        )
        response = client.post(f'/api/investor/tenders/{self.tender.pk}/apply/', {}, format='json')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data['payment_status'], pending.payment_status)
        self.assertFalse(Bid.objects.filter(tender=self.tender, bidder=self.investor).exists())

        pending.payment_status = InvestorTenderRegistration.PaymentStatus.APPROVED
        pending.save(update_fields=['payment_status'])
        approved = client.post(f'/api/investor/tenders/{self.tender.pk}/apply/', {}, format='json')
        self.assertEqual(approved.status_code, 201, approved.data)

    def test_registration_deadline_is_returned_for_investor_application_views(self):
        registration_deadline = timezone.now() + timedelta(days=1)
        self.tender.bid_submission_start = registration_deadline
        self.tender.bid_submission_deadline = registration_deadline + timedelta(days=1)
        self.tender.save(update_fields=['bid_submission_start', 'bid_submission_deadline'])
        bid = Bid.objects.create(
            tender=self.tender,
            bidder=self.investor,
            bid_reference='NLETA/BID/REGISTRATION-DEADLINE',
        )
        client = self.client_for(self.investor)

        applications = client.get('/api/investor/applications/')
        self.assertEqual(applications.status_code, 200)
        self.assertEqual(applications.data[0]['registration_deadline'], registration_deadline)

        detail = client.get(f'/api/investor/applications/{bid.pk}/')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(
            detail.data['application']['tender']['registration_deadline'],
            registration_deadline,
        )

        history = client.get('/api/investor/bid-history/')
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.data[0]['registration_deadline'], registration_deadline)

    def test_application_draft_autosave_is_private_to_its_investor(self):
        self.tender.minimum_experience = 'At least three years of lift maintenance work'
        self.tender.save(update_fields=['minimum_experience'])
        self.approve_tender_registration()
        client = self.client_for(self.investor)
        path = f'/api/investor/tenders/{self.tender.pk}/application-draft/'
        empty_draft = client.get(path)
        self.assertEqual(empty_draft.status_code, 200, empty_draft.data)
        self.assertEqual(empty_draft.data['data'], {})
        self.assertEqual(empty_draft.data['documents'], [])

        saved = client.patch(path, {
            'data': {
                'declarations': {'minimum_experience': True},
                'terms_accepted': False,
            },
        }, format='json')
        self.assertEqual(saved.status_code, 200, saved.data)
        draft = InvestorApplicationDraft.objects.get(investor=self.investor, tender=self.tender)
        self.assertEqual(draft.data['declarations'], {'minimum_experience': True})
        registration_status = client.get('/api/investor/registration-payments/')
        self.assertEqual(registration_status.status_code, 200)
        self.assertTrue(registration_status.data[0]['has_application_draft'])

        other_investor = User.objects.create_user(
            email='other-investor@example.test',
            full_name='Other Investor',
            password='S3cure!Other-2026',
            role=User.Role.INVESTOR,
            is_active=True,
            is_email_verified=True,
        )
        private_response = self.client_for(other_investor).get(path)
        self.assertEqual(private_response.status_code, 200)
        self.assertEqual(private_response.data['data'], {})
        self.assertEqual(private_response.data['documents'], [])
        self.assertEqual(
            InvestorApplicationDraftDocument.objects.filter(draft=draft).count(),
            0,
        )

    def test_optional_application_documents_are_multiple_and_visible_to_both_parties(self):
        self.create_verified_company_profile(self.investor)
        self.approve_tender_registration()
        self.tender.required_documents = ['Company registration']
        self.tender.save(update_fields=['required_documents'])
        client = self.client_for(self.investor)
        draft_path = f'/api/investor/tenders/{self.tender.pk}/application-draft/'
        saved = client.patch(draft_path, {
            'data': {'declarations': {}, 'terms_accepted': True},
        }, format='json')
        self.assertEqual(saved.status_code, 200, saved.data)

        stored_files = [
            f'investor/{self.investor.pk}/application-drafts/{self.tender.pk}/additional-documents/one.pdf',
            f'investor/{self.investor.pk}/application-drafts/{self.tender.pk}/additional-documents/two.pdf',
            f'investor/{self.investor.pk}/application-drafts/{self.tender.pk}/company-registration.pdf',
        ]
        with patch('investor.views.upload_supabase_private_file', side_effect=stored_files):
            for filename in ('one.pdf', 'two.pdf'):
                uploaded = client.post(
                    f'/api/investor/tenders/{self.tender.pk}/application-draft/documents/',
                    {
                        'category': 'additional_document',
                        'title': filename,
                        'file': SimpleUploadedFile(filename, b'%PDF-1.4 test', content_type='application/pdf'),
                    },
                    format='multipart',
                )
                self.assertEqual(uploaded.status_code, 201, uploaded.data)
                self.assertTrue(uploaded.data['is_additional'])

            draft_documents = client.get(draft_path).data['documents']
            self.assertEqual(sum(item['is_additional'] for item in draft_documents), 2)

            incomplete = client.post(
                f'/api/investor/tenders/{self.tender.pk}/apply/',
                {},
                format='json',
            )
            self.assertEqual(incomplete.status_code, 400)
            self.assertEqual(incomplete.data['missing_documents'], ['Company registration'])

            required_upload = client.post(
                f'/api/investor/tenders/{self.tender.pk}/application-draft/documents/',
                {
                    'category': 'Company registration',
                    'file': SimpleUploadedFile(
                        'company-registration.pdf',
                        b'%PDF-1.4 required',
                        content_type='application/pdf',
                    ),
                },
                format='multipart',
            )
            self.assertEqual(required_upload.status_code, 201, required_upload.data)

        submitted = client.post(
            f'/api/investor/tenders/{self.tender.pk}/apply/',
            {},
            format='json',
        )
        self.assertEqual(submitted.status_code, 201, submitted.data)
        bid = Bid.objects.get(pk=submitted.data['id'])
        self.assertEqual(bid.documents.count(), 3)
        self.assertEqual(
            bid.documents.filter(category='Additional Document').count(),
            2,
        )

        investor_applications = client.get('/api/investor/applications/')
        self.assertEqual(investor_applications.status_code, 200)
        self.assertEqual(len(investor_applications.data[0]['documents']), 3)
        organisation_bids = self.client_for(self.organisation_owner).get('/api/organisation/bids/')
        self.assertEqual(organisation_bids.status_code, 200)
        self.assertEqual(len(organisation_bids.data[0]['documents']), 3)
        self.assertEqual(
            sum(document['category'] == 'Additional Document' for document in organisation_bids.data[0]['documents']),
            2,
        )

    @patch(
        'investor.views.upload_supabase_private_file',
        side_effect=OSError('Supabase upload failed'),
    )
    def test_application_document_storage_error_preserves_existing_draft_document(self, upload_file):
        self.approve_tender_registration()
        self.tender.required_documents = ['Company registration']
        self.tender.save(update_fields=['required_documents'])
        draft = InvestorApplicationDraft.objects.create(
            investor=self.investor,
            tender=self.tender,
        )
        existing = InvestorApplicationDraftDocument.objects.create(
            draft=draft,
            title='Company registration',
            category='Company registration',
            original_filename='existing.pdf',
            file='investor/1/application-drafts/1/existing.pdf',
        )

        response = self.client_for(self.investor).post(
            f'/api/investor/tenders/{self.tender.pk}/application-draft/documents/',
            {
                'category': 'Company registration',
                'file': SimpleUploadedFile(
                    'replacement.pdf',
                    b'%PDF-1.7 replacement',
                    content_type='application/pdf',
                ),
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 502)
        existing.refresh_from_db()
        self.assertEqual(existing.file.name, 'investor/1/application-drafts/1/existing.pdf')
        self.assertEqual(InvestorApplicationDraftDocument.objects.filter(draft=draft).count(), 1)
        upload_file.assert_called_once()

    def test_final_application_saves_declarations_and_keeps_financial_bid_sealed(self):
        self.create_verified_company_profile(self.investor)
        self.approve_tender_registration()
        self.tender.minimum_experience = 'At least three years of lift maintenance work'
        self.tender.required_documents = ['Company registration']
        self.tender.save(update_fields=['minimum_experience'])
        self.tender.save(update_fields=['required_documents'])
        client = self.client_for(self.investor)
        path = f'/api/investor/tenders/{self.tender.pk}/application-draft/'
        legacy_quote = client.patch(path, {
            'data': {
                'declarations': {},
                'terms_accepted': False,
                'quoted_amount': '125000.00',
            },
        }, format='json')
        self.assertEqual(legacy_quote.status_code, 400)

        incomplete = client.patch(path, {
            'data': {
                'declarations': {},
                'terms_accepted': False,
            },
        }, format='json')
        self.assertEqual(incomplete.status_code, 200, incomplete.data)
        rejected = client.post(f'/api/investor/tenders/{self.tender.pk}/apply/', {}, format='json')
        self.assertEqual(rejected.status_code, 400)
        self.assertFalse(Bid.objects.filter(tender=self.tender, bidder=self.investor).exists())

        complete = client.patch(path, {
            'data': {
                'declarations': {'minimum_experience': True},
                'terms_accepted': True,
            },
        }, format='json')
        self.assertEqual(complete.status_code, 200, complete.data)
        with patch(
            'investor.views.upload_supabase_private_file',
            return_value='investor/test/application-drafts/company-registration.pdf',
        ):
            uploaded = client.post(
                f'/api/investor/tenders/{self.tender.pk}/application-draft/documents/',
                {
                    'category': 'Company registration',
                    'file': SimpleUploadedFile(
                        'company-registration.pdf',
                        b'%PDF-1.4 test',
                        content_type='application/pdf',
                    ),
                },
                format='multipart',
            )
        self.assertEqual(uploaded.status_code, 201, uploaded.data)
        submitted = client.post(f'/api/investor/tenders/{self.tender.pk}/apply/', {}, format='json')
        self.assertEqual(submitted.status_code, 201, submitted.data)

        bid = Bid.objects.get(pk=submitted.data['id'])
        version = BidSubmissionVersion.objects.get(bid=bid, cover='application')
        self.assertEqual(version.snapshot['declarations'], {'minimum_experience': True})
        self.assertFalse(FinancialBid.objects.filter(bid=bid).exists())
        self.assertIsNone(bid.investor_acknowledgement.financial_submitted_at)
        self.assertEqual(
            bid.documents.get().file.name,
            'investor/test/application-drafts/company-registration.pdf',
        )
        organisation_response = self.client_for(self.organisation_owner).get('/api/organisation/bids/')
        self.assertEqual(organisation_response.status_code, 200)
        self.assertEqual(
            organisation_response.data[0]['application_data']['declarations'],
            {'minimum_experience': True},
        )
        self.assertIn('bid-document', organisation_response.data[0]['documents'][0]['preview_url'])
        investor_response = client.get(f'/api/investor/applications/{bid.pk}/')
        self.assertEqual(
            investor_response.data['application']['application_data']['declarations'],
            {'minimum_experience': True},
        )

    def test_investor_financial_boq_draft_is_private_and_final_submission_is_locked(self):
        bid = Bid.objects.create(
            tender=self.tender,
            bidder=self.investor,
            bid_reference='NLETA/BID/BOQ/001',
            status='qualified',
        )
        boq = TenderBOQ.objects.create(
            tender=self.tender,
            created_by=self.organisation_owner,
            contract_number='CONTRACT-1',
            pricing_fields=['freight_amount', 'gst_percent'],
            items=[{
                'section': 'Lift work',
                'description': 'Supply and installation',
                'item_code': 'LIFT-1',
                'quantity': '2.000',
                'unit': 'Nos',
            }],
        )
        path = f'/api/investor/financial-bids/{bid.pk}/'
        client = self.client_for(self.investor)
        loaded = client.get(path)
        self.assertEqual(loaded.status_code, 200, loaded.data)
        self.assertEqual(loaded.data['boq']['id'], boq.pk)
        self.assertFalse(loaded.data['final_submitted'])

        payload = {
            'items': [{
                'bidder_rate': '100.00',
                'charges': {'freight_amount': '50.00', 'gst_percent': '10'},
            }],
            'remarks': 'Delivery included',
        }
        saved = client.patch(path, payload, format='json')
        self.assertEqual(saved.status_code, 200, saved.data)
        draft = InvestorFinancialBidDraft.objects.get(bid=bid)
        self.assertEqual(draft.data['items'][0]['bidder_rate'], '100.00')

        other_investor = User.objects.create_user(
            email='boq-other@example.test',
            full_name='Other Bidder',
            password='S3cure!Other-2026',
            role=User.Role.INVESTOR,
            is_active=True,
            is_email_verified=True,
        )
        self.assertEqual(self.client_for(other_investor).get(path).status_code, 404)

        submitted = client.post(path, {}, format='json')
        self.assertEqual(submitted.status_code, 201, submitted.data)
        financial = FinancialBid.objects.get(bid=bid)
        self.assertEqual(financial.quoted_amount, Decimal('275.00'))
        self.assertEqual(financial.boq_data['items'][0]['amounts']['gst'], '25.00')
        self.assertTrue(financial.boq_data['items'][0]['amounts']['total'] == '275.00')
        self.assertFalse(InvestorFinancialBidDraft.objects.filter(bid=bid).exists())
        self.assertIsNotNone(bid.investor_acknowledgement.financial_submitted_at)
        self.assertEqual(client.patch(path, payload, format='json').status_code, 409)
        organisation_bids = self.client_for(self.organisation_owner).get('/api/organisation/bids/')
        self.assertEqual(organisation_bids.status_code, 200)
        self.assertNotIn('boq_data', str(organisation_bids.data))

    def test_application_submits_editor_boq_atomically_and_keeps_it_confidential(self):
        self.create_verified_company_profile(self.investor)
        self.approve_tender_registration()
        boq = TenderBOQ.objects.create(
            tender=self.tender,
            created_by=self.organisation_owner,
            pricing_fields=['freight_amount', 'gst_percent'],
            items=[{
                'section': 'Lift work',
                'description': 'Supply and installation',
                'item_code': 'LIFT-1',
                'quantity': '2.000',
                'unit': 'Nos',
            }],
        )
        client = self.client_for(self.investor)
        saved = client.patch(
            f'/api/investor/tenders/{self.tender.pk}/application-draft/',
            {'data': {
                'declarations': {},
                'terms_accepted': True,
                'boq': {
                    'items': [{
                        'bidder_rate': '100.00',
                        'charges': {'freight_amount': '50.00', 'gst_percent': '10'},
                    }],
                    'remarks': 'Delivery included',
                },
                'boq_submission_method': 'portal',
            }},
            format='json',
        )
        self.assertEqual(saved.status_code, 200, saved.data)

        submitted = client.post(f'/api/investor/tenders/{self.tender.pk}/apply/', {}, format='json')
        self.assertEqual(submitted.status_code, 201, submitted.data)
        bid = Bid.objects.get(pk=submitted.data['id'])
        financial = FinancialBid.objects.get(bid=bid)
        self.assertEqual(financial.quoted_amount, Decimal('275.00'))
        self.assertFalse(financial.opened)
        self.assertEqual(financial.boq_data['items'][0]['amounts']['total'], '275.00')
        self.assertTrue(submitted.data['financial_submitted'])
        self.assertIsNotNone(bid.investor_acknowledgement.financial_submitted_at)
        self.assertTrue(BidSubmissionVersion.objects.filter(bid=bid, cover='financial').exists())
        self.assertFalse(InvestorApplicationDraft.objects.filter(tender=self.tender).exists())
        self.assertEqual(
            client.post(f'/api/investor/tenders/{self.tender.pk}/apply/', {}, format='json').status_code,
            409,
        )
        organisation_client = self.client_for(self.organisation_owner)
        financial_evaluation = organisation_client.get(
            f'/api/organisation/tenders/{self.tender.pk}/financial-evaluation/',
        )
        self.assertEqual(financial_evaluation.status_code, 200)
        self.assertFalse(financial_evaluation.data['financial_opened'])
        self.assertFalse(financial_evaluation.data['opening_allowed'])
        self.assertEqual(financial_evaluation.data['comparative_statement'], [])
        self.assertEqual(financial_evaluation.data['eligible_bidders'][0]['opening_status'], 'sealed')
        self.assertNotIn('quoted_amount', financial_evaluation.data['eligible_bidders'][0])
        self.assertNotIn('boq_data', financial_evaluation.data['eligible_bidders'][0])
        self.assertNotIn('275.00', str(financial_evaluation.data))
        self.assertEqual(
            organisation_client.post(
                f'/api/organisation/tenders/{self.tender.pk}/financial-bids/open/',
                {},
                format='json',
            ).status_code,
            409,
        )

        applications = client.get('/api/investor/applications/')
        self.assertEqual(applications.status_code, 200)
        self.assertEqual(applications.data[0]['boq']['id'], boq.pk)
        financial_detail = client.get(f'/api/investor/financial-bids/{bid.pk}/')
        self.assertEqual(financial_detail.status_code, 200)
        self.assertEqual(financial_detail.data['financial_bid']['boq_data']['total'], '275.00')

    def test_uploaded_nleta_workbook_is_validated_and_original_is_retained(self):
        self.create_verified_company_profile(self.investor)
        self.approve_tender_registration()
        boq = TenderBOQ.objects.create(
            tender=self.tender,
            created_by=self.organisation_owner,
            pricing_fields=['freight_amount', 'gst_percent'],
            items=[{
                'section': 'Lift work',
                'description': 'Supply and installation',
                'item_code': 'LIFT-1',
                'quantity': '2.000',
                'unit': 'Nos',
            }],
        )
        boq.generated_workbook = build_tender_boq_workbook(self.tender, boq)
        boq.save(update_fields=['generated_workbook'])
        workbook = load_workbook(BytesIO(bytes(boq.generated_workbook)))
        sheet = workbook['BoQ1']
        incomplete_workbook_data = BytesIO()
        workbook.save(incomplete_workbook_data)
        sheet['M13'] = 100
        sheet['P13'] = 50
        sheet['T13'] = 10
        workbook_data = BytesIO()
        workbook.save(workbook_data)

        client = self.client_for(self.investor)
        draft_path = f'/api/investor/tenders/{self.tender.pk}/application-draft/'
        saved = client.patch(draft_path, {'data': {
            'declarations': {},
            'terms_accepted': True,
            'boq_submission_method': 'upload',
        }}, format='json')
        self.assertEqual(saved.status_code, 200, saved.data)
        incomplete_workbook_file = SimpleUploadedFile(
            'incomplete-boq.xlsx',
            incomplete_workbook_data.getvalue(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        incomplete_stored_path = (
            f'investor/{self.investor.pk}/application-drafts/{self.tender.pk}'
            '/financial-boq/incomplete.xlsx'
        )
        stored_path = f'investor/{self.investor.pk}/application-drafts/{self.tender.pk}/financial-boq/original.xlsx'
        with (
            patch(
                'investor.views.upload_supabase_private_file',
                side_effect=[incomplete_stored_path, stored_path],
            ),
            patch('investor.views.delete_supabase_private_file') as delete_file,
        ):
            incomplete_upload = client.post(
                f'/api/investor/tenders/{self.tender.pk}/application-draft/documents/',
                {'category': 'financial_boq', 'file': incomplete_workbook_file},
                format='multipart',
            )
            self.assertEqual(incomplete_upload.status_code, 201, incomplete_upload.data)
            self.assertFalse(Bid.objects.filter(tender=self.tender, bidder=self.investor).exists())
            incomplete_submission = client.post(
                f'/api/investor/tenders/{self.tender.pk}/apply/',
                {},
                format='json',
            )
            self.assertEqual(incomplete_submission.status_code, 400, incomplete_submission.data)
            self.assertIn('This value is required.', str(incomplete_submission.data))
            self.assertFalse(Bid.objects.filter(tender=self.tender, bidder=self.investor).exists())

            workbook_file = SimpleUploadedFile(
                'completed-boq.xlsx',
                workbook_data.getvalue(),
                content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            )
            uploaded = client.post(
                f'/api/investor/tenders/{self.tender.pk}/application-draft/documents/',
                {'category': 'financial_boq', 'file': workbook_file},
                format='multipart',
            )
            self.assertEqual(uploaded.status_code, 201, uploaded.data)
            delete_file.assert_called_once_with(incomplete_stored_path)

        self.assertTrue(InvestorApplicationDraftDocument.objects.filter(
            draft__investor=self.investor,
            draft__tender=self.tender,
            category='financial_boq',
        ).exists())

        submitted = client.post(f'/api/investor/tenders/{self.tender.pk}/apply/', {}, format='json')
        self.assertEqual(submitted.status_code, 201, submitted.data)
        bid = Bid.objects.get(pk=submitted.data['id'])
        financial = FinancialBid.objects.get(bid=bid)
        self.assertEqual(financial.quoted_amount, Decimal('275.00'))
        self.assertEqual(financial.original_workbook_path, stored_path)
        self.assertEqual(financial.original_workbook_name, 'completed-boq.xlsx')
        financial_detail = client.get(f'/api/investor/financial-bids/{bid.pk}/')
        self.assertIn('workbook/', financial_detail.data['financial_bid']['original_workbook_url'])

        with patch('investor.views.create_supabase_signed_url', return_value='https://storage.example/download'):
            investor_download = client.get(f'/api/investor/financial-bids/{bid.pk}/workbook/')
        self.assertEqual(investor_download.status_code, 302)
        self.assertEqual(investor_download['Location'], 'https://storage.example/download')

        other_client = self.client_for(self.organisation_owner)
        self.assertEqual(
            other_client.get(f'/api/organisation/bids/{bid.pk}/financial-boq/workbook/').status_code,
            404,
        )
        financial.opened = True
        financial.save(update_fields=['opened'])
        with patch('organisation.views.create_supabase_signed_url', return_value='https://storage.example/opened'):
            organisation_download = other_client.get(
                f'/api/organisation/bids/{bid.pk}/financial-boq/workbook/',
            )
        self.assertEqual(organisation_download.status_code, 302)
        self.assertEqual(organisation_download['Location'], 'https://storage.example/opened')

    def test_uploaded_filled_pdf_boq_submits_cleanly_for_organisation_boq_attachment(self):
        self.create_verified_company_profile(self.investor)
        self.approve_tender_registration()
        TenderAttachment.objects.create(
            tender=self.tender,
            title='Bill of Quantities (BOQ) / Price Schedule',
            category='BOQ',
            file=SimpleUploadedFile('org-boq.pdf', b'%PDF-1.4 org-boq', content_type='application/pdf'),
        )
        client = self.client_for(self.investor)
        saved = client.patch(
            f'/api/investor/tenders/{self.tender.pk}/application-draft/',
            {'data': {'declarations': {}, 'terms_accepted': True, 'boq_submission_method': 'upload'}},
            format='json',
        )
        self.assertEqual(saved.status_code, 200, saved.data)

        stored_path = f'investor/{self.investor.pk}/application-drafts/{self.tender.pk}/financial-boq/filled-boq.pdf'
        with patch('investor.views.upload_supabase_private_file', return_value=stored_path):
            uploaded = client.post(
                f'/api/investor/tenders/{self.tender.pk}/application-draft/documents/',
                {
                    'category': 'financial_boq',
                    'title': 'filled-boq.pdf',
                    'file': SimpleUploadedFile('filled-boq.pdf', b'%PDF-1.4 filled-boq', content_type='application/pdf'),
                },
                format='multipart',
            )
        self.assertEqual(uploaded.status_code, 201, uploaded.data)
        submitted = client.post(f'/api/investor/tenders/{self.tender.pk}/apply/', {}, format='json')
        self.assertEqual(submitted.status_code, 201, submitted.data)
        bid = Bid.objects.get(pk=submitted.data['id'])
        financial = FinancialBid.objects.get(bid=bid)
        self.assertEqual(financial.original_workbook_path, stored_path)
        self.assertEqual(financial.original_workbook_name, 'filled-boq.pdf')
        self.assertEqual(financial.boq_data.get('submission_method'), 'uploaded_file')

    @override_settings(
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
        DEFAULT_FROM_EMAIL='nleta@example.test',
    )
    def test_registered_tender_reminders_email_and_dashboard_notifications_are_idempotent(self):
        now = timezone.now()
        self.tender.bid_submission_start = now + timedelta(minutes=50)
        self.tender.save(update_fields=['bid_submission_start'])
        registration = InvestorTenderRegistration.objects.create(
            investor=self.investor,
            tender=self.tender,
        )

        with self.captureOnCommitCallbacks(execute=True):
            call_command('send_tender_opening_notifications', stdout=StringIO())
            call_command('send_tender_opening_notifications', stdout=StringIO())
        registration.refresh_from_db()
        self.assertIsNotNone(registration.reminder_notification_sent_at)
        self.assertIsNotNone(registration.reminder_email_sent_at)
        self.assertEqual(len(mail.outbox), 1)

        self.tender.bid_submission_start = timezone.now() - timedelta(minutes=1)
        self.tender.save(update_fields=['bid_submission_start'])
        with self.captureOnCommitCallbacks(execute=True):
            call_command('send_tender_opening_notifications', stdout=StringIO())
            call_command('send_tender_opening_notifications', stdout=StringIO())
        registration.refresh_from_db()
        self.assertIsNotNone(registration.opening_notification_sent_at)
        self.assertIsNotNone(registration.opening_email_sent_at)
        self.assertEqual(len(mail.outbox), 2)

        client = self.client_for(self.investor)
        dashboard = client.get('/api/investor/dashboard/')
        self.assertEqual(len(dashboard.data['notifications']), 2)
        self.assertEqual(len(client.get('/api/investor/notifications/').data), 2)

    def test_public_tender_category_filter_uses_category_alias(self):
        Tender.objects.create(
            organisation=self.profile,
            created_by=self.organisation_owner,
            tender_reference='NLETA/INV/ESCALATOR',
            tender_title='Escalator Maintenance',
            work_category='Escalator Maintenance',
            tender_type='Open Tender',
            status=Tender.Status.PUBLISHED,
        )

        response = APIClient().get('/api/public/tenders/?category=Lift%20AMC')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['results'][0]['id'], self.tender.pk)

    def test_public_tender_category_filter_includes_new_equipment_categories(self):
        categories = (
            ('NLETA/INV/CAR-STACKER', 'Car Stacker'),
            ('NLETA/INV/SCISSOR-LIFT', 'Scissor Lift'),
            ('NLETA/INV/HYDRAULIC-LIFT', 'Hydraulic Lift'),
            ('NLETA/INV/MOVING-WALK', 'Moving Walk'),
            ('NLETA/INV/TRAVELATOR', 'Travelator'),
        )
        for reference, category in categories:
            Tender.objects.create(
                organisation=self.profile,
                created_by=self.organisation_owner,
                tender_reference=reference,
                tender_title=category,
                work_category=category,
                tender_type='Open Tender',
                status=Tender.Status.PUBLISHED,
            )

        for category in ('Car Stacker', 'Scissor Lift', 'Hydraulic Lift'):
            with self.subTest(category=category):
                response = APIClient().get('/api/public/tenders/', {'category': category})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data['count'], 1)
                self.assertEqual(response.data['results'][0]['work_category'], category)

        for category in ('Moving Walk', 'Travelator'):
            with self.subTest(category=category):
                response = APIClient().get('/api/public/tenders/', {'category': category})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data['count'], 2)

    def test_public_tender_status_filters_include_undated_open_and_expired_tenders(self):
        expired = Tender.objects.create(
            organisation=self.profile,
            created_by=self.organisation_owner,
            tender_reference='NLETA/INV/EXPIRED',
            tender_title='Expired lift tender',
            work_category='Lift AMC',
            tender_type='Open Tender',
            bid_submission_deadline=timezone.now() - timedelta(minutes=1),
            status=Tender.Status.PUBLISHED,
        )
        upcoming = Tender.objects.create(
            organisation=self.profile,
            created_by=self.organisation_owner,
            tender_reference='NLETA/INV/UPCOMING',
            tender_title='Upcoming lift tender',
            work_category='Lift AMC',
            tender_type='Open Tender',
            bid_submission_start=timezone.now() + timedelta(days=1),
            status=Tender.Status.PUBLISHED,
        )
        awarded = Tender.objects.create(
            organisation=self.profile,
            created_by=self.organisation_owner,
            tender_reference='NLETA/INV/AWARDED',
            tender_title='Awarded lift tender',
            work_category='Lift AMC',
            tender_type='Open Tender',
            status=Tender.Status.PUBLISHED,
        )
        awarded_bid = Bid.objects.create(
            tender=awarded,
            bidder=self.investor,
            bid_reference='NLETA/BID/AWARDED',
        )
        TenderAward.objects.create(
            tender=awarded,
            selected_bid=awarded_bid,
            award_amount=Decimal('1000.00'),
            award_date=timezone.localdate(),
            created_by=self.organisation_owner,
            status=TenderAward.Status.AWARD_APPROVED,
        )
        client = APIClient()

        open_response = client.get('/api/public/tenders/?status=open')
        closed_response = client.get('/api/public/tenders/?status=closed')
        upcoming_response = client.get('/api/public/tenders/?status=upcoming')
        awarded_response = client.get('/api/public/tenders/?status=awarded')

        self.assertEqual(open_response.data['count'], 1)
        self.assertEqual(open_response.data['results'][0]['id'], self.tender.pk)
        self.assertEqual(closed_response.data['count'], 1)
        self.assertEqual(closed_response.data['results'][0]['id'], expired.pk)
        self.assertEqual(upcoming_response.data['count'], 1)
        self.assertEqual(upcoming_response.data['results'][0]['id'], upcoming.pk)
        self.assertEqual(awarded_response.data['count'], 1)
        self.assertEqual(awarded_response.data['results'][0]['id'], awarded.pk)

    def test_public_tender_list_paginates_at_25_and_exposes_uploaded_logo_url(self):
        self.profile.logo.name = 'organisation/logos/test-logo.png'
        self.profile.save(update_fields=['logo'])
        for index in range(25):
            Tender.objects.create(
                organisation=self.profile,
                created_by=self.organisation_owner,
                tender_reference=f'NLETA/INV/PAGE-{index}',
                tender_title=f'Lift AMC {index}',
                work_category='Lift AMC',
                tender_type='Open Tender',
                status=Tender.Status.PUBLISHED,
            )

        first_page = APIClient().get('/api/public/tenders/')
        second_page = APIClient().get('/api/public/tenders/?page=2')
        oversized_page = APIClient().get('/api/public/tenders/?page_size=100')

        self.assertEqual(first_page.status_code, 200)
        self.assertEqual(first_page.data['count'], 26)
        self.assertEqual(len(first_page.data['results']), 25)
        self.assertTrue(first_page.data['next'])
        self.assertEqual(len(second_page.data['results']), 1)
        self.assertEqual(len(oversized_page.data['results']), 25)
        self.assertTrue(
            first_page.data['results'][0]['organisation_logo_url'].endswith(
                f'/api/organisation/private-files/profile/{self.profile.pk}/logo/?inline=1'
            )
        )

    def test_published_amendment_appears_in_tender_details_and_saved_investor_feed(self):
        InvestorSavedTender.objects.create(investor=self.investor, tender=self.tender)
        amendment = Corrigendum.objects.create(
            tender=self.tender,
            created_by=self.organisation_owner,
            amendment_number=1,
            amendment_type=Corrigendum.AmendmentType.DEADLINE,
            reason='Provide additional bidding time.',
            details='The submission deadline has been extended.',
            previous_values={'bid_submission_deadline': None},
            new_values={'bid_submission_deadline': '2026-12-30T12:00:00+05:30'},
            status=Corrigendum.Status.PUBLISHED,
            published_at=timezone.now(),
        )
        client = self.client_for(self.investor)
        detail = client.get(f'/api/investor/tenders/{self.tender.pk}/')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data['corrigenda'][0]['id'], amendment.pk)
        self.assertEqual(detail.data['corrigenda'][0]['amendment_number'], 1)

        feed = client.get('/api/investor/corrigenda/')
        self.assertEqual(feed.status_code, 200)
        self.assertEqual([row['id'] for row in feed.data], [amendment.pk])

    def test_pending_amendment_is_not_visible_to_investors(self):
        InvestorSavedTender.objects.create(investor=self.investor, tender=self.tender)
        amendment = Corrigendum.objects.create(
            tender=self.tender,
            created_by=self.organisation_owner,
            amendment_number=1,
            reason='Clarify scope',
            details='Pending Admin review.',
        )
        client = self.client_for(self.investor)
        detail = client.get(f'/api/investor/tenders/{self.tender.pk}/')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data['corrigenda'], [])

        feed = client.get('/api/investor/corrigenda/')
        self.assertEqual(feed.status_code, 200)
        self.assertEqual(feed.data, [])

    def test_amendment_notification_is_linked_and_unread_count_updates(self):
        amendment = Corrigendum.objects.create(
            tender=self.tender,
            created_by=self.organisation_owner,
            amendment_number=1,
            reason='Clarification',
            details='See the tender amendment.',
            status=Corrigendum.Status.PUBLISHED,
            published_at=timezone.now(),
        )
        notification = OrganisationNotification.objects.create(
            organisation=self.profile,
            recipient=self.investor,
            tender=self.tender,
            corrigendum=amendment,
            title='Amendment No. 1 published',
            message='Review the amendment.',
        )
        client = self.client_for(self.investor)
        count = client.get('/api/investor/notifications/unread-count/')
        self.assertEqual(count.data, {'unread_count': 1})
        rows = client.get('/api/investor/notifications/')
        self.assertEqual(rows.data[0]['corrigendum_id'], amendment.pk)
        self.assertEqual(rows.data[0]['url'], f'/investor/tenders/{self.tender.pk}#amendment-{amendment.pk}')
        marked = client.post(f'/api/investor/notifications/{notification.pk}/read/')
        self.assertEqual(marked.status_code, 200)
        self.assertEqual(client.get('/api/investor/notifications/unread-count/').data, {'unread_count': 0})

    def test_unpublished_tender_is_not_visible(self):
        self.tender.status = Tender.Status.DRAFT
        self.tender.save(update_fields=['status'])
        client = self.client_for(self.investor)
        response = client.get('/api/investor/tenders/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_investor_tender_attachments_provide_inline_and_download_links(self):
        attachment = TenderAttachment.objects.create(
            tender=self.tender,
            title='Lift BOQ',
            category='BOQ',
            file='organisation/tenders/lift-boq.xlsx',
        )
        response = self.client_for(self.investor).get(f'/api/investor/tenders/{self.tender.pk}/')
        self.assertEqual(response.status_code, 200)
        serialized = next(item for item in response.data['attachments'] if item['id'] == attachment.pk)
        self.assertIn('?inline=1', serialized['preview_url'])
        self.assertIn('?download=1', serialized['download_url'])

    def test_published_tender_boq_is_available_on_details_registration_and_download(self):
        boq = TenderBOQ.objects.create(
            tender=self.tender,
            created_by=self.organisation_owner,
            contract_number='NLETA/CONTRACT/456',
            items=[{
                'section': 'Lift installation',
                'description': 'Passenger lift installation and commissioning',
                'item_code': 'LIFT-02',
                'quantity': '1.000',
                'unit': 'Nos',
                'estimated_rate': '95000.00',
                'gst_percent': '18.00',
            }],
        )
        client = self.client_for(self.investor)

        details = client.get(f'/api/investor/tenders/{self.tender.pk}/')
        self.assertEqual(details.status_code, 200)
        self.assertEqual(details.data['boq']['id'], boq.pk)
        self.assertEqual(details.data['boq']['items'][0]['description'], boq.items[0]['description'])
        self.assertIn(f'/api/investor/tenders/{self.tender.pk}/boq/download/', details.data['boq']['download_url'])
        self.assertEqual(details.data['boq']['sheet']['name'], 'BoQ1')
        self.assertEqual(details.data['boq']['sheet']['rows'][0][0], 'Item Rate BoQ')

        self.approve_tender_registration()
        registrations = client.get('/api/investor/registration-payments/')
        self.assertEqual(registrations.status_code, 200)
        self.assertEqual(registrations.data[0]['boq']['id'], boq.pk)

        download = client.get(f'/api/investor/tenders/{self.tender.pk}/boq/download/')
        self.assertEqual(download.status_code, 200)
        self.assertEqual(
            download['Content-Type'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        self.assertTrue(download.content.startswith(b'PK'))

    def test_cancelled_tender_is_hidden_even_if_saved_or_previously_bid_on(self):
        bid = Bid.objects.create(
            tender=self.tender,
            bidder=self.investor,
            bid_reference='NLETA/BID/CANCELLED-001',
        )
        InvestorSavedTender.objects.create(investor=self.investor, tender=self.tender)
        attachment = TenderAttachment.objects.create(
            tender=self.tender,
            title='Tender specifications',
            file='organisation/tenders/specifications.pdf',
        )
        OrganisationNotification.objects.create(
            organisation=self.profile,
            recipient=self.investor,
            tender=self.tender,
            title='Tender update',
            message='Review the tender update.',
        )
        self.tender.status = Tender.Status.CANCELLED
        self.tender.save(update_fields=['status'])
        client = self.client_for(self.investor)

        self.assertEqual(client.get('/api/investor/tenders/').data, [])
        self.assertEqual(client.get('/api/investor/saved-tenders/').data, [])
        self.assertEqual(client.get(f'/api/investor/tenders/{self.tender.pk}/').status_code, 404)
        self.assertEqual(
            client.get(f'/api/organisation/private-files/tender-document/{attachment.pk}/file/').status_code,
            403,
        )
        self.assertEqual(client.get('/api/investor/applications/').data, [])
        self.assertEqual(client.get(f'/api/investor/applications/{bid.pk}/').status_code, 404)
        self.assertEqual(client.get('/api/investor/bid-history/').data, [])
        self.assertEqual(client.get('/api/investor/notifications/').data, [])
        self.assertEqual(client.get('/api/investor/notifications/unread-count/').data, {'unread_count': 0})

    def test_cancelled_tender_blocks_existing_bid_submissions_and_clarifications(self):
        bid = Bid.objects.create(
            tender=self.tender,
            bidder=self.investor,
            bid_reference='NLETA/BID/CANCELLED-002',
        )
        self.tender.status = Tender.Status.CANCELLED
        self.tender.save(update_fields=['status'])
        client = self.client_for(self.investor)

        technical = client.post(
            f'/api/investor/technical-bids/{bid.pk}/',
            {},
            format='multipart',
        )
        financial = client.post(
            f'/api/investor/financial-bids/{bid.pk}/',
            {'quoted_amount': '100000.00'},
            format='json',
        )
        clarification = client.post(
            f'/api/investor/clarifications/{bid.pk}/',
            {'query': 'Please clarify the scope.'},
            format='json',
        )

        self.assertEqual(technical.status_code, 409, technical.data)
        self.assertEqual(financial.status_code, 409, financial.data)
        self.assertEqual(clarification.status_code, 409, clarification.data)
        self.assertFalse(bid.documents.exists())
        self.assertFalse(hasattr(bid, 'financial_bid'))
        self.assertFalse(BidClarification.objects.filter(bid=bid).exists())

    def test_duplicate_application_is_prevented(self):
        self.create_verified_company_profile(self.investor)
        self.approve_tender_registration()
        client = self.client_for(self.investor)
        first = client.post(f'/api/investor/tenders/{self.tender.pk}/apply/', {}, format='json')
        self.assertEqual(first.status_code, 201)
        second = client.post(f'/api/investor/tenders/{self.tender.pk}/apply/', {}, format='json')
        self.assertEqual(second.status_code, 409)

    def test_pending_company_verification_does_not_block_application_submission(self):
        profile = self.create_verified_company_profile(self.investor)
        profile.verification_status = InvestorCompanyProfile.VerificationStatus.PENDING
        profile.save(update_fields=['verification_status'])
        InvestorDocument.objects.filter(profile=profile).update(status=InvestorDocument.Status.PENDING)
        self.approve_tender_registration()

        response = self.client_for(self.investor).post(
            f'/api/investor/tenders/{self.tender.pk}/apply/',
            {},
            format='json',
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(profile.verification_status, InvestorCompanyProfile.VerificationStatus.PENDING)
        organisation_bids = self.client_for(self.organisation_owner).get('/api/organisation/bids/')
        self.assertEqual(
            organisation_bids.data[0]['company_verification_status'],
            InvestorCompanyProfile.VerificationStatus.PENDING,
        )

    def test_investor_cannot_apply_without_required_company_document_uploads(self):
        profile = InvestorCompanyProfile.objects.create(
            owner=self.investor,
            legal_company_name='Lift Company Pvt Ltd',
            business_type='Private Limited Company',
            registration_number='CIN-123456',
            registered_address='10 Test Road',
            state='Delhi',
            district='New Delhi',
            city='New Delhi',
            pin_code='110001',
            authorised_representative='A Test',
            designation='Director',
            pan_number='ABCDE1234F',
            verification_status=InvestorCompanyProfile.VerificationStatus.VERIFIED,
        )
        response = self.client_for(self.investor).post(
            f'/api/investor/tenders/{self.tender.pk}/apply/',
            {},
            format='json',
        )
        self.assertEqual(response.status_code, 403)
        self.assertTrue(response.data['missing_documents'])
        self.assertEqual(profile.verification_status, InvestorCompanyProfile.VerificationStatus.VERIFIED)

    def test_clarification_submission_requires_owned_application(self):
        self.create_verified_company_profile(self.investor)
        self.approve_tender_registration()
        client = self.client_for(self.investor)
        apply = client.post(f'/api/investor/tenders/{self.tender.pk}/apply/', {}, format='json')
        bid_id = apply.data['id']

        submitted = client.post(
            f'/api/investor/clarifications/{bid_id}/',
            {'query': 'Please clarify AMC scope.'},
            format='json',
        )
        self.assertEqual(submitted.status_code, 201)
        clarification = BidClarification.objects.get(bid_id=bid_id)
        self.assertEqual(clarification.query, 'Please clarify AMC scope.')

        missing = client.post(
            '/api/investor/clarifications/999999/',
            {'query': 'Cross application attempt.'},
            format='json',
        )
        self.assertEqual(missing.status_code, 404)

    def test_clarification_submission_route_rejects_missing_id(self):
        client = self.client_for(self.investor)
        response = client.post(
            '/api/investor/clarifications/',
            {'query': 'No application id.'},
            format='json',
        )
        self.assertIn(response.status_code, {400, 404})

    def test_support_accepts_json_and_is_visible_to_investor_and_admin(self):
        investor_client = self.client_for(self.investor)
        submitted = investor_client.post(
            '/api/investor/support/',
            {
                'category': 'Technical issue',
                'subject': 'Upload failed',
                'description': 'The technical document upload needs review.',
            },
            format='json',
        )
        self.assertEqual(submitted.status_code, 201)
        ticket = InvestorSupportTicket.objects.get(investor=self.investor)
        self.assertEqual(ticket.subject, 'Upload failed')

        investor_list = investor_client.get('/api/investor/support/')
        self.assertEqual(investor_list.status_code, 200)
        self.assertEqual(investor_list.data[0]['subject'], 'Upload failed')

        admin = User.objects.create_user(
            email='admin-support@example.test',
            full_name='Support Admin',
            password='S3cure!Admin-2026',
            role=User.Role.ADMIN,
            is_active=True,
            is_email_verified=True,
        )
        admin_client = self.client_for(admin)
        admin_list = admin_client.get('/api/admin/investor-support/')
        self.assertEqual(admin_list.status_code, 200)
        self.assertTrue(any(row['subject'] == 'Upload failed' for row in admin_list.data))

    def test_support_json_requires_fields(self):
        client = self.client_for(self.investor)
        response = client.post(
            '/api/investor/support/',
            {'category': 'Other', 'subject': '', 'description': ''},
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_other_investor_cannot_submit_to_application(self):
        profile = InvestorCompanyProfile.objects.create(
            owner=self.investor,
            legal_company_name='Test Investor',
            verification_status='verified',
        )
        bid = Bid.objects.create(
            tender=self.tender,
            bidder=self.investor,
            bid_reference='BID/INV/CROSS',
        )
        other_investor = User.objects.create_user(
            email='other-investor@example.test',
            full_name='Other Investor',
            password='S3cure!Investor-2026',
            role=User.Role.INVESTOR,
            is_active=True,
            is_email_verified=True,
        )
        client = self.client_for(other_investor)
        response = client.post(
            f'/api/investor/clarifications/{bid.pk}/',
            {'query': 'Unauthorized question.'},
            format='json',
        )
        self.assertEqual(response.status_code, 404)

    def test_organisation_can_see_investor_clarification_for_owned_tender(self):
        InvestorCompanyProfile.objects.create(
            owner=self.investor,
            legal_company_name='Test Investor',
            verification_status='verified',
        )
        bid = Bid.objects.create(
            tender=self.tender,
            bidder=self.investor,
            bid_reference='BID/INV/ORG',
        )
        clarification = BidClarification.objects.create(
            bid=bid,
            submitted_by=self.investor,
            query='Can the response deadline be extended?',
        )
        organisation_client = self.client_for(self.organisation_owner)
        response = organisation_client.get(
            f'/api/organisation/bids/{bid.pk}/clarifications/',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(any(
            item['query'] == clarification.query
            for item in response.data
        ))

    def test_saved_tenders_reject_unpublished_tenders_and_category_aliases_match(self):
        draft_tender = Tender.objects.create(
            organisation=self.profile,
            created_by=self.organisation_owner,
            tender_reference='NLETA/INV/SAVED-DRAFT',
            tender_title='Draft Lift Modernisation',
            work_category='Lift Modernisation',
            tender_type='Open Tender',
            status=Tender.Status.DRAFT,
        )
        published_modern = Tender.objects.create(
            organisation=self.profile,
            created_by=self.organisation_owner,
            tender_reference='NLETA/INV/MODERN-1',
            tender_title='Published Modernisation',
            work_category='Lift Modernisation',
            tender_type='Open Tender',
            status=Tender.Status.PUBLISHED,
        )
        client = self.client_for(self.investor)
        self.assertEqual(
            client.post(f'/api/investor/saved-tenders/{draft_tender.pk}/', {}, format='json').status_code,
            404,
        )
        filtered = client.get('/api/investor/tenders/?category=Lift+Modernization')
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual([item['id'] for item in filtered.data], [published_modern.pk])

    @override_settings(
        SUPABASE_URL='https://storage.example.test',
        SUPABASE_SERVICE_ROLE_KEY='test-service-key',
        SUPABASE_STORAGE_BUCKET='private-documents',
    )
    @patch('investor.views.create_supabase_signed_url', side_effect=OSError('timeout'))
    def test_registration_payment_file_returns_502_on_supabase_error(self, _signed_url):
        registration = InvestorTenderRegistration.objects.create(
            investor=self.investor,
            tender=self.tender,
            fee_amount=Decimal('2000.00'),
            payment_screenshot='investor/registration-payments/999/screenshots/missing.png',
        )
        response = self.client_for(self.investor).get(
            f'/api/investor/registration-payments/{registration.pk}/file/?field=payment_screenshot',
        )
        self.assertEqual(response.status_code, 502)
