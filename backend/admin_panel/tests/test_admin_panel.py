from datetime import timedelta
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from unittest.mock import patch
from rest_framework.test import APIClient
from uuid import uuid4

from accounts.models import User
from investor.models import (
    InvestorCompanyProfile,
    InvestorDocument,
    InvestorSupportTicket,
    InvestorTenderRegistration,
)
from organisation.models import (
    Corrigendum,
    OrganisationAuditLog,
    OrganisationDocument,
    OrganisationNotification,
    OrganisationProfile,
    Tender,
    TenderAttachment,
    TenderCancellation,
    TenderCancellationHistory,
    TenderEquipment,
    TenderDocumentVersion,
    TenderPayment,
    TenderBOQ,
    TenderStatusHistory,
    PaymentHistory,
)
from admin_panel.models import AdminAuditLog, ApprovalRequest, TenderPaymentConfiguration
from organisation.tender_documents import TenderDocumentStorageError


class AdminPanelTests(TestCase):
    def setUp(self):
        self.document_version_patcher = patch('admin_panel.views.create_tender_document_version')
        self.create_document_version = self.document_version_patcher.start()
        self.addCleanup(self.document_version_patcher.stop)
        self.admin = User.objects.create_user(
            email='admin@example.test',
            full_name='Portal Admin',
            password='S3cure!Admin-2026',
            role=User.Role.ADMIN,
            is_active=True,
            is_email_verified=True,
        )
        self.organisation_owner = User.objects.create_user(
            email='organisation@example.test',
            full_name='Organisation Owner',
            password='S3cure!Organisation-2026',
            role=User.Role.ORGANISATION,
            is_active=True,
            is_email_verified=True,
        )
        self.investor = User.objects.create_user(
            email='investor@example.test',
            full_name='Investor Company',
            password='S3cure!Investor-2026',
            role=User.Role.INVESTOR,
            is_active=True,
            is_email_verified=True,
        )
        self.profile = OrganisationProfile.objects.create(
            owner=self.organisation_owner,
            organisation_name='Test RWA',
            organisation_type='rwa',
            official_email=self.organisation_owner.email,
        )
        self.tender = Tender.objects.create(
            organisation=self.profile,
            created_by=self.organisation_owner,
            tender_reference='NLETA/TEST/0001',
            tender_title='Lift AMC',
            work_category='Lift AMC',
            tender_type='Open Tender',
            description='Test tender',
            project_name='Test project',
            project_location='Test city',
            site_address='Test address',
            status=Tender.Status.PAYMENT_VERIFICATION_PENDING,
        )

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def create_investor_profile(self, verification_status=InvestorCompanyProfile.VerificationStatus.NOT_SUBMITTED):
        return InvestorCompanyProfile.objects.create(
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
            verification_status=verification_status,
        )

    def add_investor_documents(self, profile, document_status=InvestorDocument.Status.PENDING):
        return [
            InvestorDocument.objects.create(
                profile=profile,
                document_type=requirement['document_type'],
                title=requirement['title'],
                file=f'investor/{profile.pk}/{requirement["document_type"]}.pdf',
                original_filename=f'{requirement["document_type"]}.pdf',
                file_type='application/pdf',
                file_size=128,
                status=document_status,
            )
            for requirement in profile.required_documents_status()
        ]

    def add_required_documents(self, verification_status=OrganisationDocument.VerificationStatus.VERIFIED):
        return [
            OrganisationDocument.objects.create(
                profile=self.profile,
                document_type=document_type,
                title=title,
                file=f'organisation/{self.profile.pk}/documents/{document_type}.pdf',
                original_filename=f'{document_type}.pdf',
                file_type='application/pdf',
                file_size=128,
                verification_status=verification_status,
            )
            for document_type, title in OrganisationDocument.DocumentType.choices
        ]

    def test_only_admin_can_access_admin_dashboard(self):
        organisation_client = self.client_for(self.organisation_owner)
        investor_client = self.client_for(self.investor)
        unauthenticated = APIClient()
        self.assertIn(organisation_client.get('/api/admin/dashboard/').status_code, {403, 404})
        self.assertIn(investor_client.get('/api/admin/dashboard/').status_code, {403, 404})
        self.assertIn(unauthenticated.get('/api/admin/dashboard/').status_code, {401, 403})
        admin_client = self.client_for(self.admin)
        response = admin_client.get('/api/admin/dashboard/')
        self.assertEqual(response.status_code, 200)
        self.assertIn('statistics', response.data)

    def test_admin_cannot_manually_assign_investor_tender_registration_fee(self):
        registration = InvestorTenderRegistration.objects.create(
            investor=self.investor,
            tender=self.tender,
        )

        response = self.client_for(self.admin).patch(
            f'/api/admin/investor-registration-payments/{registration.pk}/fee/',
            {'amount': '250.00'},
            format='json',
        )

        self.assertEqual(response.status_code, 409, response.data)
        registration.refresh_from_db()
        self.assertIsNone(registration.fee_amount)

    def test_investor_admin_detail_includes_profile_documents_and_secure_file_urls(self):
        profile = self.create_investor_profile()
        current = InvestorDocument.objects.create(
            profile=profile,
            document_type='company_registration',
            title='Company Registration',
            file='investor/test/company-registration.pdf',
            original_filename='company-registration.pdf',
            status=InvestorDocument.Status.PENDING,
        )
        previous = InvestorDocument.objects.create(
            profile=profile,
            document_type='company_registration',
            title='Company Registration',
            file='investor/test/company-registration-v1.pdf',
            original_filename='company-registration-v1.pdf',
            status=InvestorDocument.Status.REJECTED,
            remarks='Document is unreadable.',
            is_current=False,
            replaces=None,
        )
        response = self.client_for(self.admin).get(f'/api/admin/investors/{self.investor.pk}/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['company_profile']['id'], profile.pk)
        self.assertEqual(len(response.data['documents']), 2)
        current_data = next(item for item in response.data['documents'] if item['id'] == current.pk)
        previous_data = next(item for item in response.data['documents'] if item['id'] == previous.pk)
        self.assertTrue(current_data['is_current'])
        self.assertTrue(current_data['preview_url'].endswith(
            f'/api/investor/documents/{current.pk}/file/?inline=1',
        ))
        self.assertFalse(previous_data['is_current'])
        self.assertEqual(previous_data['remarks'], 'Document is unreadable.')

    def test_admin_document_rejection_requires_reason_and_profile_verification_is_separate(self):
        profile = self.create_investor_profile()
        documents = self.add_investor_documents(profile)
        client = self.client_for(self.admin)
        profile_verify = client.post(
            f'/api/admin/investors/{self.investor.pk}/profile-action/',
            {'action': 'verify'},
            format='json',
        )
        self.assertEqual(profile_verify.status_code, 409)

        rejected_document = documents[0]
        missing_reason = client.post(
            f'/api/admin/investors/{self.investor.pk}/documents/{rejected_document.pk}/action/',
            {'action': 'reject'},
            format='json',
        )
        self.assertEqual(missing_reason.status_code, 400)
        rejected = client.post(
            f'/api/admin/investors/{self.investor.pk}/documents/{rejected_document.pk}/action/',
            {'action': 'reject', 'reason': 'The uploaded document is unreadable.'},
            format='json',
        )
        self.assertEqual(rejected.status_code, 200)
        self.assertEqual(rejected.data['status'], InvestorDocument.Status.REJECTED)
        self.assertEqual(rejected.data['remarks'], 'The uploaded document is unreadable.')

        replacement = InvestorDocument.objects.create(
            profile=profile,
            document_type=rejected_document.document_type,
            title=rejected_document.title,
            file='investor/test/replacement.pdf',
            original_filename='replacement.pdf',
            is_current=True,
            replaces=rejected_document,
            status=InvestorDocument.Status.PENDING,
        )
        rejected_document.is_current = False
        rejected_document.save(update_fields=['is_current'])
        self.assertEqual(
            client.post(
                f'/api/admin/investors/{self.investor.pk}/documents/{rejected_document.pk}/action/',
                {'action': 'verify'},
                format='json',
            ).status_code,
            409,
        )
        self.assertEqual(replacement.status, InvestorDocument.Status.PENDING)

    def test_admin_can_verify_all_required_investor_documents_then_profile(self):
        profile = self.create_investor_profile()
        documents = self.add_investor_documents(profile)
        client = self.client_for(self.admin)
        for document in documents:
            response = client.post(
                f'/api/admin/investors/{self.investor.pk}/documents/{document.pk}/action/',
                {'action': 'verify'},
                format='json',
            )
            self.assertEqual(response.status_code, 200, response.data)
            self.assertEqual(response.data['status'], InvestorDocument.Status.VERIFIED)

        response = client.post(
            f'/api/admin/investors/{self.investor.pk}/profile-action/',
            {'action': 'verify'},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['verification_status'], InvestorCompanyProfile.VerificationStatus.VERIFIED)

    @override_settings(
        SUPABASE_URL='https://storage.example.test',
        SUPABASE_SERVICE_ROLE_KEY='test-service-key',
        SUPABASE_STORAGE_BUCKET='private-documents',
    )
    @patch(
        'investor.views.create_supabase_signed_url',
        return_value='https://storage.example.test/private-document?token=admin',
    )
    def test_admin_preview_and_download_use_private_signed_document_access(self, create_signed_url):
        profile = self.create_investor_profile()
        document = InvestorDocument.objects.create(
            profile=profile,
            document_type='company_registration',
            title='Company Registration',
            file='investor/private/company-registration.pdf',
        )
        client = self.client_for(self.admin)
        preview = client.get(f'/api/investor/documents/{document.pk}/file/?inline=1')
        download = client.get(f'/api/investor/documents/{document.pk}/file/?download=1')
        self.assertEqual(preview.status_code, 302)
        self.assertEqual(download.status_code, 302)
        self.assertEqual(create_signed_url.call_count, 2)
        self.assertFalse(create_signed_url.call_args_list[0].kwargs['download'])
        self.assertTrue(create_signed_url.call_args_list[1].kwargs['download'])

    def test_admin_can_view_real_organisation_and_tender(self):
        client = self.client_for(self.admin)
        organisations = client.get('/api/admin/organisations/')
        self.assertEqual(organisations.status_code, 200)
        self.assertEqual(organisations.data[0]['organisation_name'], 'Test RWA')
        tenders = client.get('/api/admin/tenders/')
        self.assertEqual(tenders.status_code, 200)
        self.assertEqual(tenders.data[0]['tender_reference'], 'NLETA/TEST/0001')

    def submit_cancellation_request(self, reason='The work is no longer required.'):
        return self.client_for(self.organisation_owner).post(
            f'/api/organisation/tenders/{self.tender.pk}/cancellations/',
            {'reason': reason},
            format='multipart',
        )

    def test_cancellation_request_notifies_admin_and_is_visible_in_tender_management(self):
        response = self.submit_cancellation_request()

        self.assertEqual(response.status_code, 201, response.data)
        cancellation = TenderCancellation.objects.get(tender=self.tender)
        self.assertEqual(cancellation.status, TenderCancellation.Status.REQUESTED)
        self.assertEqual(self.tender.status, Tender.Status.PAYMENT_VERIFICATION_PENDING)
        duplicate = self.submit_cancellation_request()
        self.assertEqual(duplicate.status_code, 409)

        notification = OrganisationNotification.objects.get(cancellation=cancellation)
        self.assertEqual(notification.recipient, self.admin)
        admin_client = self.client_for(self.admin)
        notifications = admin_client.get('/api/admin/notifications/')
        self.assertEqual(notifications.status_code, 200)
        self.assertEqual(notifications.data['unread_count'], 1)
        self.assertEqual(notifications.data['results'][0]['cancellation_id'], cancellation.pk)

        tenders = admin_client.get('/api/admin/tenders/')
        self.assertEqual(tenders.status_code, 200)
        cancellation_data = tenders.data[0]['cancellation_requests'][0]
        self.assertEqual(cancellation_data['id'], cancellation.pk)
        self.assertEqual(cancellation_data['reason'], 'The work is no longer required.')
        linked_tenders = admin_client.get('/api/admin/tenders/', {
            'cancellation_request': cancellation.pk,
        })
        self.assertEqual([row['id'] for row in linked_tenders.data], [self.tender.pk])

        mark_read = admin_client.post(f'/api/admin/notifications/{notification.pk}/read/', {})
        self.assertEqual(mark_read.status_code, 200)
        notifications = admin_client.get('/api/admin/notifications/')
        self.assertEqual(notifications.data['unread_count'], 0)

    def test_rejecting_cancellation_keeps_tender_and_status_history_unchanged(self):
        self.assertEqual(self.submit_cancellation_request().status_code, 201)
        cancellation = TenderCancellation.objects.get(tender=self.tender)
        original_status = self.tender.status
        original_updated_at = self.tender.updated_at
        original_status_history = list(
            TenderStatusHistory.objects.filter(tender=self.tender).values_list(
                'from_status', 'to_status', 'remarks',
            ),
        )
        admin_client = self.client_for(self.admin)
        action_url = f'/api/admin/tenders/cancellations/{cancellation.pk}/action/'

        missing_reason = admin_client.post(action_url, {'action': 'reject'}, format='json')
        self.assertEqual(missing_reason.status_code, 400)
        self.assertEqual(cancellation.status, TenderCancellation.Status.REQUESTED)

        response = admin_client.post(
            action_url,
            {'action': 'reject', 'remarks': 'The current contract must continue.'},
            format='json',
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.tender.refresh_from_db()
        cancellation.refresh_from_db()
        self.assertEqual(self.tender.status, original_status)
        self.assertEqual(self.tender.updated_at, original_updated_at)
        self.assertEqual(
            list(TenderStatusHistory.objects.filter(tender=self.tender).values_list(
                'from_status', 'to_status', 'remarks',
            )),
            original_status_history,
        )
        self.assertEqual(cancellation.status, TenderCancellation.Status.REJECTED)
        self.assertEqual(cancellation.remarks, 'The current contract must continue.')
        self.assertEqual(
            list(cancellation.history.order_by('created_at').values_list('status', 'remarks')),
            [
                (TenderCancellation.Status.REQUESTED, 'Cancellation request submitted.'),
                (TenderCancellation.Status.REJECTED, 'The current contract must continue.'),
            ],
        )
        self.assertTrue(OrganisationNotification.objects.filter(
            cancellation=cancellation,
            recipient=self.organisation_owner,
            title='Tender cancellation rejected',
        ).exists())

    def test_approving_cancellation_cancels_tender_once(self):
        self.assertEqual(self.submit_cancellation_request().status_code, 201)
        cancellation = TenderCancellation.objects.get(tender=self.tender)
        action_url = f'/api/admin/tenders/cancellations/{cancellation.pk}/action/'

        response = self.client_for(self.admin).post(
            action_url,
            {'action': 'approve'},
            format='json',
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.tender.refresh_from_db()
        cancellation.refresh_from_db()
        self.assertEqual(self.tender.status, Tender.Status.CANCELLED)
        self.assertEqual(cancellation.status, TenderCancellation.Status.APPROVED)
        self.assertEqual(
            TenderStatusHistory.objects.filter(
                tender=self.tender,
                to_status=Tender.Status.CANCELLED,
            ).count(),
            1,
        )
        repeated = self.client_for(self.admin).post(
            action_url,
            {'action': 'approve'},
            format='json',
        )
        self.assertEqual(repeated.status_code, 409)

    def test_restart_after_approved_cancellation_restores_previous_status(self):
        self.tender.status = Tender.Status.PUBLISHED
        self.tender.save(update_fields=['status'])
        original_status = self.tender.status
        self.assertEqual(self.submit_cancellation_request().status_code, 201)
        cancellation = TenderCancellation.objects.get(tender=self.tender)
        admin_client = self.client_for(self.admin)
        action_url = f'/api/admin/tenders/cancellations/{cancellation.pk}/action/'

        approved = admin_client.post(action_url, {'action': 'approve'}, format='json')
        self.assertEqual(approved.status_code, 200, approved.data)
        investor_client = self.client_for(self.investor)
        self.assertEqual(investor_client.get('/api/investor/tenders/').data, [])
        restarted = admin_client.post(action_url, {'action': 'restart'}, format='json')

        self.assertEqual(restarted.status_code, 200, restarted.data)
        self.tender.refresh_from_db()
        cancellation.refresh_from_db()
        self.assertEqual(self.tender.status, original_status)
        self.assertEqual(
            [row['id'] for row in investor_client.get('/api/investor/tenders/').data],
            [self.tender.pk],
        )
        self.assertEqual(cancellation.status, TenderCancellation.Status.APPROVED)
        self.assertEqual(
            list(TenderStatusHistory.objects.filter(tender=self.tender).values_list(
                'from_status', 'to_status',
            )),
            [
                (original_status, Tender.Status.CANCELLED),
                (Tender.Status.CANCELLED, original_status),
            ],
        )
        self.assertTrue(AdminAuditLog.objects.filter(
            action='tender_cancellation_restarted',
            entity_reference=str(cancellation.pk),
        ).exists())
        self.assertTrue(OrganisationAuditLog.objects.filter(
            action='cancellation_restarted',
            related_object_id=cancellation.pk,
        ).exists())
        self.assertTrue(OrganisationNotification.objects.filter(
            recipient=self.organisation_owner,
            title='Tender restarted',
            tender=self.tender,
        ).exists())
        self.assertEqual(admin_client.post(action_url, {'action': 'restart'}, format='json').status_code, 409)

    def test_restart_is_not_available_for_rejected_cancellation(self):
        self.assertEqual(self.submit_cancellation_request().status_code, 201)
        cancellation = TenderCancellation.objects.get(tender=self.tender)
        admin_client = self.client_for(self.admin)
        action_url = f'/api/admin/tenders/cancellations/{cancellation.pk}/action/'
        rejected = admin_client.post(
            action_url,
            {'action': 'reject', 'remarks': 'Continue the existing contract.'},
            format='json',
        )
        self.assertEqual(rejected.status_code, 200, rejected.data)

        restarted = admin_client.post(action_url, {'action': 'restart'}, format='json')

        self.assertEqual(restarted.status_code, 409)
        self.tender.refresh_from_db()
        self.assertEqual(self.tender.status, Tender.Status.PAYMENT_VERIFICATION_PENDING)

    def test_approval_does_not_override_tender_state_rules(self):
        self.assertEqual(self.submit_cancellation_request().status_code, 201)
        cancellation = TenderCancellation.objects.get(tender=self.tender)
        self.tender.status = Tender.Status.CLOSED
        self.tender.save(update_fields=['status'])

        response = self.client_for(self.admin).post(
            f'/api/admin/tenders/cancellations/{cancellation.pk}/action/',
            {'action': 'approve'},
            format='json',
        )

        self.assertEqual(response.status_code, 409)
        self.tender.refresh_from_db()
        cancellation.refresh_from_db()
        self.assertEqual(self.tender.status, Tender.Status.CLOSED)
        self.assertEqual(cancellation.status, TenderCancellation.Status.REQUESTED)
        self.assertEqual(cancellation.history.count(), 1)

    def test_cancellation_request_is_rejected_for_terminal_tender_status(self):
        self.tender.status = Tender.Status.CLOSED
        self.tender.save(update_fields=['status'])

        response = self.submit_cancellation_request()

        self.assertEqual(response.status_code, 409)
        self.assertFalse(TenderCancellation.objects.filter(tender=self.tender).exists())

    @patch('organisation.views.store_organisation_file', return_value='organisation/cancellations/request.pdf')
    def test_cancellation_request_accepts_optional_supporting_document(self, store_file):
        document = SimpleUploadedFile(
            'request.pdf',
            b'%PDF-1.4 cancellation support',
            content_type='application/pdf',
        )

        response = self.client_for(self.organisation_owner).post(
            f'/api/organisation/tenders/{self.tender.pk}/cancellations/',
            {'reason': 'The work is no longer required.', 'supporting_document': document},
            format='multipart',
        )

        self.assertEqual(response.status_code, 201, response.data)
        store_file.assert_called_once()
        cancellation = TenderCancellation.objects.get(tender=self.tender)
        self.assertEqual(cancellation.supporting_document.name, 'organisation/cancellations/request.pdf')
        tender_data = self.client_for(self.admin).get('/api/admin/tenders/').data[0]
        self.assertIn('cancellation', tender_data['cancellation_requests'][0]['supporting_document_url'])

    def test_admin_can_search_amendments_and_review_audit_and_notification_links(self):
        amendment = Corrigendum.objects.create(
            tender=self.tender,
            created_by=self.organisation_owner,
            amendment_number=1,
            reason='Clarify scope',
            details='Updated scope details.',
            status=Corrigendum.Status.PUBLISHED,
            published_at=timezone.now(),
        )
        OrganisationAuditLog.objects.create(
            organisation=self.profile,
            user=self.organisation_owner,
            action='corrigendum_published',
            related_object_type='Corrigendum',
            related_object_id=amendment.pk,
            change_summary='Amendment No. 1 published.',
        )
        OrganisationNotification.objects.create(
            organisation=self.profile,
            recipient=self.investor,
            tender=self.tender,
            corrigendum=amendment,
            title='Amendment No. 1 published',
            message='Review tender update.',
        )
        client = self.client_for(self.admin)
        records = client.get('/api/admin/corrigenda/?search=NLETA%2FTEST%2F0001')
        self.assertEqual(records.status_code, 200)
        self.assertEqual(records.data[0]['amendment_number'], 1)
        self.assertEqual(records.data[0]['notifications']['generated_count'], 1)
        self.assertEqual(records.data[0]['audit_trail'][0]['action'], 'corrigendum_published')

        detail = client.get(f'/api/admin/tenders/{self.tender.pk}/')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data['corrigenda'][0]['id'], amendment.pk)

    def test_admin_approves_pending_amendment_and_publishes_to_interested_investors(self):
        from investor.models import InvestorSavedTender

        self.tender.status = Tender.Status.PUBLISHED
        self.tender.save(update_fields=['status'])
        InvestorSavedTender.objects.create(investor=self.investor, tender=self.tender)
        submitted = self.client_for(self.organisation_owner).post(
            f'/api/organisation/tenders/{self.tender.pk}/corrigenda/',
            {
                'client_submission_id': str(uuid4()),
                'amendment_type': 'correction',
                'reason': 'Clarify the work scope.',
                'details': 'The scope description has been clarified.',
                'changes': '[{"field":"description","new_value":"Revised tender scope"}]',
            },
            format='multipart',
        )
        self.assertEqual(submitted.status_code, 201, submitted.data)
        amendment = Corrigendum.objects.get(pk=submitted.data['id'])
        self.tender.refresh_from_db()
        self.assertEqual(amendment.status, Corrigendum.Status.REQUESTED)
        self.assertEqual(self.tender.description, 'Test tender')
        self.assertFalse(OrganisationNotification.objects.filter(
            corrigendum=amendment,
            recipient=self.investor,
        ).exists())

        notifications = self.client_for(self.admin).get('/api/admin/notifications/')
        self.assertEqual(notifications.status_code, 200)
        admin_notification = next(
            item for item in notifications.data['results']
            if item['corrigendum_id'] == amendment.pk
        )
        self.assertIn(f'corrigendum_id={amendment.pk}', admin_notification['url'])

        response = self.client_for(self.admin).post(
            f'/api/admin/corrigenda/{amendment.pk}/action/',
            {'action': 'approve', 'remarks': 'Approved after review.'},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        amendment.refresh_from_db()
        self.tender.refresh_from_db()
        self.assertEqual(amendment.status, Corrigendum.Status.PUBLISHED)
        self.assertEqual(amendment.review_remarks, 'Approved after review.')
        self.assertEqual(amendment.reviewed_by, self.admin)
        self.assertEqual(self.tender.description, 'Revised tender scope')
        self.assertTrue(OrganisationNotification.objects.filter(
            corrigendum=amendment,
            recipient=self.investor,
        ).exists())

    def test_admin_rejection_preserves_tender_and_records_decision(self):
        self.tender.status = Tender.Status.PUBLISHED
        self.tender.save(update_fields=['status'])
        original_status_history = TenderStatusHistory.objects.filter(tender=self.tender).count()
        submitted = self.client_for(self.organisation_owner).post(
            f'/api/organisation/tenders/{self.tender.pk}/corrigenda/',
            {
                'client_submission_id': str(uuid4()),
                'amendment_type': 'correction',
                'reason': 'Clarify the work scope.',
                'details': 'The scope description has been clarified.',
                'changes': '[{"field":"description","new_value":"Rejected tender scope"}]',
            },
            format='multipart',
        )
        self.assertEqual(submitted.status_code, 201, submitted.data)
        amendment_id = submitted.data['id']

        response = self.client_for(self.admin).post(
            f'/api/admin/corrigenda/{amendment_id}/action/',
            {'action': 'reject', 'remarks': 'The justification is insufficient.'},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        amendment = Corrigendum.objects.get(pk=amendment_id)
        self.tender.refresh_from_db()
        self.assertEqual(amendment.status, Corrigendum.Status.REJECTED)
        self.assertEqual(amendment.review_remarks, 'The justification is insufficient.')
        self.assertEqual(self.tender.description, 'Test tender')
        self.assertEqual(self.tender.status, Tender.Status.PUBLISHED)
        self.assertEqual(
            TenderStatusHistory.objects.filter(tender=self.tender).count(),
            original_status_history,
        )
        self.assertFalse(OrganisationNotification.objects.filter(
            corrigendum=amendment,
            recipient=self.investor,
        ).exists())
        self.assertTrue(OrganisationNotification.objects.filter(
            corrigendum=amendment,
            recipient=self.organisation_owner,
        ).exists())
        duplicate_decision = self.client_for(self.admin).post(
            f'/api/admin/corrigenda/{amendment_id}/action/',
            {'action': 'approve'},
            format='json',
        )
        self.assertEqual(duplicate_decision.status_code, 409)

    def test_publication_review_detail_includes_private_attachment_and_payment_urls(self):
        attachment = TenderAttachment.objects.create(
            tender=self.tender,
            title='Tender specifications',
            category='specification',
            file='organisation/tenders/specification.pdf',
        )
        payment = TenderPayment.objects.create(
            tender=self.tender,
            organisation=self.profile,
            charge_amount='999.00',
            paid_amount='999.00',
            payment_screenshot='organisation/payments/proof.png',
        )

        response = self.client_for(self.admin).get(f'/api/admin/tenders/{self.tender.pk}/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['attachments'][0]['id'], attachment.pk)
        self.assertIn(
            f'/api/organisation/private-files/tender-document/{attachment.pk}/file/?inline=1',
            response.data['attachments'][0]['preview_url'],
        )
        self.assertIn(
            f'/api/organisation/private-files/tender-document/{attachment.pk}/file/?download=1',
            response.data['attachments'][0]['download_url'],
        )
        self.assertEqual(response.data['payment']['id'], payment.pk)
        self.assertIn(
            f'/api/organisation/private-files/payment-screenshot/{payment.pk}/payment_screenshot/?inline=1',
            response.data['payment']['payment_screenshot_url'],
        )

    def test_admin_payment_approval_publishes_tender_immediately(self):
        approval_request = ApprovalRequest.objects.create(
            request_type=ApprovalRequest.RequestType.TENDER_PAYMENT,
            submitted_by=self.organisation_owner,
            subject_user=self.organisation_owner,
            reference_id=self.tender.tender_reference,
        )
        payment = TenderPayment.objects.create(
            tender=self.tender,
            organisation=self.profile,
            charge_amount='999.00',
            paid_amount='999.00',
            payment_date='2026-12-09',
            utr_reference='UTR-ADMIN-TEST-1',
            payment_screenshot='organisation/payments/test.png',
            status=TenderPayment.Status.VERIFICATION_PENDING,
        )
        client = self.client_for(self.admin)
        approval_queue = client.get('/api/admin/approvals/')
        self.assertEqual(approval_queue.status_code, 200)
        self.assertNotIn(approval_request.pk, [row['id'] for row in approval_queue.data])
        generic_action = client.post(
            f'/api/admin/approvals/{approval_request.pk}/action/',
            {'status': 'approved'},
            format='json',
        )
        self.assertEqual(generic_action.status_code, 409)
        publication_started_at = timezone.now()
        response = client.post(
            f'/api/admin/payments/{payment.pk}/action/',
            {'action': 'approve', 'remarks': 'Manual proof approved.'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        payment.refresh_from_db()
        self.assertEqual(payment.status, TenderPayment.Status.APPROVED)
        self.assertEqual(payment.approved_charge_amount, Decimal('999.00'))
        self.tender.refresh_from_db()
        self.assertEqual(self.tender.status, Tender.Status.PUBLISHED)
        self.assertIsNotNone(self.tender.publication_date)
        published_boq = TenderBOQ.objects.get(tender=self.tender)
        self.assertTrue(bytes(published_boq.generated_workbook).startswith(b'PK'))
        self.assertEqual(published_boq.items[0]['description'], self.tender.description)
        self.create_document_version.assert_called_once_with(
            payment.tender,
            TenderDocumentVersion.Source.PUBLICATION,
            actor=self.admin,
        )
        approval_request.refresh_from_db()
        self.assertEqual(approval_request.status, ApprovalRequest.Status.APPROVED)
        self.assertFalse(ApprovalRequest.objects.filter(
            request_type=ApprovalRequest.RequestType.TENDER_PUBLICATION,
            reference_id=self.tender.tender_reference,
        ).exists())

        publication_list = client.get('/api/admin/publications/')
        self.assertEqual(publication_list.status_code, 200)
        self.assertEqual(publication_list.data[0]['status'], Tender.Status.PUBLISHED)
        self.assertGreaterEqual(self.tender.publication_date, publication_started_at)
        self.assertLessEqual(self.tender.publication_date, timezone.now())
        self.assertTrue(AdminAuditLog.objects.filter(
            action='payment_approve',
            entity_reference=self.tender.tender_reference,
        ).exists())
        public_tenders = self.client_for(self.investor).get('/api/investor/tenders/')
        self.assertEqual(public_tenders.status_code, 200)
        self.assertIn(self.tender.pk, [row['id'] for row in public_tenders.data])
        organisation_tenders = self.client_for(self.organisation_owner).get('/api/organisation/tenders/')
        self.assertEqual(organisation_tenders.status_code, 200)
        self.assertEqual(organisation_tenders.data[0]['status'], Tender.Status.PUBLISHED)
        publication_status = self.client_for(self.organisation_owner).get(
            f'/api/organisation/tenders/{self.tender.pk}/status/',
        )
        self.assertEqual(publication_status.status_code, 200)
        self.assertEqual(publication_status.data['publication_status'], 'published')
        self.assertEqual(publication_status.data['payment_status'], 'approved')

    def test_retrying_completed_payment_approval_is_idempotent(self):
        payment = TenderPayment.objects.create(
            tender=self.tender,
            organisation=self.profile,
            charge_amount='999.00',
            paid_amount='999.00',
            payment_date='2026-12-09',
            utr_reference='UTR-ADMIN-RETRY-1',
            payment_screenshot='organisation/payments/test.png',
            status=TenderPayment.Status.VERIFICATION_PENDING,
        )
        client = self.client_for(self.admin)
        path = f'/api/admin/payments/{payment.pk}/action/'
        first_response = client.post(
            path,
            {'action': 'approve', 'remarks': 'Payment approved.'},
            format='json',
        )
        self.assertEqual(first_response.status_code, 200, first_response.data)
        history_count = PaymentHistory.objects.filter(payment=payment).count()
        status_history_count = TenderStatusHistory.objects.filter(tender=self.tender).count()
        audit_count = AdminAuditLog.objects.filter(action='payment_approve').count()
        notification_count = OrganisationNotification.objects.filter(
            recipient=self.organisation_owner,
            title='Payment verification update',
        ).count()

        retry_response = client.post(
            path,
            {'action': 'approve', 'remarks': 'Payment approved.'},
            format='json',
        )

        self.assertEqual(retry_response.status_code, 200, retry_response.data)
        self.assertEqual(retry_response.data['status'], TenderPayment.Status.APPROVED)
        self.assertEqual(PaymentHistory.objects.filter(payment=payment).count(), history_count)
        self.assertEqual(TenderStatusHistory.objects.filter(tender=self.tender).count(), status_history_count)
        self.assertEqual(AdminAuditLog.objects.filter(action='payment_approve').count(), audit_count)
        self.assertEqual(
            OrganisationNotification.objects.filter(
                recipient=self.organisation_owner,
                title='Payment verification update',
            ).count(),
            notification_count,
        )
        self.create_document_version.assert_called_once()

    def test_document_storage_failure_rolls_back_payment_approval_and_publication(self):
        payment = TenderPayment.objects.create(
            tender=self.tender,
            organisation=self.profile,
            charge_amount='999.00',
            paid_amount='999.00',
            payment_date='2026-12-09',
            utr_reference='UTR-DOCUMENT-STORAGE-FAILURE',
            payment_screenshot='organisation/payments/test.png',
            status=TenderPayment.Status.VERIFICATION_PENDING,
        )
        self.create_document_version.side_effect = TenderDocumentStorageError()

        response = self.client_for(self.admin).post(
            f'/api/admin/payments/{payment.pk}/action/',
            {'action': 'approve'},
            format='json',
        )

        self.assertEqual(response.status_code, 503)
        payment.refresh_from_db()
        self.tender.refresh_from_db()
        self.assertEqual(payment.status, TenderPayment.Status.VERIFICATION_PENDING)
        self.assertEqual(self.tender.status, Tender.Status.PAYMENT_VERIFICATION_PENDING)
        self.assertIsNone(self.tender.publication_date)
        self.assertFalse(PaymentHistory.objects.filter(payment=payment).exists())

    def test_payment_rejection_requires_a_reason_and_preserves_pending_state(self):
        payment = TenderPayment.objects.create(
            tender=self.tender,
            organisation=self.profile,
            charge_amount=Decimal('999.00'),
            paid_amount=Decimal('999.00'),
            payment_date='2026-12-09',
            utr_reference='UTR-REJECT-TEST-1',
            payment_screenshot='organisation/payments/test.png',
            status=TenderPayment.Status.VERIFICATION_PENDING,
        )

        response = self.client_for(self.admin).post(
            f'/api/admin/payments/{payment.pk}/action/',
            {'action': 'reject', 'remarks': '   '},
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        payment.refresh_from_db()
        self.assertEqual(payment.status, TenderPayment.Status.VERIFICATION_PENDING)

    def test_payment_queue_supports_status_and_tender_reference_filters(self):
        payment = TenderPayment.objects.create(
            tender=self.tender,
            organisation=self.profile,
            charge_amount=Decimal('999.00'),
            status=TenderPayment.Status.VERIFICATION_PENDING,
        )
        client = self.client_for(self.admin)

        response = client.get('/api/admin/payments/', {
            'status': TenderPayment.Status.VERIFICATION_PENDING,
            'search': self.tender.tender_reference,
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual([row['id'] for row in response.data], [payment.pk])

    def test_payment_queue_without_filter_includes_pending_and_completed_records(self):
        completed_tender = Tender.objects.create(
            organisation=self.profile,
            created_by=self.organisation_owner,
            tender_reference='NLETA/TEST/PAYMENT-COMPLETE-001',
            tender_title='Completed payment tender',
            work_category='Lift AMC',
            tender_type='Open Tender',
            description='Payment completed.',
            status=Tender.Status.PUBLISHED,
        )
        pending = TenderPayment.objects.create(
            tender=self.tender,
            organisation=self.profile,
            charge_amount=Decimal('999.00'),
            status=TenderPayment.Status.NOT_SUBMITTED,
        )
        completed = TenderPayment.objects.create(
            tender=completed_tender,
            organisation=self.profile,
            charge_amount=Decimal('999.00'),
            approved_charge_amount=Decimal('999.00'),
            status=TenderPayment.Status.APPROVED,
        )

        response = self.client_for(self.admin).get('/api/admin/payments/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual({row['id'] for row in response.data}, {pending.pk, completed.pk})

    @patch('organisation.views.store_organisation_file', return_value='organisation/payments/screenshots/test.png')
    def test_submitted_organisation_payment_appears_in_admin_verification_queue(self, store_file):
        self.add_required_documents()
        self.tender.estimated_value = Decimal('500000.00')
        self.tender.status = Tender.Status.AWAITING_PAYMENT
        self.tender.save(update_fields=['estimated_value', 'status'])
        organisation_client = self.client_for(self.organisation_owner)
        pending_details = organisation_client.get(
            f'/api/organisation/tenders/{self.tender.pk}/payment/',
        )
        self.assertEqual(pending_details.status_code, 200)
        self.assertFalse(pending_details.data['fee_assigned'])
        self.assertIsNone(pending_details.data['charge_amount'])
        payment = TenderPayment.objects.get(tender=self.tender)
        queue = self.client_for(self.admin).get('/api/admin/payments/')
        self.assertEqual(queue.status_code, 200)
        queued_payment = next(row for row in queue.data if row['id'] == payment.pk)
        self.assertFalse(queued_payment['fee_assigned'])
        fee_response = self.client_for(self.admin).patch(
            f'/api/admin/payments/{payment.pk}/fee/',
            {'amount': '999.00'},
            format='json',
        )
        self.assertEqual(fee_response.status_code, 200, fee_response.data)
        self.assertEqual(fee_response.data['charge_amount'], Decimal('999.00'))
        fee_notification_count = OrganisationNotification.objects.filter(
            recipient=self.organisation_owner,
            title='Tender publication fee assigned',
        ).count()
        retry_fee_response = self.client_for(self.admin).patch(
            f'/api/admin/payments/{payment.pk}/fee/',
            {'amount': '999.00'},
            format='json',
        )
        self.assertEqual(retry_fee_response.status_code, 200, retry_fee_response.data)
        self.assertEqual(
            OrganisationNotification.objects.filter(
                recipient=self.organisation_owner,
                title='Tender publication fee assigned',
            ).count(),
            fee_notification_count,
        )

        proof = SimpleUploadedFile('payment-proof.png', b'payment proof', content_type='image/png')
        submission = organisation_client.post(
            f'/api/organisation/tenders/{self.tender.pk}/payment/',
            {
                'payment_method': 'bank_transfer',
                'utr_reference': 'UTR-ADMIN-QUEUE-TEST',
                'payment_date': '2026-12-09',
                'paid_amount': '999.00',
                'payment_screenshot': proof,
            },
            format='multipart',
        )

        self.assertEqual(submission.status_code, 202, submission.data)
        store_file.assert_called_once()
        payment = TenderPayment.objects.get(tender=self.tender)
        response = self.client_for(self.admin).get('/api/admin/payments/', {
            'status': TenderPayment.Status.VERIFICATION_PENDING,
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['id'], payment.pk)
        self.assertEqual(response.data[0]['tender_reference'], self.tender.tender_reference)
        self.assertEqual(response.data[0]['utr_reference'], 'UTR-ADMIN-QUEUE-TEST')
        self.assertEqual(response.data[0]['paid_amount'], '999.00')
        self.assertIn('payment-screenshot', response.data[0]['payment_screenshot_url'])

    @patch('organisation.views.store_organisation_file', return_value='organisation/payments/screenshots/test.png')
    def test_submitted_tender_data_and_reference_survive_payment_approval(self, store_file):
        self.add_required_documents()
        organisation_client = self.client_for(self.organisation_owner)
        payload = {
            'tender_title': 'Complete Lift Maintenance Tender',
            'work_category': 'Lift Annual Maintenance',
            'tender_type': 'Open Tender',
            'description': 'Annual maintenance for passenger lifts.',
            'project_name': 'North Wing Lift Renewal',
            'project_location': 'Gurugram',
            'site_address': 'Building A, Sector 45',
            'department_division': 'Facilities',
            'contact_person': 'Tender Contact',
            'contact_email': 'tender-contact@example.test',
            'contact_number': '9876543210',
            'terms_confirmed': True,
            'scope_category': 'Annual Maintenance Contract (AMC)',
            'detailed_work_description': 'Inspect, maintain and repair all listed lifts.',
            'breakdown_response_requirements': 'Respond to emergencies within two hours.',
            'technical_specifications': 'Comply with applicable lift safety standards.',
            'safety_requirements': 'Follow site safety protocols.',
            'inspection_requirements': 'Provide quarterly inspection records.',
            'minimum_experience': 'Five years of relevant experience.',
            'technical_manpower': 'Two qualified lift technicians.',
            'other_eligibility': 'Hold a valid contractor licence.',
            'required_licences': 'Valid lift contractor licence.',
            'required_certifications': 'Current technician certifications.',
            'required_documents': ['Company registration', 'Technical compliance'],
            'estimated_value': '1250000.00',
            'tender_fee': '2500.00',
            'emd_amount': '60000.00',
            'contract_duration': '24 months',
            'payment_terms': 'Quarterly payments after service acceptance.',
            'commercial_conditions': 'Prices must include applicable taxes.',
            'publication_date': '2026-12-10T09:00:00Z',
            'document_download_start': '2026-12-10T09:00:00Z',
            'document_download_end': '2026-12-20T17:00:00Z',
            'pre_bid_meeting': '2026-12-11T10:00:00Z',
            'clarification_deadline': '2026-12-15T17:00:00Z',
            'bid_submission_start': '2026-12-10T09:00:00Z',
            'bid_submission_deadline': '2026-12-20T17:00:00Z',
            'technical_bid_opening': '2026-12-21T10:00:00Z',
            'financial_bid_opening': '2026-12-22T10:00:00Z',
            'general_terms': 'Standard tender terms apply.',
            'special_conditions': 'Work must be coordinated with building management.',
            'contract_conditions': 'Maintain all service logs during the contract.',
            'equipment': [{
                'equipment_type': 'Passenger Lift',
                'quantity': 2,
                'manufacturer': 'Test Lifts',
                'model': 'P-200',
                'rated_capacity': '8 persons / 544 kg',
                'floors_stops': '12 floors',
                'installation_year': 2020,
                'existing_condition': 'Operational',
            }],
        }
        created = organisation_client.post('/api/organisation/tenders/', payload, format='json')
        self.assertEqual(created.status_code, 201, created.data)
        tender = Tender.objects.get(pk=created.data['id'])
        expected_reference = f'TR{timezone.localdate():%d%m%Y}01'
        self.assertEqual(tender.tender_reference, expected_reference)
        for field in (
            'tender_title', 'work_category', 'tender_type', 'description',
            'project_name', 'project_location', 'site_address', 'department_division',
            'contact_person', 'contact_email', 'contact_number', 'terms_confirmed',
            'scope_category', 'detailed_work_description', 'breakdown_response_requirements',
            'technical_specifications', 'safety_requirements', 'inspection_requirements',
            'minimum_experience', 'technical_manpower', 'other_eligibility',
            'required_licences', 'required_certifications', 'required_documents',
            'contract_duration', 'payment_terms', 'commercial_conditions',
            'general_terms', 'special_conditions', 'contract_conditions',
        ):
            self.assertEqual(getattr(tender, field), payload[field], field)
        for field in ('estimated_value', 'tender_fee', 'emd_amount'):
            self.assertEqual(getattr(tender, field), Decimal(payload[field]), field)
        self.assertEqual(tender.document_download_start.isoformat(), '2026-12-10T09:00:00+00:00')
        self.assertEqual(tender.document_download_end.isoformat(), '2026-12-20T17:00:00+00:00')
        self.assertEqual(tender.pre_bid_meeting.isoformat(), '2026-12-11T10:00:00+00:00')
        self.assertEqual(tender.clarification_deadline.isoformat(), '2026-12-15T17:00:00+00:00')
        self.assertEqual(tender.bid_submission_start.isoformat(), '2026-12-10T09:00:00+00:00')
        self.assertEqual(tender.bid_submission_deadline.isoformat(), '2026-12-20T17:00:00+00:00')
        self.assertEqual(tender.technical_bid_opening.isoformat(), '2026-12-21T10:00:00+00:00')
        self.assertEqual(tender.financial_bid_opening.isoformat(), '2026-12-22T10:00:00+00:00')
        equipment = TenderEquipment.objects.get(tender=tender)
        self.assertEqual(equipment.equipment_type, 'Passenger Lift')
        self.assertEqual(equipment.quantity, 2)
        self.assertEqual(equipment.model, 'P-200')

        submitted = organisation_client.post(f'/api/organisation/tenders/{tender.pk}/submit/', {}, format='json')
        self.assertEqual(submitted.status_code, 200, submitted.data)
        payment = TenderPayment.objects.get(tender=tender)
        self.assertEqual(payment.organisation, self.profile)
        self.assertEqual(payment.charge_amount, Decimal('0.00'))
        payment_details = organisation_client.get(f'/api/organisation/tenders/{tender.pk}/payment/')
        self.assertEqual(payment_details.data['tender_reference'], expected_reference)
        self.assertIsNone(payment_details.data['charge_amount'])
        self.assertFalse(payment_details.data['fee_assigned'])
        admin_client = self.client_for(self.admin)
        fee_response = self.client_for(self.admin).patch(
            f'/api/admin/payments/{payment.pk}/fee/',
            {'amount': '3000.00'},
            format='json',
        )
        self.assertEqual(fee_response.status_code, 200, fee_response.data)
        self.assertEqual(fee_response.data['charge_amount'], Decimal('3000.00'))
        payment_details = organisation_client.get(f'/api/organisation/tenders/{tender.pk}/payment/')
        self.assertEqual(payment_details.data['charge_amount'], '3000.00')
        self.assertTrue(payment_details.data['fee_assigned'])

        proof = SimpleUploadedFile('payment-proof.png', b'payment proof', content_type='image/png')
        proof_response = organisation_client.post(
            f'/api/organisation/tenders/{tender.pk}/payment/',
            {
                'utr_reference': 'UTR-COMPLETE-FLOW-1',
                'payment_method': 'bank_transfer',
                'payment_date': '2026-12-09',
                'paid_amount': '3000.00',
                'payment_screenshot': proof,
            },
            format='multipart',
        )
        self.assertEqual(proof_response.status_code, 202, proof_response.data)
        store_file.assert_called_once()

        publication_started_at = timezone.now()
        admin_response = self.client_for(self.admin).post(
            f'/api/admin/payments/{payment.pk}/action/',
            {'action': 'approve', 'remarks': 'Complete flow payment approved.'},
            format='json',
        )
        self.assertEqual(admin_response.status_code, 200, admin_response.data)
        tender.refresh_from_db()
        payment.refresh_from_db()
        self.assertEqual(tender.status, Tender.Status.PUBLISHED)
        self.assertEqual(tender.tender_reference, expected_reference)
        self.assertEqual(tender.tender_title, payload['tender_title'])
        self.assertEqual(tender.required_documents, payload['required_documents'])
        self.assertEqual(tender.contact_email, payload['contact_email'])
        self.assertEqual(tender.detailed_work_description, payload['detailed_work_description'])
        self.assertEqual(tender.technical_specifications, payload['technical_specifications'])
        self.assertEqual(tender.general_terms, payload['general_terms'])
        self.assertEqual(tender.payment_terms, payload['payment_terms'])
        self.assertEqual(tender.contract_conditions, payload['contract_conditions'])
        self.assertEqual(tender.document_download_start.isoformat(), '2026-12-10T09:00:00+00:00')
        self.assertEqual(tender.bid_submission_deadline.isoformat(), '2026-12-20T17:00:00+00:00')
        self.assertEqual(payment.status, TenderPayment.Status.APPROVED)
        self.assertEqual(payment.approved_charge_amount, Decimal('3000.00'))
        self.assertEqual(payment.charge_amount, Decimal('3000.00'))
        self.assertEqual(payment.paid_amount, Decimal('3000.00'))
        self.assertIsNotNone(tender.publication_date)
        self.assertGreaterEqual(tender.publication_date, publication_started_at)
        self.assertLessEqual(tender.publication_date, timezone.now())
        self.assertEqual(TenderEquipment.objects.get(tender=tender).model, 'P-200')
        self.assertEqual(
            organisation_client.get('/api/organisation/tenders/').data[0]['tender_reference'],
            expected_reference,
        )
        self.assertEqual(
            organisation_client.get(f'/api/organisation/tenders/{tender.pk}/payment/').status_code,
            200,
        )

    def test_payment_settings_do_not_change_manual_organisation_fees(self):
        approved_tender = Tender.objects.create(
            organisation=self.profile,
            created_by=self.organisation_owner,
            tender_reference='NLETA/TEST/PAID-001',
            tender_title='Previously paid tender',
            work_category='Lift AMC',
            tender_type='Open Tender',
            description='Previously approved payment.',
            status=Tender.Status.PUBLISHED,
        )
        approved_payment = TenderPayment.objects.create(
            tender=approved_tender,
            organisation=self.profile,
            charge_amount=Decimal('999.00'),
            paid_amount=Decimal('999.00'),
            approved_charge_amount=Decimal('999.00'),
            status=TenderPayment.Status.APPROVED,
        )
        pending_payment = TenderPayment.objects.create(
            tender=self.tender,
            organisation=self.profile,
            charge_amount=Decimal('999.00'),
            paid_amount=Decimal('999.00'),
            status=TenderPayment.Status.VERIFICATION_PENDING,
        )
        unpaid_tender = Tender.objects.create(
            organisation=self.profile,
            created_by=self.organisation_owner,
            tender_reference='NLETA/TEST/UNPAID-001',
            tender_title='Unpaid tender',
            work_category='Lift AMC',
            tender_type='Open Tender',
            description='Payment not yet submitted.',
            estimated_value=Decimal('500000.00'),
            status=Tender.Status.AWAITING_PAYMENT,
        )
        unpaid_payment = TenderPayment.objects.create(
            tender=unpaid_tender,
            organisation=self.profile,
            charge_amount=Decimal('999.00'),
            status=TenderPayment.Status.NOT_SUBMITTED,
        )
        approval_request = ApprovalRequest.objects.create(
            request_type=ApprovalRequest.RequestType.TENDER_PAYMENT,
            submitted_by=self.organisation_owner,
            subject_user=self.organisation_owner,
            reference_id=self.tender.tender_reference,
        )

        response = self.client_for(self.admin).patch(
            '/api/admin/tender-payment-settings/',
            {
                'enabled_methods': ['neft', 'bank_transfer'],
            },
            format='json',
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertNotIn('base_charge', response.data)
        approved_payment.refresh_from_db()
        pending_payment.refresh_from_db()
        unpaid_payment.refresh_from_db()
        self.tender.refresh_from_db()
        self.assertEqual(approved_payment.charge_amount, Decimal('999.00'))
        self.assertEqual(approved_payment.approved_charge_amount, Decimal('999.00'))
        self.assertEqual(pending_payment.charge_amount, Decimal('999.00'))
        self.assertEqual(pending_payment.status, TenderPayment.Status.VERIFICATION_PENDING)
        self.assertEqual(self.tender.status, Tender.Status.PAYMENT_VERIFICATION_PENDING)
        self.assertIsNone(unpaid_payment.fee_override_amount)
        self.assertFalse(PaymentHistory.objects.filter(payment=unpaid_payment).exists())
        unpaid_details = self.client_for(self.organisation_owner).get(
            f'/api/organisation/tenders/{unpaid_tender.pk}/payment/',
        )
        self.assertEqual(unpaid_details.status_code, 200)
        self.assertTrue(unpaid_details.data['fee_assigned'])
        self.assertEqual(unpaid_details.data['charge_amount'], '999.00')
        unpaid_payment.refresh_from_db()
        self.assertEqual(unpaid_payment.charge_amount, Decimal('999.00'))
        approval_request.refresh_from_db()
        self.assertEqual(approval_request.status, ApprovalRequest.Status.PENDING)

    def test_admin_sets_investor_fee_schedule_and_individual_organisation_publication_fee(self):
        self.tender.estimated_value = Decimal('500000.00')
        self.tender.status = Tender.Status.AWAITING_PAYMENT
        self.tender.save(update_fields=['estimated_value', 'status'])
        payment = TenderPayment.objects.create(
            tender=self.tender,
            organisation=self.profile,
            charge_amount=Decimal('0.00'),
            status=TenderPayment.Status.NOT_SUBMITTED,
        )
        admin_client = self.client_for(self.admin)
        fees = ['2100.00', '3100.00', '4100.00', '5100.00', '6100.00', '7100.00', '10100.00']

        updated = admin_client.patch(
            '/api/admin/investor-registration-fee-schedule/',
            {'fees': fees},
            format='json',
        )
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual([band['fee_amount'] for band in updated.data['bands']], fees)

        individual_fee = admin_client.patch(
            f'/api/admin/payments/{payment.pk}/fee/',
            {'amount': '1499.00'},
            format='json',
        )
        self.assertEqual(individual_fee.status_code, 200, individual_fee.data)
        self.assertEqual(individual_fee.data['charge_amount'], Decimal('1499.00'))

        details = self.client_for(self.organisation_owner).get(
            f'/api/organisation/tenders/{self.tender.pk}/payment/',
        )
        self.assertEqual(details.status_code, 200)
        self.assertTrue(details.data['fee_assigned'])
        self.assertEqual(details.data['charge_amount'], '1499.00')
        payment.refresh_from_db()
        self.assertEqual(payment.fee_override_amount, Decimal('1499.00'))

        self.tender.status = Tender.Status.PUBLISHED
        self.tender.bid_submission_start = timezone.now() + timedelta(days=2)
        self.tender.save(update_fields=['status', 'bid_submission_start'])
        investor_registration = self.client_for(self.investor).post(
            f'/api/investor/tenders/{self.tender.pk}/register/',
            {},
            format='json',
        )
        self.assertEqual(investor_registration.status_code, 201, investor_registration.data)
        self.assertEqual(investor_registration.data['fee_amount'], '2100.00')

    def test_admin_cannot_change_tender_fee_after_payment_proof_submission(self):
        payment = TenderPayment.objects.create(
            tender=self.tender,
            organisation=self.profile,
            charge_amount=Decimal('999.00'),
            paid_amount=Decimal('999.00'),
            utr_reference='UTR-FEE-LOCKED-TEST',
            payment_date='2026-12-09',
            payment_screenshot='organisation/payments/fee-locked.png',
            status=TenderPayment.Status.VERIFICATION_PENDING,
            submitted_at=timezone.now(),
        )

        response = self.client_for(self.admin).patch(
            f'/api/admin/payments/{payment.pk}/fee/',
            {'amount': '1499.00'},
            format='json',
        )

        self.assertEqual(response.status_code, 409)
        payment.refresh_from_db()
        self.assertEqual(payment.charge_amount, Decimal('999.00'))
        self.assertIsNone(payment.fee_override_amount)

    def test_saved_payment_instructions_are_returned_to_organisation(self):
        self.tender.estimated_value = Decimal('500000.00')
        self.tender.save(update_fields=['estimated_value'])
        TenderPayment.objects.create(
            tender=self.tender,
            organisation=self.profile,
            charge_amount=Decimal('999.00'),
            status=TenderPayment.Status.NOT_SUBMITTED,
        )
        configuration = TenderPaymentConfiguration.objects.get(pk=1)
        configuration.upi_qr_storage_path = 'admin/tender-payment/upi-qr/test.png'
        configuration.save(update_fields=['upi_qr_storage_path'])
        signed_qr_url = 'https://storage.example.test/signed-qr'

        with (
            patch('admin_panel.serializers.create_supabase_signed_url', return_value=signed_qr_url),
            patch('organisation.views.create_supabase_signed_url', return_value=signed_qr_url),
        ):
            saved = self.client_for(self.admin).patch(
                '/api/admin/tender-payment-settings/',
                {
                    'enabled_methods': ['upi', 'neft', 'bank_transfer'],
                    'upi_id': 'payments@example.test',
                    'bank_name': 'Test Bank',
                    'bank_branch': 'Main Branch',
                    'bank_account_number': '1234567890',
                    'bank_ifsc': 'TEST0001234',
                    'bank_micr': '123456789',
                },
                format='json',
            )
            payment_details = self.client_for(self.organisation_owner).get(
                f'/api/organisation/tenders/{self.tender.pk}/payment/',
            )

        self.assertEqual(saved.status_code, 200, saved.data)
        self.assertEqual(payment_details.status_code, 200, payment_details.data)
        self.assertEqual(payment_details.data['charge_amount'], '999.00')
        self.assertEqual(
            payment_details.data['payment_configuration']['enabled_methods'],
            ['upi', 'neft', 'bank_transfer'],
        )
        self.assertEqual(
            payment_details.data['payment_configuration']['upi_qr_url'],
            signed_qr_url,
        )
        self.assertEqual(
            payment_details.data['payment_configuration']['bank_account_number'],
            '1234567890',
        )

    def test_upi_instructions_are_optional_but_bank_details_are_required(self):
        configuration = TenderPaymentConfiguration.objects.get(pk=1)
        configuration.upi_qr_storage_path = ''
        configuration.upi_id = ''
        configuration.save(update_fields=['upi_qr_storage_path', 'upi_id'])

        upi_response = self.client_for(self.admin).patch(
            '/api/admin/tender-payment-settings/',
            {
                'enabled_methods': ['upi'],
                'upi_id': '',
            },
            format='json',
        )

        self.assertEqual(upi_response.status_code, 200, upi_response.data)
        self.assertEqual(upi_response.data['enabled_methods'], ['upi'])
        self.assertEqual(upi_response.data['upi_id'], '')

        bank_response = self.client_for(self.admin).patch(
            '/api/admin/tender-payment-settings/',
            {
                'enabled_methods': ['neft', 'bank_transfer'],
                'bank_name': '',
                'bank_account_number': '',
                'bank_ifsc': '',
            },
            format='json',
        )

        self.assertEqual(bank_response.status_code, 400, bank_response.data)
        self.assertIn('bank_name', bank_response.data)
        self.assertIn('bank_account_number', bank_response.data)
        self.assertIn('bank_ifsc', bank_response.data)

    def test_organisation_receives_upi_even_without_optional_instructions(self):
        TenderPayment.objects.create(
            tender=self.tender,
            organisation=self.profile,
            charge_amount=Decimal('999.00'),
            status=TenderPayment.Status.NOT_SUBMITTED,
        )
        configuration = TenderPaymentConfiguration.objects.get(pk=1)
        configuration.enabled_methods = ['upi', 'neft', 'bank_transfer']
        configuration.upi_id = ''
        configuration.upi_qr_storage_path = ''
        configuration.bank_name = ''
        configuration.bank_account_number = ''
        configuration.bank_ifsc = ''
        configuration.save()

        response = self.client_for(self.organisation_owner).get(
            f'/api/organisation/tenders/{self.tender.pk}/payment/',
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['payment_configuration']['enabled_methods'], ['upi'])
        self.assertEqual(response.data['payment_configuration']['upi_id'], '')
        self.assertEqual(response.data['payment_configuration']['upi_qr_url'], '')

    def test_upi_qr_can_be_removed_when_upi_id_is_not_configured(self):
        configuration = TenderPaymentConfiguration.objects.get(pk=1)
        configuration.enabled_methods = ['upi']
        configuration.upi_id = ''
        configuration.upi_qr_storage_path = 'admin/tender-payment/upi-qr/saved.png'
        configuration.save()

        response = self.client_for(self.admin).delete(
            '/api/admin/tender-payment-settings/upi-qr/',
        )

        self.assertEqual(response.status_code, 200, response.data)
        configuration.refresh_from_db()
        self.assertEqual(configuration.upi_qr_storage_path, '')

    def test_admin_qr_upload_uses_private_supabase_storage(self):
        qr_file = SimpleUploadedFile(
            'payment-qr.png',
            b'\x89PNG\r\n\x1a\n' + (b'\x00' * 8),
            content_type='image/png',
        )
        with (
            patch(
                'admin_panel.views.upload_supabase_private_file',
                return_value='admin/tender-payment/upi-qr/20261209/qr.png',
            ) as upload_file,
            patch(
                'admin_panel.serializers.create_supabase_signed_url',
                return_value='https://storage.example.test/signed-qr',
            ),
        ):
            response = self.client_for(self.admin).post(
                '/api/admin/tender-payment-settings/upi-qr/',
                {'qr': qr_file},
                format='multipart',
            )

        self.assertEqual(response.status_code, 200, response.data)
        upload_file.assert_called_once()
        configuration = TenderPaymentConfiguration.objects.get(pk=1)
        self.assertEqual(
            configuration.upi_qr_storage_path,
            'admin/tender-payment/upi-qr/20261209/qr.png',
        )
        self.assertEqual(response.data['upi_qr_url'], 'https://storage.example.test/signed-qr')

    @override_settings(
        SUPABASE_URL='https://storage.example.test',
        SUPABASE_SERVICE_ROLE_KEY='test-service-key',
        SUPABASE_STORAGE_BUCKET='private',
    )
    def test_admin_can_open_private_payment_screenshot(self):
        payment = TenderPayment.objects.create(
            tender=self.tender,
            organisation=self.profile,
            charge_amount='999.00',
            paid_amount='999.00',
            payment_date='2026-12-09',
            utr_reference='UTR-ADMIN-PREVIEW',
            payment_screenshot='organisation/payments/test.png',
            status=TenderPayment.Status.VERIFICATION_PENDING,
        )
        client = self.client_for(self.admin)
        payments = client.get('/api/admin/payments/')
        self.assertEqual(payments.status_code, 200)
        self.assertIn('payment-screenshot', payments.data[0]['payment_screenshot_url'])
        with patch('organisation.views.create_supabase_signed_url', return_value='https://storage.example.test/signed-file'):
            response = client.get(
                f'/api/organisation/private-files/payment-screenshot/{payment.pk}/payment_screenshot/?inline=1',
            )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], 'https://storage.example.test/signed-file')

    def test_duplicate_admin_payment_approval_is_prevented(self):
        payment = TenderPayment.objects.create(
            tender=self.tender,
            organisation=self.profile,
            charge_amount='999.00',
            paid_amount='999.00',
            utr_reference='UTR-ADMIN-DUPLICATE',
            status=TenderPayment.Status.APPROVED,
        )
        client = self.client_for(self.admin)
        response = client.post(
            f'/api/admin/payments/{payment.pk}/action/',
            {'action': 'approve', 'remarks': 'Attempt duplicate.'},
            format='json',
        )
        self.assertEqual(response.status_code, 409)

    def test_publication_requires_payment_approval(self):
        self.tender.status = Tender.Status.AWAITING_PUBLICATION_APPROVAL
        self.tender.save(update_fields=['status'])
        client = self.client_for(self.admin)
        response = client.post(
            f'/api/admin/tenders/{self.tender.pk}/publication-action/',
            {'action': 'publish', 'remarks': ''},
            format='json',
        )
        self.assertEqual(response.status_code, 409)

    def test_publishing_tender_creates_its_initial_document_version(self):
        self.tender.status = Tender.Status.AWAITING_PUBLICATION_APPROVAL
        self.tender.save(update_fields=['status'])
        TenderPayment.objects.create(
            tender=self.tender,
            organisation=self.profile,
            charge_amount=Decimal('1200.00'),
            status=TenderPayment.Status.APPROVED,
        )

        response = self.client_for(self.admin).post(
            f'/api/admin/tenders/{self.tender.pk}/publication-action/',
            {'action': 'publish'},
            format='json',
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['status'], Tender.Status.PUBLISHED)
        published_boq = TenderBOQ.objects.get(tender=self.tender)
        self.assertTrue(bytes(published_boq.generated_workbook).startswith(b'PK'))
        self.create_document_version.assert_called_once_with(
            self.tender,
            TenderDocumentVersion.Source.PUBLICATION,
            actor=self.admin,
        )

    def test_admin_actions_create_audit_records(self):
        client = self.client_for(self.admin)
        blocked = client.post(
            f'/api/admin/organisations/{self.profile.pk}/action/',
            {'action': 'verify', 'reason': ''},
            format='json',
        )
        self.assertEqual(blocked.status_code, 409)

        self.add_required_documents()
        response = client.post(
            f'/api/admin/organisations/{self.profile.pk}/action/',
            {'action': 'verify', 'reason': ''},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(AdminAuditLog.objects.filter(
            admin_user=self.admin,
            action='organisation_verify',
        ).exists())

    def test_admin_can_reject_and_verify_documents_with_reason_and_audit(self):
        documents = self.add_required_documents(
            verification_status=OrganisationDocument.VerificationStatus.VERIFICATION_PENDING,
        )
        client = self.client_for(self.admin)
        document = documents[0]
        verified = client.post(
            f'/api/admin/organisations/{self.profile.pk}/documents/{document.pk}/action/',
            {'action': 'verify', 'reason': ''},
            format='json',
        )
        self.assertEqual(verified.status_code, 200)
        document.refresh_from_db()
        self.assertEqual(document.verification_status, OrganisationDocument.VerificationStatus.VERIFIED)

        rejected_document = documents[1]
        rejected = client.post(
            f'/api/admin/organisations/{self.profile.pk}/documents/{rejected_document.pk}/action/',
            {'action': 'reject', 'reason': 'Upload a clearer, signed certificate.'},
            format='json',
        )
        self.assertEqual(rejected.status_code, 200)
        rejected_document.refresh_from_db()
        self.assertEqual(rejected_document.verification_status, OrganisationDocument.VerificationStatus.REJECTED)
        self.assertEqual(rejected_document.rejection_reason, 'Upload a clearer, signed certificate.')
        self.assertTrue(AdminAuditLog.objects.filter(action='organisation_document_reject').exists())
        self.assertTrue(AdminAuditLog.objects.filter(action='organisation_document_verify').exists())

    def test_admin_can_update_investor_support_ticket_status(self):
        ticket = InvestorSupportTicket.objects.create(
            investor=self.investor,
            category='Technical issue',
            subject='Cannot preview BOQ',
            description='Need assistance checking file format.',
        )
        client = self.client_for(self.admin)
        missing_remarks = client.post(
            f'/api/admin/investor-support/{ticket.pk}/action/',
            {'status': 'resolved', 'remarks': ''},
            format='json',
        )
        self.assertEqual(missing_remarks.status_code, 400)

        resolved = client.post(
            f'/api/admin/investor-support/{ticket.pk}/action/',
            {'status': 'resolved', 'remarks': 'Guided investor on .xlsx format.'},
            format='json',
        )
        self.assertEqual(resolved.status_code, 200)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, InvestorSupportTicket.Status.RESOLVED)
        self.assertTrue(AdminAuditLog.objects.filter(action='investor_complaint_resolved').exists())
