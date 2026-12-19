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

Production Django settings force both session and CSRF cookies to `Secure` and `SameSite=None`; keep `DJANGO_DEBUG=False` in Render. The frontend sends credentialed requests through Vercel's same-origin `/api/*` rewrite to Render, avoiding reliance on cross-site browser cookies. Keep the Render cookie environment values set to `True` and `None` as in `render.yaml`.

To create the initial Admin, temporarily set `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` in the Render service environment, run `python manage.py bootstrap_admin` once in the Render Shell, then remove those temporary variables. The command leaves an existing Admin account unchanged.

## 2. Deploy the frontend to Vercel

1. Import the same repository into Vercel.
2. Set the project **Root Directory** to `frontend`; use `npm run build` and `dist` as the build command and output directory.
3. Set these Vercel environment variables for the Production environment:
   - `VITE_API_BASE_URL=https://nleta-e-tender.vercel.app` (the same-origin `/api/*` rewrite proxies requests to the Render API)
   - `VITE_FRONTEND_URL=https://nleta-e-tender.vercel.app` (informational)
4. Keep the rewrite destination in `frontend/vercel.json` aligned with the Render API hostname. If that hostname changes, update the destination and Vercel `VITE_API_BASE_URL`.
5. Set the final frontend origin in Render's `FRONTEND_ORIGINS` and `CSRF_TRUSTED_ORIGINS`, then redeploy the backend and frontend after changing environment variables.

The `VITE_*` variables are embedded in the public frontend build; never put credentials or private keys in them. The frontend uses one centralized API base URL for all API clients and adds `/api` once, whether the configured origin is entered with or without that suffix. The Render origin must be configured for each Vercel environment that will be built.

The Render Blueprint sets `FRONTEND_ORIGINS` and `CSRF_TRUSTED_ORIGINS` to `https://nleta-e-tender.vercel.app`, and configures secure cookies with `SameSite=None`. Verify those values and `DJANGO_DEBUG=False` in the live Render service's Environment page; existing services may not reflect later Blueprint changes. The Django settings explicitly allow this production frontend origin, while these variables remain the deployment configuration for the CORS and CSRF allowlists. Add `DATABASE_URL`, SMTP credentials, and Supabase storage settings in Render's Environment page; never put those secrets in Vercel.

## Before launch

- Confirm the Supabase database has a restorable backup before the first deployment, because the Render pre-deploy step applies migrations.
- Confirm `SUPABASE_STORAGE_BUCKET` names the existing private bucket and that the server-side service role can upload and sign objects. Keep the bucket private; public tender logos are served without login via short-lived signed URLs after checking for a published/active tender.
- If an organisation logo returns 502 because its object is missing, do not delete the database row or bucket contents. Confirm the configured bucket and profile's `logo` object key, then have the organisation owner upload that logo again through the authenticated Organisation Profile logo upload. The upload is saved only after Supabase confirms the new private object; the database key is then replaced, and the previous object is left untouched. If the owner no longer has the source image, recover it from an authorized backup before re-uploading. Do not make the bucket public or move confidential documents.
- Verify OTP email delivery, login/session persistence, CSRF-protected writes, private document upload/download, public tender listing, and Django Admin over HTTPS.
- Tender-opening reminder delivery requires a scheduler running `python manage.py send_tender_opening_notifications` approximately once per minute. This Blueprint does not create that separate scheduled service.
- This configuration does not deploy to Render or Vercel, create external accounts, configure custom domains, or access production credentials.

## Production issue fixes and verification status

- **Logo 502 root cause:** the public endpoint signs the database `logo` object key against the configured private bucket; Supabase's 404 means that key is not present in the selected bucket. The prior logo upload path used a helper that could silently fall back to Render's local filesystem when Supabase did not confirm an upload, so a later request could try to sign a missing bucket object. The live private database/bucket could not be inspected, so the particular affected rows and whether a bucket-name mismatch also exists are not verified.
- **Logo fix:** new logo uploads now require a confirmed Supabase object key before updating the profile. A missing/failed storage upload returns an explicit error and preserves the previous database value. Public logo links still require a published/active tender and return a signed URL; neither the bucket nor confidential documents are made public. Follow the recovery procedure above for missing existing objects.
- **Login 403 root cause:** the live CSRF endpoint returned a 200 response with `SameSite=Lax` and no `Secure` cookie attribute. `Lax` was the Django production fallback, despite `render.yaml` already declaring `SameSite=None` and secure cookies. The frontend already enabled Axios credentials and sent `X-CSRFToken`, but its direct Vercel-to-Render request was cross-site and the browser omitted the Lax cookie.
- **Login fix:** production cookie settings are enforced as `SameSite=None; Secure`; Vercel proxies `/api/*` to Render at the frontend origin. CSRF protection and authentication checks are unchanged.
- **Changed files:** `backend/organisation/views.py`, `backend/organisation/tests/test_organisation.py`, `backend/nleta_backend/settings.py`, `backend/accounts/test_cors.py`, `frontend/vercel.json`, `DEPLOYMENT.md`, and `AUDIT.md`.
- **Local test results:** Django system check passed; eight focused logo, public-logo, credentialed CORS, and CSRF-cookie tests passed; the Vercel rewrite file parsed as JSON; the production Vite build passed using `https://nleta-e-tender.vercel.app` as its API origin; the production-shaped Django settings check returned `SameSite=None` and `Secure=True` despite stale `Lax`/`False` environment values. Vite reported the existing large-chunk advisory.
- **Production verification:** the live logo endpoints and CSRF cookie were probed before deployment and confirmed the reported failures. They have not been re-probed after these local changes; no production fix is claimed verified.
- **Deployment steps:** confirm Render `DJANGO_DEBUG=False`, deploy the backend, set Vercel Production `VITE_API_BASE_URL` to `https://nleta-e-tender.vercel.app`, and deploy the frontend. Keep the `/api/*` rewrite target aligned with the Render hostname. In Render, verify the live CSRF response carries both `Secure` and `SameSite=None`; test login and a CSRF-protected request in the deployed browser. Verify the existing private Supabase bucket name and affected `logo` keys; only re-upload missing logos after confirming or recovering their source images. No database migration or destructive storage change is required.
