from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from pathlib import PurePath
from urllib.parse import quote

from django.conf import settings
from rest_framework.exceptions import ValidationError

from .models import (
    Bid,
    OrganisationAuditLog,
    OrganisationNotification,
    Tender,
    TenderStatusHistory,
)

AMENDMENT_TENDER_FIELDS = {
    'description',
    'project_location',
    'detailed_work_description',
    'technical_specifications',
    'safety_requirements',
    'performance_requirements',
    'inspection_requirements',
    'special_conditions',
    'minimum_experience',
    'similar_work_experience',
    'required_licences',
    'technical_manpower',
    'required_certifications',
    'financial_eligibility',
    'other_eligibility',
    'estimated_value',
    'tender_fee',
    'emd_amount',
    'emd_exemption_conditions',
    'contract_duration',
    'payment_terms',
    'applicable_taxes',
    'commercial_conditions',
    'general_terms',
    'contract_conditions',
    'warranty',
    'penalties',
    'delay_conditions',
    'safety_responsibilities',
}


ALLOWED_TENDER_TRANSITIONS = {
    'draft': {'awaiting_payment', 'cancelled'},
    'awaiting_payment': {'payment_submitted', 'cancelled'},
    'payment_submitted': {'payment_verification_pending', 'cancelled'},
    'payment_verification_pending': {'payment_approved', 'payment_rejected', 'resubmission_required', 'cancelled'},
    'payment_rejected': {'resubmission_required', 'awaiting_payment', 'cancelled'},
    'resubmission_required': {'payment_submitted', 'cancelled'},
    'payment_approved': {'awaiting_publication_approval', 'cancelled'},
    'awaiting_publication_approval': {'published', 'cancelled'},
    'published': {'active', 'closed', 'cancelled'},
    'active': {'closed', 'awarded', 'cancelled'},
    'closed': {'awarded'},
    'awarded': set(),
    'cancelled': set(),
}


def amendment_snapshot_value(value):
    if isinstance(value, Decimal):
        return str(value)
    if hasattr(value, 'isoformat'):
        return value.isoformat()
    return value


@transaction.atomic
def change_tender_status(tender, new_status, user, remarks=''):
    if new_status not in ALLOWED_TENDER_TRANSITIONS.get(tender.status, set()):
        return False
    old_status = tender.status
    tender.status = new_status
    tender.save(update_fields=['status', 'updated_at'])
    TenderStatusHistory.objects.create(
        tender=tender,
        from_status=old_status,
        to_status=new_status,
        changed_by=user,
        remarks=remarks,
    )
    return True


def restore_cancelled_tender(tender, user, remarks='Tender restarted by Admin.'):
    if tender.status != Tender.Status.CANCELLED:
        return False
    cancellation_transition = tender.status_history.filter(
        to_status=Tender.Status.CANCELLED,
    ).order_by('-created_at', '-pk').first()
    if cancellation_transition is None:
        return False
    restored_status = cancellation_transition.from_status
    if restored_status not in Tender.Status.values or restored_status == Tender.Status.CANCELLED:
        return False

    tender.status = restored_status
    tender.save(update_fields=['status', 'updated_at'])
    TenderStatusHistory.objects.create(
        tender=tender,
        from_status=Tender.Status.CANCELLED,
        to_status=restored_status,
        changed_by=user,
        remarks=remarks,
    )
    return True


def validate_tender_amendment_stage(
    tender,
    revised_deadline,
    deadline_change_explanation,
    changes,
    revised_document,
    replaces_attachment,
):
    if tender.status not in {Tender.Status.PUBLISHED, Tender.Status.ACTIVE}:
        raise ValidationError('Amendments can only be created for published or active tenders.')

    now = timezone.now()
    existing_deadline = tender.bid_submission_deadline
    if existing_deadline and existing_deadline <= now:
        raise ValidationError('This tender has passed its submission deadline and cannot be amended.')
    if revised_deadline:
        if tender.bid_submission_start and revised_deadline <= tender.bid_submission_start:
            raise ValidationError({'revised_bid_submission_deadline': 'The revised deadline must follow the bid start date.'})
        if existing_deadline and revised_deadline < existing_deadline and not deadline_change_explanation:
            raise ValidationError({
                'deadline_change_explanation': 'Explain why the submission deadline is being shortened.',
            })

    bid_exists = Bid.objects.filter(tender=tender).exists()
    bid_opening_reached = bool(
        (tender.technical_bid_opening and tender.technical_bid_opening <= now)
        or (tender.financial_bid_opening and tender.financial_bid_opening <= now)
        or Bid.objects.filter(tender=tender, financial_bid__opened=True).exists()
    )
    if bid_opening_reached:
        raise ValidationError('This tender has reached a bid-opening stage and can no longer be amended.')
    if bid_exists and changes:
        raise ValidationError(
            'Tender eligibility, technical and commercial fields cannot be changed after bids are submitted. '
            'A deadline extension or explanatory amendment may still be published.',
        )
    if bid_exists and (revised_document or replaces_attachment):
        raise ValidationError(
            'Tender documents cannot be replaced after bids are submitted. '
            'Use an explanatory amendment without changing the submitted bid records.',
        )
    if bid_exists and existing_deadline and revised_deadline and revised_deadline < existing_deadline:
        raise ValidationError('A submission deadline cannot be shortened after bids have been submitted.')
    if revised_deadline and tender.technical_bid_opening and tender.technical_bid_opening <= revised_deadline:
        raise ValidationError(
            'The revised deadline would overlap the configured technical bid opening. '
            'Update the opening schedule before changing this deadline.',
        )


def add_audit_log(profile, user, action, related_object=None, summary=''):
    OrganisationAuditLog.objects.create(
        organisation=profile,
        user=user,
        action=action,
        related_object_type=related_object.__class__.__name__ if related_object else '',
        related_object_id=getattr(related_object, 'pk', None),
        change_summary=summary,
        created_at=timezone.now(),
    )


def generate_unique_bid_reference(bid_model=Bid):
    """Return a unique NLETA bid reference, advancing sequentially past collisions."""
    year = timezone.now().year
    sequence = bid_model.objects.count() + 1
    bid_reference = f'NLETA/BID/{year}/{sequence:04d}'
    while bid_model.objects.filter(bid_reference=bid_reference).exists():
        sequence += 1
        bid_reference = f'NLETA/BID/{year}/{sequence:04d}'
    return bid_reference


def create_notification(profile, recipient, title, message):
    return OrganisationNotification.objects.create(
        organisation=profile,
        recipient=recipient,
        title=title,
        message=message,
        is_read=False,
    )


def create_payment_notification(profile, recipient, tender, status_label):
    return create_notification(
        profile,
        recipient,
        'Payment verification update',
        f'Tender {tender.tender_reference}: payment status is {status_label}.',
    )


def upload_supabase_private_file(upload, object_prefix):
    if not all((settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY, settings.SUPABASE_STORAGE_BUCKET)):
        return None

    from urllib.request import Request, urlopen
    import json
    import secrets

    extension = PurePath(upload.name.replace('\\', '/')).suffix.lower()
    if not extension or len(extension) > 12 or not extension[1:].isalnum():
        extension = '.bin'
    object_path = f'{object_prefix}/{timezone.now().strftime("%Y%m%d")}/{secrets.token_hex(16)}{extension}'
    upload.seek(0)
    bucket = quote(settings.SUPABASE_STORAGE_BUCKET, safe='')
    endpoint = (
        f'{settings.SUPABASE_URL.rstrip("/")}/storage/v1/object/{bucket}/'
        f'{quote(object_path, safe="/")}'
    )
    request = Request(
        endpoint,
        data=upload.read(),
        method='POST',
        headers={
            'Authorization': f'Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}',
            'apikey': settings.SUPABASE_SERVICE_ROLE_KEY,
            'Content-Type': getattr(upload, 'content_type', 'application/octet-stream') or 'application/octet-stream',
            'x-upsert': 'false',
        },
    )
    with urlopen(request, timeout=20) as response:
        if response.status < 200 or response.status >= 300:
            raise OSError('Supabase Storage returned an unsuccessful response.')
        result = json.loads(response.read().decode('utf-8'))
    stored_key = str(result.get('Key') or result.get('key') or '').lstrip('/')
    expected_keys = {
        f'{settings.SUPABASE_STORAGE_BUCKET}/{object_path}',
        object_path,
    }
    if stored_key not in expected_keys:
        raise OSError('Supabase Storage did not confirm the uploaded object path.')
    return object_path


def delete_supabase_private_file(object_path):
    if not all((settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY, settings.SUPABASE_STORAGE_BUCKET)):
        raise RuntimeError('Supabase private storage is not configured.')

    from urllib.request import Request, urlopen

    endpoint = (
        f'{settings.SUPABASE_URL.rstrip("/")}/storage/v1/object/'
        f'{quote(settings.SUPABASE_STORAGE_BUCKET, safe="")}/{quote(object_path, safe="/")}'
    )
    request = Request(
        endpoint,
        method='DELETE',
        headers={
            'Authorization': f'Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}',
            'apikey': settings.SUPABASE_SERVICE_ROLE_KEY,
        },
    )
    with urlopen(request, timeout=20) as response:
        if response.status < 200 or response.status >= 300:
            raise OSError('Supabase Storage returned an unsuccessful delete response.')


def create_supabase_signed_url(object_path, expires_seconds=300, download=False):
    if not all((settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY, settings.SUPABASE_STORAGE_BUCKET)):
        return None
    from urllib.request import Request, urlopen
    import json

    endpoint = (
        f'{settings.SUPABASE_URL.rstrip("/")}/storage/v1/object/sign/'
        f'{quote(settings.SUPABASE_STORAGE_BUCKET, safe="")}/{quote(object_path, safe="/")}'
    )
    payload = {'expiresIn': expires_seconds}
    if download:
        payload['download'] = True
    request = Request(
        endpoint,
        data=json.dumps(payload).encode('utf-8'),
        method='POST',
        headers={
            'Authorization': f'Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}',
            'apikey': settings.SUPABASE_SERVICE_ROLE_KEY,
            'Content-Type': 'application/json',
        },
    )
    with urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode('utf-8'))
    signed_path = payload.get('signedURL') or payload.get('signedUrl')
    if not signed_path:
        return None
    if signed_path.startswith('http://') or signed_path.startswith('https://'):
        return signed_path
    if signed_path.startswith('/storage/v1/'):
        return f'{settings.SUPABASE_URL.rstrip("/")}{signed_path}'
    return f'{settings.SUPABASE_URL.rstrip("/")}/storage/v1{signed_path}'
