from django.conf import settings
from django.db import models
from django.utils import timezone

from organisation.models import Tender, Bid


REQUIRED_PROFILE_FIELDS = (
    ('legal_company_name', 'Legal Company Name'),
    ('business_type', 'Business Type'),
    ('registration_number', 'Registration Number'),
    ('pan_number', 'PAN'),
    ('registered_address', 'Registered Address'),
    ('state', 'State'),
    ('district', 'District'),
    ('city', 'City'),
    ('pin_code', 'PIN Code'),
    ('authorised_representative', 'Authorised Representative'),
    ('designation', 'Designation'),
)


class InvestorCompanyProfile(models.Model):
    class VerificationStatus(models.TextChoices):
        NOT_SUBMITTED = 'not_submitted', 'Not Submitted'
        PENDING = 'pending', 'Pending'
        UNDER_REVIEW = 'under_review', 'Under Review'
        VERIFIED = 'verified', 'Verified'
        REJECTED = 'rejected', 'Rejected'
        RESUBMISSION_REQUIRED = 'resubmission_required', 'Resubmission Required'

    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='investor_profile')
    legal_company_name = models.CharField(max_length=250)
    business_type = models.CharField(max_length=150, blank=True)
    registration_number = models.CharField(max_length=100, blank=True)
    registered_address = models.TextField(blank=True)
    office_address = models.TextField(blank=True)
    state = models.CharField(max_length=100, blank=True)
    district = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100, blank=True)
    pin_code = models.CharField(max_length=12, blank=True)
    company_email = models.EmailField(blank=True)
    contact_number = models.CharField(max_length=25, blank=True)
    authorised_representative = models.CharField(max_length=150, blank=True)
    designation = models.CharField(max_length=150, blank=True)
    gst_number = models.CharField(max_length=30, blank=True)
    pan_number = models.CharField(max_length=20, blank=True)
    business_categories = models.JSONField(default=list, blank=True)
    service_locations = models.JSONField(default=list, blank=True)
    technical_capabilities = models.TextField(blank=True)
    previous_experience = models.TextField(blank=True)
    relevant_certifications = models.TextField(blank=True)
    profile_image = models.FileField(upload_to='investor/profile-images/', blank=True)
    verification_status = models.CharField(
        max_length=30,
        choices=VerificationStatus.choices,
        default=VerificationStatus.NOT_SUBMITTED,
    )
    verification_remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    def missing_company_information(self):
        return [
            {'field': field_name, 'label': label}
            for field_name, label in REQUIRED_PROFILE_FIELDS
            if not str(getattr(self, field_name, '') or '').strip()
        ]

    def required_documents_status(self):
        configured_types = getattr(
            settings,
            'INVESTOR_REQUIRED_DOCUMENT_TYPES',
            ('company_registration', 'pan', 'authorised_representative_proof'),
        )
        required_types: list[str] = [
            document_type
            for document_type in configured_types
            if document_type not in {'gst', 'gst_exemption_declaration'}
        ]
        gst_document_type = 'gst' if self.gst_number.strip() else 'gst_exemption_declaration'
        if gst_document_type not in required_types:
            required_types.append(gst_document_type)

        labels: dict[str, str] = {
            document_type.value: str(document_type.label)
            for document_type in InvestorDocument.DocumentType
        }
        documents: dict[str, InvestorDocument] = {}
        for document in InvestorDocument.objects.filter(
            profile=self,
            is_current=True,
        ).order_by('uploaded_at', 'pk'):
            documents[document.document_type] = document

        requirements = []
        for document_type in required_types:
            title = labels.get(document_type)
            if title is None:
                raise ValueError(f'Unknown configured Investor document type: {document_type}')
            document = documents.get(document_type)
            document_with_file = document if document is not None and document.file else None
            verification_status = document_with_file.status if document_with_file else 'not_uploaded'
            rejection_reason = ''
            if document_with_file and verification_status in {
                InvestorDocument.Status.REJECTED,
                InvestorDocument.Status.RESUBMISSION_REQUIRED,
            }:
                rejection_reason = document_with_file.remarks
            requirements.append({
                'document_type': document_type,
                'title': title,
                'status': verification_status,
                'is_complete': bool(
                    document_with_file
                    and verification_status in {
                        InvestorDocument.Status.PENDING,
                        InvestorDocument.Status.UNDER_REVIEW,
                        InvestorDocument.Status.VERIFIED,
                    }
                ),
                'is_verified': bool(
                    document_with_file
                    and verification_status == InvestorDocument.Status.VERIFIED
                ),
                'document_id': document_with_file.pk if document_with_file else None,
                'file_name': document_with_file.original_filename if document_with_file else '',
                'rejection_reason': rejection_reason,
            })
        return requirements

    def missing_documents(self):
        return [
            item for item in self.required_documents_status()
            if item['status'] in {
                'not_uploaded',
                InvestorDocument.Status.REJECTED,
                InvestorDocument.Status.RESUBMISSION_REQUIRED,
            }
        ]

    def missing_document_uploads(self):
        return [
            item for item in self.required_documents_status()
            if not item['document_id']
        ]

    def pending_documents(self):
        return [
            item for item in self.required_documents_status()
            if item['status'] in {
                InvestorDocument.Status.PENDING,
                InvestorDocument.Status.UNDER_REVIEW,
            }
        ]

    def rejected_documents(self):
        return [
            item for item in self.required_documents_status()
            if item['status'] in {
                InvestorDocument.Status.REJECTED,
                InvestorDocument.Status.RESUBMISSION_REQUIRED,
            }
        ]

    def required_documents_verified(self):
        requirements = self.required_documents_status()
        return bool(requirements) and all(item['is_verified'] for item in requirements)

    def profile_details_complete(self):
        return not self.missing_company_information()

    def completion_percentage(self):
        required_fields = len(REQUIRED_PROFILE_FIELDS)
        completed_fields = required_fields - len(self.missing_company_information())
        requirements = self.required_documents_status()
        completed_documents = sum(item['is_complete'] for item in requirements)
        total_requirements = required_fields + len(requirements)
        return round((completed_fields + completed_documents) * 100 / total_requirements)


class InvestorDocument(models.Model):
    class DocumentType(models.TextChoices):
        COMPANY_REGISTRATION = 'company_registration', 'Company Registration'
        PAN = 'pan', 'PAN'
        GST = 'gst', 'GSTIN'
        GST_EXEMPTION_DECLARATION = 'gst_exemption_declaration', 'GSTIN Not Applicable Declaration'
        EXPERIENCE_CERTIFICATE = 'experience_certificate', 'Experience Certificate'
        TECHNICAL_CERTIFICATE = 'technical_certificate', 'Technical Certificate'
        AUTHORISED_REPRESENTATIVE_PROOF = (
            'authorised_representative_proof',
            'Authorised Representative Proof',
        )

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        UNDER_REVIEW = 'under_review', 'Under Review'
        VERIFIED = 'verified', 'Verified'
        REJECTED = 'rejected', 'Rejected'
        RESUBMISSION_REQUIRED = 'resubmission_required', 'Resubmission Required'

    profile = models.ForeignKey(InvestorCompanyProfile, on_delete=models.CASCADE, related_name='documents')
    document_type = models.CharField(max_length=100, choices=DocumentType.choices)
    title = models.CharField(max_length=200)
    file = models.FileField(upload_to='investor/company-documents/')
    original_filename = models.CharField(max_length=255, blank=True)
    file_type = models.CharField(max_length=32, blank=True)
    file_size = models.PositiveBigIntegerField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.PENDING)
    remarks = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='reviewed_investor_documents',
        null=True,
        blank=True,
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    is_current = models.BooleanField(default=True)
    replaces = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        related_name='replacements',
        null=True,
        blank=True,
    )
    uploaded_at = models.DateTimeField(default=timezone.now)


class InvestorSavedTender(models.Model):
    investor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='saved_tenders')
    tender = models.ForeignKey(Tender, on_delete=models.CASCADE, related_name='saved_by_investors')
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ('investor', 'tender')


class InvestorTenderRegistration(models.Model):
    class PaymentStatus(models.TextChoices):
        NOT_REQUIRED = 'not_required', 'Not Required'
        PAYMENT_PENDING = 'payment_pending', 'Payment Pending'
        SUBMITTED = 'submitted', 'Submitted'
        VERIFICATION_PENDING = 'verification_pending', 'Verification Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'
        RESUBMISSION_REQUIRED = 'resubmission_required', 'Resubmission Required'

    investor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='tender_registrations',
    )
    tender = models.ForeignKey(
        Tender,
        on_delete=models.CASCADE,
        related_name='investor_registrations',
    )
    registered_at = models.DateTimeField(default=timezone.now)
    reminder_notification_sent_at = models.DateTimeField(null=True, blank=True)
    reminder_email_sent_at = models.DateTimeField(null=True, blank=True)
    opening_notification_sent_at = models.DateTimeField(null=True, blank=True)
    opening_email_sent_at = models.DateTimeField(null=True, blank=True)
    payment_status = models.CharField(
        max_length=30,
        choices=PaymentStatus.choices,
        default=PaymentStatus.PAYMENT_PENDING,
    )
    fee_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    payment_method = models.CharField(max_length=30, blank=True)
    utr_reference = models.CharField(max_length=100, blank=True)
    payment_date = models.DateField(null=True, blank=True)
    paid_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    payment_screenshot = models.FileField(
        upload_to='investor/registration-payments/screenshots/',
        blank=True,
    )
    receipt = models.FileField(
        upload_to='investor/registration-payments/receipts/',
        blank=True,
    )
    payment_remarks = models.TextField(blank=True)
    payment_submitted_at = models.DateTimeField(null=True, blank=True)
    payment_updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['investor', 'tender'],
                name='unique_investor_tender_registration',
            ),
        ]


class InvestorApplicationDraft(models.Model):
    investor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='application_drafts',
    )
    tender = models.ForeignKey(
        Tender,
        on_delete=models.CASCADE,
        related_name='investor_application_drafts',
    )
    data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['investor', 'tender'],
                name='unique_investor_tender_application_draft',
            ),
        ]


class InvestorFinancialBidDraft(models.Model):
    bid = models.OneToOneField(
        Bid,
        on_delete=models.CASCADE,
        related_name='investor_financial_draft',
    )
    data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)


class InvestorApplicationDraftDocument(models.Model):
    draft = models.ForeignKey(
        InvestorApplicationDraft,
        on_delete=models.CASCADE,
        related_name='documents',
    )
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=100)
    original_filename = models.CharField(max_length=255, blank=True)
    file = models.FileField(upload_to='investor/application-drafts/')
    uploaded_at = models.DateTimeField(default=timezone.now)
    is_additional = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['draft', 'category'],
                condition=models.Q(is_additional=False),
                name='unique_application_draft_document_category',
            ),
        ]


class ApplicationAcknowledgement(models.Model):
    bid = models.OneToOneField(Bid, on_delete=models.CASCADE, related_name='investor_acknowledgement')
    acknowledgement_number = models.CharField(max_length=80, unique=True)
    technical_submitted_at = models.DateTimeField(null=True, blank=True)
    financial_submitted_at = models.DateTimeField(null=True, blank=True)
    final_submitted_at = models.DateTimeField(null=True, blank=True)
    technical_receipt = models.CharField(max_length=80, blank=True)
    financial_receipt = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(default=timezone.now)


class BidSubmissionVersion(models.Model):
    bid = models.ForeignKey(Bid, on_delete=models.CASCADE, related_name='submission_versions')
    cover = models.CharField(max_length=20)
    version_number = models.PositiveIntegerField(default=1)
    snapshot = models.JSONField(default=dict, blank=True)
    submitted_at = models.DateTimeField(default=timezone.now)


class InvestorSupportTicket(models.Model):
    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        ASSIGNED = 'assigned', 'Assigned'
        UNDER_REVIEW = 'under_review', 'Under Review'
        RESOLVED = 'resolved', 'Resolved'
        CLOSED = 'closed', 'Closed'

    investor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='investor_support_tickets')
    category = models.CharField(max_length=100)
    subject = models.CharField(max_length=250)
    description = models.TextField()
    attachment = models.FileField(upload_to='investor/support/', blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
