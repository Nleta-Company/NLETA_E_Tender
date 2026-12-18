from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from django.utils import timezone

from organisation.email_notifications import MAX_EMAIL_ATTEMPTS, send_notification_email
from organisation.models import OrganisationNotification


class Command(BaseCommand):
    help = 'Retry pending or failed dashboard notification emails.'

    def add_arguments(self, parser):
        parser.add_argument('--limit', type=int, default=100)

    def handle(self, *args, **options):
        limit = options['limit']
        if limit < 1:
            raise CommandError('--limit must be a positive integer.')

        cutoff = timezone.now() - timedelta(minutes=5)
        notifications = OrganisationNotification.objects.filter(
            email_delivery_status__in=[
                OrganisationNotification.EmailDeliveryStatus.PENDING,
                OrganisationNotification.EmailDeliveryStatus.FAILED,
            ],
            email_attempt_count__lt=MAX_EMAIL_ATTEMPTS,
        ).exclude(
            email_last_error='recipient_email_missing',
        ).filter(
            Q(email_last_attempt_at__isnull=True) | Q(email_last_attempt_at__lte=cutoff),
        ).order_by('created_at').values_list('pk', flat=True)[:limit]

        attempted = sent = 0
        for notification_id in notifications:
            attempted += 1
            if send_notification_email(notification_id):
                sent += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Attempted {attempted} notification email(s); delivered {sent}.'
            )
        )
