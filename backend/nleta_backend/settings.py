import os
import re
from pathlib import Path
from urllib.parse import urlsplit

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent
load_dotenv(PROJECT_ROOT / '.env')


def env_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {'1', 'true', 'yes', 'on'}


def env_list(name, default=''):
    return [value.strip() for value in os.getenv(name, default).split(',') if value.strip()]


def _normalize_smtp_password(host, password):
    if host.lower() in {'smtp.gmail.com', 'smtp.googlemail.com'}:
        return ''.join(password.split())
    return password


def infer_supabase_url_from_database_url(database_url):
    parsed = urlsplit(database_url)
    host = (parsed.hostname or '').lower()
    username = parsed.username or ''
    project_ref_match = re.fullmatch(r'postgres\.([a-z0-9-]+)', username)
    if not host.endswith('.pooler.supabase.com') or project_ref_match is None:
        return ''
    return f'https://{project_ref_match.group(1)}.supabase.co'


SECRET_KEY = os.getenv('DJANGO_SECRET_KEY', '').strip()
if not SECRET_KEY:
    raise ImproperlyConfigured('Set DJANGO_SECRET_KEY in the repository-root .env file.')

DEBUG = env_bool('DJANGO_DEBUG', False)
ALLOWED_HOSTS = env_list('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1')
render_hostname = os.getenv('RENDER_EXTERNAL_HOSTNAME', '').strip()
if render_hostname:
    ALLOWED_HOSTS = list(dict.fromkeys([*ALLOWED_HOSTS, render_hostname]))
LOCAL_DEVELOPMENT_ORIGINS = [
    'http://127.0.0.1:5173',
    'http://localhost:5173',
    'http://127.0.0.1:5174',
    'http://localhost:5174',
]
PRODUCTION_FRONTEND_ORIGIN = 'https://nleta-e-tender.vercel.app'
DEFAULT_FRONTEND_ORIGINS = (
    'http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:5174,http://localhost:5174'
    if DEBUG
    else PRODUCTION_FRONTEND_ORIGIN
)
FRONTEND_ORIGINS = list(dict.fromkeys([
    *env_list(
        'FRONTEND_ORIGINS',
        DEFAULT_FRONTEND_ORIGINS,
    ),
    PRODUCTION_FRONTEND_ORIGIN,
]))
if DEBUG:
    FRONTEND_ORIGINS = list(dict.fromkeys([*FRONTEND_ORIGINS, *LOCAL_DEVELOPMENT_ORIGINS]))

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'corsheaders',
    'axes',
    'rest_framework',
    'accounts',
    'organisation',
    'admin_panel',
    'investor',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'axes.middleware.AxesMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'nleta_backend.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'nleta_backend.wsgi.application'
ASGI_APPLICATION = 'nleta_backend.asgi.application'

database_url = os.getenv('DATABASE_URL', '').strip()
if database_url:
    try:
        db_conn_max_age = int(os.getenv('DJANGO_DB_CONN_MAX_AGE', '0'))
        parsed_database = dj_database_url.parse(database_url, conn_max_age=db_conn_max_age)
    except ValueError as exc:
        raise ImproperlyConfigured(
            'DATABASE_URL must be a valid PostgreSQL URI. Do not wrap the hostname in square brackets; '
            'URL-encode special characters in the password.'
        ) from exc
    if parsed_database['ENGINE'] != 'django.db.backends.postgresql':
        raise ImproperlyConfigured('DATABASE_URL must use PostgreSQL; SQLite persistence is disabled.')
    DATABASES = {'default': parsed_database}
    database_options = DATABASES['default'].setdefault('OPTIONS', {})
    database_host = parsed_database.get('HOST', '').lower()
    is_supabase_database = (
        database_host.endswith('.supabase.co')
        or database_host.endswith('.pooler.supabase.com')
    )
    if is_supabase_database:
        if database_options.get('sslmode') in (None, '', 'prefer', 'allow', 'disable'):
            database_options['sslmode'] = 'require'
        database_options.setdefault('connect_timeout', 10)
    if not DEBUG:
        database_options['sslmode'] = 'require'
else:
    raise ImproperlyConfigured(
        'Set DATABASE_URL to the Supabase PostgreSQL connection URI; SQLite persistence is disabled.'
    )

AUTH_USER_MODEL = 'accounts.User'
AUTHENTICATION_BACKENDS = [
    'axes.backends.AxesStandaloneBackend',
    'django.contrib.auth.backends.ModelBackend',
]
AXES_FAILURE_LIMIT = int(os.getenv('LOGIN_FAILURE_LIMIT', '5'))
AXES_COOLOFF_TIME = float(os.getenv('LOGIN_LOCKOUT_HOURS', '0.25'))
AXES_LOCKOUT_PARAMETERS = ['username', 'ip_address']
AXES_LOCKOUT_CALLABLE = 'accounts.views.axes_lockout_response'
AXES_RESET_ON_SUCCESS = True

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.SessionAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
if not DEBUG:
    STORAGES = {
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {
            'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
        },
    }
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

CORS_ALLOWED_ORIGINS = FRONTEND_ORIGINS
CORS_ALLOW_CREDENTIALS = True
CORS_URLS_REGEX = r'^/api/.*$'
CSRF_TRUSTED_ORIGINS = env_list(
    'CSRF_TRUSTED_ORIGINS',
    DEFAULT_FRONTEND_ORIGINS,
)
CSRF_TRUSTED_ORIGINS = list(dict.fromkeys([
    *CSRF_TRUSTED_ORIGINS,
    PRODUCTION_FRONTEND_ORIGIN,
]))
if DEBUG:
    CSRF_TRUSTED_ORIGINS = list(dict.fromkeys([
        *CSRF_TRUSTED_ORIGINS,
        *LOCAL_DEVELOPMENT_ORIGINS,
    ]))
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SECURE = env_bool('CSRF_COOKIE_SECURE', False) if DEBUG else True
CSRF_COOKIE_SAMESITE = os.getenv('CSRF_COOKIE_SAMESITE', 'Lax') if DEBUG else 'None'
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = env_bool('SESSION_COOKIE_SECURE', False) if DEBUG else True
SESSION_COOKIE_SAMESITE = os.getenv('SESSION_COOKIE_SAMESITE', 'Lax') if DEBUG else 'None'
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14
SECURE_SSL_REDIRECT = env_bool('SECURE_SSL_REDIRECT', not DEBUG)
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_HSTS_SECONDS = int(os.getenv('SECURE_HSTS_SECONDS', '0' if DEBUG else '31536000'))
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool('SECURE_HSTS_INCLUDE_SUBDOMAINS', not DEBUG)
SECURE_HSTS_PRELOAD = env_bool('SECURE_HSTS_PRELOAD', False)
X_FRAME_OPTIONS = 'DENY'

EMAIL_BACKEND = os.getenv(
    'EMAIL_BACKEND',
    'django.core.mail.backends.smtp.EmailBackend',
).strip() or 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = os.getenv('EMAIL_HOST', '').strip()
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '587'))
EMAIL_USE_TLS = env_bool('EMAIL_USE_TLS', True)
EMAIL_USE_SSL = env_bool('EMAIL_USE_SSL', False)
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '').strip()
EMAIL_HOST_PASSWORD = _normalize_smtp_password(
    EMAIL_HOST,
    os.getenv('EMAIL_HOST_PASSWORD', ''),
)
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', '').strip() or EMAIL_HOST_USER
EMAIL_TIMEOUT = int(os.getenv('EMAIL_TIMEOUT', '10'))
RESEND_API_KEY = os.getenv('RESEND_API_KEY', '').strip()

OTP_EXPIRY_SECONDS = int(os.getenv('OTP_EXPIRY_SECONDS', '600'))
OTP_RESEND_COOLDOWN_SECONDS = int(os.getenv('OTP_RESEND_COOLDOWN_SECONDS', '60'))
OTP_MAX_SENDS_PER_HOUR = int(os.getenv('OTP_MAX_SENDS_PER_HOUR', '5'))
OTP_MAX_ATTEMPTS = int(os.getenv('OTP_MAX_ATTEMPTS', '5'))

MEDIA_ROOT = BASE_DIR / 'private_media'
MEDIA_URL = '/api/organisation/private-files/'
SUPABASE_URL = os.getenv('SUPABASE_URL', '').strip() or infer_supabase_url_from_database_url(
    os.getenv('DATABASE_URL', ''),
)
SUPABASE_SERVICE_ROLE_KEY = os.getenv('SUPABASE_SERVICE_ROLE_KEY', '')
SUPABASE_STORAGE_BUCKET = os.getenv('SUPABASE_STORAGE_BUCKET', '').strip()
INVESTOR_REQUIRED_DOCUMENT_TYPES = tuple(
    document_type.strip()
    for document_type in os.getenv(
        'INVESTOR_REQUIRED_DOCUMENT_TYPES',
        'company_registration,pan,authorised_representative_proof',
    ).split(',')
    if document_type.strip()
)
