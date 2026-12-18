from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from .email_notifications import send_notification_email
from .models import OrganisationNotification


@receiver(post_save, sender=OrganisationNotification)
def send_notification_by_email(sender, instance, created, **kwargs):
    if not created:
        return
    transaction.on_commit(
        lambda: send_notification_email(instance.pk),
        robust=True,
    )
