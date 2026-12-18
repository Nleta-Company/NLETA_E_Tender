from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from investor.models import InvestorTenderRegistration
from organisation.models import OrganisationNotification, Tender


class Command(BaseCommand):
    help = 'Send registered Investors the one-hour and tender-opening notifications.'

    def handle(self, *args, **options):
        now = timezone.now()
        registration_ids = InvestorTenderRegistration.objects.filter(
            tender__bid_submission_start__isnull=False,
            tender__bid_submission_start__lte=now + timedelta(hours=1),
            tender__status__in=[Tender.Status.PUBLISHED, Tender.Status.ACTIVE],
        ).values_list('pk', flat=True)
        notifications_created = 0

        for registration_id in registration_ids.iterator():
            with transaction.atomic():
                registration = InvestorTenderRegistration.objects.select_for_update().select_related(
                    'investor',
                    'tender',
                    'tender__organisation',
                ).get(pk=registration_id)
                opening_time = registration.tender.bid_submission_start
                reminder_due = now < opening_time <= now + timedelta(hours=1)
                opening_due = opening_time <= now

                if reminder_due and registration.reminder_notification_sent_at is None:
                    OrganisationNotification.objects.create(
                        organisation=registration.tender.organisation,
                        recipient=registration.investor,
                        tender=registration.tender,
                        title='Tender opens in one hour',
                        message=(
                            f'Tender {registration.tender.tender_reference} opens for applications at '
                            f'{timezone.localtime(opening_time).strftime("%d %b %Y, %I:%M %p %Z")}.'
                        ),
                    )
                    registration.reminder_notification_sent_at = now
                    notifications_created += 1

                if opening_due and registration.opening_notification_sent_at is None:
                    OrganisationNotification.objects.create(
                        organisation=registration.tender.organisation,
                        recipient=registration.investor,
                        tender=registration.tender,
                        title='Tender is now open',
                        message=(
                            f'Applications are now open for tender '
                            f'{registration.tender.tender_reference}.'
                        ),
                    )
                    registration.opening_notification_sent_at = now
                    notifications_created += 1

                registration.save(update_fields=[
                    'reminder_notification_sent_at',
                    'opening_notification_sent_at',
                ])

        self.stdout.write(
            self.style.SUCCESS(
                f'Created {notifications_created} in-app notification(s); '
                'email delivery is recorded on each notification.'
            )
        )
