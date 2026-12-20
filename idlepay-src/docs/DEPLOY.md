# Deploy and launch checklist

## What you need before you start
A server with Docker and Docker Compose, two DNS names pointing at it (for example `app.` and `api.`), and an email provider account (Resend or SMTP) so verification emails can be sent. Ports 80 and 443 must be open for automatic HTTPS.

## Steps (all manual; nothing runs by itself)
1. `cd deploy && cp .env.example .env`
2. `python ../scripts/generate_secrets.py` and paste the four secret lines into `.env`. Fill in the domains, `WEB_ORIGIN`, `NEXT_PUBLIC_WS_URL` and `SUPPORT_EMAIL`. The template uses Resend: set `RESEND_API_KEY` and `RESEND_FROM`; alternatively set `EMAIL_PROVIDER=smtp` and configure the SMTP fields. Keep `.env` out of version control.
3. `docker compose --profile tools run --rm migrate` (creates the tables; review `backend/migrations/` first).
4. `docker compose up -d --build`, then `docker compose --profile proxy up -d` for HTTPS.
5. Check `https://api.yourdomain.com/health` and open the web app.
6. Create your first administrator by following `backend/docs/ADMIN_PROVISIONING.md`.
7. Create a partner key when you have a real partner: `docker compose exec api python -m app.cli create-partner NAME`.

## Local trial (no domain)
Set in `.env`: `ENVIRONMENT=development`, `WEB_ORIGIN=http://localhost:3000`, `NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws/earnings`,
`EMAIL_PROVIDER=` (blank), `API_DOMAIN=localhost`. Then
`docker compose -f docker-compose.yml -f docker-compose.local.yml --profile tools run --rm migrate` and
`docker compose -f docker-compose.yml -f docker-compose.local.yml up --build`.
Create a sandbox partner (`docker compose exec api python -m app.cli create-partner Sandbox`), then run
`python ../scripts/smoke_test.py --partner-key ipk_...`. To watch the live balance move, use
`python ../scripts/simulate_partner.py --key ipk_... --user <id from the dashboard's /auth/me> --gb 2`.
Both scripts refuse anything that is not local.

## Before you can honestly take real users or money (not done)
- **A traffic source.** Balances only grow from partner reports. You need a signed partner and a consent-gated client app or SDK that actually shares bandwidth. Neither exists yet. Real rates must come from the partner contract.
- **Payouts stay off.** `PAYOUTS_ENABLED=false` and no payment provider is registered. Do not enable payouts before KYC and tax collection (identity, W-9/W-8) exist and a provider integration has been reviewed.
- **Legal review** of the terms, privacy policy (versions are tracked by `TERMS_VERSION` and `SHARING_POLICY_VERSION`), consent wording, tax handling and the 20% fee disclosure.
- **Tests have never been run.** Run `pytest -q` in `backend/` (and `IDLEPAY_TEST_POSTGRES_URL` for the migration check), `npm run typecheck && npm run build` in `web/`, and `pip-audit` / `npm audit`.
- **Missing features:** referrals, password reset, account export/deletion tooling (handled by email for now), fraud scoring, partner reconciliation, backups and monitoring (back up the `dbdata` volume).
- Rotate `PAYOUT_DATA_KEY` is not supported yet; keep it backed up or stored payout destinations become unreadable.
