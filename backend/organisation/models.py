from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone


class OrganisationProfile(models.Model):
    class OrganisationType(models.TextChoices):
        RWA = 'rwa', 'RWA / Housing Society'
        GOVERNMENT = 'government', 'Government Department'
        EDUCATIONAL = 'educational', 'Educational Institution'
        COMMERCIAL = 'commercial', 'Commercial / Private Organisation'
        OTHER = 'other', 'Other Eligible Institution'

    class VerificationStatus(models.TextChoices):
        PENDING = 'pending', 'Verification Pending'
        VERIFIED = 'verified', 'Verified'
        REJECTED = 'rejected', 'Rejected'

    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='organisation_profile')
    organisation_name = models.CharField(max_length=250)
    organisation_type = models.CharField(max_length=20, choices=OrganisationType.choices)
    registration_number = models.CharField(max_length=100, blank=True)
    pan = models.CharField(max_length=20, blank=True)
    gstin = models.CharField(max_length=20, blank=True)
    registered_address = models.TextField(blank=True)
    state = models.CharField(max_length=100, blank=True)
    district = models.CharField(max_length=100, blank=True)
    pin_code = models.CharField(max_length=12, blank=True)
    authorised_representative = models.CharField(max_length=150, blank=True)
    designation = models.CharField(max_length=150, blank=True)
    official_email = models.EmailField(blank=True)
    mobile_number = models.CharField(max_length=25, blank=True)
    logo = models.FileField(upload_to='organisation/logos/', blank=True)
    verification_status = models.CharField(max_length=20, choices=VerificationStatus.choices, default=VerificationStatus.PENDING)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    def completion_percentage(self):
        return round(
            (self.profile_details_completion_percentage() + self.supporting_documents_completion_percentage()) / 2
        )

    def profile_details_completion_percentage(self):
        fields = [
            self.organisation_name, self.organisation_type, self.registration_number,
            self.pan, self.registered_address, self.state, self.district, self.pin_code,
            self.authorised_representative, self.designation, self.official_email,
            self.mobile_number,
        ]
        gstin_required = self.organisation_type in {self.OrganisationType.GOVERNMENT, self.OrganisationType.COMMERCIAL}
        if gstin_required:
            fields.append(self.gstin)
        completed = sum(bool(value) for value in fields)
        return round(completed * 100 / len(fields))

    def gstin_exemption_allowed(self):
        return self.organisation_type not in {
            self.OrganisationType.GOVERNMENT,
            self.OrganisationType.COMMERCIAL,
        }

    def required_documents_status(self):
        documents = {
            document.document_type: document
            for document in self.documents.filter(document_type__isnull=False)
        }
        requirements = []
        for document_type, title in OrganisationDocument.DocumentType.choices:
            document = documents.get(document_type)
            exemption_valid = bool(
                document
                and document.is_exempt
                and document.exemption_reason.strip()
                and self.gstin_exemption_allowed()
            )
            has_submission = bool(document and (document.file or exemption_valid))
            verification_status = document.verification_status if document else 'missing'
            is_complete = bool(
                has_submission
                and verification_status in {
                    OrganisationDocument.VerificationStatus.VERIFICATION_PENDING,
                    OrganisationDocument.VerificationStatus.VERIFIED,
                }
            )
            requirements.append({
                'document_type': document_type,
                'title': title,
                'status': verification_status if has_submission else 'missing',
                'is_complete': is_complete,
                'document_id': document.pk if document else None,
                'file_name': document.original_filename if document and not document.is_exempt else '',
                'is_exempt': bool(document and document.is_exempt and exemption_valid),
                'exemption_reason': document.exemption_reason if document and exemption_valid else '',
                'rejection_reason': document.rejection_reason if document else '',
            })
        return requirements

    def supporting_documents_completion_percentage(self):
        requirements = self.required_documents_status()
        if not requirements:
            return 0
        completed = sum(requirement['is_complete'] for requirement in requirements)
        return round(completed * 100 / len(requirements))

    def required_documents_complete(self):
        return all(item['is_complete'] for item in self.required_documents_status())

    def required_documents_verified(self):
        requirements = self.required_documents_status()
        return bool(requirements) and all(
            item['is_complete'] and item['status'] == OrganisationDocument.VerificationStatus.VERIFIED
            for item in requirements
        )


class OrganisationDocument(models.Model):
    class DocumentType(models.TextChoices):
        REGISTRATION_CERTIFICATE = 'registration_certificate', 'Registration Certificate'
        PAN_DOCUMENT = 'pan_document', 'PAN Document'
        AUTHORISED_REPRESENTATIVE_LETTER = 'authorised_representative_letter', 'Authorised Representative Letter'
        GSTIN_DOCUMENT = 'gstin_document', 'GSTIN Document'

    class VerificationStatus(models.TextChoices):
        VERIFICATION_PENDING = 'verification_pending', 'Verification Pending'
        VERIFIED = 'verified', 'Verified'
        REJECTED = 'rejected', 'Rejected'

    profile = models.ForeignKey(OrganisationProfile, on_delete=models.CASCADE, related_name='documents')
    title = models.CharField(max_length=200)
    document_type = models.CharField(max_length=50, choices=DocumentType.choices, null=True, blank=True)
    file = models.FileField(upload_to='organisation/documents/', blank=True)
    original_filename = models.CharField(max_length=255, blank=True)
    file_type = models.CharField(max_length=32, blank=True)
    file_size = models.PositiveBigIntegerField(null=True, blank=True)
    verification_status = models.CharField(
        max_length=30,
        choices=VerificationStatus.choices,
        default=VerificationStatus.VERIFICATION_PENDING,
    )
    rejection_reason = models.TextField(blank=True)
    is_exempt = models.BooleanField(default=False)
    exemption_reason = models.TextField(blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='verified_organisation_documents',
        null=True,
        blank=True,
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    uploaded_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['profile', 'document_type'],
                condition=Q(document_type__isnull=False),
                name='unique_typed_organisation_document',
            ),
        ]


class OrganisationDocumentRevision(models.Model):
    document = models.ForeignKey(
        OrganisationDocument,
        on_delete=models.CASCADE,
        related_name='revisions',
    )
    previous_file_path = models.CharField(max_length=500, blank=True)
    previous_filename = models.CharField(max_length=255, blank=True)
    previous_file_type = models.CharField(max_length=32, blank=True)
    previous_file_size = models.PositiveBigIntegerField(null=True, blank=True)
    previous_verification_status = models.CharField(max_length=30)
    previous_rejection_reason = models.TextField(blank=True)
    previous_is_exempt = models.BooleanField(default=False)
    previous_exemption_reason = models.TextField(blank=True)
    replaced_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='organisation_document_revisions',
    )
    replaced_at = models.DateTimeField(default=timezone.now)


class Tender(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        AWAITING_PAYMENT = 'awaiting_payment', 'Awaiting Payment'
        PAYMENT_SUBMITTED = 'payment_submitted', 'Payment Submitted'
        PAYMENT_VERIFICATION_PENDING = 'payment_verification_pending', 'Payment Verification Pending'
        PAYMENT_APPROVED = 'payment_approved', 'Payment Approved'
        PAYMENT_REJECTED = 'payment_rejected', 'Payment Rejected'
        RESUBMISSION_REQUIRED = 'resubmission_required', 'Resubmission Required'
        AWAITING_PUBLICATION_APPROVAL = 'awaiting_publication_approval', 'Awaiting Publication Approval'
        PUBLISHED = 'published', 'Published'
        ACTIVE = 'active', 'Active'
        CLOSED = 'closed', 'Closed'
        AWARDED = 'awarded', 'Awarded'
        CANCELLED = 'cancelled', 'Cancelled'

    organisation = models.ForeignKey(OrganisationProfile, on_delete=models.CASCADE, related_name='tenders')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='created_tenders')
    tender_reference = models.CharField(max_length=260, unique=True)
    terms_confirmed = models.BooleanField(default=False)
    tender_title = models.CharField(max_length=300)
    work_category = models.CharField(max_length=100)
    tender_type = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    project_name = models.CharField(max_length=250, blank=True)
    project_location = models.CharField(max_length=250, blank=True)
    site_address = models.TextField(blank=True)
    department_division = models.CharField(max_length=200, blank=True)
    contact_person = models.CharField(max_length=150, blank=True)
    contact_email = models.EmailField(blank=True)
    contact_number = models.CharField(max_length=25, blank=True)
    scope_category = models.CharField(max_length=100, blank=True)
    detailed_work_description = models.TextField(blank=True)
    maintenance_frequency = models.CharField(max_length=100, blank=True)
    breakdown_response_requirements = models.TextField(blank=True)
    emergency_support_requirements = models.TextField(blank=True)
    expected_deliverables = models.TextField(blank=True)
    technical_specifications = models.TextField(blank=True)
    safety_requirements = models.TextField(blank=True)
    performance_requirements = models.TextField(blank=True)
    inspection_requirements = models.TextField(blank=True)
    special_conditions = models.TextField(blank=True)
    minimum_experience = models.CharField(max_length=250, blank=True)
    similar_work_experience = models.TextField(blank=True)
    required_licences = models.TextField(blank=True)
    technical_manpower = models.TextField(blank=True)
    required_certifications = models.TextField(blank=True)
    financial_eligibility = models.TextField(blank=True)
    other_eligibility = models.TextField(blank=True)
    required_documents = models.JSONField(default=list, blank=True)
    estimated_value = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    tender_fee = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    emd_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    emd_exemption_conditions = models.TextField(blank=True)
    contract_duration = models.CharField(max_length=150, blank=True)
    payment_terms = models.TextField(blank=True)
    applicable_taxes = models.CharField(max_length=150, blank=True)
    commercial_conditions = models.TextField(blank=True)
    publication_date = models.DateTimeField(null=True, blank=True)
    document_download_start = models.DateTimeField(null=True, blank=True)
    document_download_end = models.DateTimeField(null=True, blank=True)
    pre_bid_meeting = models.DateTimeField(null=True, blank=True)
    clarification_deadline = models.DateTimeField(null=True, blank=True)
    bid_submission_start = models.DateTimeField(null=True, blank=True)
    bid_submission_deadline = models.DateTimeField(null=True, blank=True)
    technical_bid_opening = models.DateTimeField(null=True, blank=True)
    financial_bid_opening = models.DateTimeField(null=True, blank=True)
    financial_evaluation_finalised = models.BooleanField(default=False)
    financial_evaluation_finalised_at = models.DateTimeField(null=True, blank=True)
    financial_evaluation_finalised_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='finalised_financial_evaluations',
        null=True,
        blank=True,
    )
    general_terms = models.TextField(blank=True)
    contract_conditions = models.TextField(blank=True)
    warranty = models.TextField(blank=True)
    penalties = models.TextField(blank=True)
    delay_conditions = models.TextField(blank=True)
    safety_responsibilities = models.TextField(blank=True)
    status = models.CharField(max_length=40, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)


class TenderEquipment(models.Model):
    tender = models.ForeignKey(Tender, on_delete=models.CASCADE, related_name='equipment')
    equipment_type = models.CharField(max_length=100)
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    manufacturer = models.CharField(max_length=150, blank=True)
    model = models.CharField(max_length=150, blank=True)
    rated_capacity = models.CharField(max_length=150, blank=True)
    floors_stops = models.CharField(max_length=150, blank=True)
    installation_year = models.PositiveIntegerField(null=True, blank=True)
    machine_type = models.CharField(max_length=150, blank=True)
    existing_condition = models.CharField(max_length=100, blank=True)
    site_details = models.TextField(blank=True)


class TenderStatusHistory(models.Model):
    tender = models.ForeignKey(Tender, on_delete=models.CASCADE, related_name='status_history')
    from_status = models.CharField(max_length=40, blank=True)
    to_status = models.CharField(max_length=40)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)


class TenderAttachment(models.Model):
    tender = models.ForeignKey(Tender, on_delete=models.CASCADE, related_name='attachments')
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=100, blank=True)
    file = models.FileField(upload_to='organisation/tenders/')
    uploaded_at = models.DateTimeField(default=timezone.now)


class TenderBOQ(models.Model):
    tender = models.OneToOneField(Tender, on_delete=models.CASCADE, related_name='boq')
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_tender_boqs',
    )
    contract_number = models.CharField(max_length=100, blank=True)
    items = models.JSONField(default=list)
    pricing_fields = models.JSONField(default=list, blank=True)
    generated_workbook = models.BinaryField(blank=True, default=b'')
    finalized_at = models.DateTimeField(default=timezone.now)


class TenderPayment(models.Model):
    class PaymentMethod(models.TextChoices):
        UPI = 'upi', 'UPI'
        NEFT = 'neft', 'NEFT'
        CHEQUE = 'cheque', 'Cheque'
        BANK_TRANSFER = 'bank_transfer', 'Bank transfer'
        OTHER = 'other', 'Other'

    class Status(models.TextChoices):
        NOT_SUBMITTED = 'not_submitted', 'Not Submitted'
        SUBMITTED = 'submitted', 'Submitted'
        VERIFICATION_PENDING = 'verification_pending', 'Verification Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'
        RESUBMISSION_REQUIRED = 'resubmission_required', 'Resubmission Required'

    tender = models.OneToOneField(Tender, on_delete=models.CASCADE, related_name='payment')
    organisation = models.ForeignKey(OrganisationProfile, on_delete=models.CASCADE, related_name='payments')
    charge_amount = models.DecimalField(max_digits=18, decimal_places=2)
    fee_override_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
        help_text='Admin-assigned fee for this tender; remains fixed when the base fee changes.',
    )
    approved_charge_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    payment_method = models.CharField(max_length=30, choices=PaymentMethod.choices, blank=True, default='')
    utr_reference = models.CharField(max_length=100, blank=True)
    payment_date = models.DateField(null=True, blank=True)
    paid_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    payment_screenshot = models.FileField(upload_to='organisation/payments/screenshots/', blank=True)
    receipt = models.FileField(upload_to='organisation/payments/receipts/', blank=True)
    remarks = models.TextField(blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.NOT_SUBMITTED)
    submitted_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def has_payment_evidence(self):
        return any((
            self.submitted_at,
            self.paid_amount,
            self.utr_reference,
            self.payment_date,
            self.payment_screenshot,
            self.receipt,
        ))

    def has_assigned_fee(self):
        return (
            self.fee_override_amount is not None
            or self.charge_amount > 0
            or self.status != self.Status.NOT_SUBMITTED
            or self.has_payment_evidence()
        )


class PaymentHistory(models.Model):
    payment = models.ForeignKey(TenderPayment, on_delete=models.CASCADE, related_name='history')
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    status = models.CharField(max_length=30)
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)


class Corrigendum(models.Model):
    class AmendmentType(models.TextChoices):
        CORRECTION = 'correction', 'Correction in tender details'
        DEADLINE = 'deadline', 'Deadline extension'
        TECHNICAL = 'technical', 'Technical specification change'
        ELIGIBILITY = 'eligibility', 'Eligibility criteria change'
        COMMERCIAL = 'commercial', 'Financial / commercial condition change'
        DOCUMENT = 'document', 'Document replacement / addition'
        OTHER = 'other', 'Other'

    class Status(models.TextChoices):
        REQUESTED = 'requested', 'Pending Admin review'
        PUBLISHED = 'published', 'Published'
        REJECTED = 'rejected', 'Rejected'

    tender = models.ForeignKey(Tender, on_delete=models.CASCADE, related_name='corrigenda')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    amendment_number = models.PositiveIntegerField(default=1)
    issue_date = models.DateField(default=timezone.localdate)
    amendment_type = models.CharField(max_length=20, choices=AmendmentType.choices, default=AmendmentType.OTHER)
    reason = models.TextField()
    details = models.TextField()
    deadline_change_explanation = models.TextField(blank=True)
    revised_bid_submission_deadline = models.DateTimeField(null=True, blank=True)
    revised_document = models.FileField(upload_to='organisation/corrigenda/', blank=True)
    revised_document_title = models.CharField(max_length=200, blank=True)
    replaces_attachment = models.ForeignKey(
        'TenderAttachment',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='replacement_amendments',
    )
    previous_values = models.JSONField(default=dict, blank=True)
    new_values = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED)
    published_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_corrigenda',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_remarks = models.TextField(blank=True)
    client_submission_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-issue_date', '-amendment_number']
        constraints = [
            models.UniqueConstraint(
                fields=['tender', 'amendment_number'],
                name='unique_corrigendum_number_per_tender',
            ),
            models.UniqueConstraint(
                fields=['tender', 'created_by', 'client_submission_id'],
                condition=Q(client_submission_id__isnull=False),
                name='unique_corrigendum_submission_per_creator',
            ),
            models.UniqueConstraint(
                fields=['tender'],
                condition=Q(status='requested'),
                name='unique_pending_corrigendum_per_tender',
            ),
        ]


class CorrigendumDocument(models.Model):
    corrigendum = models.ForeignKey(Corrigendum, on_delete=models.CASCADE, related_name='supporting_documents')
    title = models.CharField(max_length=200)
    file = models.FileField(upload_to='organisation/corrigenda/supporting/')
    uploaded_at = models.DateTimeField(default=timezone.now)


class TenderDocumentVersion(models.Model):
    class Source(models.TextChoices):
        PUBLICATION = 'publication', 'Initial publication'
        CORRIGENDUM = 'corrigendum', 'Approved corrigendum'
        LEGACY = 'legacy', 'Existing published tender'

    tender = models.ForeignKey(Tender, on_delete=models.CASCADE, related_name='document_versions')
    source_corrigendum = models.ForeignKey(
        Corrigendum,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='document_versions',
    )
    version_number = models.PositiveIntegerField()
    source = models.CharField(max_length=20, choices=Source.choices)
    snapshot = models.JSONField()
    pdf_file = models.FileField(upload_to='organisation/tender-documents/', max_length=500)
    sha256 = models.CharField(max_length=64)
    generated_at = models.DateTimeField(default=timezone.now)
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='generated_tender_documents',
    )

    class Meta:
        ordering = ['-version_number']
        constraints = [
            models.UniqueConstraint(
                fields=['tender', 'version_number'],
                name='unique_tender_document_version',
            ),
            models.UniqueConstraint(
                fields=['source_corrigendum'],
                condition=Q(source_corrigendum__isnull=False),
                name='unique_corrigendum_document_version',
            ),
        ]


class TenderCancellation(models.Model):
    class Status(models.TextChoices):
        REQUESTED = 'requested', 'Requested'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    tender = models.ForeignKey(Tender, on_delete=models.CASCADE, related_name='cancellation_requests')
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reason = models.TextField()
    supporting_document = models.FileField(upload_to='organisation/cancellations/', blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED)
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['tender'],
                condition=Q(status='requested'),
                name='unique_pending_tender_cancellation',
            ),
        ]


class TenderCancellationHistory(models.Model):
    cancellation = models.ForeignKey(TenderCancellation, on_delete=models.CASCADE, related_name='history')
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    status = models.CharField(max_length=20)
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)


class Bid(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = 'submitted', 'Submitted'
        TECHNICAL_PENDING = 'technical_pending', 'Technical Evaluation Pending'
        QUALIFIED = 'qualified', 'Qualified'
        DISQUALIFIED = 'disqualified', 'Disqualified'
        AWARDED = 'awarded', 'Awarded'

    tender = models.ForeignKey(Tender, on_delete=models.CASCADE, related_name='bids')
    bidder = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='organisation_bids')
    bid_reference = models.CharField(max_length=50, unique=True)
    submission_time = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.SUBMITTED)
    created_at = models.DateTimeField(default=timezone.now)


class BidDocument(models.Model):
    bid = models.ForeignKey(Bid, on_delete=models.CASCADE, related_name='documents')
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=100, blank=True)
    file = models.FileField(upload_to='organisation/bids/')
    uploaded_at = models.DateTimeField(default=timezone.now)


class TechnicalEvaluation(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        QUALIFIED = 'qualified', 'Qualified'
        DISQUALIFIED = 'disqualified', 'Disqualified'

    class ReviewStatus(models.TextChoices):
        PENDING = 'pending', 'Pending'
        UNDER_REVIEW = 'under_review', 'Under Review'
        CLARIFICATION_REQUESTED = 'clarification_requested', 'Clarification Requested'
        QUALIFIED = 'qualified', 'Qualified'
        DISQUALIFIED = 'disqualified', 'Disqualified'

    bid = models.ForeignKey(Bid, on_delete=models.CASCADE, related_name='technical_evaluations')
    evaluator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    eligibility_result = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    document_result = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    technical_compliance = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    overall_status = models.CharField(max_length=30, choices=ReviewStatus.choices, default=ReviewStatus.PENDING)
    eligibility_reviews = models.JSONField(default=dict, blank=True)
    technical_reviews = models.JSONField(default=dict, blank=True)
    experience_reviews = models.JSONField(default=dict, blank=True)
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)


class BidClarification(models.Model):
    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        RESPONDED = 'responded', 'Responded'
        RESOLVED = 'resolved', 'Resolved'
        FURTHER_REVIEW = 'further_review', 'Further Review'

    bid = models.ForeignKey(Bid, on_delete=models.CASCADE, related_name='clarifications')
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='submitted_clarifications')
    query = models.TextField()
    attachment = models.FileField(upload_to='organisation/clarifications/queries/', blank=True)
    response = models.TextField(blank=True)
    response_attachment = models.FileField(upload_to='organisation/clarifications/responses/', blank=True)
    responded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='responded_clarifications', null=True, blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    deadline = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(default=timezone.now)


class BidClarificationHistory(models.Model):
    class EventType(models.TextChoices):
        REQUESTED = 'requested', 'Requested'
        RESPONSE = 'response', 'Response'
        STATUS_CHANGED = 'status_changed', 'Status Changed'

    clarification = models.ForeignKey(BidClarification, on_delete=models.CASCADE, related_name='history')
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    event_type = models.CharField(max_length=20, choices=EventType.choices)
    status = models.CharField(max_length=20, choices=BidClarification.Status.choices)
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)


class FinancialBid(models.Model):
    class EvaluationStatus(models.TextChoices):
        PENDING = 'pending', 'Pending'
        UNDER_REVIEW = 'under_review', 'Under Review'
        RESPONSIVE = 'responsive', 'Financially Responsive'
        NON_RESPONSIVE = 'non_responsive', 'Financially Non-Responsive'
        FURTHER_REVIEW = 'further_review', 'Pending Further Review'

    bid = models.OneToOneField(Bid, on_delete=models.CASCADE, related_name='financial_bid')
    quoted_amount = models.DecimalField(max_digits=18, decimal_places=2)
    boq_data = models.JSONField(default=dict, blank=True)
    original_workbook_path = models.CharField(max_length=500, blank=True)
    original_workbook_name = models.CharField(max_length=255, blank=True)
    opened = models.BooleanField(default=False)
    opened_at = models.DateTimeField(null=True, blank=True)
    opened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='opened_financial_bids',
        null=True,
        blank=True,
    )
    evaluation_status = models.CharField(
        max_length=20,
        choices=EvaluationStatus.choices,
        default=EvaluationStatus.PENDING,
    )
    evaluation_remarks = models.TextField(blank=True)
    evaluated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='evaluated_financial_bids',
        null=True,
        blank=True,
    )
    evaluated_at = models.DateTimeField(null=True, blank=True)
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)


class FinancialBidEvaluationHistory(models.Model):
    financial_bid = models.ForeignKey(FinancialBid, on_delete=models.CASCADE, related_name='evaluation_history')
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    status = models.CharField(max_length=20, choices=FinancialBid.EvaluationStatus.choices)
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)


class TenderAward(models.Model):
    class Status(models.TextChoices):
        PROPOSED = 'proposed', 'Proposed'
        AWARD_APPROVED = 'award_approved', 'Award Approved'
        AWARD_CANCELLED = 'award_cancelled', 'Award Cancelled'

    tender = models.OneToOneField(Tender, on_delete=models.CASCADE, related_name='award')
    selected_bid = models.ForeignKey(Bid, on_delete=models.PROTECT, related_name='award_records')
    award_amount = models.DecimalField(max_digits=18, decimal_places=2)
    award_date = models.DateField()
    remarks = models.TextField(blank=True)
    letter_of_award = models.FileField(upload_to='organisation/awards/letters/', blank=True)
    work_order = models.FileField(upload_to='organisation/awards/work_orders/', blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.PROPOSED)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(default=timezone.now)


class TenderAwardHistory(models.Model):
    award = models.ForeignKey(TenderAward, on_delete=models.CASCADE, related_name='history')
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    status = models.CharField(max_length=30)
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)


class Contract(models.Model):
    tender = models.OneToOneField(Tender, on_delete=models.CASCADE, related_name='contract')
    award = models.OneToOneField(TenderAward, on_delete=models.PROTECT, related_name='contract')
    contract_number = models.CharField(max_length=100, unique=True)
    start_date = models.DateField()
    end_date = models.DateField()
    contract_amount = models.DecimalField(max_digits=18, decimal_places=2)
    agreement_document = models.FileField(upload_to='organisation/contracts/agreements/', blank=True)
    work_order = models.FileField(upload_to='organisation/contracts/work_orders/', blank=True)
    completion_status = models.CharField(max_length=30, default='in_progress')
    completion_certificate = models.FileField(upload_to='organisation/contracts/completion/', blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)


class ContractMilestone(models.Model):
    contract = models.ForeignKey(Contract, on_delete=models.CASCADE, related_name='milestones')
    title = models.CharField(max_length=200)
    target_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=30, default='pending')
    progress_percent = models.PositiveSmallIntegerField(default=0, validators=[MinValueValidator(0), MaxValueValidator(100)])
    remarks = models.TextField(blank=True)
    record_document = models.FileField(upload_to='organisation/contracts/milestones/', blank=True)
    created_at = models.DateTimeField(default=timezone.now)


class ProgressRecord(models.Model):
    contract = models.ForeignKey(Contract, on_delete=models.CASCADE, related_name='progress_records')
    progress_percent = models.PositiveSmallIntegerField(validators=[MinValueValidator(0), MaxValueValidator(100)])
    description = models.TextField()
    inspection_date = models.DateField(null=True, blank=True)
    attachment = models.FileField(upload_to='organisation/contracts/progress/', blank=True)
    created_at = models.DateTimeField(default=timezone.now)


class OrganisationNotification(models.Model):
    class EmailDeliveryStatus(models.TextChoices):
        PENDING = 'pending', 'Pending'
        SENT = 'sent', 'Sent'
        FAILED = 'failed', 'Failed'
        NOT_QUEUED = 'not_queued', 'Not queued'

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='organisation_notifications')
    organisation = models.ForeignKey(OrganisationProfile, on_delete=models.CASCADE, related_name='notifications')
    tender = models.ForeignKey(Tender, on_delete=models.SET_NULL, null=True, blank=True, related_name='notifications')
    corrigendum = models.ForeignKey(
        Corrigendum,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='notifications',
    )
    cancellation = models.ForeignKey(
        TenderCancellation,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='notifications',
    )
    title = models.CharField(max_length=200)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)
    read_at = models.DateTimeField(null=True, blank=True)
    email_delivery_status = models.CharField(
        max_length=12,
        choices=EmailDeliveryStatus.choices,
        default=EmailDeliveryStatus.PENDING,
    )
    email_attempt_count = models.PositiveSmallIntegerField(default=0)
    email_last_attempt_at = models.DateTimeField(null=True, blank=True)
    email_sent_at = models.DateTimeField(null=True, blank=True)
    email_last_error = models.CharField(max_length=100, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['recipient', 'corrigendum'],
                condition=Q(corrigendum__isnull=False),
                name='unique_amendment_notification_per_recipient',
            ),
            models.UniqueConstraint(
                fields=['recipient', 'cancellation'],
                condition=Q(cancellation__isnull=False),
                name='unique_cancellation_notification_per_recipient',
            ),
        ]


class SupportTicket(models.Model):
    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        IN_PROGRESS = 'in_progress', 'In Progress'
        RESOLVED = 'resolved', 'Resolved'
        CLOSED = 'closed', 'Closed'

    organisation = models.ForeignKey(OrganisationProfile, on_delete=models.CASCADE, related_name='support_tickets')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    category = models.CharField(max_length=100)
    subject = models.CharField(max_length=250)
    description = models.TextField()
    attachment = models.FileField(upload_to='organisation/support/', blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)


class SupportTicketHistory(models.Model):
    ticket = models.ForeignKey(SupportTicket, on_delete=models.CASCADE, related_name='history')
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    status = models.CharField(max_length=20)
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)


class OrganisationAuditLog(models.Model):
    organisation = models.ForeignKey(OrganisationProfile, on_delete=models.CASCADE, related_name='audit_logs')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=100)
    related_object_type = models.CharField(max_length=100, blank=True)
    related_object_id = models.PositiveBigIntegerField(null=True, blank=True)
    change_summary = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)
