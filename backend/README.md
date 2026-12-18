# Django authentication backend

For production deployment on Render with the Vite frontend on Vercel, see the repository [deployment guide](../DEPLOYMENT.md).

## Local setup (Windows PowerShell)

From the repository root:

```powershell
Set-Location backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env` before running the server:

- Set `DJANGO_SECRET_KEY` to a generated secret. For example:
  `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`
- Replace the example `DATABASE_URL` with the Supabase PostgreSQL connection URI. Do not include square brackets around the hostname, and URL-encode special characters in the database password.
- Configure Gmail SMTP with an App Password (Google account 2-Step Verification must be enabled); use the Gmail address for both `EMAIL_HOST_USER` and `DEFAULT_FROM_EMAIL`.
- If signup reports that Gmail rejected SMTP authentication, create a new Google App Password, update `EMAIL_HOST_PASSWORD` locally, and restart Django. Do not use the normal Gmail password or share/commit the App Password.
- Set the one-time admin email, password, and optional full name in `BOOTSTRAP_ADMIN_*`.

Run database migrations, create the initial admin, and start Django:

```powershell
python manage.py migrate
python manage.py bootstrap_admin
python manage.py runserver 127.0.0.1:8000
```

For local development, set `DJANGO_DEBUG=True` and configure `DATABASE_URL` with the Supabase PostgreSQL connection URI. SQLite persistence is disabled, and Django will refuse to start if the URL is missing or does not use PostgreSQL. Database connections are closed after each request by default to avoid exhausting Supabase's limited session pool; set `DJANGO_DB_CONN_MAX_AGE` to a positive number only when persistent connections are appropriate for the configured database. For production, set `DJANGO_DEBUG=False`, configure `DJANGO_ALLOWED_HOSTS`, `FRONTEND_ORIGINS`, and `CSRF_TRUSTED_ORIGINS`, and keep the secure-cookie and HTTPS settings enabled.

The initial admin is created only when `bootstrap_admin` is run. Running the command again leaves its existing password unchanged. Public registration accepts only `organisation` and `investor` accounts; admin accounts cannot be created through the signup form. Signup details and a hashed password are kept in a pending-registration row until the email OTP is verified; only then is the active user account created. OTPs are sent to the email address entered on the form, using the configured Gmail account as sender. Login failures are rate-limited with Django Axes. Email OTPs are hashed at rest, expire, and have resend and attempt limits.

## Frontend connection

Vite uses a same-origin `/api` proxy to Django during development unless `VITE_AUTH_API_BASE_URL` is explicitly set. Django trusts the local Vite origins on ports 5173 and 5174, including `localhost` and `127.0.0.1`; Vite can choose 5174 when 5173 is occupied. If you configure a direct API URL, keep the frontend and API hostnames consistent so browser session and CSRF cookies work. Authentication uses Django's secure session cookie; passwords and OTPs are not stored in browser storage.
