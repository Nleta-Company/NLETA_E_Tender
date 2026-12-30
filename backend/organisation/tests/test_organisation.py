from decimal import Decimal
from datetime import date, timedelta
import json
from unittest.mock import MagicMock, patch
from urllib.parse import unquote, urlsplit

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from nleta_backend.settings import infer_supabase_url_from_database_url
from investor.models import InvestorCompanyProfile, InvestorDocument, InvestorSavedTender
from organisation.models import (
    Bid,
    Contract,
    Corrigendum,
    FinancialBid,
    FinancialBidEvaluationHistory,
    OrganisationProfile,
    OrganisationNotification,
    SupportTicket,
    TechnicalEvaluation,
    Tender,
    TenderBOQ,
    TenderDocumentVersion,
    TenderAward,
    TenderPayment,
    BidClarification,
    ContractMilestone,
    OrganisationAuditLog,
    OrganisationDocument,
    OrganisationDocumentRevision,
    PaymentHistory,
    ProgressRecord,
    TenderAwardHistory,
    TenderCancellation,
    TenderCancellationHistory,
)
from organisation.serializers import TenderSerializer
from organisation.services import (
    delete_supabase_private_file,
    generate_unique_bid_reference,
    upload_supabase_private_file,
)


class TenderPaymentScheduleValidationTests(SimpleTestCase):
    def test_percentage_schedule_must_total_exactly_one_hundred(self):
        serializer = TenderSerializer(
            data={
                'payment_terms': (
                    'Custom Payment Terms\n'
                    'Basis: percentage\n'
                    'Stage 1: Work Order | 25%\n'
                    'Stage 2: Completion | 50%'
                ),
            },
            partial=True,
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn('must total exactly 100%', str(serializer.errors))

    def test_valid_percentage_and_fixed_amount_schedules_are_accepted(self):
        schedules = (
            'Milestone Based\nBasis: percentage\nStage 1: Work Order | 25%\nStage 2: Completion | 75%',
            'Custom Payment Terms\nBasis: amount\nStage 1: Material delivery | INR 2500.00\nStage 2: Handover | INR 5000.00',
            'Quarterly payments after service acceptance.',
        )

        for schedule in schedules:
            with self.subTest(schedule=schedule):
                serializer = TenderSerializer(
                    data={'payment_terms': schedule},
                    partial=True,
                )
                self.assertTrue(serializer.is_valid(), serializer.errors)


class TenderOptionalLegacyFieldTests(SimpleTestCase):
    def test_legacy_fields_are_not_required_by_tender_serializer(self):
        serializer = TenderSerializer(data={
            'tender_title': 'Lift Modernisation',
            'work_category': 'Lift Modernisation',
            'tender_type': 'Open Tender',
        })

        self.assertTrue(serializer.is_valid(), serializer.errors)
        for field in (
            'technical_specifications',
            'other_eligibility',
            'general_terms',
            'required_documents',
        ):
            with self.subTest(field=field):
                self.assertFalse(serializer.fields[field].required)


class OrganisationBackendTests(TestCase):
    def setUp(self):
        self.document_version_patcher = patch('admin_panel.views.create_tender_document_version')
        self.create_document_version = self.document_version_patcher.start()
        self.addCleanup(self.document_version_patcher.stop)
        self.client = APIClient()
        self.owner = User.objects.create_user(
            email='org-owner@example.test',
            full_name='Organisation Owner',
            password='S3cure!Organisation-2026',
            role=User.Role.ORGANISATION,
            is_active=True,
            is_email_verified=True,
        )
        self.other_owner = User.objects.create_user(
            email='other-org@example.test',
            full_name='Other Organisation',
            password='S3cure!Other-2026',
            role=User.Role.ORGANISATION,
            is_active=True,
            is_email_verified=True,
        )
        self.investor = User.objects.create_user(
            email='bidder@example.test',
            full_name='Bidder Company',
            password='S3cure!Bidder-2026',
            role=User.Role.INVESTOR,
            is_active=True,
            is_email_verified=True,
        )
        self.admin = User.objects.create_user(
            email='amendment-admin@example.test',
            full_name='Amendment Admin',
            password='S3cure!AmendmentAdmin-2026',
            role=User.Role.ADMIN,
            is_active=True,
            is_email_verified=True,
        )
        self.profile = OrganisationProfile.objects.create(
            owner=self.owner,
            organisation_name='Green Heights RWA',
            organisation_type=OrganisationProfile.OrganisationType.RWA,
            official_email=self.owner.email,
        )
        self.other_profile = OrganisationProfile.objects.create(
            owner=self.other_owner,
            organisation_name='Other RWA',
            organisation_type=OrganisationProfile.OrganisationType.RWA,
            official_email=self.other_owner.email,
        )

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def test_supabase_project_url_is_inferred_only_from_supabase_pooler_database_url(self):
        database_url = (
            'postgresql://postgres.project-ref-123:unused@'
            'aws-0-us-east-1.pooler.supabase.com:6543/postgres'
        )
        self.assertEqual(
            infer_supabase_url_from_database_url(database_url),
            'https://project-ref-123.supabase.co',
        )
        self.assertEqual(
            infer_supabase_url_from_database_url('postgresql://user:unused@db.example.test:5432/postgres'),
            '',
        )
        self.assertEqual(
            infer_supabase_url_from_database_url(
                'postgresql://postgres@aws-0-us-east-1.pooler.supabase.com:6543/postgres',
            ),
            '',
        )

    def create_tender(self, profile=None, status=Tender.Status.DRAFT):
        return Tender.objects.create(
            organisation=profile or self.profile,
            created_by=(profile.owner if profile else self.owner),
            tender_reference=f'NLETA/TEST/{Tender.objects.count() + 1}',
            tender_title='Lift AMC Tender',
            work_category='Lift AMC',
            tender_type='Open Tender',
            description='Annual maintenance of passenger lifts.',
            project_name='Lift Maintenance',
            project_location='Gurugram',
            site_address='Test site',
            status=status,
        )

    def add_required_documents(self, profile=None, verification_status=OrganisationDocument.VerificationStatus.VERIFICATION_PENDING):
        profile = profile or self.profile
        return [
            OrganisationDocument.objects.create(
                profile=profile,
                document_type=document_type,
                title=title,
                file=f'organisation/{profile.pk}/documents/{document_type}.pdf',
                original_filename=f'{document_type}.pdf',
                file_type='application/pdf',
                file_size=128,
                verification_status=verification_status,
            )
            for document_type, title in OrganisationDocument.DocumentType.choices
        ]

    def test_cancelled_tender_rejects_organisation_attachment_upload(self):
        tender = self.create_tender(status=Tender.Status.CANCELLED)
        document = SimpleUploadedFile(
            'tender-document.pdf',
            b'%PDF-1.4 test document',
            content_type='application/pdf',
        )

        response = self.client_for(self.owner).post(
            f'/api/organisation/tenders/{tender.pk}/attachments/',
            {'title': 'Updated specifications', 'file': document},
            format='multipart',
        )

        self.assertEqual(response.status_code, 409, response.data)
        self.assertFalse(tender.attachments.exists())
        status_response = self.client_for(self.owner).get(
            f'/api/organisation/tenders/{tender.pk}/status/',
        )
        self.assertEqual(status_response.data['publication_status'], 'cancelled')

    @patch(
        'organisation.views.store_organisation_file',
        return_value='organisation/1/tenders/1/attachments/boq.xlsx',
    )
    def test_tender_attachments_include_inline_and_download_urls(self, store_file):
        tender = self.create_tender()
        document = SimpleUploadedFile(
            'boq.xlsx',
            b'BOQ contents',
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        response = self.client_for(self.owner).post(
            f'/api/organisation/tenders/{tender.pk}/attachments/',
            {'title': 'BOQ', 'category': 'boq', 'file': document},
            format='multipart',
        )

        self.assertEqual(response.status_code, 201, response.data)
        attachment_id = response.data['id']
        self.assertIn(
            f'/private-files/tender-document/{attachment_id}/file/?inline=1',
            response.data['preview_url'],
        )
        self.assertIn(
            f'/private-files/tender-document/{attachment_id}/file/?download=1',
            response.data['download_url'],
        )

        tender_list = self.client_for(self.owner).get('/api/organisation/tenders/')
        self.assertEqual(tender_list.status_code, 200)
        attachment = tender_list.data[0]['attachments'][0]
        self.assertEqual(attachment['preview_url'], response.data['preview_url'])
        self.assertEqual(attachment['download_url'], response.data['download_url'])
        store_file.assert_called_once()

    def test_organisation_cannot_create_or_upload_a_tender_boq(self):
        tender = self.create_tender()
        client = self.client_for(self.owner)
        response = client.get(f'/api/organisation/tenders/{tender.pk}/boq/')
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data['boq'])
        self.assertEqual(
            client.post(f'/api/organisation/tenders/{tender.pk}/boq/', {}, format='json').status_code,
            405,
        )
        self.assertFalse(TenderBOQ.objects.filter(tender=tender).exists())
        self.assertEqual(
            client.get(f'/api/organisation/tenders/{tender.pk}/boq/download/').status_code,
            404,
        )
        self.assertEqual(
            self.client_for(self.other_owner).get(f'/api/organisation/tenders/{tender.pk}/boq/').status_code,
            404,
        )

    def test_published_tender_boq_backfill_is_idempotent_and_visible_to_organisation(self):
        from organisation.boq import backfill_published_tender_boqs

        tender = self.create_tender(status=Tender.Status.PUBLISHED)
        tender.publication_date = timezone.now()
        tender.save(update_fields=['publication_date'])

        self.assertEqual(backfill_published_tender_boqs(), 1)
        boq = TenderBOQ.objects.get(tender=tender)
        self.assertTrue(bytes(boq.generated_workbook).startswith(b'PK'))

        response = self.client_for(self.owner).get('/api/organisation/tenders/')
        self.assertEqual(response.status_code, 200)
        serialized = next(item for item in response.data if item['id'] == tender.pk)
        self.assertEqual(serialized['boq']['id'], boq.pk)

        sheet_response = self.client_for(self.owner).get(
            f'/api/organisation/tenders/{tender.pk}/boq/',
        )
        self.assertEqual(sheet_response.status_code, 200)
        sheet = sheet_response.data['boq']['sheet']
        self.assertEqual(sheet['name'], 'BoQ1')
        self.assertEqual(sheet['max_column'], 55)
        self.assertEqual(sheet['rows'][0][0], 'Item Rate BoQ')
        self.assertIsNone(sheet['rows'][12][12])

        public_detail = self.client.get(f'/api/public/tenders/{tender.pk}/')
        self.assertEqual(public_detail.status_code, 200)
        self.assertEqual(public_detail.data['tender']['boq']['sheet']['name'], 'BoQ1')

        download = self.client_for(self.owner).get(
            f'/api/organisation/tenders/{tender.pk}/boq/download/',
        )
        self.assertEqual(download.status_code, 200)
        self.assertTrue(download.content.startswith(b'PK'))

        self.assertEqual(backfill_published_tender_boqs(), 0)
        self.assertEqual(TenderBOQ.objects.filter(tender=tender).count(), 1)

    def test_profile_create_read_update_and_completion(self):
        client = self.client_for(self.owner)
        response = client.get('/api/organisation/profile/')
        self.assertEqual(response.status_code, 200)
        response = client.patch('/api/organisation/profile/', {
            'organisation_name': 'Green Heights Resident Welfare Association',
            'registration_number': 'RWA/2026/001',
            'pan': 'AAACG0000A',
            'registered_address': 'Sector 45',
            'state': 'Haryana',
            'district': 'Gurugram',
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.organisation_name, 'Green Heights Resident Welfare Association')
        self.assertEqual(self.profile.state, 'Haryana')
        self.assertEqual(self.profile.district, 'Gurugram')
        self.assertEqual(self.profile.official_email, self.owner.email)
        self.assertEqual(OrganisationProfile.objects.filter(owner=self.owner).count(), 1)
        self.assertGreater(self.profile.completion_percentage(), 0)
        read_back = client.get('/api/organisation/profile/')
        self.assertEqual(read_back.status_code, 200)
        self.assertEqual(read_back.data['organisation_name'], self.profile.organisation_name)
        self.assertEqual(read_back.data['state'], 'Haryana')

    def test_profile_put_updates_existing_profile_and_keeps_omitted_fields(self):
        response = self.client_for(self.owner).put('/api/organisation/profile/', {
            'organisation_name': 'Updated Green Heights',
            'mobile_number': '+91 9876543210',
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['mobile_number'], '+91 9876543210')
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.organisation_name, 'Updated Green Heights')
        self.assertEqual(self.profile.mobile_number, '+91 9876543210')
        self.assertEqual(self.profile.official_email, self.owner.email)
        self.assertEqual(OrganisationProfile.objects.filter(owner=self.owner).count(), 1)

    def test_profile_update_rejects_invalid_field_data(self):
        response = self.client_for(self.owner).patch('/api/organisation/profile/', {
            'official_email': 'not-an-email',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('official_email', response.data)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.official_email, self.owner.email)

    @patch(
        'organisation.views.upload_supabase_private_file',
        return_value='organisation/1/logo/20261219/profile.png',
    )
    def test_profile_logo_upload_is_saved_only_after_private_storage_confirms_it(self, upload_file):
        logo = SimpleUploadedFile(
            'organisation-logo.png',
            b'\x89PNG\r\n\x1a\nvalid-test-image',
            content_type='image/png',
        )
        response = self.client_for(self.owner).post(
            '/api/organisation/profile/logo/',
            {'logo': logo},
            format='multipart',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['logo'].endswith('/logo/20261219/profile.png'))
        self.assertIn(f'/organisation/private-files/profile/{self.profile.pk}/logo/', response.data['logo_url'])
        self.assertTrue(response.data['logo_url'].endswith('?inline=1'))
        upload_file.assert_called_once()
        self.assertEqual(
            upload_file.call_args.args[0].name,
            'organisation-logo.png',
        )
        self.assertEqual(upload_file.call_args.args[1], f'organisation/{self.profile.pk}/logo')
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.logo.name, 'organisation/1/logo/20261219/profile.png')

        invalid_logo = SimpleUploadedFile(
            'organisation-logo.png',
            b'%PDF-1.7 not-an-image',
            content_type='image/png',
        )
        invalid = self.client_for(self.owner).post(
            '/api/organisation/profile/logo/',
            {'logo': invalid_logo},
            format='multipart',
        )
        self.assertEqual(invalid.status_code, 400)
        self.assertIn('logo', invalid.data)

    @patch('organisation.views.upload_supabase_private_file', return_value=None)
    def test_profile_logo_upload_without_private_storage_preserves_existing_logo(self, upload_file):
        self.profile.logo = 'organisation/1/logo/existing.png'
        self.profile.save(update_fields=['logo'])
        logo = SimpleUploadedFile(
            'new-logo.png',
            b'\x89PNG\r\n\x1a\nvalid-test-image',
            content_type='image/png',
        )

        response = self.client_for(self.owner).post(
            '/api/organisation/profile/logo/',
            {'logo': logo},
            format='multipart',
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data['code'], 'logo_storage_unavailable')
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.logo.name, 'organisation/1/logo/existing.png')
        upload_file.assert_called_once()

    @patch(
        'organisation.views.upload_supabase_private_file',
        side_effect=OSError('Supabase upload failed'),
    )
    def test_profile_logo_storage_error_preserves_existing_logo(self, upload_file):
        self.profile.logo = 'organisation/1/logo/existing.png'
        self.profile.save(update_fields=['logo'])
        logo = SimpleUploadedFile(
            'replacement.png',
            b'\x89PNG\r\n\x1a\nvalid-test-image',
            content_type='image/png',
        )

        response = self.client_for(self.owner).post(
            '/api/organisation/profile/logo/',
            {'logo': logo},
            format='multipart',
        )

        self.assertEqual(response.status_code, 502)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.logo.name, 'organisation/1/logo/existing.png')
        upload_file.assert_called_once()

    def test_profile_isolated_from_another_organisation(self):
        client = self.client_for(self.owner)
        response = client.patch('/api/organisation/profile/', {
            'organisation_name': 'Owner Updated',
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.other_profile.refresh_from_db()
        self.assertEqual(self.other_profile.organisation_name, 'Other RWA')
        self.assertEqual(OrganisationProfile.objects.count(), 2)

    @patch('organisation.views.upload_supabase_private_file', return_value='organisation/1/documents/registration.pdf')
    def test_profile_document_upload_is_persisted_and_returned_after_reload(self, upload_file):
        client = self.client_for(self.owner)
        document_file = SimpleUploadedFile('registration.pdf', b'%PDF-1.7 registration', content_type='application/pdf')
        response = client.post(
            '/api/organisation/profile/documents/',
            {'document_type': 'registration_certificate', 'file': document_file},
            format='multipart',
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['document_type'], 'registration_certificate')
        self.assertEqual(response.data['file_name'], 'registration.pdf')
        self.assertEqual(response.data['verification_status'], 'verification_pending')
        upload_file.assert_called_once()

        stored = OrganisationDocument.objects.get(profile=self.profile, document_type='registration_certificate')
        self.assertEqual(stored.file.name, 'organisation/1/documents/registration.pdf')
        self.assertEqual(stored.file_size, len(b'%PDF-1.7 registration'))
        self.assertEqual(stored.verification_status, OrganisationDocument.VerificationStatus.VERIFICATION_PENDING)

        refreshed = client.get('/api/organisation/profile/documents/')
        self.assertEqual(refreshed.status_code, 200)
        self.assertEqual(refreshed.data['documents'][0]['file_name'], 'registration.pdf')
        self.assertEqual(refreshed.data['required_documents'][0]['status'], 'verification_pending')
        self.assertFalse(refreshed.data['documents_complete'])

    def test_legacy_document_file_type_is_inferred_for_preview(self):
        OrganisationDocument.objects.create(
            profile=self.profile,
            document_type='registration_certificate',
            title='Registration Certificate',
            file='organisation/1/documents/registration.png',
            original_filename='registration.png',
            file_type='',
            verification_status=OrganisationDocument.VerificationStatus.VERIFICATION_PENDING,
        )
        response = self.client_for(self.owner).get('/api/organisation/profile/documents/')
        self.assertEqual(response.status_code, 200)
        document = next(item for item in response.data['documents'] if item['document_type'] == 'registration_certificate')
        self.assertEqual(document['file_type'], 'image/png')
        self.assertTrue(document['preview_url'])
        self.assertTrue(document['download_url'])

    @patch('organisation.views.upload_supabase_private_file', side_effect=['organisation/1/documents/old.pdf', 'organisation/1/documents/new.pdf'])
    def test_document_replacement_updates_same_record_and_preserves_history(self, upload_file):
        client = self.client_for(self.owner)
        first_upload = SimpleUploadedFile('old.pdf', b'%PDF-1.7 old document', content_type='application/pdf')
        created = client.post(
            '/api/organisation/profile/documents/',
            {'document_type': 'registration_certificate', 'file': first_upload},
            format='multipart',
        )
        self.assertEqual(created.status_code, 201)
        document_id = created.data['id']

        replacement = SimpleUploadedFile('new.pdf', b'%PDF-1.7 replacement', content_type='application/pdf')
        response = client.patch(
            f'/api/organisation/profile/documents/{document_id}/',
            {'file': replacement},
            format='multipart',
        )
        self.assertEqual(response.status_code, 200)
        document = OrganisationDocument.objects.get(pk=document_id)
        self.assertEqual(OrganisationDocument.objects.filter(profile=self.profile, document_type='registration_certificate').count(), 1)
        self.assertEqual(document.file.name, 'organisation/1/documents/new.pdf')
        self.assertEqual(document.original_filename, 'new.pdf')
        self.assertEqual(document.verification_status, OrganisationDocument.VerificationStatus.VERIFICATION_PENDING)
        revision = OrganisationDocumentRevision.objects.get(document=document)
        self.assertEqual(revision.previous_file_path, 'organisation/1/documents/old.pdf')
        self.assertEqual(revision.previous_filename, 'old.pdf')
        self.assertEqual(upload_file.call_count, 2)

    @patch('organisation.views.delete_organisation_document_file')
    def test_document_delete_removes_current_and_revision_files_before_record(self, delete_file):
        document = OrganisationDocument.objects.create(
            profile=self.profile,
            document_type='registration_certificate',
            title='Registration Certificate',
            file='organisation/1/documents/current.pdf',
            original_filename='current.pdf',
        )
        OrganisationDocumentRevision.objects.create(
            document=document,
            previous_file_path='organisation/1/documents/previous.pdf',
            previous_verification_status=OrganisationDocument.VerificationStatus.VERIFICATION_PENDING,
            replaced_by=self.owner,
        )

        response = self.client_for(self.owner).delete(f'/api/organisation/profile/documents/{document.pk}/')

        self.assertEqual(response.status_code, 204)
        self.assertFalse(OrganisationDocument.objects.filter(pk=document.pk).exists())
        self.assertCountEqual(
            [call.args[0] for call in delete_file.call_args_list],
            ['organisation/1/documents/current.pdf', 'organisation/1/documents/previous.pdf'],
        )

    @patch('organisation.views.delete_organisation_document_file')
    def test_document_delete_is_owner_scoped_and_keeps_record_on_storage_failure(self, delete_file):
        document = OrganisationDocument.objects.create(
            profile=self.profile,
            document_type='registration_certificate',
            title='Registration Certificate',
            file='organisation/1/documents/current.pdf',
            original_filename='current.pdf',
        )
        response = self.client_for(self.other_owner).delete(f'/api/organisation/profile/documents/{document.pk}/')
        self.assertEqual(response.status_code, 404)
        delete_file.assert_not_called()
        unauthenticated = self.client.delete(f'/api/organisation/profile/documents/{document.pk}/')
        self.assertIn(unauthenticated.status_code, {401, 403})

        delete_file.side_effect = OSError('storage unavailable')
        response = self.client_for(self.owner).delete(f'/api/organisation/profile/documents/{document.pk}/')
        self.assertEqual(response.status_code, 502)
        self.assertTrue(OrganisationDocument.objects.filter(pk=document.pk).exists())

    @override_settings(
        SUPABASE_URL='https://storage.example.test',
        SUPABASE_SERVICE_ROLE_KEY='test-service-key',
        SUPABASE_STORAGE_BUCKET='private-documents',
    )
    @patch('urllib.request.urlopen')
    def test_supabase_delete_targets_the_configured_private_bucket(self, mocked_urlopen):
        response = MagicMock()
        response.status = 200
        response.__enter__.return_value = response
        mocked_urlopen.return_value = response

        delete_supabase_private_file('organisation/3/documents/registration file.pdf')

        request = mocked_urlopen.call_args.args[0]
        self.assertEqual(request.get_method(), 'DELETE')
        self.assertIn('/storage/v1/object/private-documents/organisation/3/documents/registration%20file.pdf', request.full_url)
        self.assertEqual(request.get_header('Authorization'), 'Bearer test-service-key')

    @patch('organisation.views.upload_supabase_private_file', return_value='organisation/1/documents/new.pdf')
    @patch('organisation.views.delete_supabase_private_file')
    def test_replacement_storage_file_is_cleaned_up_when_database_save_fails(self, delete_file, upload_file):
        document = OrganisationDocument.objects.create(
            profile=self.profile,
            document_type='registration_certificate',
            title='Registration Certificate',
            file='organisation/1/documents/old.pdf',
            original_filename='old.pdf',
        )
        client = self.client_for(self.owner)
        client.raise_request_exception = False
        replacement = SimpleUploadedFile('new.pdf', b'%PDF-1.7 replacement', content_type='application/pdf')

        with patch.object(OrganisationDocument, 'save', side_effect=OSError('database unavailable')):
            response = client.patch(
                f'/api/organisation/profile/documents/{document.pk}/',
                {'file': replacement},
                format='multipart',
            )

        self.assertEqual(response.status_code, 500)
        delete_file.assert_called_once_with('organisation/1/documents/new.pdf')
        document.refresh_from_db()
        self.assertEqual(document.file.name, 'organisation/1/documents/old.pdf')
        self.assertFalse(OrganisationDocumentRevision.objects.filter(document=document).exists())

    def test_document_upload_rejects_bad_type_size_and_duplicate(self):
        client = self.client_for(self.owner)
        unsupported = SimpleUploadedFile('registration.exe', b'MZ executable', content_type='application/octet-stream')
        response = client.post(
            '/api/organisation/profile/documents/',
            {'document_type': 'registration_certificate', 'file': unsupported},
            format='multipart',
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('file', response.data)

        mismatched = SimpleUploadedFile('registration.pdf', b'not a PDF', content_type='application/pdf')
        response = client.post(
            '/api/organisation/profile/documents/',
            {'document_type': 'registration_certificate', 'file': mismatched},
            format='multipart',
        )
        self.assertEqual(response.status_code, 400)

        oversized = SimpleUploadedFile('registration.pdf', b'%PDF-' + b'x' * (10 * 1024 * 1024), content_type='application/pdf')
        response = client.post(
            '/api/organisation/profile/documents/',
            {'document_type': 'registration_certificate', 'file': oversized},
            format='multipart',
        )
        self.assertEqual(response.status_code, 400)

        self.add_required_documents()
        duplicate = SimpleUploadedFile('another.pdf', b'%PDF-1.7 another', content_type='application/pdf')
        response = client.post(
            '/api/organisation/profile/documents/',
            {'document_type': 'registration_certificate', 'file': duplicate},
            format='multipart',
        )
        self.assertEqual(response.status_code, 409)

    @patch('organisation.views.upload_supabase_private_file', return_value=None)
    def test_document_upload_fails_explicitly_when_private_storage_is_unconfigured(self, upload_file):
        document_file = SimpleUploadedFile('registration.pdf', b'%PDF-1.7 registration', content_type='application/pdf')
        response = self.client_for(self.owner).post(
            '/api/organisation/profile/documents/',
            {'document_type': 'registration_certificate', 'file': document_file},
            format='multipart',
        )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data['code'], 'document_storage_unavailable')
        self.assertFalse(OrganisationDocument.objects.filter(profile=self.profile).exists())
        upload_file.assert_called_once()

    @override_settings(
        SUPABASE_URL='https://storage.example.test',
        SUPABASE_SERVICE_ROLE_KEY='test-service-key',
        SUPABASE_STORAGE_BUCKET='private-documents',
    )
    @patch('urllib.request.urlopen')
    def test_private_storage_upload_requires_supabase_object_confirmation(self, mocked_urlopen):
        def storage_response(request, timeout):
            object_path = unquote(urlsplit(request.full_url).path.split('/storage/v1/object/private-documents/', 1)[1])
            response = MagicMock()
            response.status = 200
            response.__enter__.return_value = response
            response.read.return_value = json.dumps({'Key': f'private-documents/{object_path}'}).encode('utf-8')
            return response

        mocked_urlopen.side_effect = storage_response
        upload = SimpleUploadedFile('registration.pdf', b'%PDF-1.7 registration', content_type='application/pdf')
        object_path = upload_supabase_private_file(upload, 'organisation/1/documents')
        self.assertTrue(object_path.startswith('organisation/1/documents/'))
        self.assertNotIn('registration.pdf', object_path)

        mocked_urlopen.side_effect = lambda request, timeout: self._storage_response_with_key('wrong/path')
        with self.assertRaises(OSError):
            upload_supabase_private_file(upload, 'organisation/1/documents')

    @staticmethod
    def _storage_response_with_key(key):
        response = MagicMock()
        response.status = 200
        response.__enter__.return_value = response
        response.read.return_value = json.dumps({'Key': key}).encode('utf-8')
        return response

    @override_settings(SUPABASE_URL='', SUPABASE_SERVICE_ROLE_KEY='', SUPABASE_STORAGE_BUCKET='')
    def test_private_profile_documents_are_scoped_to_the_owner(self):
        document = self.add_required_documents()[0]
        path = f'/api/organisation/private-files/profile-document/{document.pk}/file/'
        self.assertIn(self.client_for(self.owner).get(path).status_code, {404, 503})
        self.assertEqual(self.client_for(self.other_owner).get(path).status_code, 403)
        self.assertIn(self.client.get(path).status_code, {401, 403})

    @override_settings(
        SUPABASE_URL='https://storage.example.test',
        SUPABASE_SERVICE_ROLE_KEY='test-service-key',
        SUPABASE_STORAGE_BUCKET='private-documents',
    )
    @patch(
        'organisation.views.create_supabase_signed_url',
        return_value='https://storage.example.test/storage/v1/object/sign/private-documents/investor?token=test',
    )
    def test_investor_profile_documents_are_available_only_for_this_organisations_bid(self, create_signed_url):
        company = InvestorCompanyProfile.objects.create(
            owner=self.investor,
            legal_company_name='Bidder Company',
        )
        document = InvestorDocument.objects.create(
            profile=company,
            document_type=InvestorDocument.DocumentType.COMPANY_REGISTRATION,
            title='Company registration',
            file='investor/company-documents/registration.pdf',
        )
        bid = Bid.objects.create(
            tender=self.create_tender(),
            bidder=self.investor,
            bid_reference='BID/PROFILE-DOCUMENT/001',
        )
        path = f'/api/organisation/private-files/investor-document/{document.pk}/file/?inline=1'

        allowed = self.client_for(self.owner).get(path)
        denied = self.client_for(self.other_owner).get(path)

        self.assertEqual(allowed.status_code, 302)
        self.assertIn('token=test', allowed['Location'])
        self.assertEqual(denied.status_code, 403)
        create_signed_url.assert_called_once_with(document.file.name, download=False)
        self.assertEqual(bid.bidder_id, company.owner_id)

    @override_settings(
        SUPABASE_URL='https://storage.example.test',
        SUPABASE_SERVICE_ROLE_KEY='test-service-key',
        SUPABASE_STORAGE_BUCKET='private-documents',
    )
    @patch(
        'organisation.views.create_supabase_signed_url',
        return_value='https://storage.example.test/storage/v1/object/sign/private-documents/logo?token=test',
    )
    def test_public_profile_logo_requires_a_published_tender(self, create_signed_url):
        self.profile.logo.name = 'organisation/logos/logo.png'
        self.profile.save(update_fields=['logo'])
        tender = self.create_tender(status=Tender.Status.CANCELLED)
        path = f'/api/organisation/private-files/profile/{self.profile.pk}/logo/'

        denied = self.client.get(path)
        tender.status = Tender.Status.PUBLISHED
        tender.save(update_fields=['status'])
        allowed = self.client.get(path)

        self.assertEqual(denied.status_code, 403)
        self.assertEqual(allowed.status_code, 302)
        self.assertIn('token=test', allowed['Location'])
        create_signed_url.assert_called_once_with(
            self.profile.logo.name,
            download=False,
        )

    @override_settings(
        SUPABASE_URL='https://storage.example.test',
        SUPABASE_SERVICE_ROLE_KEY='test-service-key',
        SUPABASE_STORAGE_BUCKET='private-documents',
    )
    @patch(
        'organisation.views.create_supabase_signed_url',
        side_effect=[
            'https://storage.example.test/storage/v1/object/sign/private-documents/preview?token=preview',
            'https://storage.example.test/storage/v1/object/sign/private-documents/download?token=download',
        ],
    )
    def test_private_document_preview_and_download_redirect_to_signed_urls(self, create_signed_url):
        document = OrganisationDocument.objects.create(
            profile=self.profile,
            document_type='registration_certificate',
            title='Registration Certificate',
            file='organisation/1/documents/registration.pdf',
            original_filename='registration.pdf',
        )
        client = self.client_for(self.owner)
        preview = client.get(f'/api/organisation/private-files/profile-document/{document.pk}/file/?inline=1')
        download = client.get(f'/api/organisation/private-files/profile-document/{document.pk}/file/?download=1')

        self.assertEqual(preview.status_code, 302)
        self.assertIn('token=preview', preview['Location'])
        self.assertEqual(download.status_code, 302)
        self.assertIn('token=download', download['Location'])
        self.assertEqual(create_signed_url.call_args_list[0].args[0], document.file.name)
        self.assertFalse(create_signed_url.call_args_list[0].kwargs['download'])
        self.assertTrue(create_signed_url.call_args_list[1].kwargs['download'])

    def test_gstin_exemption_requires_an_eligible_type_and_reason(self):
        client = self.client_for(self.owner)
        invalid_reason = client.post(
            '/api/organisation/profile/documents/',
            {'document_type': 'gstin_document', 'is_exempt': True, 'exemption_reason': 'Not applicable'},
            format='json',
        )
        self.assertEqual(invalid_reason.status_code, 400)

        self.profile.organisation_type = OrganisationProfile.OrganisationType.COMMERCIAL
        self.profile.save(update_fields=['organisation_type'])
        disallowed = client.post(
            '/api/organisation/profile/documents/',
            {'document_type': 'gstin_document', 'is_exempt': True, 'exemption_reason': 'This organisation has no GSTIN registration'},
            format='json',
        )
        self.assertEqual(disallowed.status_code, 400)

        self.profile.organisation_type = OrganisationProfile.OrganisationType.RWA
        self.profile.save(update_fields=['organisation_type'])
        allowed = client.post(
            '/api/organisation/profile/documents/',
            {'document_type': 'gstin_document', 'is_exempt': True, 'exemption_reason': 'GSTIN is not applicable to our registered RWA'},
            format='json',
        )
        self.assertEqual(allowed.status_code, 201)
        self.assertTrue(allowed.data['is_exempt'])
        self.assertEqual(allowed.data['verification_status'], 'verification_pending')

    def test_unauthenticated_user_cannot_update_profile(self):
        response = self.client.put('/api/organisation/profile/', {
            'organisation_name': 'Unauthorised Update',
        }, format='json')
        self.assertIn(response.status_code, {401, 403})
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.organisation_name, 'Green Heights RWA')

    def test_tender_draft_create_update_and_cross_owner_denied(self):
        owner_client = self.client_for(self.owner)
        tender_payload = {
            'tender_reference': 'CLIENT-CONTROLLED-REFERENCE',
            'tender_title': 'Lift Modernisation',
            'work_category': 'Lift Modernisation',
            'tender_type': 'Open Tender',
            'description': 'Modernise four lifts.',
            'project_name': 'Four Lift Modernisation',
            'project_location': 'Delhi',
            'site_address': 'Sector 12',
            'contact_person': 'Tender Contact',
            'contact_email': 'tender-contact@example.test',
            'contact_number': '9876543210',
            'scope_category': 'Modernisation',
            'detailed_work_description': 'Replace and modernise four passenger lifts.',
            'department_division': 'Electrical Division',
            'technical_specifications': 'Lift type: Passenger Lift\nDrive type: Traction\nLift speed: 1.0 m/s\nCustom machine-room detail.',
            'safety_requirements': 'Safety and inspection checklist: Safety Gear Inspection, Door Interlock and Safety Circuit, Other — Site-specific pit inspection.',
            'inspection_requirements': 'Applicable standards: IS 14665 Series, Applicable State Lift Rules, Other — Local authority standard.\nStandard number, edition/year or details: IS 14665:2018.',
            'minimum_experience': 'Minimum years: 5\nCompleted projects: 3\nMinimum project value: ₹1000000',
            'similar_work_experience': 'Experience categories: Lift Installation, Lift AMC, Other — Control-system modernisation',
            'technical_manpower': '1. Lift Engineer | Qualification: Diploma in Electrical Engineering | Minimum experience: 5 years | Required quantity: 1',
            'other_eligibility': 'Minimum five years relevant experience.',
            'general_terms': 'Standard tender terms apply.',
            'terms_confirmed': True,
            'required_licences': 'Applicable State Lift Licence / Contractor Licence, Other — Local contractor permit\nSupporting licence documents: Mandatory',
            'required_certifications': 'ISO 9001: Mandatory\nManufacturer Authorisation: Optional\nCustom Safety Certification: Mandatory',
            'financial_eligibility': 'Minimum financial turnover: ₹5000000\nAudited statements for the last three years.',
            'payment_terms': 'Custom Payment Terms\nBasis: percentage\nStage 1: Work order | 30%\nStage 2: Material delivery | 30%\nStage 3: Commissioning and handover | 40%',
            'emd_amount': None,
            'required_documents': ['Company registration', 'Technical compliance'],
            'publication_date': '2026-12-10T09:00:00Z',
            'document_download_start': '2026-12-10T09:00:00Z',
            'document_download_end': '2026-12-15T09:00:00Z',
        }
        blocked = owner_client.post('/api/organisation/tenders/', tender_payload, format='json')
        self.assertEqual(blocked.status_code, 409)
        self.assertEqual(blocked.data['code'], 'required_documents_missing')

        self.add_required_documents()
        response = owner_client.post('/api/organisation/tenders/', tender_payload, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertRegex(response.data['tender_reference'], r'^GHR\d{8}01$')
        self.assertNotEqual(response.data['tender_reference'], tender_payload['tender_reference'])
        self.assertEqual(response.data['scope_category'], 'Modernisation')
        self.assertEqual(response.data['other_eligibility'], tender_payload['other_eligibility'])
        self.assertEqual(response.data['required_documents'], tender_payload['required_documents'])
        self.assertIsNone(response.data['emd_amount'])
        self.assertEqual(response.data['commercial_conditions'], '')
        self.assertTrue(response.data['terms_confirmed'])
        saved_tender = Tender.objects.get(pk=response.data['id'])
        for field in (
            'contact_person', 'contact_email', 'contact_number',
            'department_division', 'detailed_work_description', 'technical_specifications',
            'safety_requirements', 'inspection_requirements', 'minimum_experience',
            'similar_work_experience', 'technical_manpower', 'required_licences',
            'required_certifications', 'financial_eligibility', 'payment_terms', 'general_terms',
        ):
            self.assertEqual(getattr(saved_tender, field), tender_payload[field])
        reloaded = owner_client.get(f'/api/organisation/tenders/{response.data["id"]}/')
        self.assertEqual(reloaded.status_code, 200)
        for field in (
            'technical_specifications', 'safety_requirements', 'inspection_requirements',
            'minimum_experience', 'similar_work_experience', 'technical_manpower',
            'other_eligibility', 'required_licences', 'required_certifications',
            'financial_eligibility', 'payment_terms',
        ):
            self.assertEqual(reloaded.data[field], tender_payload[field])
        self.assertTrue(response.data['publication_date'])
        self.assertTrue(response.data['document_download_start'])
        tender_id = response.data['id']
        payment_details = owner_client.get(f'/api/organisation/tenders/{tender_id}/payment/')
        self.assertEqual(payment_details.status_code, 404)
        update = owner_client.patch(f'/api/organisation/tenders/{tender_id}/', {
            'tender_title': 'Updated Lift Modernisation',
        }, format='json')
        self.assertEqual(update.status_code, 200)

        other_client = self.client_for(self.other_owner)
        denied = other_client.patch(f'/api/organisation/tenders/{tender_id}/', {
            'tender_title': 'Unauthorised Edit',
        }, format='json')
        self.assertEqual(denied.status_code, 404)

    def test_required_tender_fields_and_status_transition(self):
        owner_client = self.client_for(self.owner)
        blocked = owner_client.post('/api/organisation/tenders/', {'tender_title': ''}, format='json')
        self.assertEqual(blocked.status_code, 409)
        self.add_required_documents()
        invalid = owner_client.post('/api/organisation/tenders/', {
            'tender_title': '',
        }, format='json')
        self.assertEqual(invalid.status_code, 400)
        tender = self.create_tender()
        self.profile.documents.all().delete()
        tender.tender_title = ''
        tender.save(update_fields=['tender_title'])
        submitted = owner_client.post(f'/api/organisation/tenders/{tender.pk}/submit/', {}, format='json')
        self.assertEqual(submitted.status_code, 409)
        self.add_required_documents()
        submitted = owner_client.post(f'/api/organisation/tenders/{tender.pk}/submit/', {}, format='json')
        self.assertEqual(submitted.status_code, 400)
        self.assertIn('contact_email', submitted.data['missing'])
        self.assertIn('estimated_value', submitted.data['missing'])
        for field in (
            'technical_specifications',
            'other_eligibility',
            'general_terms',
            'required_documents',
        ):
            self.assertNotIn(field, submitted.data['missing'])

        self.assertIn('terms_confirmed', submitted.data['missing'])
        tender.tender_title = 'Valid Tender'
        tender.work_category = 'Lift Annual Maintenance'
        tender.tender_type = 'Open Tender'
        tender.description = 'Annual lift maintenance.'
        tender.project_name = 'Tender project'
        tender.project_location = 'Delhi'
        tender.site_address = 'Site address'
        tender.contact_person = 'Tender Contact'
        tender.contact_email = 'tender-contact@example.test'
        tender.contact_number = '9876543210'
        tender.detailed_work_description = 'Provide scheduled lift maintenance.'
        tender.estimated_value = Decimal('500000.00')
        tender.terms_confirmed = True
        tender.save()
        submitted = owner_client.post(f'/api/organisation/tenders/{tender.pk}/submit/', {}, format='json')
        self.assertEqual(submitted.status_code, 200)
        tender.refresh_from_db()
        self.assertEqual(tender.status, Tender.Status.AWAITING_PAYMENT)
        self.assertEqual(tender.technical_specifications, '')
        self.assertEqual(tender.other_eligibility, '')
        self.assertEqual(tender.general_terms, '')
        self.assertEqual(tender.required_documents, [])
        payment = TenderPayment.objects.get(tender=tender)
        self.assertEqual(payment.organisation, self.profile)
        self.assertEqual(payment.charge_amount, Decimal('0.00'))
        self.assertFalse(submitted.data['fee_assigned'])
        payment_details = owner_client.get(f'/api/organisation/tenders/{tender.pk}/payment/')
        self.assertEqual(payment_details.status_code, 200)
        self.assertEqual(payment_details.data['tender_reference'], tender.tender_reference)
        self.assertFalse(payment_details.data['fee_assigned'])
        self.assertIsNone(payment_details.data['charge_amount'])
        assigned_fee = self.client_for(self.admin).patch(
            f'/api/admin/payments/{payment.pk}/fee/',
            {'amount': '1450.00'},
            format='json',
        )
        self.assertEqual(assigned_fee.status_code, 200, assigned_fee.data)
        payment_details = owner_client.get(f'/api/organisation/tenders/{tender.pk}/payment/')
        self.assertTrue(payment_details.data['fee_assigned'])
        self.assertEqual(payment_details.data['charge_amount'], '1450.00')

    def test_existing_tender_legacy_fields_remain_available_and_unchanged(self):
        tender = self.create_tender()
        legacy_values = {
            'technical_specifications': 'Legacy technical details',
            'other_eligibility': 'Legacy eligibility details',
            'general_terms': 'Legacy general terms',
            'required_documents': ['PAN'],
        }
        for field, value in legacy_values.items():
            setattr(tender, field, value)
        tender.save()

        response = self.client_for(self.owner).patch(
            f'/api/organisation/tenders/{tender.pk}/',
            {'tender_title': 'Updated legacy tender'},
            format='json',
        )

        self.assertEqual(response.status_code, 200, response.data)
        tender.refresh_from_db()
        for field, value in legacy_values.items():
            with self.subTest(field=field):
                self.assertEqual(getattr(tender, field), value)
                self.assertEqual(response.data[field], value)

    def test_organisation_cannot_submit_payment_before_admin_assigns_fee(self):
        self.add_required_documents()
        tender = self.create_tender(status=Tender.Status.AWAITING_PAYMENT)
        payment = TenderPayment.objects.create(
            tender=tender,
            organisation=self.profile,
            charge_amount=Decimal('0.00'),
        )
        owner_client = self.client_for(self.owner)

        details = owner_client.get(f'/api/organisation/tenders/{tender.pk}/payment/')
        self.assertEqual(details.status_code, 200)
        self.assertFalse(details.data['fee_assigned'])
        self.assertIsNone(details.data['charge_amount'])

        response = owner_client.post(
            f'/api/organisation/tenders/{tender.pk}/payment/',
            {
                'payment_method': 'bank_transfer',
                'utr_reference': 'UTR-BEFORE-FEE',
                'payment_date': '2026-12-09',
                'paid_amount': '999.00',
                'payment_screenshot': SimpleUploadedFile(
                    'proof.png',
                    b'payment proof',
                    content_type='image/png',
                ),
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'tender_fee_unavailable')
        payment.refresh_from_db()
        self.assertEqual(payment.status, TenderPayment.Status.NOT_SUBMITTED)
        self.assertFalse(payment.has_payment_evidence())

    def test_draft_tender_cannot_submit_payment_proof(self):
        self.add_required_documents()
        tender = self.create_tender()
        response = self.client_for(self.owner).post(
            f'/api/organisation/tenders/{tender.pk}/payment/',
            {
                'payment_method': 'bank_transfer',
                'utr_reference': 'UTR-DRAFT-001',
                'payment_date': '2026-12-09',
                'paid_amount': '999.00',
                'payment_screenshot': SimpleUploadedFile(
                    'proof.png',
                    b'payment proof',
                    content_type='image/png',
                ),
            },
            format='multipart',
        )
        self.assertEqual(response.status_code, 409)
        self.assertFalse(TenderPayment.objects.filter(tender=tender).exists())

    def test_payment_amount_must_match_tender_charge(self):
        self.add_required_documents()
        tender = self.create_tender(status=Tender.Status.AWAITING_PAYMENT)
        TenderPayment.objects.create(
            tender=tender,
            organisation=self.profile,
            charge_amount=Decimal('999.00'),
            fee_override_amount=Decimal('999.00'),
        )
        response = self.client_for(self.owner).post(
            f'/api/organisation/tenders/{tender.pk}/payment/',
            {
                'payment_method': 'bank_transfer',
                'utr_reference': 'UTR-WRONG-AMOUNT',
                'payment_date': '2026-12-09',
                'paid_amount': '1000.00',
                'payment_screenshot': SimpleUploadedFile(
                    'proof.png',
                    b'payment proof',
                    content_type='image/png',
                ),
            },
            format='multipart',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            TenderPayment.objects.get(tender=tender).status,
            TenderPayment.Status.NOT_SUBMITTED,
        )

    def test_upi_is_unavailable_until_admin_configures_a_id_or_qr(self):
        self.add_required_documents()
        tender = self.create_tender(status=Tender.Status.AWAITING_PAYMENT)
        TenderPayment.objects.create(
            tender=tender,
            organisation=self.profile,
            charge_amount=Decimal('999.00'),
            fee_override_amount=Decimal('999.00'),
        )
        payment_details = self.client_for(self.owner).get(
            f'/api/organisation/tenders/{tender.pk}/payment/',
        )
        self.assertEqual(payment_details.status_code, 200)
        self.assertNotIn('upi', payment_details.data['payment_configuration']['enabled_methods'])
        response = self.client_for(self.owner).post(
            f'/api/organisation/tenders/{tender.pk}/payment/',
            {
                'payment_method': 'upi',
                'utr_reference': 'UTR-UPI-NOT-CONFIGURED',
                'payment_date': '2026-12-09',
                'paid_amount': '999.00',
                'payment_screenshot': SimpleUploadedFile(
                    'proof.png',
                    b'payment proof',
                    content_type='image/png',
                ),
            },
            format='multipart',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            TenderPayment.objects.get(tender=tender).status,
            TenderPayment.Status.NOT_SUBMITTED,
        )

    def test_tender_reference_uses_organisation_initials_date_and_daily_sequence(self):
        self.profile.organisation_name = 'Student Welfare Society'
        self.profile.save(update_fields=['organisation_name'])
        self.add_required_documents()
        self.add_required_documents(profile=self.other_profile)
        payload = {
            'tender_title': 'Reference generation test',
            'work_category': 'Lift Annual Maintenance',
            'tender_type': 'Open Tender',
            'description': 'Annual lift maintenance.',
            'project_name': 'Reference project',
            'project_location': 'Delhi',
            'site_address': 'Site address',
            'contact_person': 'Tender Contact',
            'contact_email': 'tender-contact@example.test',
            'contact_number': '9876543210',
            'detailed_work_description': 'Provide scheduled lift maintenance.',
            'technical_specifications': 'Meet applicable lift safety standards.',
            'other_eligibility': 'Qualified service provider.',
            'general_terms': 'Standard tender terms apply.',
            'terms_confirmed': True,
            'required_documents': ['PAN'],
        }
        first_date = date(2026, 12, 9)
        next_date = date(2026, 12, 10)
        with patch(
            'organisation.views.timezone.localdate',
            side_effect=[first_date, first_date, first_date, next_date],
        ):
            first = self.client_for(self.owner).post('/api/organisation/tenders/', payload, format='json')
            second = self.client_for(self.owner).post('/api/organisation/tenders/', payload, format='json')
            other_society = self.client_for(self.other_owner).post('/api/organisation/tenders/', payload, format='json')
            next_day = self.client_for(self.owner).post('/api/organisation/tenders/', payload, format='json')

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(other_society.status_code, 201)
        self.assertEqual(next_day.status_code, 201)
        self.assertEqual(first.data['tender_reference'], 'SWS0912202601')
        self.assertEqual(second.data['tender_reference'], 'SWS0912202602')
        self.assertEqual(other_society.data['tender_reference'], 'OR0912202601')
        self.assertEqual(next_day.data['tender_reference'], 'SWS1012202601')

    def test_unique_tender_reference_is_generated(self):
        tender_a = self.create_tender()
        tender_b = self.create_tender()
        self.assertNotEqual(tender_a.tender_reference, tender_b.tender_reference)

    def test_payment_proof_stays_pending_and_cross_owner_cannot_see_it(self):
        self.add_required_documents()
        tender = self.create_tender(status=Tender.Status.AWAITING_PAYMENT)
        TenderPayment.objects.create(
            tender=tender,
            organisation=self.profile,
            charge_amount=Decimal('999.00'),
            fee_override_amount=Decimal('999.00'),
        )
        owner_client = self.client_for(self.owner)
        screenshot = SimpleUploadedFile('proof.png', b'not-a-real-image', content_type='image/png')
        response = owner_client.post(
            f'/api/organisation/tenders/{tender.pk}/payment/',
            {
                'payment_method': 'bank_transfer',
                'utr_reference': 'UTR-DEMO-001',
                'payment_date': '2026-12-09',
                'paid_amount': '999.00',
                'payment_screenshot': screenshot,
            },
            format='multipart',
        )
        self.assertEqual(response.status_code, 202)
        payment = TenderPayment.objects.get(tender=tender)
        self.assertEqual(payment.status, TenderPayment.Status.VERIFICATION_PENDING)
        self.assertEqual(payment.utr_reference, 'UTR-DEMO-001')
        self.assertEqual(str(payment.payment_date), '2026-12-09')
        self.assertEqual(payment.paid_amount, Decimal('999.00'))
        self.assertEqual(payment.payment_method, TenderPayment.PaymentMethod.BANK_TRANSFER)
        tender.refresh_from_db()
        self.assertEqual(tender.status, Tender.Status.PAYMENT_VERIFICATION_PENDING)

    def test_payment_file_type_validation(self):
        self.add_required_documents()
        tender = self.create_tender(status=Tender.Status.AWAITING_PAYMENT)
        TenderPayment.objects.create(
            tender=tender,
            organisation=self.profile,
            charge_amount=Decimal('999.00'),
            fee_override_amount=Decimal('999.00'),
        )
        owner_client = self.client_for(self.owner)
        bad_file = SimpleUploadedFile('proof.exe', b'malware', content_type='application/octet-stream')
        response = owner_client.post(
            f'/api/organisation/tenders/{tender.pk}/payment/',
            {
                'payment_method': 'bank_transfer',
                'utr_reference': 'UTR-001',
                'payment_date': '2026-12-09',
                'paid_amount': '999.00',
                'payment_screenshot': bad_file,
            },
            format='multipart',
        )
        self.assertEqual(response.status_code, 400)

    def test_payment_proof_requires_reference_date_amount_and_screenshot(self):
        self.add_required_documents()
        tender = self.create_tender(status=Tender.Status.AWAITING_PAYMENT)
        payment = TenderPayment.objects.create(
            tender=tender,
            organisation=self.profile,
            charge_amount=Decimal('999.00'),
            fee_override_amount=Decimal('999.00'),
        )
        owner_client = self.client_for(self.owner)
        response = owner_client.post(
            f'/api/organisation/tenders/{tender.pk}/payment/',
            {'utr_reference': 'UTR-INCOMPLETE'},
            format='multipart',
        )
        self.assertEqual(response.status_code, 400)
        payment.refresh_from_db()
        self.assertEqual(payment.status, TenderPayment.Status.NOT_SUBMITTED)

    def test_tender_cannot_be_published_directly(self):
        tender = self.create_tender(status=Tender.Status.DRAFT)
        owner_client = self.client_for(self.owner)
        response = owner_client.patch(
            f'/api/organisation/tenders/{tender.pk}/',
            {'status': Tender.Status.PUBLISHED},
            format='json',
        )
        tender.refresh_from_db()
        self.assertIn(response.status_code, {200, 409})
        self.assertNotEqual(tender.status, Tender.Status.PUBLISHED)

    def test_bid_records_are_isolated_by_tender_owner(self):
        tender = self.create_tender()
        bid = Bid.objects.create(
            tender=tender,
            bidder=self.investor,
            bid_reference='BID/2026/001',
        )
        owner_client = self.client_for(self.owner)
        other_client = self.client_for(self.other_owner)
        self.assertEqual(owner_client.get('/api/organisation/bids/').status_code, 200)
        response = other_client.get('/api/organisation/bids/')
        self.assertEqual(response.data, [])
        self.assertTrue(bid.tender.organisation.owner == self.owner)

    def test_received_bids_include_owner_scoped_investor_profile_image_link(self):
        tender = self.create_tender()
        InvestorCompanyProfile.objects.create(
            owner=self.investor,
            legal_company_name='Bidder Company',
            profile_image='investor/test/profile.png',
        )
        bid = Bid.objects.create(
            tender=tender,
            bidder=self.investor,
            bid_reference='BID/IMAGE/001',
        )

        response = self.client_for(self.owner).get('/api/organisation/bids/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        image_url = response.data[0]['bidder_profile_image_url']
        self.assertIn(f'investor_id={self.investor.pk}', image_url)
        self.assertIn(f'bid_id={bid.pk}', image_url)

    def test_financial_data_hidden_until_opening(self):
        tender = self.create_tender(status=Tender.Status.CLOSED)
        bid = Bid.objects.create(tender=tender, bidder=self.investor, bid_reference='BID/2026/002')
        financial = FinancialBid.objects.create(
            bid=bid,
            quoted_amount=Decimal('2500000.00'),
            boq_data={'total': '2500000.00', 'items': [{'description': 'Sealed response'}]},
        )
        client = self.client_for(self.owner)
        response = client.get(f'/api/organisation/tenders/{tender.pk}/financial-evaluation/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['comparative_statement'], [])
        self.assertNotIn('quoted_amount', response.data['eligible_bidders'][0])
        self.assertNotIn('boq_data', response.data['eligible_bidders'][0])

        opened = client.post(f'/api/organisation/tenders/{tender.pk}/financial-bids/open/', {}, format='json')
        self.assertEqual(opened.status_code, 200, opened.data)
        financial.refresh_from_db()
        self.assertTrue(financial.opened)
        self.assertEqual(financial.opened_by, self.owner)
        response = client.get(f'/api/organisation/tenders/{tender.pk}/financial-evaluation/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['comparative_statement'][0]['boq_data']['total'], '2500000.00')

    def test_opened_comparative_boq_returns_each_bidder_rate_charge_and_line_total(self):
        tender = self.create_tender(status=Tender.Status.CLOSED)
        first_bid = Bid.objects.create(
            tender=tender,
            bidder=self.investor,
            bid_reference='BID/2026/COMPARE-001',
        )
        second_bidder = User.objects.create_user(
            email='compare-bidder@example.test',
            full_name='Comparison Bidder',
            password='S3cure!CompareBidder-2026',
            role=User.Role.INVESTOR,
            is_active=True,
            is_email_verified=True,
        )
        second_bid = Bid.objects.create(
            tender=tender,
            bidder=second_bidder,
            bid_reference='BID/2026/COMPARE-002',
        )
        first_items = [
            {
                'description': 'Lift servicing',
                'quantity': '2',
                'unit': 'Nos',
                'bidder_rate': '100.00',
                'charges': {'gst_percent': '10.00'},
                'amounts': {'base': '200.00', 'gst': '20.00', 'total': '220.00'},
            },
            {
                'description': 'Emergency callouts',
                'quantity': '1',
                'unit': 'Year',
                'bidder_rate': '50.00',
                'charges': {'freight_amount': '5.00'},
                'amounts': {'base': '50.00', 'freight': '5.00', 'total': '55.00'},
            },
        ]
        second_items = [
            {
                **first_items[0],
                'bidder_rate': '110.00',
                'charges': {'gst_percent': '10.00'},
                'amounts': {'base': '220.00', 'gst': '22.00', 'total': '242.00'},
            },
            {
                **first_items[1],
                'bidder_rate': '60.00',
                'charges': {'freight_amount': '8.00'},
                'amounts': {'base': '60.00', 'freight': '8.00', 'total': '68.00'},
            },
        ]
        FinancialBid.objects.create(
            bid=first_bid,
            quoted_amount=Decimal('275.00'),
            boq_data={'total': '275.00', 'items': first_items},
            opened=True,
        )
        FinancialBid.objects.create(
            bid=second_bid,
            quoted_amount=Decimal('310.00'),
            boq_data={'total': '310.00', 'items': second_items},
            opened=True,
        )

        response = self.client_for(self.owner).get(
            f'/api/organisation/tenders/{tender.pk}/financial-evaluation/',
        )

        self.assertEqual(response.status_code, 200)
        statement = response.data['comparative_statement']
        self.assertEqual([row['bid_reference'] for row in statement], [
            'BID/2026/COMPARE-001',
            'BID/2026/COMPARE-002',
        ])
        self.assertEqual(
            [item['description'] for item in statement[0]['boq_data']['items']],
            ['Lift servicing', 'Emergency callouts'],
        )
        self.assertEqual(statement[0]['boq_data']['items'][0]['bidder_rate'], '100.00')
        self.assertEqual(statement[0]['boq_data']['items'][0]['charges']['gst_percent'], '10.00')
        self.assertEqual(statement[0]['boq_data']['items'][0]['amounts']['total'], '220.00')
        self.assertEqual(statement[1]['boq_data']['items'][0]['bidder_rate'], '110.00')
        self.assertEqual(statement[1]['boq_data']['items'][1]['amounts']['total'], '68.00')
        self.assertEqual([row['quoted_amount'] for row in statement], [
            Decimal('275.00'),
            Decimal('310.00'),
        ])

    def test_technical_evaluation_is_read_only(self):
        tender = self.create_tender()
        tender.technical_specifications = 'Provide a compatible maintenance plan.'
        tender.save(update_fields=['technical_specifications'])
        bid = Bid.objects.create(
            tender=tender,
            bidder=self.investor,
            bid_reference='BID/TECH/COMPLETE',
        )
        client = self.client_for(self.owner)
        endpoint = f'/api/organisation/bids/{bid.pk}/technical-evaluation/'
        response = client.post(endpoint, {
            'overall_status': 'qualified',
        }, format='json')
        self.assertEqual(response.status_code, 405)
        self.assertEqual(TechnicalEvaluation.objects.filter(bid=bid).count(), 0)
        bid.refresh_from_db()
        self.assertEqual(bid.status, Bid.Status.SUBMITTED)

    def test_financial_decisions_are_audited_and_finalisation_can_be_reopened(self):
        tender = self.create_tender(status=Tender.Status.CLOSED)
        bid = Bid.objects.create(
            tender=tender,
            bidder=self.investor,
            bid_reference='BID/FIN/REVIEW',
            status=Bid.Status.QUALIFIED,
        )
        financial = FinancialBid.objects.create(
            bid=bid,
            quoted_amount=Decimal('2500000.00'),
            boq_data={'total': '2500000.00', 'items': []},
            opened=True,
            opened_at=timezone.now(),
        )
        client = self.client_for(self.owner)
        evaluation = client.get(f'/api/organisation/tenders/{tender.pk}/financial-evaluation/')
        self.assertEqual(evaluation.status_code, 200)
        self.assertEqual(evaluation.data['comparative_statement'][0]['quoted_amount'], Decimal('2500000.00'))

        response = client.post(
            f'/api/organisation/bids/{bid.pk}/financial-evaluation/',
            {'status': FinancialBid.EvaluationStatus.RESPONSIVE, 'remarks': 'BOQ checked against tender schedule.'},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(FinancialBidEvaluationHistory.objects.filter(financial_bid=financial).count(), 1)

        response = client.post(
            f'/api/organisation/tenders/{tender.pk}/financial-evaluation/finalise/',
            {'action': 'finalise'},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        tender.refresh_from_db()
        self.assertTrue(tender.financial_evaluation_finalised)

        blocked = client.post(
            f'/api/organisation/bids/{bid.pk}/financial-evaluation/',
            {'status': FinancialBid.EvaluationStatus.NON_RESPONSIVE, 'remarks': 'Changed review.'},
            format='json',
        )
        self.assertEqual(blocked.status_code, 409)

        response = client.post(
            f'/api/organisation/tenders/{tender.pk}/financial-evaluation/finalise/',
            {'action': 'reopen', 'reason': 'A second-stage document was received for review.'},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        tender.refresh_from_db()
        self.assertFalse(tender.financial_evaluation_finalised)
        self.assertTrue(OrganisationAuditLog.objects.filter(action='financial_evaluation_reopened').exists())

    def test_clarification_request_response_and_history_are_linked_to_bid(self):
        tender = self.create_tender()
        bid = Bid.objects.create(
            tender=tender,
            bidder=self.investor,
            bid_reference='BID/CLARIFICATION/HISTORY',
        )
        organisation_client = self.client_for(self.owner)
        investor_client = self.client_for(self.investor)
        created = organisation_client.post(
            f'/api/organisation/bids/{bid.pk}/clarifications/request/',
            {'query': 'Please clarify the proposed service response time.'},
            format='json',
        )
        self.assertEqual(created.status_code, 201, created.data)
        clarification = BidClarification.objects.get(pk=created.data['id'])
        self.assertEqual(clarification.status, BidClarification.Status.OPEN)
        self.assertEqual(clarification.history.count(), 1)

        response = investor_client.post(
            f'/api/investor/clarifications/{clarification.pk}/respond/',
            {'response': 'The response time is within the stated tender limit.'},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        clarification.refresh_from_db()
        self.assertEqual(clarification.status, BidClarification.Status.RESPONDED)
        self.assertEqual(clarification.history.count(), 2)

        owner_list = organisation_client.get(f'/api/organisation/bids/{bid.pk}/clarifications/')
        self.assertEqual(owner_list.status_code, 200)
        self.assertIn(
            'response',
            {event['event_type'] for event in owner_list.data[0]['history']},
        )

        investor_question = investor_client.post(
            f'/api/investor/clarifications/{bid.pk}/',
            {'query': 'Please confirm the technical document format.'},
            format='json',
        )
        self.assertEqual(investor_question.status_code, 201, investor_question.data)
        organisation_response = organisation_client.post(
            f'/api/organisation/bids/{bid.pk}/clarifications/',
            {
                'clarification_id': investor_question.data['id'],
                'response': 'Please submit the original signed PDF.',
            },
            format='json',
        )
        self.assertEqual(organisation_response.status_code, 200, organisation_response.data)
        self.assertEqual(organisation_response.data['status'], BidClarification.Status.RESPONDED)

    def test_technical_evaluation_shows_admin_verification_and_aggregate_bidder_history(self):
        current_tender = self.create_tender()
        current_bid = Bid.objects.create(
            tender=current_tender,
            bidder=self.investor,
            bid_reference='BID/2026/EVIDENCE',
        )
        past_tender = self.create_tender(status=Tender.Status.AWARDED)
        past_bid = Bid.objects.create(
            tender=past_tender,
            bidder=self.investor,
            bid_reference='BID/2025/PAST',
        )
        award = TenderAward.objects.create(
            tender=past_tender,
            selected_bid=past_bid,
            award_amount=Decimal('5000.00'),
            award_date=date(2025, 1, 1),
            status=TenderAward.Status.AWARD_APPROVED,
            created_by=self.owner,
        )
        Contract.objects.create(
            tender=past_tender,
            award=award,
            contract_number='CONTRACT/2025/PAST',
            start_date=date(2025, 1, 1),
            end_date=date(2025, 12, 31),
            contract_amount=Decimal('5000.00'),
            completion_status='completed',
        )
        company = InvestorCompanyProfile.objects.create(
            owner=self.investor,
            legal_company_name='Bidder Company',
            verification_status=InvestorCompanyProfile.VerificationStatus.VERIFIED,
        )
        InvestorDocument.objects.create(
            profile=company,
            document_type=InvestorDocument.DocumentType.COMPANY_REGISTRATION,
            title='Company registration',
            file='investor/company-documents/registration.pdf',
            original_filename='registration.pdf',
            status=InvestorDocument.Status.VERIFIED,
            reviewed_by=self.admin,
            reviewed_at=timezone.now(),
        )

        response = self.client_for(self.owner).get(
            f'/api/organisation/bids/{current_bid.pk}/technical-evaluation/',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['bidder_history'], {
            'applications': 2,
            'awards': 1,
            'contracts': 1,
            'completed_contracts': 1,
        })
        self.assertEqual(
            response.data['company_profile']['verification_status'],
            InvestorCompanyProfile.VerificationStatus.VERIFIED,
        )
        profile_document = response.data['company_profile']['documents'][0]
        self.assertEqual(profile_document['status'], InvestorDocument.Status.VERIFIED)
        self.assertEqual(profile_document['reviewed_by_name'], self.admin.full_name)
        self.assertTrue(profile_document['is_current'])

    def test_technical_evaluation_history_preserved(self):
        tender = self.create_tender()
        bid = Bid.objects.create(tender=tender, bidder=self.investor, bid_reference='BID/2026/003')
        TechnicalEvaluation.objects.create(
            bid=bid,
            evaluator=self.owner,
            eligibility_result=TechnicalEvaluation.Status.QUALIFIED,
            document_result=TechnicalEvaluation.Status.QUALIFIED,
            technical_compliance=TechnicalEvaluation.Status.QUALIFIED,
            overall_status=TechnicalEvaluation.ReviewStatus.QUALIFIED,
            remarks='Legacy evaluation record.',
        )
        client = self.client_for(self.owner)
        response = client.get(f'/api/organisation/bids/{bid.pk}/technical-evaluation/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(TechnicalEvaluation.objects.filter(bid=bid).count(), 1)
        self.assertEqual(response.data['evaluations'][0]['remarks'], 'Legacy evaluation record.')

    def test_award_contract_records_are_linked(self):
        tender = self.create_tender(status=Tender.Status.ACTIVE)
        bid = Bid.objects.create(tender=tender, bidder=self.investor, bid_reference='BID/2026/004', status='qualified')
        client = self.client_for(self.owner)
        award = TenderAward.objects.create(
            tender=tender,
            selected_bid=bid,
            award_amount=Decimal('2500000.00'),
            award_date='2026-12-20',
            created_by=self.owner,
        )
        contract = Contract.objects.create(
            tender=tender,
            award=award,
            contract_number='CONTRACT/2026/001',
            start_date='2027-01-01',
            end_date='2027-12-31',
            contract_amount=Decimal('2500000.00'),
        )
        self.assertEqual(contract.tender, tender)
        self.assertEqual(contract.award, award)
        response = client.get(f'/api/organisation/tenders/{tender.pk}/contract/')
        self.assertEqual(response.status_code, 200)

    def test_published_award_is_limited_to_responsive_winner_and_visible_to_investor(self):
        tender = self.create_tender(status=Tender.Status.CLOSED)
        bid = Bid.objects.create(
            tender=tender,
            bidder=self.investor,
            bid_reference='BID/2026/AWARD-PUBLISHED',
        )
        financial = FinancialBid.objects.create(
            bid=bid,
            quoted_amount=Decimal('2500000.00'),
            boq_data={'total': '2500000.00', 'items': [{'description': 'Lift maintenance'}]},
            opened=True,
            evaluation_status=FinancialBid.EvaluationStatus.RESPONSIVE,
        )
        tender.financial_evaluation_finalised = True
        tender.save(update_fields=['financial_evaluation_finalised'])
        letter = SimpleUploadedFile(
            'letter-of-award.pdf',
            b'%PDF-1.4 award document',
            content_type='application/pdf',
        )
        endpoint = f'/api/organisation/tenders/{tender.pk}/award/'
        client = self.client_for(self.owner)
        with patch('organisation.views.store_organisation_file', return_value='organisation/test/letter-of-award.pdf'):
            response = client.post(
                endpoint,
                {
                    'selected_bid': bid.pk,
                    'award_amount': '2500000.00',
                    'award_date': timezone.localdate().isoformat(),
                    'remarks': 'Award approved after financial evaluation.',
                    'letter_of_award': letter,
                },
                format='multipart',
            )

        self.assertEqual(response.status_code, 201, response.data)
        award = TenderAward.objects.get(tender=tender)
        self.assertEqual(award.selected_bid, bid)
        self.assertEqual(award.status, TenderAward.Status.AWARD_APPROVED)
        self.assertEqual(award.award_amount, Decimal('2500000.00'))
        self.assertEqual(award.letter_of_award.name, 'organisation/test/letter-of-award.pdf')
        self.assertEqual(financial.evaluation_status, FinancialBid.EvaluationStatus.RESPONSIVE)
        bid.refresh_from_db()
        tender.refresh_from_db()
        self.assertEqual(bid.status, Bid.Status.AWARDED)
        self.assertEqual(tender.status, Tender.Status.AWARDED)
        self.assertTrue(OrganisationNotification.objects.filter(
            recipient=self.investor,
            title='Tender award decision',
        ).exists())

        investor_client = self.client_for(self.investor)
        awards_response = investor_client.get('/api/investor/awards/')
        self.assertEqual(awards_response.status_code, 200)
        self.assertEqual(len(awards_response.data), 1)
        self.assertEqual(awards_response.data[0]['tender_reference'], tender.tender_reference)
        self.assertEqual(awards_response.data[0]['bid_reference'], bid.bid_reference)
        self.assertEqual(awards_response.data[0]['award_amount'], Decimal('2500000.00'))
        self.assertEqual(awards_response.data[0]['remarks'], 'Award approved after financial evaluation.')
        self.assertTrue(awards_response.data[0]['letter_of_award']['url'].endswith(
            f'/awards/{award.pk}/documents/letter-of-award/',
        ))

        other_client = self.client_for(self.other_owner)
        other_bidder = User.objects.create_user(
            email='other-bidder@example.test',
            full_name='Other Bidder',
            password='S3cure!OtherBidder-2026',
            role=User.Role.INVESTOR,
            is_active=True,
            is_email_verified=True,
        )
        other_bidder_client = self.client_for(other_bidder)
        self.assertEqual(other_bidder_client.get('/api/investor/awards/').data, [])
        other_organisation_award = other_client.get(endpoint)
        self.assertEqual(other_organisation_award.status_code, 200)
        self.assertIsNone(other_organisation_award.data)
        duplicate = client.post(endpoint, {
            'selected_bid': bid.pk,
            'award_amount': '2500000.00',
            'award_date': timezone.localdate().isoformat(),
        }, format='json')
        self.assertEqual(duplicate.status_code, 409)

        with patch('investor.views.create_supabase_signed_url', return_value='https://storage.example.test/award.pdf'):
            document_response = investor_client.get(awards_response.data[0]['letter_of_award']['url'])
        self.assertEqual(document_response.status_code, 302)
        self.assertEqual(
            other_bidder_client.get(awards_response.data[0]['letter_of_award']['url']).status_code,
            404,
        )

    def test_award_cannot_be_published_before_financial_evaluation_is_finalised(self):
        tender = self.create_tender(status=Tender.Status.CLOSED)
        bid = Bid.objects.create(
            tender=tender,
            bidder=self.investor,
            bid_reference='BID/2026/AWARD-PENDING',
            status=Bid.Status.QUALIFIED,
        )
        FinancialBid.objects.create(
            bid=bid,
            quoted_amount=Decimal('2500000.00'),
            opened=True,
            evaluation_status=FinancialBid.EvaluationStatus.RESPONSIVE,
        )

        no_award = self.client_for(self.owner).get(
            f'/api/organisation/tenders/{tender.pk}/award/',
        )
        self.assertEqual(no_award.status_code, 200)
        self.assertIsNone(no_award.data)
        response = self.client_for(self.owner).post(
            f'/api/organisation/tenders/{tender.pk}/award/',
            {
                'selected_bid': bid.pk,
                'award_amount': '2500000.00',
                'award_date': timezone.localdate().isoformat(),
            },
            format='json',
        )

        self.assertEqual(response.status_code, 409)
        self.assertFalse(TenderAward.objects.filter(tender=tender).exists())
        self.assertEqual(self.client_for(self.investor).get('/api/investor/awards/').data, [])

    def test_support_ticket_is_organisation_specific(self):
        client = self.client_for(self.owner)
        response = client.post('/api/organisation/support-tickets/', {
            'category': 'Tender Creation',
            'subject': 'Field guidance',
            'description': 'Need guidance for the technical specification fields.',
        }, format='json')
        self.assertEqual(response.status_code, 201)
        ticket = SupportTicket.objects.get(subject='Field guidance')
        self.assertEqual(ticket.organisation, self.profile)

    def test_notifications_are_organisation_and_user_scoped(self):
        mine = OrganisationNotification.objects.create(
            organisation=self.profile,
            recipient=self.owner,
            title='Payment update',
            message='Payment verification is pending.',
        )
        OrganisationNotification.objects.create(
            organisation=self.profile,
            recipient=self.other_owner,
            title='Other user update',
            message='This belongs to another user.',
        )
        client = self.client_for(self.owner)
        response = client.get('/api/organisation/notifications/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['id'] for item in response.data], [mine.id])
        dashboard = client.get('/api/organisation/dashboard/')
        self.assertEqual(
            [item['id'] for item in dashboard.data['notifications']],
            [mine.id],
        )
        count = client.get('/api/organisation/notifications/unread-count/')
        self.assertEqual(count.data, {'unread_count': 1})
        mark_read = client.post(f'/api/organisation/notifications/{mine.id}/read/')
        self.assertEqual(mark_read.status_code, 200)
        self.assertEqual(
            client.get('/api/organisation/notifications/unread-count/').data,
            {'unread_count': 0},
        )

    def test_investor_cannot_access_organisation_api(self):
        client = self.client_for(self.investor)
        response = client.get('/api/organisation/dashboard/')
        self.assertIn(response.status_code, {403, 404})

    def test_unauthenticated_user_cannot_access_organisation_api(self):
        client = APIClient()
        response = client.get('/api/organisation/dashboard/')
        self.assertIn(response.status_code, {401, 403})

    def test_investor_can_submit_bid_and_document(self):
        tender = self.create_tender(status=Tender.Status.PUBLISHED)
        tender.bid_submission_deadline = timezone.now() + timedelta(days=30)
        tender.save(update_fields=['bid_submission_deadline'])
        client = self.client_for(self.investor)
        response = client.post(f'/api/organisation/tenders/{tender.pk}/bids/submit/', {}, format='json')
        self.assertEqual(response.status_code, 201)
        bid = Bid.objects.get(tender=tender, bidder=self.investor)
        document = SimpleUploadedFile('bid.pdf', b'%PDF-1.4 test', content_type='application/pdf')
        upload = client.post(
            f'/api/organisation/bids/{bid.pk}/documents/',
            {'title': 'Technical document', 'file': document},
            format='multipart',
        )
        self.assertEqual(upload.status_code, 201)

    def test_legacy_scalar_financial_submission_is_disabled(self):
        tender = self.create_tender(status=Tender.Status.CLOSED)
        Bid.objects.create(
            tender=tender,
            bidder=self.investor,
            bid_reference='BID/2026/OPEN',
            status='qualified',
        )
        investor_client = self.client_for(self.investor)
        submitted = investor_client.post(
            f'/api/organisation/tenders/{tender.pk}/financial-bids/',
            {'quoted_amount': '2450000.00'},
            format='json',
        )
        self.assertEqual(submitted.status_code, 410)
        self.assertFalse(FinancialBid.objects.filter(bid__tender=tender).exists())

    def test_contract_milestone_and_progress_apis_are_owner_scoped(self):
        tender = self.create_tender(status=Tender.Status.ACTIVE)
        award = TenderAward.objects.create(
            tender=tender,
            selected_bid=Bid.objects.create(
                tender=tender,
                bidder=self.investor,
                bid_reference='BID/2026/CONTRACT',
                status='qualified',
            ),
            award_amount=Decimal('2450000.00'),
            award_date='2026-12-20',
            created_by=self.owner,
        )
        contract = Contract.objects.create(
            tender=tender,
            award=award,
            contract_number='CON/2026/100',
            start_date='2027-01-01',
            end_date='2027-12-31',
            contract_amount=Decimal('2450000.00'),
        )
        client = self.client_for(self.owner)
        milestone = client.post(
            f'/api/organisation/tenders/{tender.pk}/contract/milestones/',
            {'title': 'Initial mobilisation', 'target_date': '2027-01-15', 'status': 'pending', 'progress_percent': 10},
            format='json',
        )
        self.assertEqual(milestone.status_code, 201)
        progress = client.post(
            f'/api/organisation/tenders/{tender.pk}/contract/progress/',
            {'progress_percent': 15, 'description': 'Mobilisation inspection completed', 'inspection_date': '2027-01-20'},
            format='json',
        )
        self.assertEqual(progress.status_code, 201)
        self.assertEqual(ContractMilestone.objects.filter(contract=contract).count(), 1)
        self.assertEqual(ProgressRecord.objects.filter(contract=contract).count(), 1)

    def test_payment_cancellation_award_and_audit_history_apis(self):
        self.add_required_documents()
        tender = self.create_tender(status=Tender.Status.AWAITING_PAYMENT)
        TenderPayment.objects.create(
            tender=tender,
            organisation=self.profile,
            charge_amount=Decimal('999.00'),
            fee_override_amount=Decimal('999.00'),
        )
        client = self.client_for(self.owner)
        payment_response = client.post(
            f'/api/organisation/tenders/{tender.pk}/payment/',
            {
                'payment_method': 'bank_transfer',
                'utr_reference': 'UTR-HISTORY-001',
                'payment_date': '2026-12-09',
                'paid_amount': '999.00',
                'payment_screenshot': SimpleUploadedFile('proof.png', b'payment proof', content_type='image/png'),
            },
            format='multipart',
        )
        self.assertEqual(payment_response.status_code, 202)
        payment_history = client.get(f'/api/organisation/tenders/{tender.pk}/payment/history/')
        self.assertEqual(payment_history.status_code, 200)
        cancellation = TenderCancellation.objects.create(
            tender=tender,
            requested_by=self.owner,
            reason='Procurement plan changed',
        )
        TenderCancellationHistory.objects.create(
            cancellation=cancellation,
            changed_by=self.owner,
            status=cancellation.status,
            remarks='Cancellation requested.',
        )
        cancellation_history = client.get(f'/api/organisation/tenders/{tender.pk}/cancellations/history/')
        self.assertEqual(cancellation_history.status_code, 200)
        audit = client.get('/api/organisation/audit-history/')
        self.assertEqual(audit.status_code, 200)
        self.assertTrue(PaymentHistory.objects.filter(payment__tender=tender).exists())

    def create_amendment(self, client, tender, submission_id, **extra):
        payload = {
            'client_submission_id': str(submission_id),
            'amendment_type': 'correction',
            'reason': 'Clarify the published tender scope.',
            'details': 'The published tender scope has been clarified.',
        }
        payload.update(extra)
        return client.post(
            f'/api/organisation/tenders/{tender.pk}/corrigenda/',
            payload,
            format='multipart',
        )

    def test_amendment_numbers_are_per_tender_and_submission_is_idempotent(self):
        from uuid import uuid4

        first_tender = self.create_tender(status=Tender.Status.PUBLISHED)
        second_tender = self.create_tender(status=Tender.Status.PUBLISHED)
        client = self.client_for(self.owner)
        first_submission = uuid4()
        first = self.create_amendment(client, first_tender, first_submission)
        repeated = self.create_amendment(client, first_tender, first_submission)
        second_pending = self.create_amendment(client, first_tender, uuid4())
        independent = self.create_amendment(client, second_tender, uuid4())

        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(repeated.status_code, 200, repeated.data)
        self.assertEqual(repeated.data['id'], first.data['id'])
        self.assertEqual(second_pending.status_code, 409, second_pending.data)
        approval = self.client_for(self.admin).post(
            f'/api/admin/corrigenda/{first.data["id"]}/action/',
            {'action': 'approve'},
            format='json',
        )
        self.assertEqual(approval.status_code, 200, approval.data)
        self.create_document_version.assert_called_once_with(
            first_tender,
            TenderDocumentVersion.Source.CORRIGENDUM,
            actor=self.admin,
            source_corrigendum=Corrigendum.objects.get(pk=first.data['id']),
        )
        second = self.create_amendment(client, first_tender, uuid4())
        self.assertEqual(second.status_code, 201, second.data)
        self.assertEqual(second.data['amendment_number'], 2)
        self.assertEqual(independent.data['amendment_number'], 1)
        self.assertEqual(Corrigendum.objects.filter(tender=first_tender).count(), 2)

    def test_deadline_amendment_updates_tender_snapshots_and_notifies_only_interested_investors(self):
        from uuid import uuid4

        tender = self.create_tender(status=Tender.Status.PUBLISHED)
        original_deadline = timezone.now() + timedelta(days=4)
        tender.bid_submission_deadline = original_deadline
        tender.save(update_fields=['bid_submission_deadline'])
        unrelated_investor = User.objects.create_user(
            email='unrelated-investor@example.test',
            full_name='Unrelated Investor',
            password='S3cure!Unrelated-2026',
            role=User.Role.INVESTOR,
            is_active=True,
            is_email_verified=True,
        )
        InvestorSavedTender.objects.create(investor=self.investor, tender=tender)
        revised_deadline = timezone.now() + timedelta(days=10)
        response = self.create_amendment(
            self.client_for(self.owner),
            tender,
            uuid4(),
            amendment_type='deadline',
            revised_bid_submission_deadline=revised_deadline.isoformat(),
        )

        self.assertEqual(response.status_code, 201, response.data)
        amendment = Corrigendum.objects.get(pk=response.data['id'])
        tender.refresh_from_db()
        self.assertEqual(amendment.status, Corrigendum.Status.REQUESTED)
        self.assertEqual(tender.bid_submission_deadline, original_deadline)
        self.assertFalse(OrganisationNotification.objects.filter(corrigendum=amendment, recipient__role=User.Role.INVESTOR).exists())
        approval = self.client_for(self.admin).post(
            f'/api/admin/corrigenda/{amendment.pk}/action/',
            {'action': 'approve'},
            format='json',
        )
        self.assertEqual(approval.status_code, 200, approval.data)
        amendment.refresh_from_db()
        tender.refresh_from_db()
        self.assertEqual(amendment.status, Corrigendum.Status.PUBLISHED)
        self.assertEqual(tender.bid_submission_deadline, revised_deadline)
        self.assertEqual(
            amendment.previous_values['bid_submission_deadline'],
            response.data['previous_values']['bid_submission_deadline'],
        )
        self.assertEqual(
            amendment.new_values['bid_submission_deadline'],
            response.data['new_values']['bid_submission_deadline'],
        )
        notification = OrganisationNotification.objects.get(
            corrigendum=amendment,
            recipient=self.investor,
        )
        self.assertEqual(notification.recipient, self.investor)
        self.assertEqual(notification.tender, tender)
        self.assertFalse(OrganisationNotification.objects.filter(recipient=unrelated_investor).exists())
        with patch(
            'organisation.views.timezone.now',
            return_value=revised_deadline - timedelta(days=1),
        ):
            submission = self.client_for(self.investor).post(
                f'/api/organisation/tenders/{tender.pk}/bids/submit/',
                {},
                format='json',
            )
        self.assertEqual(submission.status_code, 201, submission.data)

    def test_amendment_rejects_non_owned_tenders_and_field_changes_after_a_bid(self):
        from uuid import uuid4

        tender = self.create_tender(status=Tender.Status.PUBLISHED)
        tender.bid_submission_deadline = timezone.now() + timedelta(days=5)
        tender.save(update_fields=['bid_submission_deadline'])
        other_client = self.client_for(self.other_owner)
        response = self.create_amendment(other_client, tender, uuid4())
        self.assertEqual(response.status_code, 404)

        Bid.objects.create(
            tender=tender,
            bidder=self.investor,
            bid_reference='NLETA/BID/AMENDMENT-1',
            status='submitted',
        )
        response = self.create_amendment(
            self.client_for(self.owner),
            tender,
            uuid4(),
            amendment_type='technical',
            changes=json.dumps([{'field': 'technical_specifications', 'new_value': 'Revised specification'}]),
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Corrigendum.objects.filter(tender=tender).exists())

    def test_private_amendment_document_is_denied_to_unrelated_investor(self):
        tender = self.create_tender(status=Tender.Status.DRAFT)
        amendment = Corrigendum.objects.create(
            tender=tender,
            created_by=self.owner,
            amendment_number=1,
            reason='Document update',
            details='A revised document is available.',
            revised_document='organisation/1/tenders/1/corrigenda/revised.pdf',
        )
        response = APIClient().get(
            f'/api/organisation/private-files/corrigendum/{amendment.pk}/revised_document/',
        )
        self.assertIn(response.status_code, {401, 403})
        response = self.client_for(self.investor).get(
            f'/api/organisation/private-files/corrigendum/{amendment.pk}/revised_document/',
        )
        self.assertEqual(response.status_code, 403)

    @override_settings(
        SUPABASE_URL='https://storage.example.test',
        SUPABASE_SERVICE_ROLE_KEY='test-service-key',
        SUPABASE_STORAGE_BUCKET='private-documents',
    )
    @patch(
        'organisation.views.create_supabase_signed_url',
        return_value='https://storage.example.test/storage/v1/object/sign/private-documents/logo?token=org',
    )
    def test_logged_in_organisation_can_view_other_published_organisation_logo(self, create_signed_url):
        self.profile.logo.name = 'organisation/logos/published.png'
        self.profile.save(update_fields=['logo'])
        tender = self.create_tender(status=Tender.Status.PUBLISHED)
        path = f'/api/organisation/private-files/profile/{self.profile.pk}/logo/?inline=1'

        response = self.client_for(self.other_owner).get(path)
        self.assertEqual(response.status_code, 302)

        tender.status = Tender.Status.DRAFT
        tender.save(update_fields=['status'])
        denied = self.client_for(self.other_owner).get(path)
        self.assertEqual(denied.status_code, 403)

        own_profile_preview = self.client_for(self.owner).get(path)
        self.assertEqual(own_profile_preview.status_code, 302)

    def test_generate_unique_bid_reference_advances_past_collision(self):
        tender = self.create_tender(status=Tender.Status.PUBLISHED)
        year = timezone.now().year
        Bid.objects.create(
            tender=tender,
            bidder=self.investor,
            bid_reference=f'NLETA/BID/{year}/0002',
            status='submitted',
        )
        self.assertEqual(generate_unique_bid_reference(Bid), f'NLETA/BID/{year}/0003')
