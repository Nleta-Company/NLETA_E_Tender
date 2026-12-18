from django.db import transaction
from django.utils import timezone

from organisation.models import OrganisationNotification
from .models import ApplicationAcknowledgement


def create_investor_notification(profile, recipient, title, message, tender=None):
    if profile is None:
        return None
    return OrganisationNotification.objects.create(
        organisation=profile,
        recipient=recipient,
        tender=tender,
        title=title,
        message=message,
        is_read=False,
    )


@transaction.atomic
def create_acknowledgement(bid, technical_submitted=False, financial_submitted=False, final_submitted=False):
    acknowledgement, created = ApplicationAcknowledgement.objects.get_or_create(
        bid=bid,
        defaults={
            'acknowledgement_number': f'NLETA/ACK/{timezone.now().year}/{bid.pk:06d}',
        },
    )
    now = timezone.now()
    if technical_submitted:
        acknowledgement.technical_submitted_at = now
        acknowledgement.technical_receipt = f'TECH/{bid.bid_reference}/{now.strftime("%Y%m%d%H%M%S")}'
    if financial_submitted:
        acknowledgement.financial_submitted_at = now
        acknowledgement.financial_receipt = f'FIN/{bid.bid_reference}/{now.strftime("%Y%m%d%H%M%S")}'
    if final_submitted:
        acknowledgement.final_submitted_at = now
    acknowledgement.save()
    return acknowledgement
