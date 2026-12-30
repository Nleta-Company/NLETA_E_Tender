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
   - `DATABASE_URL`: the Supabase PostgreSQL Session Pooler URI (IPv4-compatible `...pooler.supabase.com:5432` with `postgres.<project_ref>` user for Render); URL-encode special characters in the password and retain `sslmode=require`.
   - `FRONTEND_ORIGINS`: comma-separated exact HTTPS frontend origins, without trailing slashes.
   - `CSRF_TRUSTED_ORIGINS`: the same exact HTTPS origins, without trailing slashes.
   - `RESEND_API_KEY` and `DEFAULT_FROM_EMAIL`: Resend API key and verified `@nleta.org.in` sender address (e.g. `info@nleta.org.in`) used for signup/resend OTP delivery.
   - `EMAIL_HOST`, `EMAIL_HOST_USER`, and `EMAIL_HOST_PASSWORD`: production SMTP settings used for platform notification emails.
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

The `VITE_*` variables are embedded in the public frontend build; never put credentials or private keys in them. Every API client uses the centralized frontend-origin `/api` base; production runtime resolves that origin from the page itself, and Vercel proxies it to Render. Set `VITE_API_BASE_URL` to the same origin as `VITE_FRONTEND_URL` (not the Render host); production builds reject a mismatch when both are set.

The Render Blueprint sets `FRONTEND_ORIGINS` and `CSRF_TRUSTED_ORIGINS` to `https://nleta-e-tender.vercel.app`, and configures secure cookies with `SameSite=None`. Verify those values and `DJANGO_DEBUG=False` in the live Render service's Environment page; existing services may not reflect later Blueprint changes. The Django settings explicitly allow this production frontend origin, while these variables remain the deployment configuration for the CORS and CSRF allowlists. Add `DATABASE_URL`, `RESEND_API_KEY`, `DEFAULT_FROM_EMAIL`, SMTP credentials, and Supabase storage settings in Render's Environment page; never put those secrets in Vercel.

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
- **Production verification:** the public logo endpoints were re-probed and still return 502. The same-origin Vercel CSRF endpoint returns 200 with `SameSite=None; Secure`; a CSRF-protected login was not tested. No new frontend build has been deployed, so the live JavaScript still uses its direct Render API base; the local code fix is not yet production-verified.
- **Deployment steps:** confirm Render `DJANGO_DEBUG=False`, deploy the backend, set Vercel Production `VITE_API_BASE_URL` to `https://nleta-e-tender.vercel.app`, and deploy the frontend. Keep the `/api/*` rewrite target aligned with the Render hostname. In Render, verify the live CSRF response carries both `Secure` and `SameSite=None`; test login and a CSRF-protected request in the deployed browser. Verify the existing private Supabase bucket name and affected `logo` keys; only re-upload missing logos after confirming or recovering their source images. No database migration or destructive storage change is required.

### 2026-12-19 — Audit image/document failures and enforce same-origin frontend requests

- **Confirmed production observations:** the live Vercel JS bundle used `https://nleta-e-tender.onrender.com/api` as its Axios base even though Vercel already had an `/api/*` rewrite. Public tender JSON also returned absolute Render logo URLs; the tender-card mapper passed those directly to `<img>`. The live Vercel proxy returns 200 for CSRF bootstrap and public tender listing, sets `SameSite=None; Secure`, and returns 403 for protected routes when queried without a session. The live public organisation logo endpoints for profiles 1 and 4 return 502.
- **Unverified production causes:** Render logs and Supabase project credentials/bucket/object metadata are not available in this workspace. The backend maps upstream Supabase upload/signing network or HTTP errors to 502; it is not possible here to confirm which configured bucket or object path caused each Organisation/Investor image, document, or application-document error. The affected authenticated upload endpoints could not be exercised without user credentials. Anonymous protected-route 403 responses do not establish the reported authenticated 401 cause. No production DB record or storage object was modified.
- **Frontend fixes:** production API clients now use the current Vercel page origin plus `/api`, regardless of a stale direct-Render build value. Production builds verify `VITE_API_BASE_URL` matches `VITE_FRONTEND_URL` when both are provided. Public tender logo URLs are normalized through `apiFileUrl`, so absolute backend URLs also go through the proxy. Added the existing NLETA logo as the browser-tab favicon using a generated 64×64 `frontend/public/favicon.png`.
- **Storage/error regressions:** added Organisation logo upload failure coverage and Investor image upload/signing, company-document upload, and application-draft document upload failure tests. Tests assert previous paths and records remain intact after upstream storage errors. Existing tests already cover successful uploads, signed/private document retrieval, owner scoping, and application-document submission. Storage algorithms, bucket names, database paths, permissions, and authentication rules were not changed because their production cause could not be established.
- **Files changed:** `frontend/src/config/env.js`, `frontend/src/shared/utils/tenderService.js`, `frontend/vite.config.js`, `frontend/index.html`, `frontend/public/favicon.png`, `backend/organisation/tests/test_organisation.py`, `backend/investor/tests/test_investor.py`, `AUDIT.md`, and `DEPLOYMENT.md`.
- **Validation:** Django system check passed; the Organisation upload-failure test and four focused Investor image/document/draft storage-failure tests passed. The full backend run found 197 tests but ended with 4 failures and 13 errors: most Organisation errors followed the test PostgreSQL connection closing; the four failures were in unrelated Admin payment and Investor BOQ/registration assertions. `npm run build` and direct Vite production build passed with both Vite values set to `https://nleta-e-tender.vercel.app`; built output uses `location.origin`, does not embed the Render API base, and includes `favicon.png`. The mismatch guard rejected a Render API origin. The existing large-chunk advisory remains.
- **Manual production steps:** inspect Render logs around the failed requests and verify, without changing, `SUPABASE_URL`, configured private `SUPABASE_STORAGE_BUCKET`, the service-role upload/sign permissions, and each affected stored key. Recover missing objects only from an authorized source or re-upload through the authenticated owner flow; do not make the bucket public or delete existing data. Set Vercel Production `VITE_API_BASE_URL` and `VITE_FRONTEND_URL` to `https://nleta-e-tender.vercel.app`, rebuild/redeploy, then verify every authenticated upload/read with the affected account. A 401 still needs an authenticated browser/network trace to distinguish a missing session cookie, expired session, or unrelated auth response.
