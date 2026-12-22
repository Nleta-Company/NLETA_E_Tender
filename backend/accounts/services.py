import json
import logging
import os
import re
import secrets
from datetime import timedelta
from email.utils import formataddr, parseaddr
from urllib import request
from urllib.error import HTTPError, URLError

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils.html import escape
from django.utils import timezone


RESEND_API_URL = 'https://api.resend.com/emails'
RESEND_REQUEST_TIMEOUT_SECONDS = 10
OTP_SENDER_DOMAIN = 'nleta.org.in'
logger = logging.getLogger(__name__)


class OtpRateLimitError(Exception):
    pass


class EmailConfigurationError(Exception):
    pass


class EmailDeliveryError(Exception):
    pass


def _configured_otp_sender_address():
    configured_sender = os.getenv('DEFAULT_FROM_EMAIL', '').strip()
    _, configured_address = parseaddr(configured_sender)
    _, sender_address = parseaddr(settings.DEFAULT_FROM_EMAIL)

    if not configured_address or not sender_address or configured_address.casefold() != sender_address.casefold():
        raise EmailConfigurationError(
            'Signup email sender is missing or invalid. Configure DEFAULT_FROM_EMAIL with a verified NLETA sender address.'
        )

    try:
        validate_email(sender_address)
    except ValidationError as exc:
        raise EmailConfigurationError(
            'Signup email sender is invalid. Configure DEFAULT_FROM_EMAIL with a verified NLETA sender address.'
        ) from exc

    sender_domain = sender_address.rsplit('@', 1)[-1].casefold()
    if sender_domain != OTP_SENDER_DOMAIN:
        raise EmailConfigurationError(
            'Signup email sender must use the verified nleta.org.in domain in DEFAULT_FROM_EMAIL.'
        )

    return sender_address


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
    sender_address = _configured_otp_sender_address()
    return {
        'from': formataddr(('NLETA', sender_address)),
        'to': [email],
        'subject': subject,
        'text': message,
        'html': html_message,
    }


def _email_delivery_error(exc):
    return EmailDeliveryError(
        'The verification email could not be sent. Please try again later.'
    )


def _send_resend_email(email_payload):
    resend_api_key = settings.RESEND_API_KEY.strip()
    if not resend_api_key:
        raise EmailConfigurationError(
            'Email delivery is not configured. Set RESEND_API_KEY in the environment.'
        )

    sender_address = _configured_otp_sender_address()
    expected_sender = formataddr(('NLETA', sender_address))
    if email_payload.get('from') != expected_sender:
        raise EmailConfigurationError(
            'Signup email sender does not match DEFAULT_FROM_EMAIL. Check the email configuration.'
        )

    encoded_payload = json.dumps(email_payload).encode('utf-8')
    outgoing_payload = json.loads(encoded_payload)
    outgoing_from = outgoing_payload.get('from')
    _, outgoing_sender_address = parseaddr(
        outgoing_from if isinstance(outgoing_from, str) else ''
    )
    if outgoing_from != expected_sender or outgoing_sender_address != sender_address:
        raise EmailConfigurationError(
            'Signup email sender in the Resend payload does not match DEFAULT_FROM_EMAIL.'
        )

    http_request = request.Request(
        RESEND_API_URL,
        data=encoded_payload,
        headers={
            'Authorization': f'Bearer {resend_api_key}',
            'Content-Type': 'application/json',
            'User-Agent': 'NLETA-E-Tender/1.0',
        },
        method='POST',
    )

    logger.info(
        'Sending signup OTP through Resend from=%s domain=%s',
        outgoing_sender_address,
        outgoing_sender_address.rsplit('@', 1)[-1].casefold(),
    )

    try:
        with request.urlopen(
            http_request,
            timeout=RESEND_REQUEST_TIMEOUT_SECONDS,
        ) as response:
            status = getattr(response, 'status', None) or response.getcode()
    except HTTPError as exc:
        provider_name = 'unknown_error'
        provider_message = exc.reason or 'Resend rejected the request'
        try:
            body = exc.read(4096)
            if body:
                provider_response = json.loads(body.decode('utf-8', errors='replace'))
                if isinstance(provider_response, dict):
                    response_name = provider_response.get('name')
                    response_message = provider_response.get('message')
                    if isinstance(response_name, str) and response_name.strip():
                        provider_name = response_name.strip()
                    if isinstance(response_message, str) and response_message.strip():
                        provider_message = response_message.strip()
        except (json.JSONDecodeError, UnicodeDecodeError, OSError):
            pass

        sensitive_values = (
            resend_api_key,
            str(email_payload.get('to', [''])[0] if email_payload.get('to') else ''),
            *re.findall(r'\b\d{5}\b', str(email_payload.get('text', ''))),
        )
        for sensitive_value in filter(None, sensitive_values):
            provider_name = provider_name.replace(sensitive_value, '[REDACTED]')
            provider_message = provider_message.replace(sensitive_value, '[REDACTED]')

        logger.error(
            'Resend signup email rejected: status=%s name=%s message=%s',
            exc.code,
            provider_name[:200],
            provider_message[:500],
        )
        raise _email_delivery_error(exc) from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise _email_delivery_error(exc) from exc

    if status < 200 or status >= 300:
        raise EmailDeliveryError(
            'The verification email could not be sent. Please try again later.'
        )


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

    _configured_otp_sender_address()
    if not settings.RESEND_API_KEY.strip():
        raise EmailConfigurationError(
            'Email delivery is not configured. Set RESEND_API_KEY in the environment.'
        )

    code = f'{secrets.randbelow(100_000):05d}'
    email_payload = _build_otp_email(
        email,
        full_name,
        code,
        max(1, settings.OTP_EXPIRY_SECONDS // 60),
    )

    _send_resend_email(email_payload)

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
