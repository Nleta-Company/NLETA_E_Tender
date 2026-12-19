# Render + Vercel deployment

## Architecture

- **Render:** Django API and Django Admin.
- **Vercel:** Vite/React frontend.
- **Supabase:** PostgreSQL and private object storage already used by the application.

The Render Blueprint uses the existing Supabase database URL; it does not provision a new database. Applying its pre-deploy command runs Django migrations. Do not apply it until the selected database and backup are confirmed.

## Local environment

Use one ignored repository-root `.env` for local development. Django loads it with `python-dotenv`; Vite's `envDir` also points to the repository root and its `envPrefix` is restricted to `VITE_`, so Django secrets are not included in browser code. Existing local credentials were consolidated from the prior backend and frontend env files without changing their values.

The root `.env.example` is the only committed environment template. To bootstrap a fresh checkout, copy it once to `.env` and fill in the required local values. In this existing checkout the root `.env` has already been created using the existing configured values. Start Django at `http://localhost:8000`, then run `npm run dev` from `frontend` for `http://localhost:5173`. The centralized frontend config appends `/api` once.

## 1. Deploy the backend to Render

1. Push this project to a Git provider connected to Render.
2. In Render, create a Blueprint from the repository root containing `render.yaml`.
3. This Blueprint runs migrations in Render's pre-deploy command, which is available only on a paid web-service plan. Review the plan and pricing before applying; Render's default plan is paid.
4. Enter the requested environment values:
   - `DATABASE_URL`: the existing Supabase PostgreSQL connection URI; URL-encode special characters in the password and retain `sslmode=require`.
   - `FRONTEND_ORIGINS`: comma-separated exact HTTPS frontend origins, without trailing slashes.
   - `CSRF_TRUSTED_ORIGINS`: the same exact HTTPS origins, without trailing slashes.
   - `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, and `DEFAULT_FROM_EMAIL`: production SMTP settings used for OTP and notifications.
   - `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and `SUPABASE_STORAGE_BUCKET`: the existing private-storage configuration. Keep the service-role key only in Render.
5. Add any custom API hostname to `DJANGO_ALLOWED_HOSTS` in Render. The generated `*.onrender.com` hostname is added automatically.
6. Apply the Blueprint and verify the Render deploy logs, database connectivity, and `/api/public/tenders/`.

The Blueprint enables secure cookies, HTTPS redirects, and cross-site cookie support for separate Vercel/Render domains. For reliable browser authentication, prefer custom frontend/API hostnames under the same registrable domain (for example, `app.example.com` and `api.example.com`); browser third-party-cookie restrictions can interfere with the default `*.vercel.app` and `*.onrender.com` domains. With same-site custom domains, set both `SESSION_COOKIE_SAMESITE` and `CSRF_COOKIE_SAMESITE` to `Lax`.

To create the initial Admin, temporarily set `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` in the Render service environment, run `python manage.py bootstrap_admin` once in the Render Shell, then remove those temporary variables. The command leaves an existing Admin account unchanged.

## 2. Deploy the frontend to Vercel

1. Import the same repository into Vercel.
2. Set the project **Root Directory** to `frontend`; use `npm run build` and `dist` as the build command and output directory.
3. Set these Vercel environment variables for the Production environment:
   - `VITE_API_BASE_URL=https://<your-render-host>` (the centralized frontend configuration appends `/api`)
   - `VITE_FRONTEND_URL=https://nleta-e-tender.vercel.app` (informational)
4. Set the final frontend origin in Render's `FRONTEND_ORIGINS` and `CSRF_TRUSTED_ORIGINS`, then redeploy the backend and frontend after changing environment variables.

The `VITE_*` variables are embedded in the public frontend build; never put credentials or private keys in them. The frontend uses one centralized API base URL for all API clients and adds `/api` once, whether the configured origin is entered with or without that suffix. The Render origin must be configured for each Vercel environment that will be built.

The Render Blueprint sets `FRONTEND_ORIGINS` and `CSRF_TRUSTED_ORIGINS` to `https://nleta-e-tender.vercel.app`, and configures secure cookies with `SameSite=None` for the split Vercel/Render origins. Verify those exact values in the live Render service's Environment page as well: existing services may not reflect later Blueprint changes. The Django settings explicitly allow this production frontend origin, while these variables remain the deployment configuration for the CORS and CSRF allowlists. Add `DATABASE_URL`, SMTP credentials, and Supabase storage settings in Render's Environment page; never put those secrets in Vercel.

## Before launch

- Confirm the Supabase database has a restorable backup before the first deployment, because the Render pre-deploy step applies migrations.
- Confirm the Supabase private bucket exists and permits the server-side service-role operations required for document uploads.
- Verify OTP email delivery, login/session persistence, CSRF-protected writes, private document upload/download, public tender listing, and Django Admin over HTTPS.
- Tender-opening reminder delivery requires a scheduler running `python manage.py send_tender_opening_notifications` approximately once per minute. This Blueprint does not create that separate scheduled service.
- This configuration does not deploy to Render or Vercel, create external accounts, configure custom domains, or access production credentials.
