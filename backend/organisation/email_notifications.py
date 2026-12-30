import logging
import smtplib
from html import escape
from urllib.parse import urljoin

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.utils import timezone

from .models import OrganisationNotification


logger = logging.getLogger(__name__)
MAX_EMAIL_ATTEMPTS = 5


def _notification_path(notification):
    role = notification.recipient.role
    if role == 'admin':
        if notification.cancellation_id:
            return f'/admin/tenders/?cancellation_request={notification.cancellation_id}'
        if notification.corrigendum_id:
            return f'/admin/amendments/?corrigendum_id={notification.corrigendum_id}'
        return '/admin/tenders/' if notification.tender_id else '/admin/'

    if role == 'investor':
        if notification.tender_id:
            suffix = f'#amendment-{notification.corrigendum_id}' if notification.corrigendum_id else ''
            return f'/investor/tenders/{notification.tender_id}{suffix}'
        return '/investor/notifications'

    if notification.cancellation_id:
        return '/organisation/cancellation'
    if notification.corrigendum_id:
        return '/organisation/amendments'
    if notification.tender_id:
        return '/organisation/tenders'
    return '/organisation/notifications'


def _is_local_origin(origin):
    lowered = origin.lower()
    return '://127.0.0.1' in lowered or '://localhost' in lowered


def _notification_url(notification):
    origins = [origin for origin in getattr(settings, 'FRONTEND_ORIGINS', ()) if origin]
    if not getattr(settings, 'DEBUG', False):
        non_local = [origin for origin in origins if not _is_local_origin(origin)]
        origin = non_local[0] if non_local else getattr(
            settings,
            'PRODUCTION_FRONTEND_ORIGIN',
            origins[0] if origins else 'https://nleta-e-tender.vercel.app',
        )
    else:
        origin = origins[0] if origins else 'http://localhost:5173'
    return urljoin(f'{origin.rstrip("/")}/', _notification_path(notification).lstrip('/'))


def build_notification_email(
    title,
    message,
    recipient_name='',
    action_url='',
    tender_reference='',
    tender_title='',
):
    tender_details = ''
    if tender_reference:
        tender_details = (
            '<p style="margin:0 0 16px;padding:12px;background:#f3f6fa;'
            'border-radius:6px;font-size:13px">'
            f'<strong>Tender:</strong> {escape(tender_reference)}'
            f'{f" — {escape(tender_title)}" if tender_title else ""}'
            '</p>'
        )
    action = ''
    if action_url:
        action = (
            '<div style="margin-top:24px">'
            f'<a href="{escape(action_url, quote=True)}" '
            'style="display:inline-block;padding:12px 18px;border-radius:6px;'
            'background:#123a73;color:#ffffff;text-decoration:none;font-weight:700">'
            'Open NLETA e-Tender'
            '</a></div>'
        )
    safe_message = escape(message).replace('\n', '<br>')
    return (
        '<!doctype html><html><body style="margin:0;background:#f3f6fa;font-family:Segoe UI,Arial,sans-serif">'
        '<div style="max-width:640px;margin:24px auto;background:#ffffff;border:1px solid #dbe4ef;border-radius:10px;overflow:hidden">'
        '<div style="background:#123a73;padding:20px 24px;color:#ffffff">'
        '<div style="font-size:22px;font-weight:800">NLETA e-Tender</div>'
        '<div style="margin-top:4px;font-size:13px;color:#dbe7f5">National Lift and Escalator Tendering Portal</div>'
        '</div>'
        '<div style="padding:28px 24px;color:#26374d">'
        f'<h2 style="margin:0 0 14px;font-size:20px;color:#123a73">{escape(title)}</h2>'
        f'<p style="margin:0 0 12px;font-size:14px;line-height:1.7">Hello {escape(recipient_name or "User")},</p>'
        f'{tender_details}'
        f'<div style="font-size:14px;line-height:1.7;color:#40516a">{safe_message}</div>'
        f'{action}'
        '<p style="margin-top:24px;padding-top:16px;border-top:1px solid #edf1f5;font-size:12px;color:#7a8796">'
        'This is an automated notification from NLETA e-Tender. Please do not reply to this email.'
        '</p></div></div></body></html>'
    )


def _email_error_code(exc):
    if isinstance(exc, smtplib.SMTPResponseException):
        return f'smtp_{exc.smtp_code}'
    return type(exc).__name__[:100]


def send_notification_email(notification_id):
    with transaction.atomic():
        notification = OrganisationNotification.objects.select_for_update(of=('self',)).select_related(
            'recipient',
            'tender',
        ).get(pk=notification_id)
        if notification.email_delivery_status == OrganisationNotification.EmailDeliveryStatus.SENT:
            return True
        if notification.email_attempt_count >= MAX_EMAIL_ATTEMPTS:
            return False

        notification.email_last_attempt_at = timezone.now()
        recipient_email = (notification.recipient.email or '').strip()
        if not recipient_email:
            notification.email_delivery_status = OrganisationNotification.EmailDeliveryStatus.FAILED
            notification.email_last_error = 'recipient_email_missing'
            notification.save(update_fields=[
                'email_delivery_status',
                'email_last_attempt_at',
                'email_last_error',
            ])
            logger.warning(
                'Notification email skipped for notification_id=%s: recipient email is missing.',
                notification.pk,
            )
            return False

        notification.email_attempt_count += 1
        tender_reference = notification.tender.tender_reference if notification.tender_id else ''
        tender_title = notification.tender.tender_title if notification.tender_id else ''
        action_url = _notification_url(notification)
        text_message = (
            f'Hello {notification.recipient.full_name or "User"},\n\n'
            f'{notification.title}\n\n'
            f'{notification.message}'
        )
        if tender_reference:
            text_message += f'\n\nTender: {tender_reference}'
            if tender_title:
                text_message += f' — {tender_title}'
        text_message += f'\n\nOpen NLETA e-Tender: {action_url}'
        html_message = build_notification_email(
            title=notification.title,
            message=notification.message,
            recipient_name=notification.recipient.full_name,
            action_url=action_url,
            tender_reference=tender_reference,
            tender_title=tender_title,
        )
        email_message = EmailMultiAlternatives(
            subject=f'NLETA e-Tender: {notification.title}',
            body=text_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient_email],
            headers={'Message-ID': f'<nleta-notification-{notification.pk}@nleta.local>'},
        )
        email_message.attach_alternative(html_message, 'text/html')

        try:
            sent_count = email_message.send(fail_silently=False)
        except (smtplib.SMTPException, OSError, TimeoutError) as exc:
            error_code = _email_error_code(exc)
            notification.email_delivery_status = OrganisationNotification.EmailDeliveryStatus.FAILED
            notification.email_last_error = error_code
            notification.save(update_fields=[
                'email_delivery_status',
                'email_attempt_count',
                'email_last_attempt_at',
                'email_last_error',
            ])
            logger.warning(
                'Notification email delivery failed for notification_id=%s (%s).',
                notification.pk,
                error_code,
            )
            return False

        if sent_count != 1:
            notification.email_delivery_status = OrganisationNotification.EmailDeliveryStatus.FAILED
            notification.email_last_error = 'email_backend_no_delivery'
            notification.save(update_fields=[
                'email_delivery_status',
                'email_attempt_count',
                'email_last_attempt_at',
                'email_last_error',
            ])
            logger.warning(
                'Notification email backend did not confirm delivery for notification_id=%s.',
                notification.pk,
            )
            return False

        sent_at = timezone.now()
        notification.email_delivery_status = OrganisationNotification.EmailDeliveryStatus.SENT
        notification.email_sent_at = sent_at
        notification.email_last_error = ''
        notification.save(update_fields=[
            'email_delivery_status',
            'email_attempt_count',
            'email_last_attempt_at',
            'email_sent_at',
            'email_last_error',
        ])
        _mark_tender_reminder_sent(notification, sent_at)
        return True


def _mark_tender_reminder_sent(notification, sent_at):
    if notification.recipient.role != 'investor' or not notification.tender_id:
        return
    from investor.models import InvestorTenderRegistration

    registration = InvestorTenderRegistration.objects.filter(
        investor=notification.recipient,
        tender_id=notification.tender_id,
    ).first()
    if registration is None:
        return
    if notification.title == 'Tender opens in one hour':
        registration.reminder_email_sent_at = sent_at
        registration.save(update_fields=['reminder_email_sent_at'])
    elif notification.title == 'Tender is now open':
        registration.opening_email_sent_at = sent_at
        registration.save(update_fields=['opening_email_sent_at'])
