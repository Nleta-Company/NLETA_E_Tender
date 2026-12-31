import re
from types import SimpleNamespace
from datetime import date
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from organisation.models import (
    Corrigendum,
    OrganisationProfile,
    Tender,
    TenderAttachment,
    TenderDocumentVersion,
)
from organisation.tender_documents import (
    TenderDocumentStorageError,
    _format_date,
    build_tender_document_snapshot,
    create_tender_document_version,
    read_tender_document_version,
    render_tender_document_pdf,
)


class TenderDocumentTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email='document-owner@example.test',
            full_name='Document Owner',
            password='S3cure!Document-Owner-2026',
            role=User.Role.ORGANISATION,
            is_active=True,
            is_email_verified=True,
        )
        self.other_owner = User.objects.create_user(
            email='document-other@example.test',
            full_name='Other Document Owner',
            password='S3cure!Document-Other-2026',
            role=User.Role.ORGANISATION,
            is_active=True,
            is_email_verified=True,
        )
        self.investor = User.objects.create_user(
            email='document-investor@example.test',
            full_name='Document Investor',
            password='S3cure!Document-Investor-2026',
            role=User.Role.INVESTOR,
            is_active=True,
            is_email_verified=True,
        )
        self.profile = OrganisationProfile.objects.create(
            owner=self.owner,
            organisation_name='NLETA Document Test Organisation',
            organisation_type=OrganisationProfile.OrganisationType.EDUCATIONAL,
            registered_address='Test address, Ghaziabad',
            state='Uttar Pradesh',
            district='Ghaziabad',
            pin_code='201001',
            authorised_representative='Test Representative',
            official_email=self.owner.email,
            mobile_number='+91 9000000000',
        )
        self.tender = Tender.objects.create(
            organisation=self.profile,
            created_by=self.owner,
            tender_reference='NLETA-DOCUMENT-TEST-01',
            tender_title='Lift maintenance tender document test',
            work_category='Lift Annual Maintenance',
            tender_type='Open Tender',
            description='Test scope for PDF rendering.',
            project_name='Test project',
            project_location='Ghaziabad',
            site_address='Test project address',
            detailed_work_description='Inspect and maintain the listed lift equipment.',
            bid_submission_deadline=timezone.now(),
        )

    def test_document_snapshot_renders_as_a_multipage_pdf(self):
        self.tender.detailed_work_description = 'Inspection and maintenance details. ' * 400
        self.tender.save(update_fields=['detailed_work_description'])
        snapshot = build_tender_document_snapshot(self.tender, 1, 'draft_preview')

        pdf_bytes = render_tender_document_pdf(snapshot, draft=True)

        self.assertTrue(pdf_bytes.startswith(b'%PDF-'))
        self.assertGreater(len(re.findall(rb'/Type\s*/Page\b', pdf_bytes)), 1)

    def test_datetime_values_are_displayed_in_india_standard_time(self):
        self.assertEqual(_format_date('2026-12-10T10:00:00+05:30'), '10 Dec 2026, 10:00 AM IST')
        self.assertEqual(_format_date('2026-12-10'), '10 Dec 2026')

    @patch('organisation.tender_documents.create_supabase_signed_url', return_value='https://storage.example.test/signed')
    @patch('organisation.tender_documents.urlopen')
    def test_document_download_rejects_content_with_a_mismatched_hash(self, open_url, signed_url):
        response = open_url.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = b'%PDF-test-document'
        storage = SimpleNamespace(exists=lambda _path: False)
        version = SimpleNamespace(
            pdf_file=SimpleNamespace(name='private/tender.pdf', storage=storage),
            sha256='0' * 64,
        )

        with self.assertRaises(TenderDocumentStorageError):
            read_tender_document_version(version)

        signed_url.assert_called_once_with(
            'private/tender.pdf',
            expires_seconds=120,
            download=False,
        )

    @override_settings(
        SUPABASE_URL='https://storage.example.test',
        SUPABASE_SERVICE_ROLE_KEY='test-service-key',
        SUPABASE_STORAGE_BUCKET='private-documents',
    )
    @patch(
        'organisation.tender_documents.upload_supabase_private_file',
        return_value='organisation/1/tenders/1/documents/test.pdf',
    )
    def test_approved_corrigendum_creates_an_immutable_next_version(self, upload_pdf):
        first = create_tender_document_version(
            self.tender,
            TenderDocumentVersion.Source.PUBLICATION,
            actor=self.owner,
        )
        self.tender.description = 'Updated after the published amendment.'
        self.tender.save(update_fields=['description'])
        corrigendum = Corrigendum.objects.create(
            tender=self.tender,
            created_by=self.owner,
            amendment_number=1,
            issue_date=date.today(),
            amendment_type=Corrigendum.AmendmentType.CORRECTION,
            reason='Clarify the scope.',
            details='The revised scope is reflected in the tender fields.',
            status=Corrigendum.Status.PUBLISHED,
            published_at=timezone.now(),
        )

        second = create_tender_document_version(
            self.tender,
            TenderDocumentVersion.Source.CORRIGENDUM,
            actor=self.owner,
            source_corrigendum=corrigendum,
        )
        repeated = create_tender_document_version(
            self.tender,
            TenderDocumentVersion.Source.CORRIGENDUM,
            actor=self.owner,
            source_corrigendum=corrigendum,
        )

        self.assertEqual(first.version_number, 1)
        self.assertEqual(second.version_number, 2)
        self.assertEqual(repeated.pk, second.pk)
        self.assertEqual(second.snapshot['tender']['description'], 'Updated after the published amendment.')
        self.assertEqual(TenderDocumentVersion.objects.filter(tender=self.tender).count(), 2)
        self.assertEqual(upload_pdf.call_count, 2)

    def test_organisation_document_preview_is_owner_scoped_and_does_not_create_an_issued_version(self):
        owner_client = APIClient()
        owner_client.force_authenticate(user=self.owner)
        other_client = APIClient()
        other_client.force_authenticate(user=self.other_owner)

        response = owner_client.get(f'/api/organisation/tenders/{self.tender.pk}/document/')
        denied = other_client.get(f'/api/organisation/tenders/{self.tender.pk}/document/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertTrue(response.content.startswith(b'%PDF-'))
        self.assertEqual(denied.status_code, 404)
        self.assertFalse(TenderDocumentVersion.objects.filter(tender=self.tender).exists())

    def test_investor_document_endpoint_rejects_unpublished_tenders(self):
        client = APIClient()
        client.force_authenticate(user=self.investor)

        response = client.get(f'/api/investor/tenders/{self.tender.pk}/document/')

        self.assertEqual(response.status_code, 404)
        self.assertFalse(TenderDocumentVersion.objects.filter(tender=self.tender).exists())

    @override_settings(
        SUPABASE_URL='https://storage.example.test',
        SUPABASE_SERVICE_ROLE_KEY='test-service-key',
        SUPABASE_STORAGE_BUCKET='private-documents',
    )
    @patch('investor.views.read_tender_document_version', return_value=b'%PDF-test-issued-document')
    @patch(
        'organisation.tender_documents.upload_supabase_private_file',
        return_value='organisation/1/tenders/1/documents/test.pdf',
    )
    def test_investor_can_download_only_a_published_issued_document(self, upload_pdf, read_pdf):
        self.tender.status = Tender.Status.PUBLISHED
        self.tender.save(update_fields=['status'])
        client = APIClient()
        client.force_authenticate(user=self.investor)

        response = client.get(f'/api/investor/tenders/{self.tender.pk}/document/?download=1')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertTrue(response['Content-Disposition'].startswith('attachment;'))
        self.assertEqual(response.content, b'%PDF-test-issued-document')
        self.assertTrue(TenderDocumentVersion.objects.filter(tender=self.tender).exists())
        upload_pdf.assert_called_once()
        read_pdf.assert_called_once()

    def test_uploaded_tender_attachments_are_served_by_organisation_and_investor_document_endpoints(self):
        nit = TenderAttachment.objects.create(
            tender=self.tender,
            title='Notice Inviting Tender (NIT)',
            category='NIT',
            file=SimpleUploadedFile('nit.pdf', b'%PDF-uploaded-nit', content_type='application/pdf'),
        )
        tender_doc = TenderAttachment.objects.create(
            tender=self.tender,
            title='Tender Document / Terms & Conditions',
            category='Tender Document',
            file=SimpleUploadedFile('tender-doc.pdf', b'%PDF-uploaded-tender-doc', content_type='application/pdf'),
        )
        boq_doc = TenderAttachment.objects.create(
            tender=self.tender,
            title='Bill of Quantities (BOQ) / Price Schedule',
            category='BOQ',
            file=SimpleUploadedFile('boq.pdf', b'%PDF-uploaded-boq', content_type='application/pdf'),
        )

        owner_client = APIClient()
        owner_client.force_authenticate(user=self.owner)
        investor_client = APIClient()
        investor_client.force_authenticate(user=self.investor)

        self.assertEqual(owner_client.get(f'/api/organisation/tenders/{self.tender.pk}/document/').content, b'%PDF-uploaded-tender-doc')
        self.assertEqual(owner_client.get(f'/api/organisation/tenders/{self.tender.pk}/document/?doc=nit').content, b'%PDF-uploaded-nit')
        self.assertEqual(owner_client.get(f'/api/organisation/tenders/{self.tender.pk}/document/?doc=boq').content, b'%PDF-uploaded-boq')
        self.assertEqual(
            owner_client.get(f'/api/organisation/tenders/{self.tender.pk}/document/?attachment_id={nit.pk}').content,
            b'%PDF-uploaded-nit',
        )
        self.assertEqual(investor_client.get(f'/api/investor/tenders/{self.tender.pk}/document/').status_code, 404)

        self.tender.status = Tender.Status.PUBLISHED
        self.tender.save(update_fields=['status'])

        inv_doc = investor_client.get(f'/api/investor/tenders/{self.tender.pk}/document/')
        self.assertEqual(inv_doc.status_code, 200)
        self.assertEqual(inv_doc.content, b'%PDF-uploaded-tender-doc')
        self.assertEqual(investor_client.get(f'/api/investor/tenders/{self.tender.pk}/document/?doc=boq').content, b'%PDF-uploaded-boq')
        self.assertEqual(
            investor_client.get(f'/api/investor/tenders/{self.tender.pk}/document/?attachment_id={nit.pk}').content,
            b'%PDF-uploaded-nit',
        )

        detail = investor_client.get(f'/api/investor/tenders/{self.tender.pk}/')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual([item['id'] for item in detail.data['attachments']], [nit.pk, tender_doc.pk, boq_doc.pk])
        self.assertTrue(all(item['is_pdf'] and item['file_extension'] == '.pdf' for item in detail.data['attachments']))

        listed = investor_client.get('/api/investor/tenders/')
        self.assertEqual(listed.status_code, 200)
        self.assertEqual([item['id'] for item in listed.data[0]['attachments']], [nit.pk, tender_doc.pk, boq_doc.pk])
