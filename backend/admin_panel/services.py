from django.db import transaction
from django.utils import timezone

from organisation.models import OrganisationNotification, PaymentHistory, TenderStatusHistory
from .models import AdminAuditLog, ApprovalHistory, ApprovalRequest


@transaction.atomic
def record_admin_action(request, action, entity_type, reference, previous_status='', new_status='', remarks='', related_object=None):
    log = AdminAuditLog.objects.create(
        admin_user=request.user,
        action=action,
        entity_type=entity_type,
        entity_reference=str(reference),
        previous_status=previous_status,
        new_status=new_status,
        remarks=remarks,
        ip_address=request.META.get('REMOTE_ADDR'),
    )
    return log


@transaction.atomic
def set_approval_status(request, approval, new_status, remarks=''):
    allowed = {'pending', 'under_review', 'approved', 'rejected', 'resubmission_required', 'held'}
    if approval.status in {'approved', 'rejected'}:
        return False
    if new_status not in allowed:
        return False
    previous = approval.status
    approval.status = new_status
    approval.remarks = remarks
    approval.reviewed_by = request.user
    approval.reviewed_at = timezone.now()
    approval.save(update_fields=['status', 'remarks', 'reviewed_by', 'reviewed_at', 'updated_at'])
    ApprovalHistory.objects.create(
        approval=approval,
        changed_by=request.user,
        previous_status=previous,
        new_status=new_status,
        remarks=remarks,
    )
    return True


def notify_recipient(profile, recipient, title, message):
    return OrganisationNotification.objects.create(
        organisation=profile,
        recipient=recipient,
        title=title,
        message=message,
        is_read=False,
    )


def record_payment_history(payment, user, status, remarks):
    return PaymentHistory.objects.create(
        payment=payment,
        changed_by=user,
        status=status,
        remarks=remarks,
    )


def record_tender_status(tender, user, old_status, new_status, remarks):
    return TenderStatusHistory.objects.create(
        tender=tender,
        from_status=old_status,
        to_status=new_status,
        changed_by=user,
        remarks=remarks,
    )
