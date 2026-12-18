import secrets
import smtplib
from datetime import timedelta
from email.utils import formataddr, parseaddr

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.utils.html import escape
from django.utils import timezone


class OtpRateLimitError(Exception):
    pass


class EmailConfigurationError(Exception):
    pass


class EmailDeliveryError(Exception):
    pass


def _build_otp_email(email, full_name, code, expiry_minutes):
    subject = 'Your NLETA e-Tender verification code'
    recipient_name = full_name or 'there'
    message = (
        f'Hello {recipient_name},\n\n'
        'Use this one-time code to verify your email address:\n\n'
        f'{code}\n\n'
        f'This code expires in {expiry_minutes} minutes. Never share it with anyone.\n\n'
        'If you did not request this code, you can ignore this email.\n\n'
        'NLETA e-Tender'
    )
    html_message = (
        '<!doctype html><html lang="en"><body style="margin:0;background:#f2f5f9;'
        'font-family:Arial,Helvetica,sans-serif;color:#243247">'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
        'style="background:#f2f5f9;padding:28px 12px"><tr><td align="center">'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
        'style="max-width:560px;background:#ffffff;border:1px solid #dfe6ef;'
        'border-radius:12px;overflow:hidden">'
        '<tr><td style="background:#102b56;padding:22px 28px;color:#ffffff">'
        '<div style="font-size:20px;font-weight:700;letter-spacing:.2px">NLETA e-Tender</div>'
        '<div style="margin-top:5px;font-size:12px;color:#d9e5f4">'
        'National Lift Escalator Testing Agency</div>'
        '</td></tr><tr><td style="padding:30px 28px">'
        '<h1 style="margin:0 0 16px;color:#102b56;font-size:23px;line-height:1.3">'
        'Verify your email address</h1>'
        f'<p style="margin:0 0 12px;font-size:15px;line-height:1.6">Hello {escape(recipient_name)},</p>'
        '<p style="margin:0 0 22px;color:#526174;font-size:14px;line-height:1.6">'
        'Use this one-time verification code to finish creating your account:</p>'
        '<div style="padding:18px 12px;border:1px solid #dce5f0;border-radius:10px;'
        'background:#f6f9fc;text-align:center">'
        '<div style="margin-bottom:8px;color:#66758a;font-size:12px;text-transform:uppercase;'
        'letter-spacing:1px">Your verification code</div>'
        f'<div style="color:#102b56;font-family:Consolas,Monaco,monospace;font-size:32px;'
        f'font-weight:700;letter-spacing:9px;line-height:1.4">{escape(code)}</div>'
        '</div>'
        '<p style="margin:12px 0 0;color:#66758a;font-size:12px;line-height:1.5">'
        'Select and copy the code, then paste it on the verification screen.</p>'
        f'<p style="margin:22px 0 0;color:#526174;font-size:14px;line-height:1.6">'
        f'This code expires in <strong>{expiry_minutes} minutes</strong>. Never share it with anyone.</p>'
        '<p style="margin:16px 0 0;color:#526174;font-size:13px;line-height:1.6">'
        'If you did not request this code, you can ignore this email.</p>'
        '</td></tr><tr><td style="padding:16px 28px;border-top:1px solid #edf1f5;'
        'color:#7b8797;font-size:11px;line-height:1.5">'
        'Automated security email from NLETA e-Tender.</td></tr>'
        '</table></td></tr></table></body></html>'
    )
    _, sender_address = parseaddr(settings.DEFAULT_FROM_EMAIL)
    email_message = EmailMultiAlternatives(
        subject,
        message,
        formataddr(('NLETA e-Tender', sender_address or settings.DEFAULT_FROM_EMAIL)),
        [email],
    )
    email_message.attach_alternative(html_message, 'text/html')
    return email_message


def _email_delivery_error(exc):
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        if settings.EMAIL_HOST.lower() in {'smtp.gmail.com', 'smtp.googlemail.com'}:
            message = (
                'Gmail rejected SMTP authentication. Generate a valid Google App Password, '
                'update EMAIL_HOST_PASSWORD in the repository-root .env, and restart the backend.'
            )
        else:
            message = (
                'The SMTP server rejected authentication. Check EMAIL_HOST_USER and '
                'EMAIL_HOST_PASSWORD in the repository-root .env.'
            )
        return EmailDeliveryError(message)
    return EmailDeliveryError('The verification email could not be sent. Check the SMTP settings.')


@transaction.atomic
def issue_email_otp(challenge, email, full_name):
    challenge = challenge.__class__.objects.select_for_update().get(pk=challenge.pk)
    now = timezone.now()
    cooldown = timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS)

    if challenge.sent_at and now < challenge.sent_at + cooldown:
        remaining = int((challenge.sent_at + cooldown - now).total_seconds()) + 1
        raise OtpRateLimitError(f'Please wait {remaining} seconds before requesting another code.')

    hour = timedelta(hours=1)
    window_started_at = challenge.window_started_at
    send_count = challenge.send_count
    if not window_started_at or now >= window_started_at + hour:
        window_started_at = now
        send_count = 0

    if send_count >= settings.OTP_MAX_SENDS_PER_HOUR:
        raise OtpRateLimitError('Too many verification codes were requested. Try again in an hour.')

    if settings.EMAIL_BACKEND == 'django.core.mail.backends.smtp.EmailBackend' and not all(
        (settings.EMAIL_HOST, settings.EMAIL_HOST_USER, settings.EMAIL_HOST_PASSWORD, settings.DEFAULT_FROM_EMAIL)
    ):
        raise EmailConfigurationError(
            'Email delivery is not configured. Set EMAIL_HOST_USER and EMAIL_HOST_PASSWORD in the repository-root .env.'
        )

    code = f'{secrets.randbelow(100_000):05d}'
    email_message = _build_otp_email(
        email,
        full_name,
        code,
        max(1, settings.OTP_EXPIRY_SECONDS // 60),
    )

    try:
        sent_count = email_message.send(fail_silently=False)
    except (smtplib.SMTPException, OSError) as exc:
        raise _email_delivery_error(exc) from exc

    if sent_count != 1:
        raise EmailDeliveryError('The verification email could not be sent. Check the SMTP settings.')

    challenge.code_hash = make_password(code)
    challenge.expires_at = now + timedelta(seconds=settings.OTP_EXPIRY_SECONDS)
    challenge.sent_at = now
    challenge.window_started_at = window_started_at
    challenge.send_count = send_count + 1
    challenge.failed_attempts = 0
    challenge.save(update_fields=[
        'code_hash',
        'expires_at',
        'sent_at',
        'window_started_at',
        'send_count',
        'failed_attempts',
        'updated_at',
    ])
