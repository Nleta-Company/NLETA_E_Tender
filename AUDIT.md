- Updated Vite production build validation to avoid blocking the same-origin Vercel API proxy due to mismatched environment-variable origins.
- Verified local production build successfully.
# NLETA Project Audit Log

This is the project-wide engineering change log. Backend authentication and database work is documented in detail below; append an entry here for every future code, configuration, migration, or dependency change, including small fixes.

**Timezone:** Asia/Kolkata (IST, UTC+05:30).  
**Last updated:** 2026-12-31.
**Security:** Never add passwords, OTP values, SMTP credentials, database URLs, secret keys, or personal account data to this log.

### 2026-12-31 16:45 IST — Align stale confidentiality test assertion with FinancialEvaluationView

- **Root cause:** `test_application_submits_editor_boq_atomically_and_keeps_it_confidential` in `backend/investor/tests/test_investor.py` still expected HTTP 409 from `GET /api/organisation/tenders/<id>/financial-evaluation/`, whereas `FinancialEvaluationView` (used by `FinancialEvaluationPage`, `TenderAwardPage`, and verified in `organisation.tests.test_organisation.OrganisationBackendTests.test_financial_data_hidden_until_opening`) intentionally returns HTTP 200 with a sealed summary (`financial_opened=False`, `opening_allowed=False`, empty `comparative_statement`, and `quoted_amount`/`boq_data` omitted) while `POST /api/organisation/tenders/<id>/financial-bids/open/` enforces HTTP 409 before opening is permitted.
- **Fix:** Updated only `test_application_submits_editor_boq_atomically_and_keeps_it_confidential` in `backend/investor/tests/test_investor.py` to verify both the sealed `financial-evaluation/` 200 payload (no leaked amounts/BOQ rows) and the HTTP 409 block on premature `financial-bids/open/`. Preserved all confidentiality controls, `FinancialEvaluationView`, and the Investor download/offline-fill/upload BOQ workflow unchanged.
- **Files changed:** `backend/investor/tests/test_investor.py`, `AUDIT.md`.

### 2026-12-31 13:35 IST — Investor download/upload BOQ flow and Apply mandatory documents upgrade

- **Investor BOQ (Download & Upload only):** Removed online BOQ editing (`Fill / Edit Rates` / `Edit`) buttons from Investor Tender BOQ modals/sheets (`UploadedBOQModal`, `InvestorTenderDetailsPage`, `BOQSheet`) and from the Apply flow (`InvestorApplicationPage`), while keeping the separate submitted BOQ process (`/investor/applications/:bidId/boq`) cleanly separated (`My Submitted BOQ`).
- **Backend flexible BOQ upload & Apply:** Updated `InvestorApplicationDraftView`, `InvestorApplicationDraftDocumentView`, `ApplyTenderView`, `InvestorSubmittedBOQWorkbookView`, and `OrganisationSubmittedBOQWorkbookView` so Investors can upload their offline-filled BOQ in PDF, Excel (`.xls`/`.xlsx`), Word, or CSV when Organisation provides an uploaded BOQ file or generated workbook, while preserving strict NLETA workbook parsing and rate validation when the generated NLETA `.xlsx` template is uploaded. Also allowed standard technical/eligibility bid document uploads alongside `tender.required_documents`.
- **Apply Page Mandatory Documents:** Upgraded `InvestorApplicationPage` Step 1 (`Details & mandatory docs`) to surface any missing Company Profile fields, show and allow direct inline upload of all mandatory Company KYC documents (`Company Registration`, `PAN`, `Authorised Representative Proof`, `GSTIN` / declaration), display Organisation uploaded tender documents, and structure tender bid document uploads cleanly; Step 2 (`Download & upload BOQ`) provides direct Download + Upload of the filled BOQ without an inline editor.
- **Files changed:** `backend/investor/views.py`, `backend/organisation/views.py`, `backend/investor/tests/test_investor.py`, `frontend/src/shared/components/UploadedBOQModal.jsx`, `frontend/src/Investor/pages/InvestorWorkspacePages.jsx`, `frontend/src/Investor/pages/InvestorApplicationPage.jsx`, `frontend/src/Investor/styles/investor.css`, `AUDIT.md`.

### 2026-12-31 13:15 IST — Serve uploaded tender attachments across Organisation and Investor/Bidder portals

- **Change:** Updated Organisation, Investor/Bidder, Public Tender Details, and backend document endpoints so documents uploaded during tender creation (`NIT`, `Tender Document`, `BOQ`, `Technical Specifications`, `Scope of Work`, `Drawings`, `Supporting Documents`) are displayed and served directly instead of auto-generated placeholders when uploaded attachments exist.
- **Backend:** Added `find_uploaded_tender_attachment`, `read_tender_attachment_bytes`, and `tender_attachment_response` in `backend/organisation/tender_documents.py`. Updated `TenderDocumentView`, `InvestorTenderDocumentView`, `PrivateFileView`, `PublicTenderSerializer`, `TenderSerializer`, `SavedTenderListView`, `PublicTenderDetailView`, and `InvestorBidHistoryView` to expose uploaded attachment metadata (`file_extension`, `is_pdf`) in upload order, support same-origin streaming/attachment selection (`?attachment_id=`, `?doc=`, `?stream=1`), and fall back to legacy generated documents only when no uploaded document exists.
- **Frontend:** Added shared `frontend/src/shared/utils/tenderDocuments.js` and `frontend/src/shared/components/UploadedBOQModal.jsx`, upgraded `TenderDocumentViewerPage` with multi-document tabs and non-PDF file download handling, updated Organisation `My Tenders` (`View PDF`, `Tender Document`, `BOQ`) and `TenderPrintPage`, and updated Investor `Browse Tenders`, `Saved Tenders`, `Tender Details`, `My Applications` (`Registered Tenders` & `Submitted Applications`), `Bid Status & History`, `Apply`, and public `TenderDetailsPage`.
- **Files changed:** `backend/organisation/tender_documents.py`, `backend/organisation/serializers.py`, `backend/organisation/views.py`, `backend/organisation/tests/test_tender_documents.py`, `backend/investor/serializers.py`, `backend/investor/views.py`, `frontend/src/shared/utils/tenderDocuments.js`, `frontend/src/shared/components/UploadedBOQModal.jsx`, `frontend/src/shared/components/TenderDocumentViewerPage.jsx`, `frontend/src/shared/components/TenderDocumentViewerPage.css`, `frontend/src/shared/components/BOQSheet.css`, `frontend/src/Organisation/pages/TenderDocumentPage.jsx`, `frontend/src/Organisation/pages/TenderPrintPage.jsx`, `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`, `frontend/src/Organisation/styles/organisation.css`, `frontend/src/Investor/components/InvestorTenderCard.jsx`, `frontend/src/Investor/pages/InvestorTenderDocumentPage.jsx`, `frontend/src/Investor/pages/InvestorWorkspacePages.jsx`, `frontend/src/Investor/pages/InvestorApplicationPage.jsx`, `frontend/src/Investor/styles/investor.css`, `frontend/src/main-website/page-2/TenderDetailsPage.jsx`, `AUDIT.md`.

### 2026-12-31 01:30 IST — Fix Step 1 select value display on Create Tender

- **Root cause:** In `frontend/src/Organisation/pages/CreateNewTenderPage.jsx`, `<form>` listened to both `onInput={markFormChanged}` and `onChange={markFormChanged}`. In Chromium + React 19, selecting an option in a `<select>` dispatches a native `input` event before `change`. `onInput` triggered `setFormRevision` before the controlled `<select>`'s own `onChange` updated `organisationDetails`, causing React to reconcile the controlled `<select>` back to its empty `""` placeholder before `change` arrived.
- **Fix:** Removed the redundant `onInput={markFormChanged}` handler on `<form>` while keeping React's unified `onChange={markFormChanged}` (which handles text inputs, textareas, checkboxes, and selects in the same event batch), and separated the `City / District` custom-entry wrapper from `<label>` (`div.organisation-field`) so the manual `<input>` and `<select>` do not share one `<label>` element.
- **Validation:** Vite production build passed (`787 modules transformed`). Headless Chrome verification against the built app confirmed selecting `Organisation Type` (`rwa` / `RWA / Housing Society`), `State`, and `City / District` immediately displays the selected option, populates state districts, persists across reload, and preserves Step 2 live typing/auto-save to `localStorage`.
- **Files changed:** `frontend/src/Organisation/pages/CreateNewTenderPage.jsx`, `AUDIT.md`.

### 2026-12-30 — Migrate local Django database to the new Supabase project

- Confirmed `backend/nleta_backend/settings.py` loads the repository-root `.env` with `python-dotenv`'s default `override=False`; no process-level overrides were present for `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, or `SUPABASE_STORAGE_BUCKET`. Django read the root `.env` configuration. The Supabase URL project reference matched the `postgres.<project-ref>` database username, and the database host used the Supabase session pooler in a different region from the previously audited database. No URL, password, or key was recorded.
- A read-only connection through `migrate --plan` succeeded. The reviewed plan applied all pending migrations for a fresh schema; it contained no table drops or raw data-deletion SQL. Obsolete framework fields were removed only from tables created earlier in this same migration sequence. Existing migration backfills and the singleton payment-configuration default ran; no users, tenders, or sample business records were created.
- All migrations applied successfully. `showmigrations` confirmed every migration is applied. Django system checks passed both before and after migration.
- Read-only Supabase Storage bucket metadata returned HTTP 200 and confirmed `nleta-private-documents` exists and is private. Django uses the verified new project URL, configured service-role key, and bucket; existing upload, signed-preview, download, replacement, and deletion logic was not changed. The bucket was not created or made public.
- Validation from `backend/`: `python manage.py check` passed before migration; `python manage.py migrate --plan` connected and displayed the reviewed plan; `python manage.py migrate --noinput` applied all migrations successfully; `python manage.py showmigrations` showed all migrations checked; `python manage.py check` passed after migration. A read-only Storage metadata request confirmed the configured bucket is private. No deployment was performed.
- **Manual Render follow-up:** update/check the Render service's `DATABASE_URL`, `SUPABASE_URL` (project root URL, not `/rest/v1/`), `SUPABASE_SERVICE_ROLE_KEY`, and `SUPABASE_STORAGE_BUCKET` against the new project; keep the bucket private. Verify the existing production email, allowed-origin, and secure-cookie settings in Render, then deploy through the normal approved process. Local `.env` values are not automatically copied to Render.

### 2026-12-23 — Remove Notices from primary navigation

- Removed the separate Notices item from the primary navigation in English and Hindi. Notices remain available in the Results page and other existing links to that section are unchanged.

### 2026-12-23 — Add temporary Vite environment diagnostics

- Added production-build-only diagnostics in `frontend/vite.config.js` showing whether `VITE_API_BASE_URL` and `VITE_FRONTEND_URL` came from `process.env` or `loadEnv`, their parsed origins and pathnames, and whether their origins match. The log does not include full variable values or unrelated environment variables; URL validation and build behavior remain unchanged.

### 2026-12-22 — Replace repeated category images and clarify notices

- Replaced reused category photos with distinct car-stacker, scissor-lift, moving-walk, and travelator images. Added source, artist, and CC BY-SA credits in the footer's image-attribution list; Lift AMC now uses the existing elevator-control-panel photo, while Hydraulic Lift retains the motor image.
- Added clear no-notice states to the homepage Latest Updates panel and Results page. The Notices navigation link now scrolls directly to the Latest Notices panel.
- At tablet/mobile widths, Latest Published Tenders now appears before Quick Links and Latest Updates.
- Validation: Vite production build passed (existing large-chunk advisory). Browser checks confirmed 10 unique category image URLs with 0 broken images, Notices navigation and empty-state visibility, homepage empty-state visibility, and tender-first order at 1024px and 375px. `git diff --check` passed. The local Django API was unavailable; these changes do not modify API or database behavior.

### 2026-12-22 — Remove auth pop-up and improve tender-load error

- Removed the global floating authentication-session error; login and registration form submission errors remain inline in their forms.
- Replaced the public homepage's plain tender-load failure text with a responsive illustration, friendly retry guidance, and a working Try again action.
- Validation: Vite production build and `git diff --check` passed. Browser checks confirmed no auth pop-up on Login or Home, the new error state on tender API failure, and successful recovery after retry. The real local API was unavailable during the final browser check.

### 2026-12-22 — Enable downloads for provided tender templates

- Mapped the NIT, Tender Document / Terms & Conditions, BOQ, Technical Specifications, and Scope of Work rows to the matching files in `frontend/src/documents`. The valid NIT `.docx` is used; the duplicate `.docs` file is not used.
- Drawings and Other Supporting Documents have no matching template in the folder, so their existing selected-file download behavior remains.
- Browser DOM verification confirmed five enabled template links with the expected download filenames. Vite build output included all five assets; no upload, submission, backend, or database behavior changed.

### 2026-12-22 — Verify Create Tender field progression and persistence

- A browser walkthrough with mocked Organisation profile and tender endpoints verified required-field blocking, the `UP` to `Uttar Pradesh` label, selected Organisation and tender dropdown values, state-change district clearing, four mandatory PDF upload gating, Review, and value retention when navigating back. The profile PATCH was mocked and tender writes were blocked; no request was sent to the live tender endpoint, and no production database record was created or changed.
- The NIT source DOCX was missing during the final dev-server check. Restored the exact 103,068-byte asset from the matching built file and confirmed its SHA-256; a browser reload then showed no import overlay.
- Four focused tests passed against the preserved `test_postgres` database using `--keepdb`: profile create/read/update, profile update retaining omitted fields, tender draft create/update and ownership, and tender reference sequencing. `python manage.py check` and `git diff --check` passed. These tests verified backend persistence in the isolated test database; no schema or migration changes were made.
- The production Vite build passed with same-origin proxy URL overrides (`VITE_API_BASE_URL` and `VITE_FRONTEND_URL` set to `https://nleta.org.in`). The real browser profile endpoint timed out after mocks were removed, so a live frontend-to-database write remains unverified. The original browser draft was restored.

### 2026-12-22 — Add NIT template download and tender-reference preview

- Connected the NIT row's Download control to the existing `frontend/src/documents/NLETA - Notice Inviting Tender (NIT) Form.docx` file. Other document rows retain their selected-file download behavior.
- The reference field now shows the organisation's latest tender reference and previews the next number using the existing daily initials/date/sequence format. This is a preview only; the backend continues to assign and confirm the authoritative number when the draft is saved. No reference-generation, backend, or database logic changed.
- Validation: Vite production build passed (777 modules; existing large-chunk advisory); built output includes the NIT DOCX. Browser fetch returned HTTP 200 and 103,068 bytes for the template, and showed previous reference `SWS1812202602` with expected next reference `SWS2212202601`. `git diff --check` passed.

### 2026-12-22 — Align tender upload and organisation location controls

- Removed Registration Number from the visible Organisation Details form and review card. The existing profile/database value is not deleted or overwritten; no backend or schema change was made.
- Added a State dropdown with Indian states/UTs. City / District is a dropdown showing the saved district plus an “Other / Enter manually” option so other district names remain supported without a hardcoded incomplete directory.
- Matched the upload table to the reference columns and layout: Yes/No requirement, Download inline with that badge, file chooser in Upload File, preview/delete controls in Status, and Add More in the last row. Other rows download their selected local file; the NIT row uses the template connected in the entry above.
- Validation: direct Vite production build passed (776 modules; existing large-chunk advisory); browser DOM check confirmed no Registration Number field, State and City/District selectors, five expected table headers, inline Download, seven file pickers, and Status actions. `git diff --check` passed. `npm run build` exited 1 without diagnostics in this environment; the direct Vite build succeeded.

### 2026-12-22 — Correct Create Tender edit and document controls

- Made the Organisation Details controls editable and save their values through the existing Organisation profile PATCH API when continuing and before submission. No new profile fields or API routes were added.
- Removed the No Tender Document Fee checkbox; an empty fee now submits as `null`.
- Added a Download icon/action in the Mandatory column for each document row. At that time, downloads used the selected local file and no blank templates were available; the NIT template download was added in a subsequent update above.
- Validation: seven focused Organisation tender/profile tests passed; Django system check passed; `makemigrations --check --dry-run` reported no changes; Vite production build passed with the existing large-chunk advisory. Browser DOM verification confirmed editable Organisation inputs, no fee checkbox, and seven Download actions.

### 2026-12-22 — Match Organisation Create Tender to the four reference stages

- Replaced the previous Create Tender UI with the four requested stages, the specified Organisation and Tender fields, the seven required document rows (including BOQ spreadsheet attachments), the review cards/checklist, and the exact declaration text. The form remains responsive and uses the existing profile, tender, attachment, and payment APIs.
- Removed `technical_specifications`, `other_eligibility`, `general_terms`, and bidder `required_documents` from the new form payload. The submit endpoint no longer requires these values. They remain optional model columns and are still returned for existing tenders; no database schema or migration changed. Serializer checks confirm none of these fields is required.
- Kept the existing profile-document gate, tender-reference generation, browser-local draft behavior, DRAFT creation, attachment upload, tender submit, Consultancy/Independent choice, and payment navigation. Document files are staged locally and uploaded through the existing attachment API before submit; Save as Draft still does not retain file contents.
- This entry supersedes the earlier Create Tender note below that excluded BOQ uploads: BOQ is now accepted as a tender attachment (PDF, XLS, or XLSX); the separate TenderBOQ workflow is unchanged.
- Validation: six focused Organisation tender tests passed, including attachment upload, serializer optionality, submission without the four values, legacy value preservation, and existing schedule validation. `python backend\\manage.py check` passed; `makemigrations --check --dry-run` reported no changes. The Vite production build passed with both API/frontend URLs set to the same non-local origin; the default local URL is correctly rejected for production builds. Existing large-chunk advisory remains.

### 2026-12-22 — Redesign Organisation tender creation form

- Reworked the Organisation create-tender page into the four screenshot stages: Organisation Details, Tender Details, Upload Documents, and Review & Submit. Organisation information is read from the existing profile API; existing tender fields, schedule checks, profile-document gate, reference generation, and Consultancy/Independent submission choices remain in use.
- Added NLETA lift/elevator work-type and selectable scope options, tender document fee / no-fee handling through the existing `tender_fee` field, an upload table with preview/replace/remove for locally selected files, review summaries, edit links, and a submission checklist.
- Selected tender documents use the existing private attachment API and are uploaded immediately before the existing tender submit endpoint. They are held only in page memory until Independent submission; browser Save as Draft remains localStorage-based and does not retain file contents. Re-select files after reopening a saved browser draft.
- BOQ creation and upload remain excluded; the existing Investor BOQ workflow is unchanged. No backend code, database schema, migrations, storage configuration, or post-submission payment/publication behavior was changed.
- Validation: Vite production build passed (existing large-chunk advisory); `python backend\\manage.py check` passed; `python backend\\manage.py makemigrations --check --dry-run` reported no changes; the existing `test_tender_attachments_include_inline_and_download_urls` test passed. The local browser redirected the unauthenticated page to `/login`, so the full authenticated form and payment flow were not manually exercised. No real file upload, submission, deployment, or payment was performed.

### 2026-12-22 — Add new tender equipment categories

- Removed Spare Parts from the public category cards and homepage work-category filter; added Car Stacker, Scissor Lift, Hydraulic Lift, Moving Walk, and Travelator.
- Added matching options to Organisation tender creation so tenders can be assigned these categories. Added public tender query filters for each; Moving Walk and Travelator also match each other's synonymous work-category values.
- No migration or database changes.
- Validation: the focused public category-filter test passed; `python backend\manage.py check` passed; the Vite production build passed with the existing large-chunk advisory.

### 2026-12-22 — Guard OTP Resend sender against Gmail fallback

- **Runtime trace:** `.env` sets `DEFAULT_FROM_EMAIL=info@nleta.org.in`; a fresh Django settings load resolves `settings.DEFAULT_FROM_EMAIL` to `info@nleta.org.in`. `settings.py` can otherwise resolve an empty `DEFAULT_FROM_EMAIL` to `EMAIL_HOST_USER`. The provider log confirms a Gmail sender was used by the failing process, but does not contain its full prior payload/address. `SERVER_EMAIL` is not configured in the project settings or used by the OTP delivery path.
- **OTP-only fix:** before building/sending, the OTP path now requires a non-empty raw `DEFAULT_FROM_EMAIL` matching Django's effective setting, validates it as an email, and rejects addresses outside `nleta.org.in`. It never uses the SMTP `EMAIL_HOST_USER` fallback. The serialized Resend JSON body is checked immediately before sending and its `from` must exactly equal `NLETA <{parsed settings.DEFAULT_FROM_EMAIL}>`.
- **Safe diagnostic:** immediately before `urlopen()`, logs only the sender address and its domain as parsed from the serialized JSON. API key, recipient, OTP, and full payload are not logged. Organisation SMTP notifications and global settings remain unchanged.
- **Regression coverage:** tests call the complete `issue_email_otp()` flow, inspect the JSON body passed to mocked `urllib.request.urlopen`, confirm `NLETA <info@nleta.org.in>` with a Gmail recipient, assert the safe sender-only diagnostic, and confirm the Gmail fallback is rejected before any HTTP request.
- **Validation:** `python backend\manage.py test accounts.tests --verbosity 1 --keepdb` passed all 18 account/OTP tests; `python backend\manage.py check` passed with no issues. No deployment or real email request was performed.

### 2026-12-22 — Correct signup OTP Resend sender address

- **Root cause:** Django settings resolve `DEFAULT_FROM_EMAIL` to `EMAIL_HOST_USER` when `DEFAULT_FROM_EMAIL` is empty. The repository `.env` has a Gmail `EMAIL_HOST_USER`, which explains a Gmail sender if the running Django process had an empty/stale/overridden `DEFAULT_FROM_EMAIL`. The current `.env` and a fresh Django settings load resolve the configured sender to `info@nleta.org.in`.
- **Change:** OTP Resend payload now uses display name `NLETA` and the address parsed from Django `settings.DEFAULT_FROM_EMAIL`; it does not hardcode the sender address. Expected payload value is `NLETA <info@nleta.org.in>`. The recipient field remains the signup email supplied by the user.
- **Regression test:** captured the actual mocked outgoing Resend JSON for a Gmail recipient and asserted the configured NLETA sender and unchanged Gmail recipient. Existing OTP/register/verify behavior is unchanged.
- **Previous sender:** legacy Gmail fallback was `NLETA e-Tender <EMAIL_HOST_USER>` (Gmail domain). The Resend log itself only identifies the `gmail.com` domain; the old process's full runtime setting cannot be read back from that log.
- **Validation:** `python backend\manage.py test accounts.tests --verbosity 1 --keepdb` passed all 17 account/OTP tests; `python backend\manage.py check` passed with no issues. No deployment or real email request was performed.

### 2026-12-22 — Allow auth request to receive Resend timeout response

- **Finding:** the frontend auth Axios timeout and the signup Resend HTTP timeout were both 10 seconds. A slow provider request could make the browser close the connection before Django returns its existing delivery error, consistent with the reported frontend "Cannot reach the authentication service" message and Django `Broken pipe` log.
- **Change:** increased the shared auth API client timeout to 15 seconds. The Resend request remains capped at 10 seconds; OTP handling and the existing generic delivery error remain unchanged.
- **Resend rejection remains separate:** HTTP 403 means Resend rejected the request. The app already logs the HTTP status and parsed provider error name/message without secrets; use that line to identify whether the active API key or sender/domain configuration is rejected. No SMTP fallback was added.
- **Validation:** `node ./node_modules/vite/bin/vite.js build` passed with production-shaped frontend origins (existing large-chunk advisory only); `python backend\manage.py test accounts.tests --verbosity 1 --keepdb` passed all 16 tests; `python backend\manage.py check` passed with no issues. A read-only local `/api/auth/csrf/` request returned 200 and a read-only database `SELECT 1` succeeded. No deployment or real email request was performed.

### 2026-12-22 — Add Resend request User-Agent header

- **Change scope:** the signup OTP Resend HTTPS request now sends `User-Agent: NLETA-E-Tender/1.0` explicitly alongside the existing Bearer authorization and JSON content headers.
- **Preserved behavior:** the Resend endpoint, 10-second timeout, sender, recipient, existing email payload/template, HTTPError diagnostics, generic frontend 503 response, and OTP workflow remain unchanged.
- **Test coverage:** the existing account resend-request assertion verifies User-Agent while retaining Authorization, Content-Type, HTTPS endpoint, POST method, sender, recipient, text, and HTML payload checks.
- **Validation:** `python backend\manage.py test accounts.tests --verbosity 1 --keepdb` passed all 16 account/OTP tests; `python backend\manage.py check` passed with no issues. No deployment or real Resend email was sent.

### 2026-12-22 — Add Resend HTTP rejection diagnostics

- **Change scope:** `_send_resend_email()` now handles `urllib.error.HTTPError` separately and reads a bounded 4 KB provider response body. It extracts string `name` and `message` fields safely when valid JSON is returned.
- **Logging:** logs only the HTTP status, provider error name, and provider error message through the Django `accounts.services` logger. API keys, recipient emails, OTP/code values, authorization headers, and complete request payloads are not logged. Known sensitive values are redacted if they appear in provider fields.
- **User response:** the existing generic `EmailDeliveryError` text remains unchanged and is still returned as HTTP 503 by the signup flow.
- **No behavioral change:** this diagnostic-only update does not alter OTP generation, expiry, attempts, pending registration, verification, database logic, settings, or frontend behavior.
- **Validation:** `python backend\manage.py test accounts.tests --verbosity 1 --keepdb` passed all 16 existing account/OTP tests; `python backend\manage.py check` passed with no issues. No deployment or real Resend email request was performed.

### 2026-12-22 — Replace signup OTP email delivery with Resend API

- **Change scope:** signup OTP email delivery now sends an HTTPS POST to `https://api.resend.com/emails` using the existing 5-digit OTP template. The Resend API key is read from `RESEND_API_KEY`, the sender is read from `DEFAULT_FROM_EMAIL`, and the recipient remains the existing signup/pending-registration email address. The HTTP timeout is 10 seconds. No OTP, API key, authorization header, or provider response is exposed in API responses or audit logs.
- **Preserved OTP behavior:** 600-second expiry, 5-digit code generation, resend cooldown and hourly send limit, wrong-attempt limit, pending-registration workflow, verified-email duplicate handling, and user creation only after successful OTP verification remain unchanged.
- **SMTP dependency finding:** backend-wide search found SMTP/Django mail usage in Organisation notification delivery (`backend/organisation/email_notifications.py`) and its retry command/tests. Therefore the existing SMTP settings and Organisation notification mail code were preserved. No SMTP configuration was removed.
- **Resend handling:** non-2xx or failed HTTP responses raise the existing `EmailDeliveryError`/`EmailConfigurationError` handling and return the existing 503 signup response shape. Challenge code/hash, expiry, sent timestamp, and send success state are updated only after a successful 2xx Resend response.
- **Environment variables:** `RESEND_API_KEY` and `DEFAULT_FROM_EMAIL=info@nleta.org.in` are used directly. No `.env` value or secret was changed or recorded in this audit.
- **Tests:** `python backend\manage.py test accounts.tests --verbosity 1 --keepdb` passed all 16 focused account/OTP tests. Coverage includes mocked Resend success, sender/recipient, Bearer authentication header, HTTPS POST endpoint, provider-neutral Resend failure handling, OTP generation/formatting, 600-second expiry, wrong-attempt limits, resend cooldown, pending registration, and verification. `python backend\manage.py check` passed with no issues.
- **Manual deployment:** Render must have `RESEND_API_KEY` configured and its sender domain/address must be valid for `DEFAULT_FROM_EMAIL`; no real email was sent during automated tests.

### 2026-12-19 — Bound local Supabase PostgreSQL connections and recheck storage

- **Pooler diagnosis:** the local `DATABASE_URL` parses to Supabase's `aws-1-ap-northeast-2.pooler.supabase.com:5432` session-pooler endpoint and the `postgres.<project-ref>` username format. `dj-database-url` parsed host/port correctly. The URL had no explicit `sslmode`; local `DEBUG=True` meant settings previously forced SSL only in production. Psycopg did negotiate TLS with its default mode, and a fresh connection using either the configured URL or `sslmode=require` succeeded. The previously observed `SSL error: unexpected eof while reading` was not reproducible in bounded checks; the pooler closed an earlier connection, but provider-side logs are unavailable to establish why.
- **Database configuration fix:** Supabase hosts now use `sslmode=require` locally; any stronger TLS mode already specified locally is preserved. The existing production behavior still requires SSL. Supabase connections also have a 10-second `connect_timeout`. `CONN_MAX_AGE=0` remains unchanged: Django closes connections per request, so stale persistent connections and disabled health checks are not the cause in this configuration. No pooler host, port, user, password, or database data was changed.
- **Storage verification:** the configured bucket remains private. The database key for Organisation profile 1 remains under `organisation/1/logo/...`; it is not `/private-files/profile/1/logo/`, which is the Django API route. A fresh signed read of the saved object returned HTTP 200 `image/png` (158,398 bytes). The earlier 404 came from the malformed local Supabase base URL already corrected in the preceding entry; no existing object was overwritten or deleted.
- **Python environment:** the runserver executable is Anaconda Python 3.13 with user-site packages enabled. Django 5.2.18, psycopg 3.3.10, and dj-database-url 2.3.0 load from the user's Python 3.13 site-packages, while python-dotenv 1.1.0 and cryptography 46.0.3 load from Anaconda. These versions satisfy `backend/requirements.txt`; the repository has no Python-version or interpreter pin, and `.vscode/settings.json` does not select an interpreter. This explains the mixed paths, but no evidence ties it to the transient pooler EOF. No packages were upgraded or replaced.
- **Local verification:** `python backend\manage.py check` passed; `SELECT 1` succeeded over TLS with the new `sslmode=require`/10-second timeout settings; the saved logo signed and downloaded successfully. The preceding entry records successful authenticated API upload, image display, preview, download, and required/optional application-document retrieval tests. Frontend build was not rerun because no frontend files changed.
- **Still unverified / local server state:** the transient pooler EOF cause remains unverified without Supabase pooler logs. The Vite frontend is still running, but the Django runserver shell was stopped by the user; port 8000 has no listener, so the browser's current `ERR_CONNECTION_REFUSED` is expected until the user restarts Django. No background command was started for this follow-up, and nothing was pushed or deployed.
- **Files changed in this follow-up:** `backend/nleta_backend/settings.py` and `AUDIT.md`.

### 2026-12-19 — Fix local Supabase Storage URL and verify upload flows

- **Confirmed local root cause:** the ignored repository-root `.env` set `SUPABASE_URL` to the Supabase REST endpoint ending in `/rest/v1/`. All affected upload and signed-read paths share `organisation.services`, which appends `/storage/v1/...`; this produced malformed `/rest/v1/storage/v1/...` requests. Supabase returned HTTP 404 `Invalid path specified in request URL` for the configured base. This was a URL configuration error, not evidence that the stored object keys were missing.
- **Fix:** changed only the local `.env` value to the project root URL, as already specified in `.env.example`. The `nleta-private-documents` bucket is reachable with the configured server credential and reports `public: false`. No source storage paths, bucket permissions, database values, or existing files were changed.
- **Verified existing objects:** after correcting the URL, both saved Organisation logos, the saved Investor profile image, and all five current Investor documents signed and downloaded successfully from their existing database keys. The restarted local public-logo endpoint returned HTTP 200 `image/png` with 158,398 bytes; the logo also opened as an image in the local browser.
- **End-to-end local API verification:** authenticated Django APIClient requests uploaded a real existing PNG as an Organisation logo and Investor profile image, then displayed/retrieved each through its application endpoint. Investor document upload returned 201; inline preview and download both returned the exact 125-byte test PDF. Required and optional application-draft uploads both returned 201, their stored paths retrieved the exact test bytes, and the draft GET listed both documents.
- **Cleanup and privacy:** only uniquely generated diagnostic Supabase objects were deleted. Temporary test users, profiles, tender, registration, uploaded document rows, and their linked audit row were removed; a follow-up query found no probe accounts. The bucket remains private. The first endpoint harness attempt hit a transient PostgreSQL connection loss before upload; the database recovered and the subsequent full endpoint run passed.
- **Validation:** `python backend\manage.py check` passed. A live read-only bucket metadata probe returned HTTP 200 and confirmed the bucket is private; the malformed configured-base probe reproduced HTTP 404. Authenticated APIClient endpoint tests passed using temporary test users. A subsequent shared local browser login returned HTTP 200; the tender cards displayed Organisation logos and the Investor signed-image endpoint returned HTTP 200. The runserver separately logged one PostgreSQL `SSL error: unexpected eof while reading` during a public tender-list request at 20:09; later tender requests returned HTTP 200. `Broken pipe` notices indicate clients closed connections before Django finished writing and were interleaved with successful requests; they did not reproduce a storage 502. No deployment, push, or production verification was performed.
- **Files/config changed for this follow-up:** local ignored `.env` and `AUDIT.md` only. No deployment is needed for this local configuration correction; restart local Django after changing `SUPABASE_URL`.

### 2026-12-19 — Stop production API bypass and add NLETA tab icon

- **Confirmed API cause:** the deployed Vercel JavaScript bundle embeds `https://nleta-e-tender.onrender.com/api` as its shared Axios base, while all five frontend Axios clients use that shared value. This bypasses the existing Vercel `/api/*` rewrite. Public tender JSON also emits absolute Render logo URLs and the tender-card mapper previously passed them directly to `<img>`, bypassing the proxy even if API requests were same-origin.
- **Fix:** production clients now derive `/api` from the current page origin; production build configuration rejects a `VITE_API_BASE_URL`/`VITE_FRONTEND_URL` origin mismatch. Tender-card logo URLs pass through `apiFileUrl()` so absolute Render API links are rewritten to the same-origin proxy. Local development continues to use its configured backend origin.
- **Confirmed production observations:** live Vercel proxy `GET /api/auth/csrf/` and `/api/public/tenders/` return 200; the CSRF cookie is `SameSite=None; Secure`. Anonymous protected profile/document/draft requests return 403 as expected for session-protected routes. The public Organisation logo endpoints returned 502 before this local follow-up; this does not establish that their object keys are missing.
- **Unverified production storage/auth causes:** Render logs and production runtime environment values were unavailable, so the local `/rest/v1/` misconfiguration has not been confirmed in Render. Production upload/retrieval failures and the reported authenticated 401 still require production-side logs and authenticated verification. No production authenticated upload was performed.
- **Tab icon:** the live page had no favicon declaration and `/favicon.ico` served the SPA HTML. Added `frontend/public/favicon.png`, a 64×64 derivative of the existing NLETA logo, and referenced it from `frontend/index.html`.
- **Regression coverage:** added failure tests for Organisation logo upload and Investor profile-image upload, profile-image signing, company-document upload, and application-draft document upload; they assert stored paths and existing records remain unchanged on storage errors. Existing tests cover successful uploads, signed/private retrieval, owner scoping, and application-document submission.
- **Files changed:** `frontend/src/config/env.js`, `frontend/src/shared/utils/tenderService.js`, `frontend/vite.config.js`, `frontend/index.html`, `frontend/public/favicon.png`, `backend/organisation/tests/test_organisation.py`, `backend/investor/tests/test_investor.py`, `AUDIT.md`, and `DEPLOYMENT.md`.
- **Validation:** Django `check` passed. Five focused new storage failure regressions passed. The full backend run discovered 197 tests but ended with 4 failures and 13 errors: most Organisation errors followed PostgreSQL reporting `server closed the connection unexpectedly` / `the connection is closed`; the four assertion failures were in unrelated Admin payment and Investor BOQ/registration tests. `npm run build` passed with both Vite values set to the frontend origin and the Windows `ComSpec` script shell configured; a direct Vite build also passed. Output checks confirmed the Render API base is absent, `location.origin` is used, and the favicon is included. A production build with a direct Render API origin was correctly rejected. The existing >500 kB chunk-size advisory remains. No fix is claimed for the unverified Supabase failures.
- **Deployment/recovery:** set Vercel Production `VITE_API_BASE_URL` and `VITE_FRONTEND_URL` both to `https://nleta-e-tender.vercel.app`, rebuild/redeploy Vercel, and verify requests use same-origin `/api/*`. The favicon ships with that build. Inspect Render logs and verify existing private Supabase bucket settings/object keys without changing them; restore/re-upload only verified-missing objects from authorized sources. Never make the bucket public or delete existing records/files. Verify the reported 401 using the authenticated browser session.

### 2026-12-19 — Fix production organisation logos and cross-site login cookies

- **Organisation logos:** The live public logo endpoints for organisation profiles 4 and 1 returned HTTP 502. The endpoint loads the `logo` field's stored object key and signs that exact key in the configured private Supabase bucket; the reported Supabase HTTP 404 means the object is absent at that bucket/key. The upload path used the generic `store_organisation_file()` helper, which could fall back to local `FileSystemStorage` when Supabase returned no object. A local upload on Render can later disappear, leaving a database key that cannot be signed from Supabase. Production database and bucket records were not accessible, so the precise history of each missing object or a possible bucket-name mismatch is unverified.
- **Logo fix:** Organisation logo uploads now write directly to Supabase and update the database only after Supabase confirms the object key. Missing storage returns an explicit 503 and failed uploads do not overwrite the previous logo. Public logo access remains unauthenticated only for organisations with a published/active tender and uses short-lived signed URLs; confidential files and the bucket remain private. Recovery is non-destructive: verify the bucket and record key, then re-upload the image through the Organisation profile; if unavailable, recover it from an authorized backup. Existing objects are not deleted.
- **Login CSRF:** A live GET to `/api/auth/csrf/` returned 200 but set a `SameSite=Lax` CSRF cookie without `Secure`. The production settings previously defaulted SameSite to `Lax`; the Render Blueprint already specified secure `None` cookies, so the live service configuration/release was not applying those values (or another runtime value overrode them). The frontend already used `withCredentials` and sent `X-CSRFToken`, but called the `onrender.com` API directly from `vercel.app`; the browser therefore omitted the cross-site Lax cookie.
- **Login fix:** Production Django settings now enforce `SameSite=None` and `Secure=True` when `DJANGO_DEBUG=False`. Vercel now rewrites same-origin `/api/*` requests to Render. CSRF middleware, token validation, credentialed requests, authentication rules, and private storage access remain enabled.
- **Changed files:** `backend/organisation/views.py`, `backend/organisation/tests/test_organisation.py`, `backend/nleta_backend/settings.py`, `backend/accounts/test_cors.py`, `frontend/vercel.json`, `DEPLOYMENT.md`, and `AUDIT.md`.
- **Local verification:** `python backend\manage.py check` passed; eight focused logo/CORS/CSRF tests passed using the existing PostgreSQL test database; a production-shaped settings probe remained `None/True` even when stale `Lax`/`False` environment values were supplied; the Vercel JSON parsed; the frontend production build passed with the Vercel same-origin API origin; `git diff --check` passed. Vite emitted the existing >500 kB chunk advisory.
- **Production verification and deployment:** Before these changes were deployed, live Render probes confirmed the logo 502s and the CSRF cookie attributes above. No post-change production verification has been performed. Set/confirm Render `DJANGO_DEBUG=False` and deploy the backend; set Vercel Production `VITE_API_BASE_URL=https://nleta-e-tender.vercel.app` and deploy the frontend. Confirm the Vercel rewrite hostname and the private Supabase bucket/key before performing any logo re-upload.

### 2026-12-19 — Make production Vercel CORS origin explicit

- Added `https://nleta-e-tender.vercel.app` to the Django CORS and CSRF trusted-origin lists independently of environment-variable parsing; configured additional origins remain supported as comma-separated values.
- Kept credentialed CORS enabled, retained the existing `CorsMiddleware` placement before `CommonMiddleware`, and preserved secure cookie, SameSite, CSRF, and authentication settings. `django-cors-headers` was already installed in `backend/requirements.txt`; the Render Blueprint already declares both production origin variables.
- Added focused tests for the production allowlist, middleware ordering, rejection of an untrusted origin, and credentialed OPTIONS preflight headers.
- Validation: `python backend\manage.py check` passed; `python backend\manage.py test accounts.test_cors --verbosity 2` passed all four tests. Live, unauthenticated probes of Render's OPTIONS tender-list and GET session endpoints returned no `Access-Control-Allow-Origin` header before this change. The deployed service must receive this code and be redeployed before the production fix can be verified.

### 2026-12-18 — Fix Render static collection configuration

- Made `STATIC_ROOT = BASE_DIR / 'staticfiles'` unconditional alongside `STATIC_URL`, leaving the existing production static storage configuration unchanged.
- Confirmed WhiteNoise middleware is already configured exactly once immediately after Django `SecurityMiddleware`; no middleware change was needed.
- Confirmed `render.yaml` already pins `PYTHON_VERSION` to `3.13.4`; no Render configuration change was needed.
- Validation: `python manage.py check` passed with no issues; `python manage.py collectstatic --noinput` copied 163 static files successfully.

### 2026-12-18 — Consolidate local configuration into root .env

- Merged the pre-existing `backend/.env` and Vite's `env/.env.development` into the ignored repository-root `.env`. Parsed values for every pre-existing assignment were compared after the merge; all matched before the redundant source files were removed. No values were displayed or written to this audit.
- Django now loads the root file; Vite's `envDir` also points to the repository root and explicitly exposes only `VITE_*` values. Production builds reject localhost backend URLs.
- Replaced the multiple committed example files with the single safe root `.env.example`. Updated setup/error guidance and the Render/Vercel deployment instructions.
- Validation: Django checks passed from the root configuration; the local `/api/auth/csrf/` request returned 200 with the localhost CORS origin, credential permission, and CSRF cookie; Vite returned localhost API/frontend values and did not expose backend environment variable names. Supabase storage settings were present. The production build passed with a test Render origin and the bundle was checked for backend secrets, localhost API URLs, and duplicate `/api/api`. Build retains the existing large-chunk advisory.
- Production still requires the actual Render URL in Vercel and production secrets in Render's dashboard; deployed authentication and storage were not tested.

### 2026-12-18 — Centralized local and production frontend environments

- Reused Vite's existing `envDir` (`env/`) and the existing `src/config/env.js`; local development reads ignored `env/.env.development`, and Vercel production reads its Production environment variables (with ignored `.env.production` supported locally if configured).
- Centralized all five Axios clients, document preview/download URLs, and BOQ downloads on the normalized `VITE_API_BASE_URL`. The config appends `/api` once, supports a supplied `/api` suffix, rejects malformed/non-HTTP URLs, and requires a production backend URL instead of falling back to localhost.
- Removed duplicate `VITE_AUTH_API_BASE_URL` handling and scattered per-client backend fallbacks. Corrected the development example, added a safe `env/.env.example`, and retained the Vercel production example as a placeholder template.
- Configured local Vite at `http://localhost:5173` and Render CORS/CSRF origins for `https://nleta-e-tender.vercel.app`; existing secure cookie behavior remains enabled.
- Verification: local Vite server returned the transformed config with `http://localhost:8000/api` and no Render URL; Django local CORS/CSRF checks passed. Production build with a test Render origin passed; generated JS contained that origin, with no localhost backend, `127.0.0.1:8000`, or `/api/api`. A production build without `VITE_API_BASE_URL` correctly failed early. All five Axios clients use `env.apiBaseUrl`, file links use `apiFileUrl`, and source scan found no direct `fetch` calls or scattered backend origins. Render Blueprint YAML parsed successfully. Build retains the existing large-chunk advisory.
- Remaining manual setup: enter the actual Render service URL as Vercel `VITE_API_BASE_URL`; populate Render database, SMTP, and Supabase secrets. Live browser cookie/login/upload checks require the deployed services.

### 2026-12-18 — Render and Vercel deployment preparation

- Added a Render Blueprint for the Django API, with production WSGI serving, static collection, secure-cookie/HTTPS environment settings, and a pre-deploy migration command.
- Added WhiteNoise static-file serving and Gunicorn dependencies; Django now recognizes Render's forwarded HTTPS and generated hostname.
- Added Vercel SPA routing and made the frontend use `VITE_API_BASE_URL` as the fallback for all API clients, including authentication.
- Documented existing Supabase, SMTP, cross-origin cookie/CSRF, Admin bootstrap, and launch-validation requirements in `DEPLOYMENT.md`.
- Validation: Django checks passed with production-shaped settings; `collectstatic --dry-run` passed; the Vercel config parsed as JSON; the Vite production build passed with a test Render API URL and the URL was confirmed in the generated bundle (existing large-chunk advisory remains). Render Blueprint validation requires the Render platform/CLI.
- No cloud deployment, production migration, or database write was performed. Tender-opening reminder scheduling remains a separate deployment task.

### 2026-12-18 — Render Investor tender card dates in IST

- Updated the Investor tender card's bid-deadline formatter to parse the ISO timestamp and format it explicitly in `Asia/Kolkata`. Applied the same explicit timezone to registration-deadline/opening-time displays in the card, including its confirmation text and tooltip.
- No phase, registration, payment approval, application eligibility, bid validation, scheduling, or database behavior changed.
- Validation: Node formatting assertions confirmed `16:20Z` displays as `9:50 pm IST` and `15:47Z` as `9:17 pm IST`; Vite production build passed (existing large-chunk advisory remains). No frontend test runner or focused test files are configured.
- Files changed: `frontend/src/Investor/components/InvestorTenderCard.jsx` and `AUDIT.md`.

### 2026-12-18 — Show Investor registration deadlines

- Added an explicit Registration deadline to Investor tender cards, tender details, registration confirmation/payment views, dashboard upcoming-deadline table, registered-tender and application cards, and application status history. Kept the bid submission deadline separately labeled.
- Reused the existing tender `bid_submission_start` as the registration cutoff. Added that date to the Investor application-list, application-detail, and bid-history responses where it was not previously included. No model changes or database migration were required.
- Validation: focused API regression test passed; Django system check passed; Vite production build passed (existing large-chunk advisory remains).
- Files changed: `backend/investor/views.py`, `backend/investor/tests/test_investor.py`, `frontend/src/Investor/components/InvestorTenderCard.jsx`, `frontend/src/Investor/pages/InvestorRegistrationPaymentPage.jsx`, `frontend/src/Investor/pages/InvestorPaymentsPage.jsx`, `frontend/src/Investor/pages/InvestorApplicationPage.jsx`, `frontend/src/Investor/pages/InvestorWorkspacePages.jsx`, `frontend/src/Investor/pages/Dashboard/InvestorDashboard.jsx`, and `AUDIT.md`.

### 2026-12-18 — Separate Investor registration and Organisation publication fees

- Moved the estimated-tender-value fee bands to Investor tender registration. New registration requests save the calculated fee immediately; Admin reviews the payment proof rather than assigning the Investor's fee. The settings page and API now identify the schedule as Investor Registration Fee Settings, while the existing persisted settings key and legacy route remain supported.
- Organisation tender submissions now wait for Admin to assign the publication fee in the Admin payment queue. The Organisation sees the assigned amount and can submit payment evidence only after assignment. Admin fee assignment is limited to eligible unpaid tender-payment records and cannot alter a fee after payment evidence has been submitted.
- Restored a dedicated Organisation Fees tab in Admin Payment Management for submitted tender fee assignment, separate from payment-proof verification and Investor fee settings. Clarified the Organisation's final submit button and added a Refresh payment status action so the assigned fee can be loaded after Admin sets it.
- Updated Investor, Organisation, and Admin payment wording and controls to reflect the separate workflows. Existing assigned fees are not silently overwritten. No model changes or database migration were required.
- Validation: seven focused fee-workflow regression tests passed using the existing PostgreSQL test database with `--keepdb`; the three Organisation fee-assignment/payment/publication workflow tests passed again after restoring the Admin section; `python manage.py check` passed; Vite production build passed (existing large-chunk advisory remains).
- Files changed: `backend/admin_panel/tender_fees.py`, `backend/admin_panel/views.py`, `backend/admin_panel/urls.py`, `backend/admin_panel/tests/test_admin_panel.py`, `backend/investor/views.py`, `backend/investor/tests/test_investor.py`, `backend/organisation/views.py`, `backend/organisation/urls.py`, `backend/organisation/tests/test_organisation.py`, `frontend/src/admin/pages/Payments/TenderFeeSettingsSection.jsx`, `frontend/src/admin/pages/Payments/PaymentApprovalsPage.jsx`, `frontend/src/admin/pages/Payments/InvestorRegistrationPaymentsSection.jsx`, `frontend/src/admin/pages/Payments/PaymentSettingsSection.jsx`, `frontend/src/Organisation/pages/CreateNewTenderPage.jsx`, `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`, `frontend/src/Investor/components/InvestorTenderCard.jsx`, `frontend/src/Investor/pages/InvestorRegistrationPaymentPage.jsx`, and `AUDIT.md`.

### 2026-12-18 — Organisation tender creation draft autosave

- Added account-scoped browser autosave for the complete tender form, including named fields, department/division selection and its custom Other value, checklists, wizard step, equipment/manpower rows, EMD, and payment stages. Draft values restore on reload; the selected department now remains visible in its dropdown. Added an explicit Save draft action; successful tender submission clears the local draft.
- Unified Equipment type, Current condition, Department / division, and Payment terms on the same controlled picker so a choice is shown in the closed control. Fixed autosave dependencies so Payment terms and EMD choices also trigger immediate persistence.
- Drafts use browser `localStorage` for the same signed-in Organisation and browser; they are not server-side or cross-device drafts. No backend changes or database migrations were required.
- Validation: Vite production build passed. Shared-browser click-and-reload tests confirmed the selected department, equipment condition, and payment term remain displayed; earlier reload tests also restored custom Other values, checklists, equipment/manpower rows, EMD amount, payment stage, and the current wizard step. The shared browser also showed an Organisation profile/documents request warning; that separate issue was not changed here.
- Files changed: `frontend/src/Organisation/pages/CreateNewTenderPage.jsx`, `frontend/src/Organisation/styles/organisation.css`, and `AUDIT.md`.

### 2026-12-18 — Investor registration fee assignment error

- Fixed Admin assignment of an Investor tender registration fee: the PATCH view referenced `PaymentFeeUpdateSerializer` without importing it, causing a `NameError` and the UI's generic “Could not assign the registration fee” message. Added the missing import; fee validation and assignment behavior are unchanged.
- Added a focused API regression test that verifies the fee, pending-payment status, Investor notification and Admin audit entry are saved.
- No model changes or database migration were required.
- Validation: the targeted test passed using the existing PostgreSQL test database with `--keepdb`; `python manage.py check` passed. The initial test invocation without `--keepdb` was blocked because `test_postgres` already existed; no database was deleted.
- Files changed: `backend/admin_panel/views.py`, `backend/admin_panel/tests/test_admin_panel.py`, and `AUDIT.md`.

### 2026-12-18 — Admin payment verification timeout and safe retry

- Extended the Admin payment-approval request timeout to 60 seconds so it can accommodate publication-document generation and private-storage uploads. Network/timeout failures now say the result could not be confirmed and direct Admins to refresh the payment list, instead of implying the payment definitely failed.
- Made a repeated approval request return the already-approved payment without repeating publication, notifications, audit records, or payment history. This safely handles a retry when the first response was delayed or lost.
- No model changes or database migration were required.
- Validation: three focused approval/publication, idempotent-retry, and storage-failure rollback tests passed with `--keepdb`; Django system check passed; Vite production build passed (existing large-chunk advisory remains).
- Files changed: `frontend/src/admin/services/adminApi.js`, `frontend/src/admin/pages/Payments/PaymentApprovalsPage.jsx`, `backend/admin_panel/views.py`, `backend/admin_panel/tests/test_admin_panel.py`, and `AUDIT.md`.

### 2026-12-18 — Organisation Profile page load reliability

- The Organisation Profile page no longer blocks profile rendering on a parallel `/organisation/profile/documents/` request. The profile endpoint already serializes the documents, required-document checklist, and completion/verification statuses, so initial load and refresh now use that single response. Document endpoints remain in use for document changes.
- No model changes or database migrations were required. Validation: direct Vite production build and `python manage.py check` passed; the matching Organisation account was not available for browser verification.
- Files changed: `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx` and `AUDIT.md`.

### 2026-12-18 — Shared profile-photo rendering

- Added a reusable authenticated `ProfileAvatar` renderer and applied it to Organisation and Investor account avatars, the Organisation profile page, the Investor profile page, and investor avatars shown in Organisation/Admin bid views. Organisation account menus now load the saved organisation logo and refresh it immediately after profile uploads; Investor menus refresh after upload as well.
- Fixed the Investor image resolver to request signed-image metadata for both own-profile and bid-scoped image URLs, then load local files through the authenticated download API when needed.
- Organisation profile logos were serialized as private-file URLs without `inline=1`, while the private-file endpoint defaults to attachment delivery. Added inline display mode for Organisation and public tender logo URLs; the Organisation profile image now loads through the authenticated API rather than a raw `<img src>` request.
- No model changes or database migrations were required. Admin accounts do not currently have a profile-image upload field; their own avatar remains the initials fallback, while the shared Investor image renderer is used for Investor photos in Admin views.
- Validation: Django system check passed; Pylance found no syntax errors in changed Python serializers and tests; direct Vite production build passed (777 modules; existing >500 kB chunk advisory remains). A no-database serializer check produced `?inline=1` for both Organisation profile and public tender logo URLs. Database-backed tests were not run because of the configured test-database teardown issue recorded earlier. The integrated browser redirected to a different authenticated account, so the specific uploaded Organisation profile image was not visually verified there.
- Files changed: `backend/organisation/serializers.py`, `backend/organisation/tests/test_organisation.py`, `backend/investor/serializers.py`, `backend/investor/tests/test_investor.py`, `frontend/src/shared/components/ProfileAvatar.jsx`, `frontend/src/shared/components/OrganisationProfileMenu.jsx`, `frontend/src/shared/styles/global.css`, `frontend/src/Investor/components/InvestorProfileAvatar.jsx`, `frontend/src/Investor/components/InvestorProfileMenu.jsx`, `frontend/src/Investor/pages/InvestorWorkspacePages.jsx`, `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`, `frontend/src/Organisation/styles/organisation.css`, and `AUDIT.md`.

### 2026-12-18 — Investor application status tracker and neutral BOQ route

- Removed the Investor-facing Technical Bid upload page and the old standalone Technical / Financial Bid page routes. Legacy `/investor/technical/*` and `/investor/financial/*` URLs now redirect to My Applications.
- Added a Status action to submitted applications and a per-application progress view, with a history view listing every submitted tender. Progress is derived from the investor's saved bid status, financial-evaluation-finalised flag, and an approved TenderAward; result details are shown only after an award is approved (or when that investor's own bid is disqualified). No bidder prices or evaluation amounts were added to the status response.
- Preserved BOQ filling, draft, download, and submission. Application BOQ access now uses `/investor/applications/<application-id>/boq`; legacy financial-page URLs do not expose the BOQ. Also corrected the BOQ page's submitted-workbook download handler scope so the existing download action can run.
- The status API now returns application/tender identifiers, organisation name, BOQ availability, and a concise stage/message. It uses existence checks for BOQ and submitted financial data, and only selects the award status/selected bid needed for tracking. No model or API submission contract changed; no database migration is required or applied.
- Validation: Django system check passed; Pylance found no syntax errors in `backend/investor/views.py`; the ORM status-query relation paths generated successfully without a database-backed test. Direct Vite production build passed (776 modules; existing >500 kB chunk advisory remains). `npm run build` exited with code 1 without diagnostic output, so the equivalent direct Vite build was run successfully. Shared-browser verification was interrupted when active user input switched the browser to the Organisation Financial Evaluation page; no Investor UI interaction is claimed as verified.
- Files changed: `backend/investor/views.py`, `frontend/src/Investor/config/investorNavigation.js`, `frontend/src/Investor/pages/InvestorWorkspacePages.jsx`, `frontend/src/Investor/pages/InvestorApplicationPage.jsx`, `frontend/src/Investor/routes/InvestorRoutes.jsx`, `frontend/src/Investor/styles/investor.css`, and `AUDIT.md`.

### 2026-12-18 — Remove standalone Investor bid queues

- Removed the separate Technical Bid and Financial Bid navigation entries and their Hindi labels from Investor Bid Management.
- The standalone `/investor/technical` and `/investor/financial` queue URLs now redirect to My Applications. Kept application-specific `/technical/:bidId` and `/financial/:bidId` routes because they support existing submitted-application technical documents and the required confidential BOQ editing/submission workflow. Updated their back navigation to My Applications.
- No database/model changes were made; no database migration is needed or applied.
- Restored the `FiFileText` icon import still used by the Investor Tender Management navigation heading after removing the two submenu entries; this fixed the startup `ReferenceError`.
- Validation: Vite production build passed (776 modules; existing large-chunk advisory remains). No backend or database schema changes were made.
- Files changed: `frontend/src/Investor/config/investorNavigation.js`, `frontend/src/Investor/routes/InvestorRoutes.jsx`, `frontend/src/Investor/pages/InvestorWorkspacePages.jsx`, and `AUDIT.md`.

### 2026-12-18 — EMD conditional input and optional standards controls

- Updated only the Organisation Create Tender commercial/technical controls: selecting Yes for EMD opens a bordered amount-entry box beside the selector on wide screens (stacked on mobile). The EMD choice itself remains optional; No or no selection hides the amount and does not block proceeding. Yes still requires a positive amount, and an entered amount is submitted only when Yes is selected.
- Simplified Required Standards & Certifications to compact optional checkbox groups. Removed per-certification Mandatory/Optional dropdowns and validation that blocked progress when no options or Other details were selected. Other detail fields are optional; selected options, including an unspecified Other choice, continue to be saved through the existing tender text fields.
- No model or API schema changed. Existing nullable `emd_amount` and text requirement fields already persist these values, so no database migration is required or applied.
- Validation: Django system check passed; `makemigrations --check --dry-run` reported no changes; Vite production build passed (776 modules; existing large-chunk advisory remains). Browser interaction was not available for this change.
- Files changed: `frontend/src/Organisation/pages/CreateNewTenderPage.jsx`, `frontend/src/Organisation/styles/organisation.css`, and `AUDIT.md`.

### 2026-12-18 — EMD selector interaction fallback

- Replaced the native EMD dropdown with explicit Yes / No buttons so selection updates immediately and the amount box is driven directly by the selected state. Neither button is preselected; both remain optional. The existing hidden form value preserves the current backend submission contract.
- No migration is required because the Tender model/API fields are unchanged.
- Validation: Django system check passed, `makemigrations --check --dry-run` reported no changes, and Vite production build passed (776 modules; existing large-chunk advisory remains). The shared browser showed the old dropdown still selected its placeholder; verification clicks were interrupted by active user input, so the new button interaction itself was not re-tested there.

### 2026-12-16 — Estimated-value Organisation tender fee schedule

- Replaced the per-tender Admin fee assignment workflow with a saved, Admin-editable seven-band fee schedule in the existing `PlatformSetting` store. Defaults are ₹2,000 up to ₹10 lakh; ₹3,000 above ₹10–20 lakh; ₹4,000 above ₹20–30 lakh; ₹5,000 above ₹30–40 lakh; ₹6,000 above ₹40–50 lakh; ₹7,000 above ₹50 lakh–₹1 crore; and ₹10,000 above ₹1 crore. Individual fee assignment now returns HTTP 409.
- Organisation tender publication now requires an estimated tender value and calculates the fee from the saved schedule. The Create Tender form previews the fee as the estimate changes. Unpaid payments recalculate when payment details are loaded and before proof submission; fees stop changing after payment evidence is submitted.
- Removed Relevant Experience Categories from the Organisation form and its new submission payload without deleting the existing Tender field or historical saved values. Merged Applicable Standards and Required Certifications into one form section while continuing to save to the existing `inspection_requirements` and `required_certifications` fields. Existing required tender fields remain required.
- Updated Organisation and Admin payment wording for automatic publication fees. No model changes or database migration were required.
- Validation: Django system check passed; three focused fee-calculation/validation tests passed without database access; changed Python files compiled successfully; direct Vite production build passed (776 modules; existing large-chunk advisory remains). The repository `npm run build` wrapper exited with code 1 without diagnostic output; direct invocation of the same installed Vite build succeeded. Database-backed workflow tests and live browser/UI interaction were not run to avoid touching the configured PostgreSQL test database; persistence and payment-proof flows therefore remain integration-unverified.
- Files changed: `backend/admin_panel/tender_fees.py`, `backend/admin_panel/serializers.py`, `backend/admin_panel/views.py`, `backend/admin_panel/urls.py`, `backend/admin_panel/tests/test_tender_fees.py`, `backend/admin_panel/tests/test_admin_panel.py`, `backend/organisation/models.py`, `backend/organisation/views.py`, `backend/organisation/tests/test_organisation.py`; `frontend/src/admin/pages/Payments/TenderFeeSettingsSection.jsx`, `frontend/src/admin/pages/Payments/PaymentApprovalsPage.jsx`, `frontend/src/admin/styles/admin.css`; `frontend/src/Organisation/pages/CreateNewTenderPage.jsx`, `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`, `frontend/src/Organisation/styles/organisation.css`; and `AUDIT.md`.

### 2026-12-16 — Remove duplicated tender requirement controls

- Removed the lift dropdowns/speed field, safety checklist/frequency controls, eligibility status grid, and licence checklist/document-status dropdown shown in the follow-up screenshots. Restored plain text inputs for safety/inspection requirements and required licences, while retaining the existing technical specifications and eligibility text fields.
- Made the conditional EMD amount input appear directly below the EMD selector when Yes is selected; the value stays available when toggling and is submitted only when Yes is selected.
- No database columns or migration were introduced by the previous UI work, so no migration or database cleanup was necessary. Existing tender data and model fields were left untouched.
- Validation: Django system check passed; Vite production build passed (775 modules transformed; existing >500 kB chunk advisory remains). No database migration or database operation was run; browser interaction was not available for this change.
- Files changed: `frontend/src/Organisation/pages/CreateNewTenderPage.jsx`, `frontend/src/Organisation/styles/organisation.css`, and `AUDIT.md`.

### 2026-12-16 — Organisation tender requirements and payment terms

- Updated the existing Organisation Create Tender form only: removed Limited Tender from the tender-type choices, changed Department / Division to mapped suggestions with a custom Other value, removed Tender Fee from the form/payload, and made EMD conditional (Yes requires an amount; No stores no EMD).
- Added the requested technical/eligibility inputs without adding model fields: categorical lift attributes; multi-select safety, standards, experience, licence and certification lists with custom Other entries; numeric experience/value inputs; repeatable manpower rows; and per-item eligibility/certification statuses. Existing required-field rules, including technical specifications and eligibility details, remain in place.
- Added the payment-term presets and a custom/milestone stage editor. Percentage schedules require complete positive stages totaling exactly 100%; fixed-amount stages require positive INR amounts. The backend validates custom/milestone schedules while retaining legacy free-text terms.
- Extended Investor tender detail, public tender detail, and application displays to show saved technical requirements and payment terms with their line breaks.
- Reused existing Tender fields and serializer/API structure; no model or migration changes were required.
- Validation: `manage.py check` passed; `makemigrations --check --dry-run` reported no changes; both focused payment schedule serializer tests passed; the Organisation tender create/read/update API test passed its create, persistence, and reload assertions. Warning: Django found the pre-existing PostgreSQL test database `test_postgres` and replaced it for this test run; teardown then failed because another connection prevented dropping the recreated test database. No further database-backed tests or cleanup were attempted. Vite production build passed; the existing >500 kB chunk advisory remains. Browser interaction was not verified.
- Files changed: `frontend/src/Organisation/pages/CreateNewTenderPage.jsx`, `frontend/src/Organisation/styles/organisation.css`, `backend/organisation/serializers.py`, `backend/organisation/tests/test_organisation.py`, `frontend/src/Investor/pages/InvestorWorkspacePages.jsx`, `frontend/src/Investor/pages/InvestorApplicationPage.jsx`, `frontend/src/main-website/page-2/TenderDetailsPage.jsx`, and `AUDIT.md`.

### 2026-12-15 — Organisation technical and financial evaluation workspaces

- Replaced the basic Technical Evaluation route with a tender-specific, searchable and paginated review workspace. It shows the application snapshot, bidder profile and securely scoped profile documents, submitted bid documents, tender requirements, required-document evidence, manual review notes, technical decision history, and clarification requests/responses/status history.
- Added Organisation APIs for clarification requests and status transitions; investor responses now preserve event history, support an optional attachment, and notify the Organisation. Private investor-profile files are accessible to an Organisation only when that Investor has a bid on one of its tenders.
- Reworked Financial Evaluation to list all of the Organisation’s tenders, keep submitted totals and BOQ data out of responses until authorised opening, record who opened bids, display an item-wise comparative BOQ after opening, save manually reasoned financial decisions/history, and audit finalisation/reopening. Finalisation rejects missing BOQs, unopened bids, and unresolved decisions; submitted bidder records are never rewritten.
- Added migration `organisation.0018_bidclarification_status_financialbid_evaluated_at_and_more` for review statuses, evaluator/opening metadata, decision-history tables and clarification history. It backfills existing clarification responses and request/response events. The migration was applied to the configured database after the user explicitly approved the schema and data update.
- Validation: six focused Organisation workflow tests passed using `--keepdb`; Django system checks and migration consistency checks passed; Vite production build passed with the existing large-chunk advisory. In the authenticated VS Code shared browser, Technical Evaluation loaded an existing application and its review sections; Financial Evaluation showed the selected tender’s opening time and kept its financial BOQs confidential because no qualified bidder/BOQ was available and opening time had not arrived. Two asset requests returned HTTP 403 while viewing bidder detail, so profile-image/document preview behavior needs follow-up. No bid decision, BOQ opening, award, or other application data was changed.
- Files changed: `backend/organisation/models.py`, `serializers.py`, `views.py`, `urls.py`, `migrations/0018_bidclarification_status_financialbid_evaluated_at_and_more.py`, `tests/test_organisation.py`; `backend/investor/views.py`; `frontend/src/Organisation/pages/OrganisationEvaluationPages.jsx`, `OrganisationWorkspacePages.jsx`, `routes/OrganisationRoutes.jsx`, `styles/organisation.css`; `frontend/src/Investor/pages/InvestorWorkspacePages.jsx`; and `AUDIT.md`.

### 2026-12-12 — Investor payment status and Payments section

- Corrected tender-card wording: a registration request now shows **Payment Pending** until the proof is submitted, **Payment Under Review** while Admin reviews it, and **Payment Complete** after approval. Rejected/correction-needed requests link back to payment correction.
- Added a dedicated **Payments** section and `/investor/payments` page to the Investor sidebar. It lists the signed-in Investor’s tender registrations, per-tender fee, opening date, submission time, Admin remarks, and payment status.
- The card and tender-details view only offer Apply after registration payment approval and when the tender is open. An approved payment before opening shows a disabled “Apply when tender opens” action. `ApplyTenderView` also enforces Admin payment approval server-side, so direct API calls cannot bypass the UI.
- Added owner-scoped `GET /api/investor/registration-payments/` for the Payments page; it returns only the authenticated Investor’s registration rows and application state.
- Validation: five focused backend tests passed, including fee assignment, payment resubmission/approval, pending-payment Apply denial, approved Apply, opening-time checks, and existing application behaviors. Django check and migration consistency checks passed; Vite build passed with the existing large-chunk advisory. In the authenticated Investor browser, `/investor/payments` displayed the existing request as **Payment Pending** with fee assignment waiting. No payment action was submitted. Tender cards were not visually verified because Browse Tenders showed no currently published tenders in that browser session.
- Files changed for this correction: `backend/investor/views.py`, `urls.py`, `tests/test_investor.py`; `frontend/src/Investor/components/InvestorTenderCard.jsx`, `pages/InvestorRegistrationPaymentPage.jsx`, `pages/InvestorPaymentsPage.jsx`, `pages/InvestorWorkspacePages.jsx`, `components/InvestorLayout.jsx`, `routes/InvestorRoutes.jsx`, `styles/investor.css`; and `AUDIT.md`.

### 2026-12-12 — Investor tender registration fee and approval workflow

- Replaced immediate “Registered” behavior with a confirmation dialog that shows the tender opening time. Confirming creates one Investor/tender registration request; it remains payment-pending until Admin assigns a per-Investor fee, the Investor submits proof, and Admin approves it.
- Added the Investor payment detail page at `/investor/tenders/<tender_id>/registration-payment/`, using existing Admin payment instructions and the private-file access pattern. It shows the assigned fee, payment status/rejection reason, accepts payment details and proof, and allows correction/resubmission. Payment proof remains owner-scoped; approval marks the registration and payment complete.
- Integrated a separate Investor Registration tab into the existing `/admin/payments` page. Admin can search requests, assign or revise a fee before proof submission, preview/download proof, request correction or reject with a mandatory reason, and approve a matching payment. This stays separate from Organisation tender-publishing fees.
- Reused the existing `InvestorTenderRegistration`, `OrganisationNotification` and central notification-email delivery signal; no signup OTP, login, Organisation payment, tender publication, or bidding behavior was changed. Tender serialization now uses its existing per-Investor status annotations instead of per-card database lookups.
- Added migration `investor.0005_investortenderregistration_fee_amount_and_more` for the payment lifecycle fields. Applied it to the configured PostgreSQL database; `showmigrations` confirms `0005` is applied. Existing registrations remain payment-pending until Admin fee assignment/payment approval; no live payment or tender record was edited.
- Endpoints: Investor registration `POST /api/investor/tenders/<tender_id>/register/`; payment details/proof `GET/POST /api/investor/tenders/<tender_id>/registration-payment/`; registration list `GET /api/investor/registration-payments/`; owner-scoped file access `GET /api/investor/registration-payments/<registration_id>/file/`; Admin queue `GET /api/admin/investor-registration-payments/`, fee assignment `PATCH /api/admin/investor-registration-payments/<registration_id>/fee/`, review `POST /api/admin/investor-registration-payments/<registration_id>/action/`, and Admin-only proof files under `/api/admin/investor-registration-payments/<registration_id>/files/<field_name>/`.
- Files changed: `backend/investor/views.py`, `backend/investor/serializers.py`, `backend/investor/urls.py`, `backend/investor/tests/test_investor.py`, and `backend/investor/migrations/0005_investortenderregistration_fee_amount_and_more.py`; `frontend/src/Investor/components/InvestorTenderCard.jsx`, `pages/InvestorRegistrationPaymentPage.jsx`, `pages/InvestorPaymentsPage.jsx`, `pages/InvestorWorkspacePages.jsx`, `components/InvestorLayout.jsx`, `routes/InvestorRoutes.jsx`, `styles/investor.css`; `frontend/src/admin/pages/Payments/PaymentApprovalsPage.jsx`, `InvestorRegistrationPaymentsSection.jsx`, `styles/admin.css`; and `AUDIT.md`.
- Validation: focused end-to-end backend test passed for request idempotency, Admin fee assignment, owner-scoped payment/file access, correction/resubmission, Admin approval, and registered status. The existing card regression test passed after updating its old expectation that a request alone was “Registered.” Django checks and `makemigrations --check --dry-run` passed; migration state verified. Vite production build passed with the existing >500 kB chunk advisory. The complete Investor test module ran 37 tests: 36 passed and one stale expectation failed before being updated; both affected tests then passed on rerun.
- No authenticated browser workflow was performed. Supabase object persistence, actual SMTP delivery, and inbox delivery were not verified in this task; upload integration tests mocked the storage helper. No real payment proof was uploaded and no production payment was approved.

### 2026-12-12 — Correction: dashboard notification emails; signup OTP preserved

- Corrected the earlier scope mistake: restored `accounts.services.issue_email_otp` to its original plain-text `send_mail` implementation. OTP generation, expiry, cooldowns, attempt limits, signup verification, login, and authentication were not changed. Dashboard notification emails use a separate service and never generate or request OTPs.
- Kept the existing environment-driven Gmail SMTP configuration unchanged: Django SMTP backend, Gmail host, port 587, STARTTLS, and optional SSL setting remain sourced from environment variables.
- Every newly created `OrganisationNotification` now schedules a branded HTML/plain-text email after its database transaction commits. The exact recipient user is loaded from the notification row and their registered email is used; no fixed recipient is configured. Email includes the existing title/message, tender reference/title when linked, and a role-appropriate portal link. This central model covers Organisation, Investor, and Admin notification records without changing dashboard UI.
- Added persisted per-notification email delivery state, attempt count, sent/last-attempt timestamps, and a non-secret error code. SMTP failures are logged without recipient addresses or response text and do not roll back the dashboard notification. Sent records are idempotent under repeated delivery calls; historical notifications are marked `not_queued` by migration so they are not mass-emailed. `python manage.py retry_notification_emails` retries eligible failed/pending records (up to five attempts, with a five-minute delay).
- Confirmed the 10 notifications already in PostgreSQL remain `not_queued`; applying the migration did not trigger a backfill or send emails.
- Tender-opening reminder timestamps now reflect successful delivery rather than being marked sent merely when an in-app notification is created.
- Migration `organisation.0012_organisationnotification_email_attempt_count_and_more` was applied to the configured PostgreSQL database.
- Files changed for this correction: `backend/organisation/models.py`, `migrations/0012_organisationnotification_email_attempt_count_and_more.py`, `apps.py`, `signals.py`, `email_notifications.py`, `management/commands/retry_notification_emails.py` and package initializers; `backend/accounts/services.py` (OTP sender restored), `backend/accounts/tests.py`, `backend/investor/management/commands/send_tender_opening_notifications.py`, `backend/investor/tests/test_investor.py`, `backend/organisation/tests/test_notification_email.py`, and `AUDIT.md`.
- Validation: 19 focused notification/OTP/reminder tests passed; Django system checks passed; `makemigrations --check --dry-run` reported no changes; migration `0012` is applied. Tests cover Organisation, Investor and Admin dashboard visibility and recipient routing, email content/link, failed SMTP persistence, command retry, one-email-per-notification, and OTP separation. No frontend build was needed because no frontend files changed.
- SMTP handshake and STARTTLS succeeded, but the live Gmail LOGIN test returned response 535; this is the current delivery blocker and is not treated as proof the user's password is invalid. No real email or OTP was sent. Locmem tests verify notification email construction and routing only; actual inbox delivery remains unverified. Automatic retry requires scheduling `retry_notification_emails`; no scheduler was added or started.

### 2026-12-12 — Immediate SMTP email delivery for notifications

- Added environment-driven SMTP configuration: `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`, and `EMAIL_TIMEOUT`.
- Every newly created `OrganisationNotification` was wired to send a branded HTML and plain-text email to its recipient's saved email address. This entry's statement that OTP verification mail used the branded format was a temporary, unrelated change and is superseded by the correction above.
- The tender-opening reminder command was initially wired to the central notification email sender. Its registration delivery timestamps are now updated only after the notifier confirms email delivery, as documented in the correction above.
- Files changed: `backend/nleta_backend/settings.py`, `backend/.env.example`, `backend/organisation/apps.py`, `backend/organisation/signals.py`, `backend/organisation/email_notifications.py`, `backend/accounts/services.py`, `backend/investor/management/commands/send_tender_opening_notifications.py`, and `AUDIT.md`.
- Validation: Django system check passed; 14 focused notification/OTP tests passed; frontend production build passed. The current backend loads SMTP values from `backend/.env`; Gmail greeting, STARTTLS, and post-TLS EHLO succeeded on port 587. The backend process started after the current `.env` modification time. Found a likely reference Django project at `Nelta_VT_News/nleta-vt-news`; its SMTP transport and all corresponding `.env` values compare equal to NLETA (only equality/configured booleans were inspected; no credentials were printed). Its settings read `os.environ` and do not load its local `.env`, and no local process for that project was running, so its effective runtime configuration could not be verified. Python's default SMTP login tries PLAIN before LOGIN; explicit LOGIN-only auth using NLETA's loaded settings returned Gmail response 535. The transport configuration is therefore not the mismatch, and the reference instance's effective environment remains the unresolved point. No email was sent and actual OTP delivery remains unverified.
- No notification, tender, payment, OTP, or profile record was created or changed for SMTP verification. No real email was sent.

### 2026-12-11 — Investor tender lifecycle actions and opening notifications

- Added stage-aware actions to Investor dashboard and Browse Tenders cards: **Document**, **BOQ**, and **Register** before opening; **Document**, **BOQ**, and **Apply** while open; **Result Coming Soon** after closing; and **Result** only after an award is approved. Registration is saved once per Investor/tender, and application submission is rejected until the opening time and after the deadline.
- The dashboard now includes recent Investor notifications with mark-read actions and links, while the Notifications page remains the full history. Registration reminders create in-app notifications and send email one hour before opening and at/after opening; delivery timestamps make retries idempotent and SMTP failures remain retryable. Emails use the authenticated Investor account address. WhatsApp and phone notifications are not implemented.
- Added `InvestorTenderRegistration` and applied migration `investor.0004_investortenderregistration` to the configured PostgreSQL database. The registration API is `POST /api/investor/tenders/<tender_id>/register/`; dashboard and tender listing use the existing authenticated endpoints, and existing notification-history/read endpoints are reused. Existing tender documents, payment, authentication, and award responsibilities were not changed.
- Reminder delivery is implemented as `python manage.py send_tender_opening_notifications`; it must be invoked by a deployment scheduler (approximately once per minute) for timely automatic delivery. No scheduler was configured in this change, and live SMTP delivery was not verified.
- Files changed: `backend/investor/models.py`, `migrations/0004_investortenderregistration.py`, `serializers.py`, `views.py`, `urls.py`, `services.py`, `management/commands/send_tender_opening_notifications.py` and its package initializers, and `tests/test_investor.py`; `frontend/src/Investor/components/InvestorTenderCard.jsx`, `pages/Dashboard/InvestorDashboard.jsx`, `pages/InvestorWorkspacePages.jsx`, `components/InvestorLayout.jsx`, `styles/investor.css`; and `AUDIT.md`.
- Validation: all 36 Investor tests passed with `--keepdb`; Django system checks passed; `makemigrations --check --dry-run` reported no changes; Vite production build passed with the existing large-chunk advisory. The logged-in VS Code embedded app was read-only inspected on Saved Tenders, but navigation to other pages was interrupted by active user input; no registration, application, or notification action was submitted. No live email or scheduler run was performed.

### 2026-12-11 — Separating Investor application and bid navigation

- Fixed the duplicate active sidebar item: Technical Bid and Financial Bid now have distinct routes (`/investor/technical` and `/investor/financial`) instead of both pointing at My Applications.
- Added separate technical/financial application queues using the existing authenticated applications endpoint. Each row opens the existing application-specific bid screen; both detail screens now have a clear return link to their matching queue. My Applications and per-bid submission workflows remain available.
- Files changed: `frontend/src/Investor/components/InvestorLayout.jsx`, `frontend/src/Investor/routes/InvestorRoutes.jsx`, `frontend/src/Investor/pages/InvestorWorkspacePages.jsx`, and `AUDIT.md`.
- Validation: Vite production build passed. In the logged-in browser, the sidebar links expose distinct URLs and an Investor page loaded. A broader screen-by-screen review was not completed because repeated browser actions were interrupted by active user input, and one intermediate navigation showed stale page content. The earlier account review found no applications, so per-application queue actions could not be tested with existing records. No application, bid, tender, or payment data was submitted or changed.

### 2026-12-11 — Investor profile image upload and visibility

- Added an Investor company profile image field and applied migration `investor.0003_investorcompanyprofile_profile_image` to the configured PostgreSQL database.
- Added authenticated `POST /api/investor/profile/image/` for Investor-owned PNG/JPG/JPEG uploads, reusing the Organisation image validation and private Supabase upload helpers. Replacing an image stores the new object and profile path before attempting to remove the previous object; storage and database failures are returned/logged explicitly.
- Added authenticated `GET /api/investor/profile/image/` access for the Investor owner and Admin; an Organisation can view the image only for a bid submitted to one of its own tenders. Images use short-lived signed URLs or an authenticated local-file blob fallback; anonymous access and public Storage URLs are not enabled.
- The uploaded image replaces initials in the Investor Company Profile and workspace header, appears in the Admin Investor company-profile review, and is shown alongside bidder names in Organisation bid and evaluation screens. Initials remain when no image is configured.
- Files changed: `backend/investor/models.py`, `serializers.py`, `views.py`, `urls.py`, `migrations/0003_investorcompanyprofile_profile_image.py`, `tests/test_investor.py`; `backend/organisation/serializers.py`, `views.py`, `tests/test_organisation.py`; `frontend/src/Investor/components/InvestorProfileAvatar.jsx`, `components/InvestorLayout.jsx`, `pages/InvestorWorkspacePages.jsx`, `styles/investor.css`; `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`, `styles/organisation.css`; `frontend/src/admin/services/adminApi.js`, `pages/AdminWorkspacePages.jsx`, `styles/admin.css`; and `AUDIT.md`.
- Validation: six focused profile-image tests passed, covering upload persistence, invalid image rejection, Investor ownership isolation, Admin signed access, Organisation bid-only access, and image links in the Organisation bid list. The full Investor test module passed (33 tests); `python manage.py check` passed; `makemigrations --check --dry-run` reported no changes; Vite production build passed with the existing large-chunk advisory.
- Actual browser upload and Supabase object verification were not performed because no real image was provided. The shared browser page was not used to upload test data.

### 2026-12-11 — Returning Investor profile to read-only after uploads

- Fixed Save Changes when only an image/document had changed: uploads are already persisted by their upload actions, so saving unchanged company fields now exits edit mode and displays a success message instead of the red “No changes” error. A selected-but-not-yet-uploaded image or document still blocks the save with an explicit instruction, preventing it from being silently discarded.
- File changed: `frontend/src/Investor/pages/InvestorWorkspacePages.jsx` and `AUDIT.md`.
- Validation: Vite production build passed. No profile details or documents were modified during verification.

### 2026-12-11 — Investor profile edit mode and document previews

- Matched the Organisation Profile interaction pattern: company details now open read-only, **Edit Profile** switches to a form, and **Save Changes / Cancel** appear while editing. Saving uses a partial PATCH; invalid PAN/GSTIN/PIN values are highlighted inline, backend field errors are shown beside their fields, and missing verification fields are called out without blocking valid partial saves.
- Reworked uploaded documents into status cards showing the original filename, type, size, upload date, rejection reason and version state. Upload controls are available in edit mode; successful uploads refresh the card list and show clear progress/result feedback. Previous versions remain available.
- Fixed the real preview failure: embedded file requests to the authenticated API returned 403/ORB errors. Added an owner/Admin-scoped `?signed=1` response to the existing private document endpoint. Preview/download now obtain a short-lived URL through the authenticated API; local-storage files use a credentialed blob fallback. Preview opens in a full-screen modal for PDFs/images.
- Files changed: `frontend/src/Investor/pages/InvestorWorkspacePages.jsx`, `frontend/src/Investor/styles/investor.css`, `backend/investor/views.py`, `backend/investor/tests/test_investor.py`, and `AUDIT.md`.
- Validation: Vite production build passed with the existing large-chunk advisory; `test_signed_private_document_url_is_owner_scoped` passed. In the authenticated Investor browser, invalid PAN input was marked and blocked from saving, then Cancel restored the saved value. An existing image document rendered in the new preview modal through a signed private URL. No profile changes were submitted and no file was downloaded or uploaded; actual upload/replacement and Admin browser review remain unverified.

### 2026-12-11 — Investor company profile, private documents, and Admin review

- Connected the existing Investor Company Profile UI to authenticated profile and document APIs. Profile data persists to the Investor-owned PostgreSQL record; partial updates preserve saved values when blank fields are submitted. PAN, GSTIN, PIN code, and document file validation run on the server as well as in the UI.
- Reused the Organisation module's private Supabase Storage integration and secure file-access pattern without changing Organisation Profile behavior. Document upload stores the private file and database record together, reports storage failures explicitly, and removes the uploaded object if the database save fails.
- Added Investor-specific document versions and review states, including replacement links, reviewer metadata, rejection reasons, and read-only prior versions. Replacements return to pending verification and do not inherit approval. File preview/download is authenticated and scoped to the owning Investor or Admin.
- Completion and missing/pending/rejected requirements are calculated from saved profile details and applicable document requirements. Company Registration, PAN, and Authorised Representative Proof are required by the current configurable defaults; GST proof is required when a GSTIN is supplied, otherwise an Admin-reviewed not-applicable declaration is used. Experience and Technical Certificates are not universally required. Profile completion is not treated as verification.
- Extended the existing Admin Manage Investors module to show company details, completion, document files, replacement history, and separate profile/document review actions. Document rejection and profile rejection/resubmission require reasons; profile verification is refused until required fields and documents are complete and verified.
- Added the application eligibility gate to the existing Investor application endpoint. Profile changes and required-document replacements invalidate approval as appropriate; tender browsing remains available.
- Endpoints: `GET/PATCH /api/investor/profile/`; `GET/POST /api/investor/documents/`; authenticated `GET /api/investor/documents/<id>/file/`; Admin `GET /api/admin/investors/<id>/`, `POST /api/admin/investors/<id>/profile-action/`, and `POST /api/admin/investors/<id>/documents/<document_id>/action/`; application submission remains `POST /api/investor/tenders/<tender_id>/apply/`.
- Database: added `InvestorDocument` metadata/version fields through migration `investor.0002_investordocument_file_size_and_more`. Applied the migration to the configured PostgreSQL database on 2026-12-11; `showmigrations` confirmed both Investor migrations applied. Runtime reports PostgreSQL and the required Supabase private-storage configuration is present. No real document was uploaded, so actual object persistence in the Supabase bucket is not yet verified.
- Files changed: `backend/investor/models.py`, `serializers.py`, `views.py`, `urls.py`, `migrations/0002_investordocument_file_size_and_more.py`, and `tests/test_investor.py`; `backend/admin_panel/serializers.py`, `views.py`, `urls.py`, and `tests/test_admin_panel.py`; `backend/nleta_backend/settings.py`, `backend/.env.example`; `frontend/src/Investor/pages/InvestorWorkspacePages.jsx`, `frontend/src/Investor/styles/investor.css`; `frontend/src/admin/pages/AdminWorkspacePages.jsx`, and `frontend/src/admin/styles/admin.css`.
- Automated validation: the focused 9 Investor tests and 4 Admin review tests passed during implementation. A follow-up run of both test modules executed 66 tests: 65 passed and one existing `test_organisation_receives_upi_even_without_optional_instructions` assertion failed because it expected `['upi']` but received `[]`; no Investor profile or document test failed. Django system checks passed. `npm.cmd run build --loglevel verbose` passed; Vite reported the existing large-chunk advisory (largest JS asset about 1.16 MB). These tests/build do not establish live Storage or browser workflow success.
- Browser verification: the original browser session was an Administrator and initially redirected from `/investor/profile`; after the user switched to an Investor account, the profile page loaded the saved profile and backend-derived 7% completion/missing-field/document statuses. Reloading the page loaded the same state again. No profile values were edited or saved, no document was uploaded (the user chose to skip the real-file test), and no Admin review action was performed in the browser. Actual Supabase object persistence and authenticated Admin browser review remain unverified.

### 2026-12-10 — NLETA tender document generator

- Implemented a multi-page NLETA PDF using the supplied Railway document only as a section/layout reference; no Railway branding, clauses, or policies were copied. The PDF uses saved Tender, Organisation, equipment, attachment metadata, and published-corrigendum data, with clear placeholders for missing information and the supplied NLETA support contacts.
- Added immutable-by-workflow document versions with JSON snapshots, version/source metadata, SHA-256 integrity checks, and private Supabase Storage files. A version is created on existing Admin payment auto-publication or publication action, and when an Admin approves a corrigendum. Existing published tenders without a version are backfilled on first authorized document access. Storage failures return an error and roll back the corresponding publication/amendment transaction.
- Added owner-scoped `GET /api/organisation/tenders/<id>/document/` and published-tender-only `GET /api/investor/tenders/<id>/document/`. Added Organisation and Investor document viewer routes with preview, download, print, and Back actions; My Tenders now has a separate **Tender Document** action beside **View PDF**, and Investor tender details link to the same issued document. No Admin route was added; the existing payment, publication, and corrigendum actions now generate document versions.
- The Organisation payment approval and Admin publication workflows remain unchanged apart from document generation. Per-tender fee assignment, amount locking, and payment instructions were not changed.
- Migration `organisation.0011_tenderdocumentversion` was applied to the configured Supabase PostgreSQL database. The table existed and was empty immediately after migration. A later read-only check found one `legacy` version-1 row for an already-published tender, attributed to an Organisation-role user and recorded at `2026-12-10T12:08:02Z`; this appears to have been created by an authenticated document request, which this session did not initiate. The row was not modified or deleted, and its PDF was not fetched. No tender, payment, proof, or publication record was created or changed by this implementation.
- Files changed: `backend/requirements.txt`; `backend/organisation/models.py`, `views.py`, `urls.py`, `tender_documents.py`, `migrations/0011_tenderdocumentversion.py`, `tests/test_tender_documents.py`, and `tests/test_organisation.py`; `backend/admin_panel/views.py` and `tests/test_admin_panel.py`; `backend/investor/views.py` and `urls.py`; `frontend/src/shared/auth/organisationApi.js`, `frontend/src/shared/components/TenderDocumentViewerPage.jsx` and `.css`; `frontend/src/Organisation/pages/TenderDocumentPage.jsx`, `pages/OrganisationWorkspacePages.jsx`, and `routes/OrganisationRoutes.jsx`; `frontend/src/Investor/services/investorApi.js`, `pages/InvestorTenderDocumentPage.jsx`, `pages/InvestorWorkspacePages.jsx`, and `routes/InvestorRoutes.jsx`; and `AUDIT.md`.
- Validation: 12 focused document/publication/amendment tests passed; Django system check and `makemigrations --check --dry-run` passed; Vite production build passed with the existing large-chunk advisory. A non-submitted in-memory fixture rendered to six PDF pages; first, middle, and final pages were inspected, including pagination and the draft watermark.
- A broader 90-test run was attempted. It encountered one unrelated existing UPI-configuration assertion failure and three database-connection errors after Supabase pooler DNS resolution failed; the focused 12 tests subsequently passed. No browser sessions were used and no server was started.
- No live tender was submitted, so no Tender Reference Number exists. Genuine payment proof was not provided; Admin payment verification/publication and Organisation My Tenders reload-persistence were not performed. Actual Hindi/Devanagari glyph rendering has not been verified; the current PDF uses ReportLab's built-in Helvetica font.

### 2026-12-10 16:03 IST — Distinguishing sent fees from revisions

- After a tender-specific fee is assigned, the Fee card now shows **Fee sent to Organisation** instead of offering the same send action again. If the Admin changes the amount, the action becomes **Send revised fee**; its success message confirms a revised fee was sent. Initial unassigned requests still show **Send fee to Organisation**.
- Files changed: `frontend/src/admin/pages/Payments/PaymentApprovalsPage.jsx`, `frontend/src/admin/styles/admin.css`, and `AUDIT.md`. No API or database behavior changed.
- Validation: Vite production build passed with the existing large-chunk advisory. No fee was sent or changed in the live browser.

### 2026-12-10 15:47 IST — View tender details before fee assignment

- Added a **View** action immediately left of the fee-status badge on each pre-payment Fee card. It loads the existing Admin tender-detail endpoint and opens the submitted tender fields, equipment/scope, attachments, and status history in a read-only dialog. The existing detail renderer is shared with Tender Publication Review; no API, database, or payment behavior changed.
- Files changed: `frontend/src/admin/pages/Payments/PaymentApprovalsPage.jsx`, `frontend/src/admin/pages/Tenders/TenderPublicationReviewPage.jsx`, `frontend/src/admin/styles/admin.css`, and `AUDIT.md`.
- Validation: Vite production build passed with the existing large-chunk advisory. Browser verification opened the details dialog and confirmed submitted fields load. The dialog was closed without changing or sending a fee.

### 2026-12-10 15:37 IST — Separating Admin payment sections

- `/admin/payments` now has three distinct sections: **Payment Verification** for reviewing submitted proofs, **Fee** for assigning the per-tender amount, and **Instruction** for payment methods and bank/UPI details. The fee editor was removed from verification cards; instruction settings no longer imply that they also manage fees.
- Payment records are fetched only while viewing Payment Verification or Fee. Search and status filters remain available in both sections. No API, database, or payment workflow behavior changed.
- Files changed: `frontend/src/admin/pages/Payments/PaymentApprovalsPage.jsx`, `frontend/src/admin/pages/Payments/PaymentSettingsSection.jsx`, `frontend/src/admin/styles/admin.css`, and `AUDIT.md`.
- Validation: Vite production build passed with the existing large-chunk advisory. No server was started and no payment or database records were changed.

### 2026-12-10 15:43 IST — Isolating payment and fee queues

- Corrected the section contents: **Fee** now lists only unlocked `not_submitted` requests, where the fee can be assigned before payment. **Payment Verification** lists requests after submission/when proof is locked; pre-payment requests no longer appear there. The Fee search has no unrelated payment-status filter.
- This supersedes the earlier entry's temporary status-filter description: the status filter is only shown in Payment Verification.
- Made the three section tabs compact and reduced the Payment page's content width, spacing, and card density without changing other Admin pages.
- Browser verification on the authenticated Admin page confirmed the pending unpriced request appears only under Fee, a completed payment appears only under Payment Verification, and Instruction contains payment settings only. No fee was sent and no records were modified.
- Validation: Vite production build passed with the existing large-chunk advisory. No API, database, or schema changes.

### 2026-12-10 — Follow-up: request-specific payment fees and contact card

- This entry supersedes the 14:45 entry's global base-fee behavior. Independent tender requests now start without a payable amount; Admin assigns a positive fee to the specific payment request, and only that Organisation is notified and shown the fee. The Organisation cannot submit proof until the fee is assigned. Unpaid legacy requests without proof or an explicit fee assignment are shown as unpriced even if an old ₹999 amount remains stored. Fees are locked after proof/evidence is submitted, preserving submitted and completed historical amounts.
- `/admin/payments` no longer references an out-of-scope `payment` value in its page heading, which could crash rendering. Each payment request now shows its reference, Organisation name/email, fee state, and an inline tender-specific fee editor. `GET /api/admin/payments/` and `PATCH /api/admin/payments/<payment_id>/fee/` support this workflow. `GET/PATCH /api/admin/tender-payment-settings/` still manages payment instructions and enabled methods, but no longer exposes or applies a global base fee. Organisation proof submission via `POST /api/organisation/tenders/<tender_id>/payment/` rejects unassigned fees; UPI is hidden and rejected until an Admin configures an ID or QR.
- The Consultancy contact card now uses larger, single-row phone/email values with copy buttons and visible copy feedback.
- Files changed: `backend/admin_panel/serializers.py`, `backend/admin_panel/views.py`, `backend/admin_panel/tests/test_admin_panel.py`, `backend/organisation/models.py`, `backend/organisation/views.py`, `backend/organisation/tests/test_organisation.py`, `backend/nleta_backend/settings.py`, `backend/.env.example`, `frontend/src/Organisation/pages/CreateNewTenderPage.jsx`, `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`, `frontend/src/Organisation/styles/organisation.css`, `frontend/src/admin/pages/Payments/PaymentApprovalsPage.jsx`, `frontend/src/admin/pages/Payments/PaymentSettingsSection.jsx`, `frontend/src/admin/styles/admin.css`, and `AUDIT.md`.
- No migration was required or applied for this follow-up. The legacy `base_charge` model/database field remains for compatibility but is not returned by the payment-settings API or used to price tenders.
- Validation: 15 focused Admin/Organisation payment tests passed using the preserved `test_postgres` test database (`--keepdb --noinput`); Vite production build passed with its existing large-chunk advisory. No production tender/payment data was created or changed.
- **Actual Supabase/browser workflow remains unverified.** No live Supabase record was read or written during this follow-up. No Tender Reference Number exists for this task; no genuine payment proof was provided or submitted, and no Admin verification/publication or Organisation My Tenders reload-persistence check was performed. No server was started. Do not treat the test database or build as proof of live publication.

### 2026-12-10 14:45 IST — Per-tender fees and publication service choice

- Admin Payment Verification now loads all payment records by default, keeps status/search filters, shows the fee due alongside the amount paid, and allows an individual fee to be assigned or reset to the current base fee before payment proof is submitted. The Organisation is notified when its fee changes. Fee edits are rejected once proof/evidence exists; global base-fee updates skip individual overrides and submitted/completed payments.
- New and previously unpaid tenders without proof use the latest global base fee. A saved individual override is retained when the global fee changes. Payment proof must match the effective fee, and the approved amount remains recorded as the historical amount.
- Added `PATCH /api/admin/payments/<payment_id>/fee/`. Existing Admin APIs remain `GET /api/admin/payments/`, `POST /api/admin/payments/<payment_id>/action/`, and `GET/PATCH /api/admin/tender-payment-settings/`. Fee changes are recorded in payment history and Admin audit logs.
- Tender creation now presents a full-page Consultancy / Independent choice after validating the form. Consultancy displays NLETA's inspection, stage-wise review and handover support description plus the supplied contact channels; service scope and charges are confirmed manually. Independent continues into the existing tender submission and platform-payment flow. A back action preserves the entered form.
- Added a visible Organisation “Home / Dashboard” sidebar link. The unread count implementation was already scoped to the logged-in Organisation and unread notifications; a read-only Supabase check showed five notifications, four unread for the target Organisation, so those records were not auto-marked or cleared. Replaced the old support contacts in the public contact/helpdesk areas and Organisation Help & Support with the supplied NLETA details; Footer social links now point to NLETA's Instagram and Facebook pages.
- Database migration `organisation.0010_tenderpayment_fee_override_amount` adds one nullable fee-override column and was applied to the configured Supabase PostgreSQL database. Post-migration verification confirmed PostgreSQL, the new column, and no pending migrations. No business records were created, deleted, reset, or changed by this task.
- Files changed: `backend/organisation/models.py`, `backend/organisation/migrations/0010_tenderpayment_fee_override_amount.py`, `backend/admin_panel/serializers.py`, `backend/admin_panel/views.py`, `backend/admin_panel/urls.py`, `backend/admin_panel/tests/test_admin_panel.py`, `frontend/src/admin/pages/Payments/PaymentApprovalsPage.jsx`, `frontend/src/admin/pages/Payments/PaymentSettingsSection.jsx`, `frontend/src/admin/styles/admin.css`, `frontend/src/Organisation/pages/CreateNewTenderPage.jsx`, `frontend/src/Organisation/components/OrganisationLayout.jsx`, `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`, `frontend/src/Organisation/styles/organisation.css`, `frontend/src/shared/config/contactDetails.js`, `frontend/src/shared/styles/global.css`, `frontend/src/main-website/page-1/HomePage.jsx`, `frontend/src/main-website/page-6/FaqContactPage.jsx`, `frontend/src/main-website/components/Footer.jsx`, and `AUDIT.md`.
- Validation: Django system check and `makemigrations --check --dry-run` passed. Five focused Admin payment/fee tests passed using the preserved test database. Vite production build passed with the existing large-chunk advisory. Read-only authenticated API checks against Supabase returned 200 for the Organisation profile, unread count (4), and Admin payment list.
- **Actual browser workflow remains incomplete.** The open Admin Payment Verification page reported aborted/unavailable payment-settings requests; the Organisation Create Tender page reported HTTP 502 for profile/notification requests. The Create Tender page rendered the new Home / Dashboard navigation and choice-flow intro, but the live form could not be completed through the browser. No demo tender was created, so no Tender Reference Number exists. No genuine payment proof was provided or uploaded, and no Admin payment verification, publication action, reload persistence, or My Tenders publication was performed. Do not treat the passing tests or direct API reads as proof of end-to-end completion. Resume after the shared browser sessions/API are working; stop at payment submission until genuine proof is available, then require an authorized human Admin to verify it.

### 2026-12-10 12:32 IST — Live public tender browsing

- Replaced the public homepage/category/detail mock-tender path with anonymous API reads of published or active tenders whose submission deadline is open or unset. The public list supports category aliases and search and paginates at a fixed 25 results per request; `/categories` provides a Load more action, and the homepage refreshes live data every 30 seconds.
- Added Organisation logo URLs to public tender data. Public logo access is limited to uploaded logos belonging to Organisations with at least one published or active tender; private profile documents remain protected. Cards and details retain a blank logo space when none is uploaded.
- Category cards now filter the live tender list, and tender details are fetched by public tender ID. Category browsing is responsive, allows the result list to flow below the category tiles, and ignores stale Load more responses after a category change.
- Files changed: `backend/investor/serializers.py`, `backend/investor/views.py`, `backend/investor/tests/test_investor.py`, `backend/nleta_backend/urls.py`, `backend/organisation/views.py`, `backend/organisation/tests/test_organisation.py`, `frontend/src/shared/utils/tenderService.js`, `frontend/src/main-website/page-1/HomePage.jsx`, `frontend/src/main-website/components/TenderCard.jsx`, `frontend/src/main-website/page-2/BrowseCategoriesPage.jsx`, `frontend/src/main-website/page-2/TenderDetailsPage.jsx`, `frontend/src/shared/styles/global.css`, and `AUDIT.md`.
- Validation: Django system check passed; `makemigrations --check --dry-run` reported no changes; all 21 focused Investor public-tender and Organisation logo-privacy tests passed; the Vite production build passed with the existing large-chunk advisory. Browser verification confirmed the live homepage listing, category page/filter and public tender detail page, including the blank logo state. The live test account had one published tender (in Escalator Maintenance), so its Lift AMC filter correctly returned no matches. Browser verification used read-only requests; no live tender or Organisation data was changed.
- Refresh behavior is polling every 30 seconds, not push/WebSocket delivery. No non-tender homepage content without a backend source was changed.

### 2026-12-10 12:36 IST — Published-tender section and footer flow

- The category page's desktop fixed-height portal layout caused the footer to begin before the expanded tender list ended. The category page now grows with its contents, keeping the footer after the published results. “View All Published Tenders” explicitly scrolls to the results and clears any active category filter; choosing a category still filters the results in place.
- Browser verification: “View All Published Tenders” showed the live published list; selecting Escalator showed the matching tender; desktop and mobile layouts both kept the tender card above the footer. The shared database currently has one matching live tender.
- Files changed: `frontend/src/shared/styles/global.css`, `frontend/src/main-website/page-2/BrowseCategoriesPage.jsx`, and `AUDIT.md`.
- Validation: Vite production build passed with the existing large-chunk advisory. Browser checks were read-only; no tender data was changed.

### 2026-12-10 14:04 IST — Dedicated category tender pages

- Category cards now open dedicated routes (`/categories/<slug>`) with only matching published tenders and a back-to-all-categories link. The mixed published-tender list is hidden on the overview until “View All Published Tenders” is clicked; it remains paginated at 25 results per request.
- Reduced the oversized category-card images to a consistent aspect ratio. Kept the category page content-height flow so the footer follows the list rather than overlapping it. Existing `?category=` links continue to render the selected category page.
- Files changed: `frontend/src/App.jsx`, `frontend/src/main-website/page-2/BrowseCategoriesPage.jsx`, `frontend/src/shared/styles/global.css`, and `AUDIT.md`.
- Validation: Vite production build passed with the existing large-chunk advisory. Browser verification confirmed the Escalator route displays its one matching live tender without the category grid, the overview starts without the mixed list and reveals it on button click, and the category/results/footer layout fits desktop and mobile. No live tender data was changed.

### 2026-12-10 12:09 IST — Read-only cancelled tenders and Admin restart

- Admin-approved cancellation now removes the tender from all Investor-facing tender, saved-tender, application, bid-history, amendment, clarification, award, contract and notification views. Existing records remain stored for Organisation/Admin review. Investor tender-document access is denied while cancelled, and bid, financial-bid and clarification writes are blocked.
- Organisation owners keep the tender and cancellation history for reference, but cancelled tender attachments, evaluations, clarifications, awards, contracts, milestones, progress, bid opening and financial-bid actions are read-only. The My Tenders and Publication Status pages explicitly show the cancelled/read-only/hidden state instead of reporting publication as merely pending.
- Manage All Tenders shows “Restart tender” only on the latest approved cancellation when the tender is still cancelled. Restart restores the exact pre-cancellation status recorded in tender-status history, records the reverse status transition and audit entries, and notifies the Organisation. Rejected cancellation requests cannot be restarted. Restart notifications are separate from the unique per-request notification record.
- No schema changes or migration were needed. Files changed: `backend/organisation/services.py`, `backend/organisation/views.py`, `backend/investor/views.py`, `backend/admin_panel/views.py`, `backend/admin_panel/tests/test_admin_panel.py`, `backend/organisation/tests/test_organisation.py`, `backend/investor/tests/test_investor.py`, `frontend/src/admin/pages/AdminWorkspacePages.jsx`, `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`, and `AUDIT.md`.
- Validation: Django system check passed; `makemigrations --check --dry-run` reported no changes; Python compilation passed; nine focused cancellation, restart, Investor visibility, and existing publication/amendment regression tests passed using the preserved test database; Vite production build passed with the existing large-chunk advisory. No live tender or business records were modified.

### 2026-12-10 11:08 IST — Tender cancellation approval workflow

**Files changed**

- `backend/organisation/models.py`
- `backend/organisation/views.py`
- `backend/organisation/migrations/0008_organisationnotification_cancellation_and_more.py`
- `backend/admin_panel/serializers.py`
- `backend/admin_panel/views.py`
- `backend/admin_panel/urls.py`
- `backend/admin_panel/tests/test_admin_panel.py`
- `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`
- `frontend/src/admin/pages/AdminWorkspacePages.jsx`
- `frontend/src/admin/components/AdminLayout.jsx`
- `frontend/src/admin/styles/admin.css`
- `AUDIT.md`

**Findings and changes**

- Organisation cancellation submissions previously had no Admin review route or Admin notification, and the optional supporting file selected in the form was not included in its JSON request.
- Organisation cancellation submissions now use the multipart endpoint, notify active Admin accounts, and retain the request reason, optional private supporting document, and request history. A conditional database constraint and a locked tender check prevent concurrent pending requests. Tenders whose existing state rules do not allow cancellation cannot enter the request queue.
- Admin Manage All Tenders now displays all cancellation requests and their reasons, supports secure supporting-document downloads, and provides approve/reject actions. Rejection requires a reason and only updates the cancellation record/history/audit/notifications; it does not change the tender or create tender-status history. Approval uses the existing tender state-transition service and returns a conflict if cancellation is not allowed.
- The Admin notification badge and menu now show unread cancellation requests and link to the request in Manage All Tenders. Organisation notifications are also generated with the decision. Rejected requests stay visible in the Admin tender list and Organisation cancellation history.
- Added focused coverage for notification routing/read state, duplicate pending requests, document uploads, approval, rejection preserving tender state/history, repeated decisions, and terminal tender states.
- Applied migration `organisation.0008_organisationnotification_cancellation_and_more` to the configured PostgreSQL database. Before and after application, there were no cancellation requests; after application there were no duplicate pending tenders or cancellation notifications. No live cancellation request was created.

**Validation**

- `python manage.py check` — passed.
- `python manage.py makemigrations --check --dry-run` — no changes detected.
- Seven focused cancellation and history tests — passed.
- Combined Admin and Organisation backend suites — 72 of 73 tests passed. The unrelated `organisation.tests.test_organisation.OrganisationBackendTests.test_upi_is_unavailable_until_admin_configures_a_id_or_qr` failed because it expected HTTP 400 but received HTTP 202; cancellation-related tests passed.
- `node .\node_modules\vite\bin\vite.js build --bypass-lock` — passed; Vite reported its large-chunk advisory.
- Local UI rendered. The protected Organisation cancellation and Admin tender routes redirected to Login because this browser session had no authenticated account, so no authenticated visual review or real cancellation submission was performed.

### 2026-12-10 11:33 IST — Corrigendum Admin approval workflow

- This change supersedes the earlier amendment entry's direct-publication behavior: an Organisation amendment is now a pending request and does not change tender data or notify Investors until Admin approval.
- Added Admin review metadata and a one-pending-amendment-per-tender constraint in migration `organisation.0009_corrigendum_admin_review`. Before applying it, the configured PostgreSQL database had zero Corrigendum rows and no pending requests. Migration `0009` was applied successfully; the live Corrigendum table remains empty.
- Organisation submissions now notify active Admin accounts and remain `requested`. Admin can approve and publish, which rechecks tender stage and stored snapshots, applies permitted field/deadline changes, creates Investor notifications, records audit entries and notifies the Organisation. Rejection requires a reason, records reviewer/decision details, notifies the Organisation, and leaves tender fields/status/history unchanged. Pending/rejected Corrigenda remain excluded from Investor views and document access.
- Updated the Organisation UI to say “Submit for Admin approval,” show pending/published/rejected decisions and reviewer remarks, and display a clear red API-session error explaining that a 403 means the request was not saved. Admin Tender Amendments now has approve/reject controls, requires rejection remarks, supports notification deep links, and displays review decisions. The Admin notification menu now covers both cancellation and amendment requests.
- Files changed: `backend/organisation/models.py`, `backend/organisation/services.py`, `backend/organisation/views.py`, `backend/organisation/serializers.py`, `backend/organisation/migrations/0009_corrigendum_admin_review.py`, `backend/organisation/tests/test_organisation.py`, `backend/admin_panel/views.py`, `backend/admin_panel/serializers.py`, `backend/admin_panel/urls.py`, `backend/admin_panel/tests/test_admin_panel.py`, `backend/investor/tests/test_investor.py`, `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`, `frontend/src/Organisation/styles/organisation.css`, `frontend/src/admin/pages/AdminWorkspacePages.jsx`, `frontend/src/admin/components/AdminLayout.jsx`, `frontend/src/admin/styles/admin.css`, and `AUDIT.md`.
- Validation: `python manage.py check` passed; `python manage.py makemigrations --check --dry-run` reported no changes. The following focused Django test command passed all 10 tests with `--keepdb --noinput`: `python manage.py test organisation.tests.test_organisation.OrganisationBackendTests.test_amendment_numbers_are_per_tender_and_submission_is_idempotent organisation.tests.test_organisation.OrganisationBackendTests.test_deadline_amendment_updates_tender_snapshots_and_notifies_only_interested_investors organisation.tests.test_organisation.OrganisationBackendTests.test_amendment_rejects_non_owned_tenders_and_field_changes_after_a_bid organisation.tests.test_organisation.OrganisationBackendTests.test_private_amendment_document_is_denied_to_unrelated_investor investor.tests.test_investor.InvestorPanelTests.test_published_amendment_appears_in_tender_details_and_saved_investor_feed investor.tests.test_investor.InvestorPanelTests.test_pending_amendment_is_not_visible_to_investors investor.tests.test_investor.InvestorPanelTests.test_amendment_notification_is_linked_and_unread_count_updates admin_panel.tests.test_admin_panel.AdminPanelTests.test_admin_can_search_amendments_and_review_audit_and_notification_links admin_panel.tests.test_admin_panel.AdminPanelTests.test_admin_approves_pending_amendment_and_publishes_to_interested_investors admin_panel.tests.test_admin_panel.AdminPanelTests.test_admin_rejection_preserves_tender_and_records_decision --keepdb --noinput`. The first run exposed deadline snapshots being rejected by the Admin field allowlist; the dedicated deadline path was corrected and the rerun passed. `node .\node_modules\vite\bin\vite.js build --bypass-lock` passed with the existing large-chunk advisory.
- Browser check: the Admin Tender Amendments route rendered with the updated review description and an empty records table. The configured database has zero real amendments, so no live review action was performed. The Organisation amendment route redirected to the public home page because the available browser session is logged in as Admin; its authenticated UI was not visually checked. No live amendment, tender, bid, payment or notification record was created or changed. Test data stayed in the preserved PostgreSQL test database.

### 2026-12-10 11:45 IST — Admin cancellation request visibility and notification deep links

- Replaced the collapsed `<details>` cancellation UI in Manage All Tenders with an always-visible request card. Status, request date, requester, reason, supporting document, rejection-reason field and Approve & cancel / Reject actions are now visible without clicking the date. Buttons show a saving state and prevent duplicate submissions while the request is being reviewed.
- Admin notification items now identify the Open request action. Clicking a cancellation or amendment notification marks it read, navigates to its filtered review route, scrolls the target request into view and highlights it.
- Validation: Vite production build (`node .\node_modules\vite\bin\vite.js build --bypass-lock`) passed; the existing large-chunk advisory remains. Browser checks with mocked API responses confirmed cancellation actions/reason are visible without expanding the date, and clicking a cancellation notification navigates to `/admin/tenders/?cancellation_request=501` with the matching request visible. An amendment notification navigated to `/admin/amendments/?corrigendum_id=601`, opened the request details, and showed the matching reason and review actions. The shared Admin browser session itself receives HTTP 403 from the Admin API, so no live request action was performed. No business records were modified.

### 2026-12-09 09:47 IST — Organisation profile save flow fix

**Files changed**

- `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`
- `frontend/src/Organisation/styles/organisation.css`
- `backend/organisation/tests/test_organisation.py`
- `AUDIT.md`

**Findings and changes**

- The Save Changes callback selected `.organisation-profile-content`, which was a `div`, then passed it to `new FormData(...)`. Since that element was not a form, form data could not be collected and the request never started.
- Replaced the disconnected button callback with a real form `onSubmit` flow. The header Save Changes button now submits that form; it is disabled during saving and native required/email validation is retained.
- The frontend now submits only changed serializer fields with `PATCH`, using the existing CSRF-aware, cookie-authenticated Organisation API client. On success it fetches the profile again and displays a refreshed read-only profile with an Edit Profile action.
- Added field-level server validation messages and distinct success/error notices. Unchanged fields are omitted from the request.
- Confirmed the existing Django endpoint already accepts both PUT and PATCH, validates partial serializer updates, derives the existing profile from the logged-in user, and has Organisation-only permissions. The existing profile owner relation is one-to-one; no profile creation/update endpoint, auth system, model, or migration needed changing.
- Added tests for PATCH persistence/read-back, partial PUT preserving omitted values, invalid email rejection, anonymous update denial, owner isolation, and no duplicate profile creation.

**Validation**

- `manage.py test organisation.tests -v 1` with an in-memory SQLite test database — **23 tests passed**; Django system check passed.
- `py_compile` on `backend/organisation/tests/test_organisation.py` — **passed**.
- Direct Vite production build (`node .\node_modules\vite\bin\vite.js build --bypass-lock`) — **passed**; Vite reported its existing large-chunk advisory.
- `npm run build` could not run in this shell: npm failed before invoking the script with `ERR_INVALID_ARG_TYPE` because its spawned shell command was undefined. The equivalent direct Vite build passed.
- A live authenticated browser click, Django runserver log inspection, and logout/login check were **not performed**; no authenticated browser page was shared. The backend tests did verify the update response, database persistence after refresh, and subsequent profile GET.

## Backend and authentication change history

### 2026-12-04 — Django authentication foundation

Exact edit time is not retained in the session history.

- Added a Django 5.2 backend using Python 3.13, a custom email-based user, and the `admin`, `organisation`, and `investor` roles.
- Added Supabase PostgreSQL support through `DATABASE_URL`; local SQLite is only the development fallback when no database URL is configured.
- Added registration, email OTP verification/resend, login, logout, CSRF, and session endpoints.
- Added Gmail SMTP delivery, hashed five-digit OTPs, a configurable expiry, resend/send limits, and failed-attempt limits.
- Added environment-based initial admin provisioning and login lockout protection with Django Axes.
- Connected the React frontend to the Django API with cookie-based sessions, CSRF requests, registration/login forms, and the signed-in profile avatar.
- Added the initial account schema migration (`accounts.0001_initial.py`) and environment/setup documentation.

### 2026-12-04 17:35 IST — Supabase setup and first admin

- Validated Django settings, PostgreSQL connectivity, and SMTP authentication without displaying `.env` values.
- After the local database URL was corrected, applied the initial Django migrations to Supabase and ran the idempotent `bootstrap_admin` command.
- Confirmed one initial admin was provisioned; account credentials are intentionally not recorded here.

### 2026-12-05 — Pending signup and verification-before-account creation

- Added `PendingRegistration` and migration `accounts.0002_pendingregistration`.
- New signups now store their details and a Django-hashed password in a pending row. The real user account is created and activated only after a valid email OTP is submitted.
- The OTP recipient is the email supplied in the signup form; the configured Gmail account is only the sender.
- Kept existing legacy unverified-user verification/resend handling so older pending registrations can finish verification.

### 2026-12-05 23:12–23:32 IST — Four-point logic audit

- Added regression coverage for wrong OTP, ten-minute expiry, duplicate verified/pending email, role persistence, and pre-verification account state.
- Hardened duplicate pending signup handling: repeat requests do not replace the first pending name, role, or password hash; concurrent inserts are resolved through the email uniqueness constraint.
- Improved typing around Django's custom authenticated user and OTP model without changing API behavior.
- Confirmed the real runtime selects PostgreSQL and reports `OTP_EXPIRY_SECONDS=600`. Checked PostgreSQL with `SELECT 1`; a rollback-only ORM insert probe confirmed both user and pending-registration tables accept writes without leaving probe rows.
- Confirmed migrations are current and SMTP authentication succeeds. No real OTP email was sent during the audit.
- Restarted the Django server with the updated code. A live CSRF request returned HTTP 200 and a validation-only signup request returned HTTP 400 as expected; no user or OTP email was created.
- Created this global audit file.

### 2026-12-06 12:17 IST — Organisation Panel frontend module

- Confirmed there was no existing `buyer-inviter` folder in `frontend/src`; no unrelated folder was renamed or deleted.
- Created the dedicated frontend module at `frontend/src/Organisation/` with the exact module name `Organisation`.
- Added a private role-aware `/organisation/*` route in the existing React router. Non-Organisation users and unauthenticated users are redirected without changing public authentication or backend logic.
- Added a shared Organisation workspace layout with NLETA branding, grouped left navigation, collapse/expand behavior, mobile sidebar, top organisation header, notification entry and user avatar context.
- Implemented Organisation dashboard and profile/account pages using clearly marked demo or illustrative values.
- Implemented a 10-step Create New Tender form covering basic information, organisation details, multiple equipment entries, scope, specifications, eligibility, documents, commercial fields, dates and terms.
- Added local draft-save behavior using browser localStorage and tender preview/confirmation UI. Sensitive organisation profile or financial data is not stored in the implementation.
- Implemented My Tenders, payment and verification, publication status, corrigendum, cancellation, received bids, technical evaluation, clarifications, financial evaluation, tender award, contract/work tracking, reports, notifications and help/support frontend pages.
- Payment remains explicitly demonstrative: illustrative ₹999 charge, UTR/reference and proof upload UI, verification timeline and demo status only. No real payment, publication or admin approval response is simulated as completed backend action.
- Added a profile-menu link for signed-in Organisation users to open `/organisation`; the public website header and existing auth behavior remain unchanged.
- Did not modify Django, Supabase, migrations, OTP, signup/login, session, investor/admin panels or public website pages.
- Production frontend build passed after implementation.

### 2026-12-06 12:54 IST — Organisation Backend Implementation

- Created the separate Django application at `backend/organisation/` and registered it in Django settings and API URLs.
- Added Django REST Framework support to the existing backend requirements and settings without replacing session authentication or CSRF conventions.
- Implemented Organisation profile, profile documents and computed profile-completion models.
- Implemented full Tender models for basic details, equipment, scope, specifications, eligibility, documents, commercial data, important dates, terms and attachments.
- Implemented backend-controlled tender status and history models with allowed transition rules. Draft, payment, publication, active/closed/awarded/cancelled states are not directly trusted from frontend input.
- Implemented configurable one-time platform charge support in environment settings. The default audit/example value is `999`; no real payment gateway or successful payment claim was created.
- Implemented payment proof, payment history and private file metadata models. Organisation users can submit proof, but only verification-pending state is set automatically.
- Implemented corrigendum, cancellation request, bid, bid document, technical evaluation, clarification, financial bid, award, contract, milestone, progress, notification, support ticket and audit-log models.
- Applied migration `organisation.0001_initial` to the configured Supabase PostgreSQL database.
- Added private local media storage under `backend/private_media/`. Files are restricted to authenticated Organisation API access rather than permanent public URLs. Supabase Storage credentials were not available, so no external storage bucket was assumed.
- Added Organisation API routes for dashboard, profile/logo/documents, tender list/detail/submit/status/payment/attachments, corrigenda, cancellations, bids, technical evaluation, clarifications, financial evaluation, award, contracts, notifications, support tickets, reports and private files.
- Added ownership derivation from the authenticated custom `User` model and Organisation role checks. Cross-Organisation tender/profile access is denied.
- Dashboard, profile, tender list and payment frontend calls now use the Organisation API client where corresponding backend endpoints exist.
- `AUDIT.md` is the only project-level audit record; no credentials or personal data are stored in it.
- **Deferred by scope:** actual Admin approval/payment decision endpoints, real Investor/Bidder submission frontend/panel and external Supabase Storage integration remain separate future work.
- **26 tests passed**: Organisation backend tests plus existing authentication tests, using isolated in-memory test databases.
- Django system check passed, migration check passed, and the Supabase migration state is current.
- Frontend production build passed after API client integration.
- Live anonymous Organisation API access was checked and returned HTTP 403 because authentication and Organisation role are required.

### 2026-12-06 12:56 IST — Backend startup error recovery

- Corrected the OTP expiry regression assertion to test that expiry is in the future and not rely on a timing-tight upper bound.
- Verified Python can import `organisation` and `organisation.urls` directly from `backend/`.
- Replaced live-database test runs with an isolated in-memory SQLite test database for the Organisation and authentication suites.
- The server restart should be performed from `backend/` using `py -3.13 manage.py runserver 127.0.0.1:8000 --noreload`.

### 2026-12-06 13:07 IST — Startup recovery verified

- The `organisation` Python package and `organisation.urls` module both import successfully from the backend directory.
- Django system check passed after the restart.
- Live CSRF endpoint returned HTTP 200 with a token.
- Live unauthenticated `/api/organisation/dashboard/` access returned HTTP 403, confirming that protected Organisation APIs are not publicly accessible.
- The isolated Organisation and authentication suites passed 26 tests after the expiry assertion correction.

### 2026-12-06 15:26 IST — Organisation pending-work completion pass

- Added `TenderAwardHistory` and `TenderCancellationHistory` models and migration `organisation.0002_tenderawardhistory_tendercancellationhistory`; migration was applied successfully to the configured Supabase PostgreSQL database.
- Added payment-history API, cancellation-history API, award-history API, contract milestone API, work-progress API and Organisation audit-history API.
- Added bid submission and bid-document APIs for future Investor accounts, clarification-submission API, financial-bid submission API and organisation financial-bid opening API.
- Added support-ticket history creation and support-ticket history API.
- Added notification triggers for payment submission, bid submission and clarification submission.
- Added tender, bid, financial and contract status APIs and ownership checks across the Organisation application.
- Added optional Supabase Storage integration hooks using `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` and `SUPABASE_STORAGE_BUCKET`. Private upload/download code is implemented; actual external bucket operations require valid Supabase storage credentials and a configured private bucket.
- Local private media remains the fallback until Supabase Storage credentials are configured.
- Updated the 10-step tender form to collect real form values and submit/patch draft records through Django REST API. It now maps frontend equipment fields to backend equipment fields.
- Connected dashboard summary/profile progress, My Tenders, publication status, payment proof submission, bids, technical evaluation, clarifications, financial evaluation, award, contract, reports, notifications and support pages to backend APIs where corresponding endpoints exist.
- Removed hardcoded Organisation names, tender samples, bid samples, completion values, evaluation samples and notification samples from the Organisation workspace. Empty states are displayed for missing backend records.
- Expanded the backend test suite from 26 to 30 tests. The 30 Organisation/authentication tests passed in an isolated in-memory test database.
- Django system check passed.
- Migration state check passed and no model changes are pending.
- Supabase Organisation migrations `0001_initial` and `0002_tenderawardhistory_tendercancellationhistory` are applied.
- Frontend production build passed after the completion pass.
- No Django/Python server process was left running after validation.

### 2026-12-06 16:04 IST — Admin Panel foundation and workflow implementation

- Added the dedicated backend app `backend/admin_panel/` with permissions, models, serializers, services, views and API routes under `/api/admin/`.
- Added `AdminAuditLog`, `AccountStatusHistory`, `ApprovalRequest`, `ApprovalHistory` and `PlatformSetting` models.
- Applied migration `admin_panel.0001_initial` to the configured Supabase PostgreSQL database.
- Reused existing custom `User`, `OrganisationProfile`, `Tender`, `TenderPayment`, `Bid`, `SupportTicket`, `OrganisationNotification` and tender status history models; no duplicate Organisation or Tender models were created.
- Added backend Admin-only role permission. Organisation and Investor accounts are denied from Admin APIs.
- Added real dashboard statistics and database-backed chart data for tender trends, status distribution, organisation/investor trends, completion, payment status, bid trends and complaint status.
- Added Organisation and Investor listing/detail/action APIs, tender monitoring/detail APIs, bid monitoring, verification list, payment list/action, publication action, approval queue/action, complaint management, reports, settings and immutable audit-log reads.
- Implemented duplicate completion prevention, payment rejection/resubmission/hold state handling, UTR duplicate detection, organisation/tender ownership checks and status-history/audit records.
- Implemented payment-to-publication gating: payment approval creates the publication approval queue item, and publication is not allowed before the payment is approved.
- Admin publication action supports hold/reject/publish states and records remarks, timestamps and Admin identity.
- Financial bid amounts remain outside the Admin bid-monitoring response; Admin monitoring does not expose unopened financial quotations.
- Added frontend `frontend/src/Admin/` with Admin layout, sidebar, header, role guard, 11 module routes, real overview charts using Recharts and operational page lists.
- Added `/admin` login redirection for the existing `admin` role. Existing public, Organisation and authentication routes remain in the existing router.
- Added real payment-proof approval/rejection/resubmission controls; no payment gateway or bank reconciliation was invented.
- Added CSRF-aware `adminApi.js` session API client.
- Added 6 focused Admin-panel tests covering role isolation, real Organisation/tender visibility, payment approval, duplicate approval prevention, publication gating and audit logging.
- Combined test suites: 36 Admin/Organisation/authentication tests passed in isolated in-memory test databases.
- Django system check passed.
- Migration check passed and no model changes were pending.
- Frontend production build passed with the Recharts Admin dashboard.
- Supabase migration application passed.

### 2026-12-06 16:43 IST — Investor Panel implementation

- Added the dedicated frontend module `frontend/src/Investor/` with role-protected routes, a consistent NLETA layout, sidebar, header, dashboard charts, tender discovery, saved tenders, applications, technical bid, financial bid, clarification, corrigendum, bid history, awards, contracts, company profile, notifications and support pages.
- Connected existing login role routing so authenticated `investor` users redirect to `/investor`; Organisation and Admin login redirects remain separate.
- Added the dedicated backend app `backend/investor/`.
- Reused existing shared `User`, `Tender`, `OrganisationProfile`, `Bid`, `BidDocument`, `TechnicalEvaluation`, `BidClarification`, `FinancialBid`, `TenderAward`, `Contract`, `Corrigendum`, `OrganisationNotification`, `SupportTicket` and audit-related models.
- Added new Investor-specific models:
  - `InvestorCompanyProfile`
  - `InvestorDocument`
  - `InvestorSavedTender`
  - `ApplicationAcknowledgement`
  - `BidSubmissionVersion`
  - `InvestorSupportTicket`
- Applied migration `investor.0001_initial` to the configured Supabase PostgreSQL database.
- Added `/api/investor/` endpoints for dashboard, profile, documents, tenders, saved tenders, applications, technical bids, financial bids, clarifications, corrigenda, bid history, awards, contracts, notifications and support.
- Implemented Investor-only permissions and backend ownership checks for profiles, applications, technical documents, financial bids and notifications.
- Tender discovery exposes only published/active tenders and excludes expired opportunities.
- Application creation prevents duplicate applications and rejects unpublished/cancelled/expired tender applications.
- Added technical bid document upload and final-submission acknowledgement support.
- Added financial bid confidentiality handling and final-submission receipt support.
- Added saved-tender bookmarking and removal.
- Added clarification and response records, corrigendum visibility, bid-status history, award visibility and contract visibility.
- Added real Investor dashboard statistics and charts based on actual database records.
- Removed hardcoded Investor names, tender records, bidder records, chart values and dummy bid information from the module.
- Added 6 focused Investor tests. The combined Admin/Organisation/Investor/authentication suite passed 42 tests.
- Django system check and migration check passed.
- Frontend production build passed with the complete three-role frontend bundle.
- No development server was left running after validation.
- Supabase private-bucket credentials and a live external end-to-end browser test remain infrastructure/manual dependencies.

### 2026-12-06 17:22 IST — Live testing clarification and support bug fix

**Observed root causes**

- Clarification submission used `POST /api/investor/clarifications/${selectedBid}/`, while the Investor frontend could select an empty application ID and the URL then became `/api/investor/clarifications//`. The backend had no collection POST route and the original view method required `bid_id`, producing the observed 404/route mismatch.
- Support submission used JSON through `investorPost()`, but `InvestorSupportView` configured only `MultiPartParser`. DRF therefore rejected JSON before the view could validate or save the ticket.

**Fixes implemented**

- Added the Investor clarification collection route and application-specific route in [backend/investor/urls.py](backend/investor/urls.py):
  - `POST /api/investor/clarifications/` now safely returns `400` when no application ID is supplied.
  - `POST /api/investor/clarifications/<bid_id>/` submits against the Investor's owned application.
- Made the Investor clarification view optional for the collection route and enforced ownership with `Bid.objects.filter(pk=bid_id, bidder=request.user)`.
- Updated [frontend/src/Investor/pages/InvestorWorkspacePages.jsx](frontend/src/Investor/pages/InvestorWorkspacePages.jsx) to validate that an application is selected, trim the question, use `/clarifications/<bid_id>/`, refresh clarification history after submission and show a readable validation message.
- Updated `InvestorSupportView` to accept `JSONParser`, `FormParser` and `MultiPartParser`, matching the existing frontend JSON payload and preserving future attachment support.
- Added field validation for support category, subject and description and saved successful JSON submissions in `InvestorSupportTicket`.
- Added `/api/admin/investor-support/` in [backend/admin_panel/views.py](backend/admin_panel/views.py) and [backend/admin_panel/urls.py](backend/admin_panel/urls.py), allowing Admin to see Investor support requests.
- Updated the Admin Complaints page to combine Organisation complaints and Investor support requests without exposing unrelated private records.
- Existing Organisation clarification response endpoint remains the same and uses the owned tender/bid ownership check.

**Security and integration checks**

- Clarifications can only be created for the authenticated Investor's own bid; cross-Investor bid IDs return `404`.
- Clarification history remains bidder-owned and is returned only to the owning Investor.
- Organisation can retrieve clarifications only for bids belonging to its own tender.
- Support tickets are filtered by `investor=request.user`; other Investors cannot read or create tickets on another Investor account.
- Admin support visibility is protected by `IsAdminUser`.
- Financial bid confidentiality and existing role checks were not changed.

**Regression tests**

- Added clarification success test with an owned application ID.
- Added missing/invalid clarification application ID test.
- Added cross-Investor clarification access test.
- Added Organisation visibility test for an Investor clarification.
- Added support JSON submission test and persistence assertion.
- Added support missing-field validation test.
- Added Admin visibility test for Investor support tickets.

**Test results**

- Three-role suite: 48 tests passed using isolated in-memory test databases.
- Django system check: passed.
- Migration check: no missing migrations.
- Frontend production build: passed.
- No fake or production user/tender records were inserted.

**Not manually integration-tested**

- Live browser submission against running Django/Supabase requires starting the development servers and using real accounts. No server was left running.
- Supabase private file bucket credentials and live email/SMTP delivery remain separate manual infrastructure dependencies.
- Investor, Organisation and Admin modules do not duplicate Tender, Organisation, Bid or Contract database models.
- No real dummy records were inserted.
- Supabase Storage credentials and actual Investor frontend submission remain external/future integrations.
- Existing signup, login, OTP, public website and database configuration were not replaced or rebuilt.
- No Admin approval panel or Investor/Bidder frontend panel was created.

## Current acceptance checks

| Requirement | Result | Evidence |
|---|---|---|
| Wrong OTP does not create an account | **PASS** | Invalid codes are compared against the stored hash; failed attempts are counted and limited. Tests confirm no `User` row is created. |
| OTP expires after ten minutes | **PASS** | Runtime setting is `600` seconds. Verification rejects an expired challenge and removes the pending row; the expired challenge does not create a user. |
| Duplicate email cannot create another account | **PASS** | Email is normalized; `User.email` and `PendingRegistration.email` are unique. A verified duplicate receives HTTP 409; pending duplicate requests preserve the original signup data. |
| User and pending signup data use Supabase PostgreSQL | **PASS** | Runtime database vendor is PostgreSQL; `SELECT 1`, migration check, and rollback-only ORM insert checks passed. Test-suite SQLite databases are isolated in-memory test databases. |
| OTP is sent to the signup email | **PASS** | Registration passes the submitted email as the recipient; focused tests check recipient and sender separately. SMTP authentication was checked without sending a message. |

## Verification run

- `py -3.13 manage.py test accounts --verbosity 1` — **10 tests passed** using an isolated in-memory test database.
- `py -3.13 manage.py check` — **passed**.
- `py -3.13 manage.py makemigrations --check --dry-run` — **no model changes pending**.
- `py -3.13 manage.py migrate --check --noinput` — **Supabase migrations current**.
- Frontend production build (`npm run build`) — **passed**.
- Organisation frontend module production build (`npm run build`) — **passed** at 2026-12-06 12:17 IST; no existing public website, authentication or backend files were modified.
- Live auth API: CSRF endpoint returned HTTP 200; anonymous session returned the expected HTTP 401; invalid registration input returned HTTP 400 with a validation message.
- A live OTP delivery to a user mailbox was not attempted; use a mailbox you can access for the signup test.

### 2026-12-09 10:20 IST — Organisation mandatory documents and profile UI

**Files changed**

- `backend/organisation/models.py`
- `backend/organisation/serializers.py`
- `backend/organisation/services.py`
- `backend/organisation/views.py`
- `backend/organisation/urls.py`
- `backend/organisation/migrations/0003_organisationdocumentrevision_and_more.py`
- `backend/organisation/tests/test_organisation.py`
- `backend/admin_panel/serializers.py`
- `backend/admin_panel/views.py`
- `backend/admin_panel/urls.py`
- `backend/admin_panel/tests/test_admin_panel.py`
- `frontend/src/shared/auth/organisationApi.js`
- `frontend/src/Organisation/components/MandatoryDocumentsModal.jsx`
- `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`
- `frontend/src/Organisation/pages/CreateNewTenderPage.jsx`
- `frontend/src/Organisation/styles/organisation.css`
- `frontend/src/admin/pages/AdminWorkspacePages.jsx`
- `frontend/src/admin/styles/admin.css`
- `AUDIT.md`

**Implementation**

- Extended the existing `OrganisationDocument` model rather than creating a duplicate. Added typed document records, filename/MIME/size metadata, Admin verification and rejection state, GSTIN exemption declarations, and replacement revisions. Migration `0003` maps recognizable legacy document titles to the new types and adds a conditional uniqueness constraint.
- Added authenticated list, upload, replacement, and private-file flows. Uploads accept PDF/JPG/JPEG/PNG up to 10 MB, check extension, MIME and file signature, use safe random object names, and remain verification-pending until an Admin reviews them. Replacements update the existing typed record and preserve prior file metadata in revision rows.
- Supabase upload now requires the Storage response to confirm the expected object key before creating a document record. Missing storage configuration returns HTTP 503 rather than local/fake upload success. Private preview/download routes use ownership checks and signed URLs when configured.
- Added reason-validated GSTIN exemption declarations only for eligible organisation types. They remain pending Admin verification and are not represented as a verified document.
- Added backend-derived profile-details, document and total completion indicators. Organisation profile detail edits remain saveable as drafts; tender creation, tender submission and tender payment-proof submission are blocked until required documents are complete. Admin Organisation verification now requires all required documents to be verified; Admin document review supports verify/reject/resubmission.
- Replaced the profile upload rows with responsive document cards, progress indicators, status/rejection details, preview/download/replace controls and a mandatory-documents modal. Tender entry also prompts for missing documents. Kept existing authentication, role architecture and portal navigation unchanged.

**Automated validation**

- `py -3.13 manage.py test organisation.tests admin_panel.tests -v 1` with an isolated in-memory SQLite test database — **37 tests passed**; Django system check passed.
- Coverage includes document persistence/read-back, replacement history, file type/signature/size validation, duplicate prevention, explicit storage-unavailable behavior, Storage object-key confirmation, private document ownership, GSTIN exemption rules, tender creation/submission gates, and Admin document/Organisation verification actions.
- `py -3.13 manage.py makemigrations --check --dry-run` — **no model changes pending**.
- `node .\\node_modules\\vite\\bin\\vite.js build --bypass-lock` from `frontend/` — **passed**. Vite emitted its existing advisory for chunks larger than 500 kB.
- Pylance syntax checks for changed Python views, services and test files — **no syntax errors**.

**External/manual verification still required**

- `backend/.env` has no `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` or `SUPABASE_STORAGE_BUCKET`. Therefore no real Supabase upload/object read-back or live database document record could be verified in this environment. With this configuration, uploads correctly fail with HTTP 503 until the private bucket and credentials are configured.
- No authenticated browser session or running Django server was available. Browser clicking, reload/logout-login persistence, in-app preview/download against real storage, and the full four-document/Admin review journey were not performed. The automated persistence checks use the isolated test database and a mocked successful Storage object response; they are not evidence of live Supabase storage.
- Configure the private bucket and service-role credentials, then complete authenticated browser and real Storage verification before release.

### 2026-12-09 10:23 IST — Organisation profile page load failure

- Reproduced the screenshot’s underlying issue: the configured PostgreSQL database had `organisation.0003_organisationdocumentrevision_and_more` unapplied, while profile serializers and document-list queries already expected its new fields.
- Applied `py -3.13 manage.py migrate organisation 0003 --noinput` to the configured development database (`DJANGO_DEBUG=True`). Django reported `OK`; `showmigrations organisation` now marks `0001`, `0002` and `0003` applied.
- Verified read-only authenticated API calls against an existing Organisation profile: `GET /api/organisation/profile/` returned **200** and `GET /api/organisation/profile/documents/` returned **200** with all **4** required-document entries.
- The integrated browser had no shared authenticated session and redirected to `/login`; the user’s authenticated visual page could not be reloaded here. Supabase Storage remains unconfigured, so this migration fixes the profile schema error but does not enable real document uploads until the bucket credentials are supplied.

### 2026-12-09 10:35 IST — Organisation document cards and profile identity

- Restyled each required document as a colorful folder/document card inspired by the supplied reference. Cards remain visible while editing profile details and show the document filename below the folder artwork.
- Clicking a stored document card (or using Enter/Space) opens a full-viewport viewer with PDF/image preview, download control, close action and document name/type caption. Unsupported formats have an explicit information state and download option.
- Added per-document upload progress, success, failure and refresh-warning status beside the upload controls. Success is shown only after the upload request and document-list refresh both succeed; a successful upload with failed refresh is identified separately.
- Organisation workspace header and avatar now use the saved Organisation profile name from the backend, update after profile edits, and fall back to the signed-in user's name when the profile name is unavailable.
- Frontend production build (`node .\\node_modules\\vite\\bin\\vite.js build --bypass-lock`) — **passed**; Vite retained its large-chunk advisory.
- Authenticated interactive visual testing was not available in this session; the browser shared with the agent was redirected to `/login`. Real file preview and upload status require a configured Supabase private bucket.

### 2026-12-09 10:46 IST — Profile editing and saved document cards

- Made the saved/read-only profile view show document thumbnails with the lower portion blurred, uploaded filenames, verification status, and preview/download actions. Upload/replace and GSTIN declaration controls are shown in Edit Profile mode; the missing-documents modal and tender redirect now open the profile in edit mode so Upload Now leads to usable controls.
- Added authenticated organisation-logo upload to the edit form, with client-side preview and backend PNG/JPG/JPEG MIME/signature/size validation. The profile serializer now exposes a private owner-scoped logo URL.
- Edit Profile now focuses the first editable field when opened. Existing organisation name, type, registration number, PAN/GSTIN, address, representative, email and phone fields remain editable and save back into read-only profile view. The workspace header refreshes from the saved profile name.
- Improved the document upload error text: the displayed 503 means private Supabase Storage configuration is absent; the upload is not saved. No fake success or insecure public/local document fallback was added.
- `py -3.13 manage.py test organisation.tests admin_panel.tests -v 1` — **38 tests passed**, including the profile logo test. Targeted logo and storage-configuration tests also passed after the final API message adjustment.
- `py -3.13 manage.py makemigrations --check --dry-run` — **no model changes pending**.
- Direct Vite production build — **passed** with the existing large-chunk advisory. A real authenticated visual edit/upload/preview test remains unverified because no authenticated browser session or Supabase Storage configuration is available.

### 2026-12-09 10:57 IST — No-change edit flow and legacy image preview

- The no-change Save Changes path no longer closes Edit Profile. It now keeps the editable form open and asks for a field or image change before saving, avoiding the confusing read-only view with “No changes to save.”
- Found the existing typed Organisation document record had a filename and stored file but empty `file_type` metadata. The authenticated preview route already returned HTTP 200 with `image/png`; the frontend therefore lacked the MIME type needed to select the image preview. The document serializer now infers a missing MIME type from the stored filename extension without overriding recorded MIME metadata.
- Verified against the existing database after the fix: the registration document API now returns `image/png`; its authenticated private preview route returns HTTP 200 and `image/png`.
- Current Django settings loaded by `manage.py shell` report no Supabase URL, service-role key, or bucket configured. Existing local file storage is present for the previously saved image; this does not verify Supabase upload. New document uploads continue to fail explicitly until backend storage settings are available.
- Added a regression test for legacy image MIME inference.
- `py -3.13 manage.py test organisation.tests admin_panel.tests -v 1` — **39 tests passed**; Django system check passed.
- `py -3.13 manage.py makemigrations --check --dry-run` — **no model changes pending**.
- Direct Vite production build — **passed** with the existing large-chunk advisory.

### 2026-12-09 11:35 IST — Supabase document storage integration follow-up

**Files changed**

- `backend/organisation/services.py`
- `backend/organisation/views.py`
- `backend/organisation/tests/test_organisation.py`
- `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`
- `frontend/src/Organisation/styles/organisation.css`
- `AUDIT.md`

**Findings and changes**

- Safely inspected only whether storage variables were populated. `backend/.env` and active Django settings contain the service-role key and the expected bucket name, but **do not contain/load `SUPABASE_URL`**. The private document upload endpoint therefore correctly still returns HTTP 503; no storage request can be made without the project URL. No credentials or URL values were logged.
- Rechecked after the user confirmed saving the URL: the parsed `backend/.env` still contains only the service-key and bucket variable names, and a fresh Django process still loads an empty URL. The running backend was not restarted and no real Storage calls were attempted.
- Added authenticated Organisation document deletion for the current Storage object and its retained replacement-history objects. Storage deletion must succeed before the database document/revisions are removed; storage errors return HTTP 502 and preserve the database record for retry. The edit-mode card now has an in-app delete confirmation.
- Added compensation to remove a newly uploaded Storage object if creation/replacement fails to persist in the database; existing replacement files remain retained as revision history.
- Private file access now serves a legacy local file only when that local object exists; otherwise it requires configured Supabase settings and redirects to a short-lived signed URL. Signed URL creation errors are reported as HTTP 502 rather than an unhandled server error. Signed URL responses that already include `/storage/v1/` are normalized without duplicating that path.
- No migration or authentication changes were made.

**Validation and remaining verification**

- `py -3.13 manage.py test organisation.tests -v 1 --keepdb` — **37 tests passed**. The first run without `--keepdb` could not create the test database because `test_postgres` already exists; no database was deleted. The retry reused the existing test database. The expected storage-failure test logged its simulated exception.
- Focused upload/replacement/delete/preview/download tests — **6 passed**.
- `py -3.13 manage.py makemigrations --check --dry-run` — **no changes detected**.
- Python syntax checks for the changed backend source/tests — **passed**.
- Direct Vite production build — **passed** with the pre-existing large-chunk advisory.
- **Not verified against real Supabase:** no real upload, bucket object, signed preview/download, replacement or deletion was possible because `SUPABASE_URL` is absent from `backend/.env` and Django settings. No backend restart was performed, because restarting with the same missing URL would leave uploads unavailable. Authenticated browser verification also remains outstanding.

### 2026-12-09 11:49 IST — Supabase URL derived from DATABASE_URL and live storage verified

**Files changed**

- `backend/nleta_backend/settings.py`
- `backend/organisation/tests/test_organisation.py`
- `AUDIT.md`

**Findings and changes**

- The configured `DATABASE_URL` is a Supabase pooler connection, not a `SUPABASE_URL`. Added a narrow fallback that derives the Supabase API URL only when the database host is a Supabase pooler and its username has the standard `postgres.<project-ref>` form. An explicitly configured `SUPABASE_URL` still takes precedence; unrelated database URLs do not produce a guessed Storage URL.
- Added regression coverage for valid Supabase pooler inference and rejection of non-Supabase or incomplete connection URLs.
- Confirmed the configured bucket is reachable and reports `public=false`; credentials, connection strings, and project identifiers were not printed.

**Real Storage/API verification**

- Restarted the Django backend with the updated settings. The live CSRF endpoint returned HTTP 200.
- Ran a temporary authenticated Organisation API flow against the real Supabase database and private Storage bucket inside a rollback-only database transaction:
  - Uploaded a PDF through the Organisation document endpoint; confirmed the exact bytes could be read from the bucket and the document record appeared in the authenticated list.
  - Opened the authenticated preview route and downloaded the signed URL; both returned the expected PDF bytes.
  - Replaced the document; confirmed the replacement appeared in the list and the old path was retained in revision history.
  - Deleted the document through the authenticated endpoint; confirmed its database record was absent and both current and historical Storage objects were no longer downloadable.
  - Confirmed the temporary database user/profile did not persist after rollback. Temporary Storage objects were removed.
- This was an authenticated API integration check using a temporary forced-authenticated test user, not an interactive browser login. The shared browser pages were unauthenticated, so a manual visual browser check was not performed.

**Validation**

- `py -3.13 manage.py test organisation.tests -v 1 --keepdb` — **38 tests passed**; Django system check passed. The existing `test_postgres` database was reused, not deleted.
- Focused URL-inference test — **passed**.
- `py -3.13 manage.py makemigrations --check --dry-run` — **no model changes pending**.
- Python syntax checks for the updated settings and Organisation tests — **passed**.
- The frontend production build passed in the preceding storage-integration validation; no frontend files changed in this follow-up.

### 2026-12-09 11:56 IST — Organisation logo Save Changes recognition

**Files changed**

- `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`
- `AUDIT.md`

**Findings and changes**

- The supplied screenshot showed the Save handler taking its “No changes” branch after image selection. The logo upload depended on a React state value passing an `instanceof File` check, so the selected image was not recognized as a pending upload.
- Store the selected file in a ref at selection time and detect it by its non-zero file size. Saving a selected image now reaches the logo upload request; after a successful save and profile refresh, the page exits edit mode and shows the existing Edit Profile action.
- No other profile fields, document flows, API endpoints, or panels were changed.

**Validation**

- Direct Vite production build — **passed**, with the existing large-chunk advisory.
- The frontend has no configured component-test suite. Interactive browser verification was unavailable because the shared browser page was unauthenticated.

### 2026-12-09 12:00 IST — Account email and password settings

**Files changed**

- `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`
- `backend/accounts/views.py`
- `backend/accounts/urls.py`
- `backend/accounts/tests.py`
- `AUDIT.md`

**Findings and changes**

- Account Settings displayed a hard-coded example email, and its password fields/button had no submit handler or backend endpoint.
- Registered email now comes from the authenticated login session, with the Organisation profile's official email as a fallback; the displayed email is read-only.
- Added a session-authenticated, CSRF-protected password-change endpoint. It checks the current password, confirmation, and Django's configured password validators; it rejects reusing the current password, hashes the new password, and preserves the active session.
- Connected the Account Settings form to that endpoint with mismatch feedback, busy state, success/error messages, and password-field reset after success. No login, registration, or role architecture was changed.

**Validation**

- `py -3.13 manage.py test accounts.tests -v 1 --keepdb` — **13 tests passed**.
- Focused password-change tests for unauthenticated denial, current-password/confirmation/strength validation, hash update, session persistence, and old/new login behavior — **3 passed** after the final backend edit.
- Direct Vite production build — **passed**, with the existing large-chunk advisory.
- Python syntax checks passed; Pylance reported no new diagnostics in `accounts/views.py`.
- Interactive browser submission was not performed because the shared browser session was unauthenticated.

### 2026-12-09 12:07 IST — Account Settings mobile number binding

**Files changed**

- `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`
- `backend/organisation/tests/test_organisation.py`
- `AUDIT.md`

**Findings and changes**

- The Account Settings mobile field still displayed the hard-coded `+91` placeholder. It now fetches `mobile_number` from the authenticated Organisation profile API and is read-only, matching its account-information purpose. The login email remains primary, with profile email as fallback.
- Added an assertion that the profile API returns the saved mobile number.

**Validation**

- Focused Organisation profile API test — **passed**.
- Direct Vite production build — **passed**, with the existing large-chunk advisory.
- The shared browser pages remain logged out, so an interactive account-session check was not possible. No password was requested or changed on the user's behalf; the password-change flow is covered by the preceding 13-account-test and 3-focused-test results.

### 2026-12-09 12:36 IST — Organisation sidebar active-link matching

**Files changed**

- `frontend/src/Organisation/components/OrganisationLayout.jsx`
- `frontend/src/Organisation/styles/organisation.css`
- `AUDIT.md`

**Findings and changes**

- React Router's default prefix matching marked both `Create New Tender` and its parent-prefix sibling `My Tenders` active at `/organisation/tenders/create`. `My Tenders` now uses exact matching so only the current page is highlighted.
- Reverted an unrelated select-indicator styling change made while initially interpreting the report as a dropdown-arrow issue.

**Validation**

- `node .\node_modules\vite\bin\vite.js build --bypass-lock` — **passed**; Vite reported the existing large-chunk advisory.
- Interactive browser verification was unavailable because the shared browser session is unauthenticated.

### 2026-12-09 13:43 IST — Tender publish and payment approval workflow

**Files changed**

- `frontend/src/Organisation/pages/CreateNewTenderPage.jsx`
- `frontend/src/Organisation/styles/organisation.css`
- `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`
- `backend/organisation/views.py`
- `backend/organisation/tests/test_organisation.py`
- `frontend/src/admin/pages/Payments/PaymentApprovalsPage.jsx`
- `frontend/src/admin/styles/admin.css`
- `backend/admin_panel/serializers.py`
- `backend/admin_panel/views.py`
- `backend/admin_panel/tests/test_admin_panel.py`
- `AUDIT.md`

**Findings and changes**

- Grouped tender entry into five steps while retaining all step fields in the form so values remain present when moving between steps and are included in the API payload.
- Required fields and organisation documents determine whether a step is complete. Visited incomplete steps appear yellow; completed steps remain complete when navigating backward. Publishing routes to the first incomplete step and requires the required fields and organisation documents.
- Replaced the user-facing draft action with Publish. Publishing creates or updates the tender, submits it to the existing backend validation, then opens payment verification for that tender.
- Payment verification loads the configured charge and requires a transaction reference, payment date, positive amount and screenshot. Organisation payment details are owner-scoped.
- Admin payment review provides private proof links and verifies the submitted details. Approval publishes the tender and records the existing status history, audit event and approval request update; published tenders appear in My Tenders.
- No migration or external payment gateway was added.

**Validation**

- Vite production build — passed; the existing advisory for chunks larger than 500 kB remains.
- Browser check — verified only Create New Tender is active in the sidebar; an incomplete visited step is yellow; a fully filled required first step is complete and stays complete after navigating back.
- Focused Django tests for payment submission, Admin payment approval/publication and Admin access to private payment proof — **3 passed**; Django system check passed.
- The initial 47-test run exposed two test issues: an existing payment fixture omitted newly required proof fields, and publication assertions were placed in the private-file test. Both test issues were corrected. A focused rerun using the preserved test database passed; the full suite was not rerun.

### 2026-12-09 14:12 IST — Tender reference, form validation and stepper refinement

**Files changed**

- `backend/organisation/models.py`
- `backend/organisation/views.py`
- `backend/organisation/migrations/0004_tender_reference_and_terms_confirmation.py`
- `backend/organisation/tests/test_organisation.py`
- `frontend/src/Organisation/pages/CreateNewTenderPage.jsx`
- `frontend/src/Organisation/styles/organisation.css`
- `AUDIT.md`

**Findings and changes**

- Tender references are generated server-side from each organisation name's word initials, the backend-local date in `DDMMYYYY` format, and that organisation/date's next two-digit sequence. For example, `Student Welfare Society` on 09-12-2026 receives `SWS0912202601`; the next same-day tender receives `SWS0912202602`. Client-supplied reference values are ignored. My Tenders and Admin views continue to display the serializer-generated reference.
- Increased the reference field capacity and added a persisted terms-confirmation flag. Backend submission now enforces the same key required tender fields as the UI, plus a bidder-document selection and terms confirmation. These values are persisted before the payment workflow can start.
- Removed numbered step indicators and the “Step x of 5” heading; the progress strip uses arrows and completion marks. Active/visited incomplete steps are yellow, and a step is green only when its required fields are complete.
- Removed default-checked bidder-document boxes. The form now distinguishes bidder documents from the organisation's separately uploaded profile documents and requires an explicit bidder-document selection.
- Clarified the tender category versus service/contract model, and the short tender summary versus detailed scope. Tender contact fields prefill from the organisation profile but remain editable. Equipment rows are optional and empty rows are not sent.
- Found and fixed a navigation defect: the Publish click could also trigger the dynamically rendered Next submit button, advancing past the first incomplete step. Next is now a button action; browser verification confirmed incomplete Publish stays on the correct section and sends no tender-create request.
- Admin payment approval sets `publication_date` to the current timestamp. This overwrites any publication date entered in the form, consistent with treating that field as the actual publication timestamp; if the form value is meant to be a scheduled date, a separate persistence policy/field is needed before changing this behavior.

**Validation**

- `node .\\node_modules\\vite\\bin\\vite.js build --bypass-lock` — passed; the existing >500 kB chunk advisory remains.
- `py -3.13 manage.py test organisation.tests admin_panel.tests -v 1` against an isolated SQLite test database — **48 passed**; Django system check passed. A follow-up persistence test also passed and confirmed contact, scope, specification, terms, and confirmation values read back from the database.
- `py -3.13 manage.py makemigrations --check --dry-run` against local SQLite — **no changes pending**.
- Backend tests confirmed the exact `SWS0912202601`, daily increment, organisation separation and next-day reset. Browser verification confirmed the UI has no visible step numbers, bidder documents start unchecked, font sizes are larger, required steps turn green only when complete, and incomplete Publish does not create a tender. A fully completed form showed all steps complete and Publish enabled; Publish was not clicked.
- The configured PostgreSQL pool reported its connection limit during an initial migration-history check. No live migration or tender was created; all subsequent tests/checks used SQLite. Apply migration `0004` to the intended application database before deploying this schema change.
- The first SQLite-focused test run exposed a missing `date` test import and an overlong reference regex; both test-only issues were fixed before the passing focused and full runs.

### 2026-12-09 14:16 IST — Per-tender payment flow and required-field markers

**Files changed**

- `frontend/src/Organisation/components/OrganisationLayout.jsx`
- `frontend/src/Organisation/pages/CreateNewTenderPage.jsx`
- `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`
- `frontend/src/Organisation/styles/organisation.css`
- `backend/organisation/views.py`
- `backend/admin_panel/views.py`
- `backend/organisation/tests/test_organisation.py`
- `backend/admin_panel/tests/test_admin_panel.py`
- `AUDIT.md`

**Findings and changes**

- Required-field asterisks on the tender and payment forms now use a dedicated red marker (`#c62828`); the field-label text keeps its existing color.
- Moved Payment & Verification above My Tenders in the organisation sidebar. My Tenders now maps tender statuses correctly and shows Pay Now / Resubmit Proof for tenders that can accept payment.
- The final valid tender submission creates its own one-to-one `TenderPayment` record, tied to the same tender ID and generated tender reference. It snapshots the configured `ORGANISATION_PLATFORM_CHARGE` base amount to two decimal places. That amount is immutable for that tender's payment workflow; the Admin checks the submitted payment against that stored charge.
- Payment & Verification lists only tenders awaiting payment or payment resubmission; drafts no longer appear. It shows Payment Pending with that tender's generated reference and amount. Pay Now opens the proof form for that exact tender, without a tender dropdown; the amount is read-only. After proof submission, the form closes and the status is shown as awaiting Admin verification.
- Backend payment proof submission now rejects Draft tenders and amounts that do not exactly match the tender's stored base charge. The payment-details endpoint also refuses tenders outside the payment/resubmission states.
- Added a full isolated-database workflow test: create a tender with form fields and equipment, read back its generated reference and stored fields, submit it, verify the per-tender charge, submit proof and approve as Admin. It confirms the same tender record is published after approval and its generated reference/data remain available.

**Validation**

- `py -3.13 manage.py test organisation.tests admin_panel.tests -v 1` against isolated SQLite — **51 passed**; Django system check passed. Follow-up end-to-end persistence test with date-schedule assertions — **1 passed**.
- `py -3.13 manage.py makemigrations --check --dry-run` against local SQLite — **no changes detected**.
- Vite production build — **passed** (`VITE_EXIT=0`); the existing large-chunk advisory remains.
- Browser check — required asterisks computed to `rgb(198, 40, 40)`; sidebar order is Payment then My Tenders. With a mocked pending tender, the page showed `SWS0912202601`, the matching `₹999.00` charge and Pay Now; clicking it opened the proof form for the same reference with no tender selector. No payment proof was submitted in the browser.
- No live tender, payment or production database was modified. The complete persistence and Admin publication flow was exercised only in the isolated test database; file storage was mocked.
- The first focused run had a test-only reference expectation error (`Test RWA` initials are `TR`, not `TRW`); after correcting it, the focused flow and all 51 tests passed. PowerShell initially reported the Vite size advisory as a native stderr error; the captured build process exit was `VITE_EXIT=0`.

## 2026-12-09 14:58 +05:30 - Admin-managed tender payments

This addendum supersedes the earlier payment bullets above where they say the base charge is immutable or the payment-details endpoint rejects completed tenders.

**Files changed**

- `backend/admin_panel/models.py`
- `backend/admin_panel/migrations/0002_tenderpaymentconfiguration.py`
- `backend/admin_panel/serializers.py`
- `backend/admin_panel/urls.py`
- `backend/admin_panel/views.py`
- `backend/admin_panel/tests/test_admin_panel.py`
- `backend/organisation/models.py`
- `backend/organisation/migrations/0005_payment_method_and_approved_charge.py`
- `backend/organisation/serializers.py`
- `backend/organisation/views.py`
- `backend/organisation/tests/test_organisation.py`
- `frontend/src/admin/pages/AdminWorkspacePages.jsx`
- `frontend/src/admin/pages/Payments/PaymentApprovalsPage.jsx`
- `frontend/src/admin/services/adminApi.js`
- `frontend/src/admin/styles/admin.css`
- `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`
- `frontend/src/Organisation/styles/organisation.css`
- `AUDIT.md`

**Changes**

- Added a database-backed Admin tender-payment configuration with an initial base charge of ₹999, the supplied SBI bank details, selectable UPI/NEFT/cheque/bank-transfer/other methods, and Admin-managed UPI ID and QR.
- Admin QR images upload to private Supabase Storage. Only the object path is stored in PostgreSQL; APIs return signed URLs. The organisation payment page hides UPI until an ID or usable QR is configured.
- Changing the base charge updates every tender payment's current `charge_amount`, including paid/published tenders. Approved amounts remain in `approved_charge_amount` as historical evidence. Pending proof with a paid amount that no longer matches moves to resubmission-required, gets payment/tender history records, and updates any existing Admin approval request so it cannot remain misleadingly pending.
- Organisation payment now records the selected method, shows the configured bank details, and displays three payment stages: Payment Pending → Verification Pending → Payment Complete. Completed tenders remain visible with their historical approved amount.
- Increased required-document checklist checkboxes and kept the payment, Admin settings, and QR controls responsive.
- App settings resolve to `django.db.backends.postgresql` with Supabase configured. After explicit user authorization, migrations `admin_panel.0002_tenderpaymentconfiguration`, `organisation.0004_tender_reference_and_terms_confirmation`, and `organisation.0005_payment_method_and_approved_charge` were applied successfully. The singleton configuration row was seeded with ₹999 and the supplied bank details. Existing approved payment amounts were backfilled into `approved_charge_amount`; no live tender or payment was created and no proof/status was changed.

**Validation**

- `py -3.13 manage.py test organisation.tests admin_panel.tests -v 1` using isolated in-memory SQLite — **54 passed**; Django system check passed.
- Focused Admin fee-update and QR-upload regression tests using mocked Supabase Storage — **2 passed**; no external storage upload occurred.
- `py -3.13 manage.py makemigrations --check --dry-run` using isolated SQLite — **no changes detected**.
- Vite production build — **passed**; the existing large-chunk advisory remains.
- Pylance syntax checks — no syntax errors in the modified Python modules.
- Browser route check reached the local payment page but the API returned 401 in the available browser session, so authenticated UI interactions were not verified.
- Confirmed application configuration selects PostgreSQL and has a Supabase URL configured. All test writes used only the isolated in-memory SQLite database.
- Post-migration Supabase verification confirmed the configuration row and methods/bank details are present, all three migrations are recorded as applied, and there are no approved payment rows missing their historical charge snapshot. Account number and connection credentials were not printed.

## 2026-12-09 15:16 +05:30 — Fee update boundary, notifications and database enforcement

This addendum supersedes the earlier fee-policy bullet that said Admin base-charge changes update every tender. It also supersedes the historical development note that SQLite is a supported fallback.

**Files changed**

- `backend/admin_panel/views.py`
- `backend/admin_panel/tests/test_admin_panel.py`
- `backend/organisation/views.py`
- `backend/organisation/urls.py`
- `backend/organisation/tests/test_organisation.py`
- `backend/nleta_backend/settings.py`
- `backend/README.md`
- `frontend/src/admin/pages/AdminWorkspacePages.jsx`
- `frontend/src/Organisation/components/OrganisationLayout.jsx`
- `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`
- `frontend/src/Organisation/styles/organisation.css`
- `AUDIT.md`

**Changes**

- Admin base-charge changes now update only tender payments still in `NOT_SUBMITTED` with no payment evidence. A submitted proof, UTR, payment date, amount, screenshot or receipt preserves that tender's quoted charge throughout verification and approval.
- Updated the Admin settings explanation so it matches the persisted fee rule.
- Added a recipient- and organisation-scoped unread-count API. Notification lists, dashboard notifications and mark-as-read operations are scoped to the logged-in Organisation user; the header badge now uses that count rather than a hardcoded value and refreshes periodically.
- Added a visible Organisation home link, kept Payment & Verification above My Tenders, and improved the empty My Tenders state with a create-tender action.
- Removed the SQLite application-database fallback. Django now requires a PostgreSQL `DATABASE_URL`; README setup instructions say to use the configured Supabase PostgreSQL database in development and production. No schema migration was needed.

**Validation**

- Focused fee-boundary and notification-scope tests passed against the existing dedicated PostgreSQL test database with `--keepdb` (**2 passed**); the live application database was not used for test writes.
- Frontend production build passed. Vite still reports the existing advisory about a bundle chunk larger than 500 kB.
- Pylance syntax checks found no syntax errors in the modified Python modules.
- Authenticated, read-only browser verification confirmed zero unread Organisation notifications, an empty My Tenders state with its create action, a visible home link, Payment & Verification above My Tenders, and no records in Admin Manage All Tenders. The Organisation documents remain pending Admin review; no verification action was taken.
- The authenticated Admin Platform Settings page rendered the tender-payment controls with the configured ₹999 charge and all five payment methods. The UPI ID and QR are not configured, so the Organisation UI must continue to hide UPI until genuine details are supplied. No settings were changed.
- The full create-tender → proof-submission → Admin approval/publication workflow test passed (**1 test**) on the dedicated PostgreSQL test database. Test tender data was transaction-isolated and proof-file storage was mocked; nothing was created in the live application database or uploaded to Supabase Storage. An initial test invocation used the wrong module label; the corrected label passed.
- Legacy SQLite data was not inspected or imported. A CSV/JSON/PostgreSQL export is needed if historical records must be migrated without using SQLite.
- No live tender was created, no payment proof was uploaded, and no payment was approved or tender published. Genuine tender requirements and payment evidence are still needed to complete the live workflow.

## 2026-12-09 16:18 +05:30 — Admin publication review UI and equipment selection

**Previous-task report:** The prior session implemented and tested the per-tender payment submission and backend Admin approval/publication flow. It did not create or submit any live tender or payment. The Admin payment verification page existed, but its link to `/admin/publications` had no frontend route, so the Admin could not review tender details or complete publication through that UI.

**Changes**

- Added the Admin Tender Publication Review route and sidebar link. Admins can search/filter eligible tenders, inspect full tender fields and equipment, view/download any tender attachments and payment proof, review status history, approve for publication, publish, hold, or reject with required remarks where applicable.
- Admin tender detail now returns authenticated private-file URLs for tender attachments and complete payment details/proof URLs. Publication records can be searched and filtered by state.
- Made equipment type option values explicit and added an accessible label to the select.
- No migration or database configuration changes.

**Validation**

- Direct Vite production build — **passed** (existing large-bundle advisory remains).
- Django system check — **passed**.
- The new Admin tender-detail/file-link API test — **passed** on the existing isolated PostgreSQL test database (`--keepdb`).
- Admin panel test module — **13/14 passed**. One existing end-to-end assertion expects `publication_date` to be null after submission, but the submitted test tender contains a planned publication timestamp (`2026-12-10T09:00:00Z`). This assertion failure is unrelated to the added review UI/API; the publication-date policy remains unchanged.
- No live application records were written.
- No tender form fields were filled; no payment proof was uploaded; no review action was submitted.

### 2026-12-09 16:31 +05:30 — Localhost authentication connectivity

- Diagnosed the generic authentication-service error as an IPv6 loopback mismatch: the browser's `localhost` API request can resolve to `::1`, while Django is listening on `127.0.0.1`. Confirmed IPv4 API access succeeds and IPv6 access is refused.
- In Vite development, API clients now use same-origin `/api`; Vite proxies `/api` requests to Django at `127.0.0.1:8000`. This avoids the localhost IPv6 mismatch and cross-origin cookie handling. An explicit `VITE_AUTH_API_BASE_URL` continues to override the development default.
- Verified the configured `info@nleta.com` account exists and is active with the Admin role. No password was checked or login submitted.
- No database writes or migrations.

### 2026-12-09 16:40 +05:30 — Equipment type click selection

- Replaced the Equipment type native dropdown with a small accessible click-to-select menu. Clicking Passenger Lift, Goods Lift, Escalator, or Other now updates the displayed value and the tender's equipment state immediately; Escape closes the menu.
- Kept the options and submitted equipment values unchanged.
- Stopped the temporary Vite process after proxy verification; no background development command was left running.

### 2026-12-09 16:45 +05:30 — CSRF origin for Vite fallback port

- Added the exact local origins `http://localhost:5174` and `http://127.0.0.1:5174` to active backend environment settings, safe defaults, and `.env.example` for both CORS and CSRF.
- In `DEBUG` mode, the exact local Vite origins are merged into both allowlists even when the shell environment already contains older `FRONTEND_ORIGINS` or `CSRF_TRUSTED_ORIGINS` values.
- Updated backend frontend-connection notes: Vite may fall back to port 5174, and development uses the same-origin `/api` proxy unless an explicit API URL overrides it.
- Django system check passed. A live, no-credentials POST from `http://localhost:5174` passed CSRF/CORS and returned the expected missing-login-fields response (HTTP 400); no credentials were submitted and no records were changed.
- No wildcard origins, database writes, or payment/tender submissions.

### 2026-12-09 16:56 +05:30 — Tender schedule validation feedback

- The reported `POST /api/organisation/tenders/` response was HTTP 400 with a 91-byte body. That size matches the backend's bid-submission schedule validation responses; the log did not include the response body, so the exact failing date pair could not be determined.
- Updated `CreateNewTenderPage.jsx` to check the same three date-order rules before sending the create request, show the relevant message, and focus the date that needs correction. Existing form entries stay in place.
- Backend serializer field errors are now rendered in the form instead of being replaced by the generic publish/payment message.
- Direct Vite production build passed (existing large-chunk advisory remains). `npm run build` exited with code 1 without diagnostic output in this shell; the equivalent direct Vite command succeeded.
- No live tender was submitted and no payment was made.

### 2026-12-09 17:10 +05:30 — Admin payment verification navigation and settings

- Replaced the Admin sidebar's User Verification entry with Payment Verification, linking to the existing `/admin/payments` route. The old `/admin/verifications` route now redirects to payment verification.
- Payment Verification defaults to the `verification_pending` queue. The existing Admin API already reads `/api/admin/payments/`, including proof URLs, submitted amount, UTR, tender reference, organisation and payment status.
- Kept fee/method/bank/UPI/QR configuration in the Payment Verification page's Payment Settings tab, and removed the duplicate tender-payment configuration UI/API loading from Platform Settings. Platform Settings now contains only general settings.
- Added a regression test that submits proof through the Organisation payment endpoint and checks that Admin's pending payment list returns that same payment and proof metadata.
- Direct Vite production build passed (existing large-chunk advisory remains). The focused Django test could not initialize its isolated PostgreSQL test database because the Supabase session pool reported `EMAXCONNSESSION` (15 client limit); no application or test records were written by that attempt.
- No migration or live payment/review action was performed.

### 2026-12-09 17:26 +05:30 — Admin payment queue connectivity follow-up

- Corrected the Admin route import casing in `frontend/src/App.jsx`; the running Vite page had been loading the old Admin module, so its Payment Verification navigation did not appear. The updated browser page now shows the Payment Verification menu and queue.
- A no-credentials GET to `/api/admin/payments/` returned HTTP 403, confirming the API route is registered and enforcing authentication. The authenticated queue request still displayed a load error; its exact response was not available from the browser session.
- The focused backend test attempt had already hit Supabase's 15-session connection limit (`EMAXCONNSESSION`). Set Django's default database connection age to zero, with `DJANGO_DB_CONN_MAX_AGE` as an explicit override, so pooled connections are released after requests and reduce session-pool pressure.
- Updated the Admin queue error state to show an HTTP status or an explicit backend-connectivity message instead of masking the cause with a generic error.
- Backend server restart is required for the database connection-age setting to take effect. No payment records or review actions were read or changed by the unauthenticated route probe.
- Validation: direct Vite production build passed (existing large-chunk advisory remains); Python compilation of `nleta_backend/settings.py` passed. The authenticated live queue and focused Django integration test remain unverified; the previous test attempt was blocked by the Supabase session limit.

### 2026-12-09 17:29 +05:30 — Admin payment review UI and proof preview

- Replaced the horizontally scrolling payment table with responsive review cards showing the tender, organisation, amount, transaction reference, payment date, method, proof and status in larger text. Reason entry now appears only after choosing Reject or Request correction.
- Added an in-page proof preview dialog and normalized private-file links to the configured Admin API origin. The old absolute `127.0.0.1` links did not match the Admin page's `localhost` session origin; the preview now uses the authenticated `/api` route.
- Verified the currently running Admin page shows the payment queue and that its Preview button renders the submitted image in the dialog. Did not verify, reject, or request changes to any payment.
- Direct Vite production build passed (existing large-chunk advisory remains).

### 2026-12-09 17:47 +05:30 — Admin payment settings and Organisation instructions

- Reorganized Fees & Instructions into clearer fee, payment-method, UPI and bank-instruction sections, with larger grouped settings UI and explicit QR upload/save behavior. Upload/removal persists immediately; Save payment settings persists the fee, enabled methods and text instructions.
- Switching between payment queue and settings now clears stale success/error notices. Organisation payment details display only the instructions for the chosen method, and unavailable methods are omitted.
- Backend settings validation now requires a UPI ID or QR when UPI is enabled, and bank name/account/IFSC when NEFT or bank transfer is enabled. Removing the only active UPI instruction is blocked.
- Added focused coverage for settings propagation, incomplete instructions, unavailable Organisation methods and preventing removal of the only UPI instruction. Split missing-UPI and missing-bank test cases so DRF's field-level blank-value errors are tested separately from object-level UPI validation.
- Direct Vite production build passed (existing large-bundle advisory remains). Four focused Django tests passed with `--keepdb`; Django system check passed as part of the test run. The first run exposed the test assertion issue described above; the corrected run passed.
- Visually checked the running Admin Fees & Instructions tab: fee, payment methods, UPI and bank fields, upload guidance and Save action render. The currently loaded configuration reports that UPI has no ID or QR; bank details are present. No settings were saved or changed during the check.
- No live payment settings, QR image or payment records were changed.

### 2026-12-09 17:48 +05:30 — Optional UPI instructions

- Made the UPI ID and QR optional when saving Admin payment settings or enabling UPI. Admin can remove the QR even when no UPI ID is set.
- Organisation payment configuration now keeps enabled UPI available without an ID/QR, and UPI payment proof submission no longer rejects the method just because optional instructions are blank. NEFT and bank transfer still require bank name, account number and IFSC.
- Organisation payment details display each available UPI instruction; missing UPI ID and QR are explicitly shown as `N/A`. Admin settings explain that missing details are optional and will appear as `N/A`.
- Four focused Django tests passed, including optional UPI save, Organisation method/configuration propagation, QR removal, and continued bank-field validation. Django system check passed. Vite production build passed (existing large-bundle advisory remains).
- Reloaded the running Admin page and confirmed the obsolete UPI-required warning is gone. The Organisation display was verified through the API response/test and frontend build; it was not opened in an authenticated Organisation browser session. No live settings or payment records were changed.

### 2026-12-09 17:53 +05:30 — Main website navigation from workspaces

- Added a persistent `Main Website` link to the Admin and Organisation sidebars, routing to `/` so users can return to the public portal with its home, login and registration entry points.
- Confirmed `/` renders the public NLETA home page. The running Admin page shows the new sidebar link and its `/` destination; the Organisation layout includes the same navigation link.
- Vite production build passed (existing large-bundle advisory remains). No data or settings were changed.

### 2026-12-09 18:05 +05:30 — Organisation payment and tender list UI

- Removed the repeated three-row green payment progress strip from payment status cards and the payment submission screen. The payment card now has one prominent status badge, larger tender/amount text, and labels the payment method separately rather than presenting it as another status.
- Replaced the My Tenders table with responsive cards backed by the existing `/api/organisation/tenders/` response. Cards show reference, title, category, creation/deadline dates, status and a Pay/Resubmit action when applicable.
- Restyled status filters as larger responsive chips with pressed-state accessibility and result counts. Added loading and clearer empty/error states so the list does not look empty while data is fetching.
- Vite production build passed (existing large-bundle advisory remains). The provided screenshots informed the redesign; no Organisation-authenticated browser session was available for a live visual check. No tender or payment data was changed.

### 2026-12-09 18:09 +05:30 — Tender cards and printable detail view

- Removed the full-width white panel surrounding My Tenders; tender cards now use fixed desktop widths and flow side by side without stretching a single result across the page.
- Added a View PDF action per tender and an Organisation-owned detail route that fetches the complete tender record from the existing detail API. The print-ready page includes populated overview, scope, technical, eligibility, commercial, date and terms fields, plus equipment and attachment metadata.
- Added a Save as PDF action using the browser's print-to-PDF dialog and print styles that remove workspace navigation from the document.
- Vite production build passed (existing large-bundle advisory remains). The authenticated Organisation route could not be visually exercised in the shared browser; no tender data was changed.

### 2026-12-09 18:11 +05:30 — Portrait tender card styling

- Updated My Tenders cards to a portrait layout (280px wide, minimum 500px tall), with a navy reference banner, vertically stacked details and full-width actions; cards remain side by side where space allows and constrain to the viewport on mobile.
- Verified with `node .\node_modules\vite\bin\vite.js build --bypass-lock` from `frontend\`: build passed. Existing large-bundle advisory remains; no authenticated Organisation browser session was available for visual validation.

### 2026-12-09 18:14 +05:30 — Compact tender cards

- Reduced the My Tenders card minimum height from 500px to 410px and shortened the reference banner, icon, content spacing, detail rows and action buttons to avoid excessive vertical space while retaining the portrait layout.
- Verified with `node .\node_modules\vite\bin\vite.js build --bypass-lock` from `frontend\`: build passed. Existing large-bundle advisory remains; no authenticated Organisation browser session was available for visual validation.

### 2026-12-09 18:23 +05:30 — Organisation workspace responsive UI review

- Opened all 18 Organisation navigation routes and reviewed their rendered sections. CSS-only fixes stack page-heading actions on small screens, contain the dashboard activity table within its panel, tighten the header at widths under 360px, and style file-upload rows with an accessible focus indicator.
- Checked responsive page overflow at 320px for all 18 routes: no horizontal page overflow remains. Also checked the dashboard at 390px, 768px and 1440px with no horizontal overflow or heading/action overlap.
- Verified with `node .\node_modules\vite\bin\vite.js build --bypass-lock` from `frontend\`: build passed; existing large-bundle advisory remains. No application logic, API, backend, or user data was changed.

### 2026-12-10 10:28 +05:30 — Corrigendum / Amendment workflow

- Inspected the existing Organisation amendment form/API, tender and Corrigendum models, Supabase private-file helpers, Investor tender/application/notification APIs and pages, Admin tender detail/audit APIs, and current audit history. The existing feature only created a minimally described Corrigendum; it had no numbering, snapshots, document upload wiring, Investor amendment display/notification links, unread count, or Admin amendment monitoring.
- Added Organisation migration `organisation.0007_corrigendumdocument_alter_corrigendum_options_and_more`. It adds per-tender sequential amendment numbers, issue date/type/status/publication time, immutable before/after snapshots, deadline explanation, submission-id idempotency, replaced-document references, supporting-document metadata, linked tender/amendment notifications, and database uniqueness constraints. Existing Corrigenda are backfilled in issue-date/number order. The migration was applied to the configured Supabase PostgreSQL database without resetting it.
- The Organisation API now creates and publishes amendments directly, consistent with the existing Organisation authority (there is no amendment Admin approval policy). It locks the tender row while allocating a number and updating fields, validates ownership, status, date, fields and files, and writes audit and recipient-scoped notifications in the same transaction. The tender’s current permitted fields/deadline update immediately; document history remains additive and old attachment records are retained. Field/document changes are blocked after bid submission, and amendments are blocked after bid opening or after the current deadline.
- Connected the Organisation form/history to multipart uploads, optional tender-field/deadline/document/supporting-document changes, explicit status/error messaging, old-vs-new comparisons, and duplicate-submit protection.
- Investors can view published amendment history on tender details, the Corrigendum feed, and submitted-bid technical pages. Revised files use authenticated private-file routes. Notifications link to the right tender/amendment; read state and the header unread badge use live API data. Recipient selection is limited to saved-tender Investors and existing bidders, with a unique recipient/amendment constraint. No view-tracking facility exists, so Investors who only viewed a tender are not notified.
- Admin now has a searchable amendments page showing details, snapshots, document links, notification recipients/read status, and audit entries; the Admin tender-detail API includes the same read-only amendment history.
- Files changed: `backend/organisation/models.py`, `backend/organisation/serializers.py`, `backend/organisation/views.py`, `backend/organisation/migrations/0007_corrigendumdocument_alter_corrigendum_options_and_more.py`, `backend/organisation/tests/test_organisation.py`, `backend/investor/serializers.py`, `backend/investor/views.py`, `backend/investor/urls.py`, `backend/investor/tests/test_investor.py`, `backend/admin_panel/serializers.py`, `backend/admin_panel/views.py`, `backend/admin_panel/urls.py`, `backend/admin_panel/tests/test_admin_panel.py`, `frontend/src/Organisation/pages/OrganisationWorkspacePages.jsx`, `frontend/src/Organisation/styles/organisation.css`, `frontend/src/Investor/pages/InvestorWorkspacePages.jsx`, `frontend/src/Investor/components/InvestorLayout.jsx`, `frontend/src/Investor/styles/investor.css`, `frontend/src/admin/pages/AdminWorkspacePages.jsx`, `frontend/src/admin/components/AdminLayout.jsx`, `frontend/src/admin/routes/AdminRoutes.jsx`, and `frontend/src/admin/styles/admin.css`.
- Database/environment verification: `python manage.py shell` confirmed the configured database engine is PostgreSQL and the host is Supabase; migration `0007` is applied. There are currently zero amendment rows. No tender, bid, payment, notification, or audit business records were created in the live database. The test runner reused and preserved its PostgreSQL test database (`--keepdb`).
- Backend tests: 7 focused amendment tests passed (numbering/idempotency, deadline snapshot and actual bid-window use, notification isolation, ownership/stage restrictions, Investor detail/feed/notification/read-count, Admin search/history). A further 5 related existing private-document, bid-submission, tender-discovery, and Admin-detail regression tests passed. Exact commands used:
  - `python manage.py test organisation.tests.test_organisation.OrganisationBackendTests.test_amendment_numbers_are_per_tender_and_submission_is_idempotent organisation.tests.test_organisation.OrganisationBackendTests.test_deadline_amendment_updates_tender_snapshots_and_notifies_only_interested_investors organisation.tests.test_organisation.OrganisationBackendTests.test_amendment_rejects_non_owned_tenders_and_field_changes_after_a_bid organisation.tests.test_organisation.OrganisationBackendTests.test_private_amendment_document_is_denied_to_unrelated_investor investor.tests.test_investor.InvestorPanelTests.test_published_amendment_appears_in_tender_details_and_saved_investor_feed investor.tests.test_investor.InvestorPanelTests.test_amendment_notification_is_linked_and_unread_count_updates admin_panel.tests.test_admin_panel.AdminPanelTests.test_admin_can_search_amendments_and_review_audit_and_notification_links --keepdb --noinput`
  - `python manage.py test organisation.tests.test_organisation.OrganisationBackendTests.test_private_document_preview_and_download_redirect_to_signed_urls organisation.tests.test_organisation.OrganisationBackendTests.test_private_profile_documents_are_scoped_to_the_owner organisation.tests.test_organisation.OrganisationBackendTests.test_investor_can_submit_bid_and_document investor.tests.test_investor.InvestorPanelTests.test_published_tender_discovery_and_saved_tender admin_panel.tests.test_admin_panel.AdminPanelTests.test_admin_can_view_real_organisation_and_tender --keepdb --noinput`
- `python manage.py check`, `python manage.py makemigrations --check --dry-run`, and Python compilation of changed backend modules all passed. `node .\node_modules\vite\bin\vite.js build --bypass-lock` passed; the existing large-JavaScript-chunk advisory remains.
- Browser verification: visually inspected the authenticated Organisation amendments page at `/organisation/amendments`, including its eligible tender selection, responsive history/form layout and optional file controls. The page loaded with the existing Student Welfare society tender and no amendments. No live amendment was submitted because that would change a real production tender. Separate logged-in Investor/Admin browser sessions were not available, so only their API/UI builds and automated API tests were checked.
- Not verified end-to-end against live Supabase data: actual private document upload/preview/download, receipt of live Investor notifications, Investor/Admin browser rendering, or persistence/reload of a newly created amendment. The automated tests verify API behavior using the preserved PostgreSQL test database, not live business records. These need a designated safe test tender (with permitted status/deadline and no bid-opening conflicts) and, for the browser checks, Investor/Admin sessions. No existing records should be modified for those tests.

## Future entry format

For each follow-up change, append the local date and time, files changed, behavior/reason, migrations or configuration affected, and exact validation performed/results. Record failures and follow-up fixes as well. Keep secrets and personal data out of the report.
