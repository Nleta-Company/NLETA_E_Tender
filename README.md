# NLETA Lift e-Tender Portal

## Frontend

```bash
cd frontend
npm install
npm run dev
```

For Render + Vercel deployment, see the [deployment guide](./DEPLOYMENT.md).

## Authentication backend

The backend uses Django, Supabase PostgreSQL, SMTP email OTP verification, and server-side sessions. Follow the [backend setup guide](./backend/README.md) to create the local environment, configure Supabase and Gmail SMTP, run migrations, and provision the initial admin account.

Copy `env/.env.development.example` to `env/.env.local` and set `VITE_AUTH_API_BASE_URL` to the Django API URL. For local development, start Django at `http://localhost:8000` and the frontend at `http://localhost:5173`.

## Investor BOQ workflow

The Organisation publishes the tender BOQ from the existing tender data; it does not create or enter a separate BOQ. Each Investor has a private BOQ draft for each tender. The Investor can open the BOQ from tender details, the application form, or My Applications. Selecting **Edit** opens a dedicated full-page editor for that tender; changing and saving bidder quotation fields updates the same draft across Investor pages and includes it when that Investor submits the application.

Alternatively, the Investor can download the same workbook and upload the completed `.xlsx` file during the application. Portal editing and workbook upload are mutually exclusive submission methods; saving portal edits after a workbook upload requires explicit confirmation to replace the uploaded workbook. The final submitted BOQ is locked, preserved with its application, and its financial values remain confidential until authorised financial bid opening.

Required tender documents and the Investor's required company information/documents must be provided before an application can be submitted. Admin verification is not a submission gate; its current status is shown to Organisation evaluators. Investors may also add multiple optional supporting documents. Submitted documents are retained with the bid and listed in Investor **My Applications** and Organisation **Bids**.
