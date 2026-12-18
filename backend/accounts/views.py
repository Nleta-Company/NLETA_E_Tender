import json
import logging
import re
from json import JSONDecodeError
from typing import cast

from django.conf import settings
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from .models import EmailOTP, PendingRegistration, User
from .services import (
    EmailConfigurationError,
    EmailDeliveryError,
    OtpRateLimitError,
    issue_email_otp,
)

logger = logging.getLogger(__name__)


def axes_lockout_response(request, credentials, *args, **kwargs):
    retry_minutes = max(1, int(settings.AXES_COOLOFF_TIME * 60))
    return _json_error(
        f'Too many failed sign-in attempts. Wait {retry_minutes} minutes and try again.',
        429,
    )


def _read_json(request):
    try:
        payload = json.loads(request.body)
    except (JSONDecodeError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _json_error(detail, status):
    return JsonResponse({'detail': detail}, status=status)


def _email_value(value):
    if not isinstance(value, str):
        return ''
    return value.strip().casefold()


def _user_payload(user):
    return {
        'id': user.pk,
        'fullName': user.full_name,
        'email': user.email,
        'role': user.role,
        'roleLabel': user.get_role_display(),
        'initial': (user.full_name or user.email or 'U').strip()[0].upper(),
    }


def _issue_otp_response(challenge, email, full_name):
    try:
        issue_email_otp(challenge, email, full_name)
    except OtpRateLimitError as exc:
        return _json_error(str(exc), 429)
    except EmailConfigurationError as exc:
        return _json_error(str(exc), 503)
    except EmailDeliveryError as exc:
        logger.exception('Could not send the signup verification email.')
        return _json_error(str(exc), 503)
    return None


@require_GET
@ensure_csrf_cookie
def csrf_token(request):
    return JsonResponse({'csrfToken': get_token(request)})


@require_POST
@transaction.atomic
def register(request):
    payload = _read_json(request)
    if payload is None:
        return _json_error('Send registration details as a JSON object.', 400)

    full_name = payload.get('fullName')
    email = _email_value(payload.get('email'))
    password = payload.get('password')
    role = payload.get('role')

    if not isinstance(full_name, str) or not full_name.strip() or len(full_name.strip()) > 150:
        return _json_error('Enter your full name (up to 150 characters).', 400)
    if not email:
        return _json_error('Enter a valid email address.', 400)
    try:
        validate_email(email)
    except ValidationError:
        return _json_error('Enter a valid email address.', 400)
    if not isinstance(password, str) or not password:
        return _json_error('Enter a password.', 400)
    if not isinstance(role, str) or role not in {User.Role.ORGANISATION, User.Role.INVESTOR}:
        return _json_error('Select Organisations or Investors as your account type.', 400)

    prospective_user = User(email=email, full_name=full_name.strip())
    try:
        validate_password(password, user=prospective_user)
    except ValidationError as exc:
        return _json_error(' '.join(exc.messages), 400)

    existing_user = User.objects.select_for_update().filter(email=email).first()
    if existing_user and existing_user.is_email_verified:
        return _json_error('This email is already registered. Please sign in.', 409)

    if existing_user:
        challenge, _ = EmailOTP.objects.get_or_create(user=existing_user)
        error_response = _issue_otp_response(
            challenge,
            existing_user.email,
            existing_user.full_name,
        )
    else:
        registration = PendingRegistration.objects.select_for_update().filter(email=email).first()
        if not registration:
            try:
                with transaction.atomic():
                    registration = PendingRegistration.objects.create(
                        email=email,
                        full_name=full_name.strip(),
                        role=role,
                        password_hash=make_password(password),
                    )
            except IntegrityError:
                registration = PendingRegistration.objects.select_for_update().get(email=email)
        error_response = _issue_otp_response(registration, email, full_name.strip())
    if error_response:
        return error_response

    return JsonResponse({'detail': 'A verification code has been sent to your email.'}, status=202)


@require_POST
@transaction.atomic
def verify_otp(request):
    payload = _read_json(request)
    if payload is None:
        return _json_error('Send verification details as a JSON object.', 400)

    email = _email_value(payload.get('email'))
    code = payload.get('code')
    if not email or not isinstance(code, str) or not re.fullmatch(r'\d{5}', code):
        return _json_error('Enter the five-digit verification code.', 400)

    registration = PendingRegistration.objects.select_for_update().filter(email=email).first()
    if registration:
        challenge = registration
        user = None
    else:
        user = User.objects.select_for_update().filter(email=email).first()
        if not user or user.is_email_verified:
            return _json_error('The verification code is invalid or has expired.', 400)
        try:
            challenge = EmailOTP.objects.select_for_update().get(user=user)
        except EmailOTP.DoesNotExist:
            return _json_error('The verification code is invalid or has expired.', 400)

    if not challenge.expires_at or challenge.expires_at <= timezone.now():
        challenge.delete()
        return _json_error('The verification code has expired. Request a new one.', 400)
    if challenge.failed_attempts >= settings.OTP_MAX_ATTEMPTS:
        return _json_error('Too many incorrect attempts. Request a new verification code.', 429)
    if not check_password(code, challenge.code_hash):
        challenge.failed_attempts += 1
        challenge.save(update_fields=['failed_attempts', 'updated_at'])
        if challenge.failed_attempts >= settings.OTP_MAX_ATTEMPTS:
            return _json_error('Too many incorrect attempts. Request a new verification code.', 429)
        return _json_error('The verification code is incorrect.', 400)

    if registration:
        user = User(
            email=registration.email,
            full_name=registration.full_name,
            role=registration.role,
            is_active=True,
            is_email_verified=True,
        )
        user.password = registration.password_hash
        try:
            with transaction.atomic():
                user.save()
        except IntegrityError:
            registration.delete()
            return _json_error('This email is already registered. Please sign in.', 409)
        registration.delete()
    else:
        if user is None:
            return _json_error('The verification code is invalid or has expired.', 400)
        user.is_email_verified = True
        user.is_active = True
        user.save(update_fields=['is_email_verified', 'is_active'])
        challenge.delete()
    login(request, user, backend='django.contrib.auth.backends.ModelBackend')

    return JsonResponse({'user': _user_payload(user)})


@require_POST
@transaction.atomic
def resend_otp(request):
    payload = _read_json(request)
    if payload is None:
        return _json_error('Send the email address as a JSON object.', 400)

    email = _email_value(payload.get('email'))
    if not email:
        return _json_error('Enter a valid email address.', 400)

    registration = PendingRegistration.objects.select_for_update().filter(email=email).first()
    if registration:
        challenge = registration
        recipient_name = registration.full_name
    else:
        user = User.objects.select_for_update().filter(email=email).first()
        if not user or user.is_email_verified:
            return _json_error('No pending verification was found for this email.', 404)
        try:
            challenge = EmailOTP.objects.select_for_update().get(user=user)
        except EmailOTP.DoesNotExist:
            return _json_error('No pending verification was found for this email.', 404)
        recipient_name = user.full_name

    error_response = _issue_otp_response(challenge, email, recipient_name)
    if error_response:
        return error_response
    return JsonResponse({'detail': 'A new verification code has been sent.'})


@require_POST
def login_view(request):
    payload = _read_json(request)
    if payload is None:
        return _json_error('Send login details as a JSON object.', 400)

    email = _email_value(payload.get('email'))
    password = payload.get('password')
    remember_me = payload.get('rememberMe', True)
    if not email or not isinstance(password, str) or not password:
        return _json_error('Enter your email and password.', 400)
    if not isinstance(remember_me, bool):
        return _json_error('Remember Me must be true or false.', 400)

    authenticated_user = authenticate(request, username=email, password=password)
    if authenticated_user is None:
        return _json_error('Invalid email or password, or email is not verified.', 401)
    user = cast(User, authenticated_user)
    if not user.is_email_verified:
        return _json_error('Invalid email or password, or email is not verified.', 401)

    login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    request.session.set_expiry(settings.SESSION_COOKIE_AGE if remember_me else 0)
    return JsonResponse({'user': _user_payload(user)})


@require_POST
def logout_view(request):
    logout(request)
    return JsonResponse({'detail': 'You have been signed out.'})


@require_GET
def current_session(request):
    if not request.user.is_authenticated:
        return _json_error('You are not signed in.', 401)
    user = cast(User, request.user)
    return JsonResponse({'user': _user_payload(user)})


@require_POST
def change_password(request):
    if not request.user.is_authenticated:
        return _json_error('You are not signed in.', 401)

    payload = _read_json(request)
    if payload is None:
        return _json_error('Send the password fields as a JSON object.', 400)

    current_password = payload.get('current_password')
    new_password = payload.get('new_password')
    confirm_password = payload.get('confirm_password')
    if (
        not isinstance(current_password, str)
        or not current_password
        or not isinstance(new_password, str)
        or not new_password
        or not isinstance(confirm_password, str)
        or not confirm_password
    ):
        return _json_error('Enter your current password, new password and confirmation.', 400)
    if new_password != confirm_password:
        return _json_error('New password and confirmation do not match.', 400)

    user = cast(User, request.user)
    if not user.check_password(current_password):
        return _json_error('Current password is incorrect.', 400)
    if user.check_password(new_password):
        return _json_error('Choose a new password that differs from your current password.', 400)
    try:
        validate_password(new_password, user=user)
    except ValidationError as exc:
        return _json_error(' '.join(exc.messages), 400)

    user.set_password(new_password)
    user.save(update_fields=['password'])
    update_session_auth_hash(request, user)
    return JsonResponse({'detail': 'Password updated successfully.'})
