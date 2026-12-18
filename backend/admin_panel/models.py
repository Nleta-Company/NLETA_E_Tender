from django.conf import settings
from django.db import models
from django.utils import timezone


class AdminAuditLog(models.Model):
    admin_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='admin_audit_logs')
    action = models.CharField(max_length=100)
    entity_type = models.CharField(max_length=100)
    entity_reference = models.CharField(max_length=150, blank=True)
    previous_status = models.CharField(max_length=100, blank=True)
    new_status = models.CharField(max_length=100, blank=True)
    remarks = models.TextField(blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)


class AccountStatusHistory(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='admin_status_history')
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='account_status_changes')
    previous_status = models.BooleanField()
    new_status = models.BooleanField()
    reason = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)


class ApprovalRequest(models.Model):
    class RequestType(models.TextChoices):
        ORGANISATION_REGISTRATION = 'organisation_registration', 'Organisation Registration'
        INVESTOR_REGISTRATION = 'investor_registration', 'Investor Registration'
        USER_VERIFICATION = 'user_verification', 'User Verification'
        TENDER_PAYMENT = 'tender_payment', 'Tender Payment'
        TENDER_PUBLICATION = 'tender_publication', 'Tender Publication'
        ACCOUNT_REACTIVATION = 'account_reactivation', 'Account Reactivation'
        OTHER = 'other', 'Other'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        UNDER_REVIEW = 'under_review', 'Under Review'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'
        RESUBMISSION_REQUIRED = 'resubmission_required', 'Resubmission Required'
        HELD = 'held', 'Held'

    request_type = models.CharField(max_length=40, choices=RequestType.choices)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='admin_approval_requests')
    subject_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='subject_approval_requests')
    reference_id = models.CharField(max_length=100)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.PENDING)
    remarks = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='reviewed_approval_requests', null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['request_type', 'reference_id'],
                name='unique_admin_approval_request',
            )
        ]


class ApprovalHistory(models.Model):
    approval = models.ForeignKey(ApprovalRequest, on_delete=models.CASCADE, related_name='history')
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    previous_status = models.CharField(max_length=30)
    new_status = models.CharField(max_length=30)
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)


class PlatformSetting(models.Model):
    key = models.CharField(max_length=100, unique=True)
    value = models.TextField(blank=True)
    description = models.TextField(blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class TenderPaymentConfiguration(models.Model):
    base_charge = models.DecimalField(max_digits=18, decimal_places=2, default=999)
    enabled_methods = models.JSONField(default=list)
    upi_id = models.CharField(max_length=100, blank=True)
    upi_qr_storage_path = models.CharField(max_length=500, blank=True)
    bank_name = models.CharField(max_length=150, default='State Bank of India (SBI)')
    bank_branch = models.CharField(max_length=200, default='Govind Puram, Ghaziabad')
    bank_account_number = models.CharField(max_length=40, default='43883521789')
    bank_ifsc = models.CharField(max_length=20, default='SBIN0011469')
    bank_micr = models.CharField(max_length=20, default='110002462')
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='updated_tender_payment_configurations',
    )
    updated_at = models.DateTimeField(auto_now=True)
