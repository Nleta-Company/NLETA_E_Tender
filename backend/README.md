# Django authentication backend

For production deployment on Render with the Vite frontend on Vercel, see the repository [deployment guide](../DEPLOYMENT.md).

## Local setup (Windows PowerShell)

Create the repository-root `.env` from `.env.example` only if it does not already exist. The existing root `.env` is shared by Django and Vite; keep backend secrets in it and expose only `VITE_*` entries to the frontend build.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
Set-Location backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Configure the root `.env` before running the server:

- Set `DJANGO_SECRET_KEY` to a generated secret. For example:
  `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`
- Replace the example `DATABASE_URL` with the Supabase PostgreSQL connection URI. Do not include square brackets around the hostname, and URL-encode special characters in the database password.
- Configure Gmail SMTP with an App Password (Google account 2-Step Verification must be enabled); use the Gmail address for both `EMAIL_HOST_USER` and `DEFAULT_FROM_EMAIL`.
- If signup reports that Gmail rejected SMTP authentication, create a new Google App Password, update `EMAIL_HOST_PASSWORD` in the root `.env`, and restart Django. Do not use the normal Gmail password or share/commit the App Password.
- Set the one-time admin email, password, and optional full name in `BOOTSTRAP_ADMIN_*`.

Run database migrations, create the initial admin, and start Django:

```powershell
python manage.py migrate
python manage.py bootstrap_admin
python manage.py runserver localhost:8000
```

For local development, set `DJANGO_DEBUG=True` and configure `DATABASE_URL` with the Supabase PostgreSQL connection URI. SQLite persistence is disabled, and Django will refuse to start if the URL is missing or does not use PostgreSQL. Database connections are closed after each request by default to avoid exhausting Supabase's limited session pool; set `DJANGO_DB_CONN_MAX_AGE` to a positive number only when persistent connections are appropriate for the configured database. For production, set `DJANGO_DEBUG=False`, configure `DJANGO_ALLOWED_HOSTS`, `FRONTEND_ORIGINS`, and `CSRF_TRUSTED_ORIGINS`, and keep the secure-cookie and HTTPS settings enabled.

The initial admin is created only when `bootstrap_admin` is run. Running the command again leaves its existing password unchanged. Public registration accepts only `organisation` and `investor` accounts; admin accounts cannot be created through the signup form. Signup details and a hashed password are kept in a pending-registration row until the email OTP is verified; only then is the active user account created. OTPs are sent to the email address entered on the form, using the configured Gmail account as sender. Login failures are rate-limited with Django Axes. Email OTPs are hashed at rest, expire, and have resend and attempt limits.

## Frontend connection

The frontend loads the same repository-root `.env` through Vite's `envDir` and connects directly to `http://localhost:8000`; only variables prefixed with `VITE_` are exposed to browser code. Django's local CORS and CSRF defaults allow `http://localhost:5173`. Authentication uses Django's session cookie and CSRF protection; passwords and OTPs are not stored in browser storage.
