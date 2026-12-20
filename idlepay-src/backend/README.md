# Idlepay backend: authentication (1e) plus consent, ledger, earnings and payouts (Modules 2 to 5)

Python 3.12, FastAPI, PostgreSQL, SQLAlchemy 2.x, Alembic. No command in this project runs automatically.

## Setup (manual)
1. Create a PostgreSQL database and a least-privilege application role yourself.
2. Create a virtual environment and install the pinned `requirements.txt`. Run `pip-audit` and check each pin exists.
3. Copy `.env.example` to `.env` and **export those variables yourself** (`.env` is not auto-loaded). Set `DATABASE_URL`
   and a random `JWT_SECRET`. Outside development also set a different `REFRESH_GRACE_KEY` (base64 of 32 random bytes),
   `ALLOWED_HOSTS`, `CORS_ORIGINS`, `FRONTEND_URL` and `EMAIL_PROVIDER`.
4. Review `migrations/` (001 to 004; a fresh-install chain), then run `alembic upgrade head` when you choose.
5. Start with `uvicorn app.main:app --reload`.
6. Generate API docs yourself: `python -m app.export_openapi` (writes `openapi.json`; run it with `ENVIRONMENT=development`).

## Local signup without an email provider
`python -m app.dev_verify you@example.com` prints a fresh verification link. It refuses to run unless
`ENVIRONMENT=development` and the database host is local. Open the link in your frontend's `/verify` page, which must
read the token from the URL fragment and POST `{token, password}` to `/auth/verify`.

## Endpoints
- `POST /auth/register`: same `202` response for new and existing addresses. A registration for an existing
  **unverified** ordinary account replaces its password, consent and verification token.
- `POST /auth/resend-verification`: generic `202`, rate limited by IP, email and email+IP.
- `POST /auth/verify`: body `{token, password}`. The password must match the stored one, so only the person who
  knows the registered password can verify an address.
- `POST /auth/login`: generic `401` for every failure. Admins without TOTP get a five-minute setup-only token.
- `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me`
- `POST /auth/admin/2fa/setup`, `POST /auth/admin/2fa/enable` (setup token), `GET /auth/admin/check`

## What changed in 1e
Unverified-account takeover fix, resend endpoint, verification requires the password, grace ciphertext wiped on expiry
or revocation with its own key, dev verification command, startup failure without a real email provider, TOTP replay
protection and its own rate limit, structured auth logging, migration 003. Also fixed: `app.models.rate_limit` did not
exist (the app could not import), and tests lacked `testserver` in `ALLOWED_HOSTS`.

## Clock
`app/core/clock.py` is the single source of time (`utcnow()`, `timestamp()`). Tests can freeze or advance it with
`set_clock(FrozenClock())`; overriding is refused unless `ENVIRONMENT=development`.

## Email
`EMAIL_PROVIDER=resend` sends verification mail through the Resend HTTPS API and requires `RESEND_API_KEY` plus `RESEND_FROM`. Alternatively, `EMAIL_PROVIDER=smtp` sends through your SMTP server using the standard library (`SMTP_HOST`, `SMTP_PORT` 587 with STARTTLS or 465 for implicit TLS, `SMTP_USER`/`SMTP_PASSWORD`, `SMTP_FROM`). Delivery failures are logged without the address or link and never shown to the caller. Outside development the app refuses to start unless a registered provider is configured. The development sender (and `python -m app.dev_verify`) only works when `ENVIRONMENT=development`.

## Logging
Auth events are JSON lines on the `idlepay.auth` logger (login, register, verify, resend, refresh, refresh_replay,
logout, admin 2FA, rate_limited). Passwords, tokens, TOTP data and full emails are never logged; emails appear as a
masked hint. IPs are personal data: apply your retention policy.

## Rate limiting
Each counter commits in its own short transaction, so failed logins and 429s still count. Any database error returns 503.

## Admins
See `docs/ADMIN_PROVISIONING.md`.

## Tests
86 test functions in `tests/` (one PostgreSQL migration-consistency test is skipped unless `IDLEPAY_TEST_POSTGRES_URL`
points at a throwaway database whose name contains "test"). **None have been run.** Run `pytest -q` yourself.
Still missing: PostgreSQL concurrency tests for refresh races and the atomic limiter.

## Manual cleanup
`docs/manual_auth_cleanup.sql` is documentation only and is never executed automatically.


## Modules 2 to 5: consent, ledger, earnings API, payouts
**Money rules (fixed in `app/core/money.py`, enforced on the server only):** $0.10 per GB to the user, a hard cap of
$10 per user per UTC day (100 GB), each user's own daily cap (1 to 100 GB, default 10), a 20% withdrawal fee taken
from the gross amount (half-up cents), $5.00 minimum payout. Money is integer micro-dollars; payouts are integer cents.

**Who creates earnings:** only authenticated partners, via `POST /partner/usage` with an `X-Partner-Key` header.
A user's own token is rejected. Reports are idempotent per `(partner, report_id)`; unknown or inactive users and users
without active sharing consent are rejected and credit nothing. Reports under 10 KB earn zero (amounts round down) but
still count toward the daily cap, so partners should batch (for example hourly). Create a partner with
`python -m app.cli create-partner NAME` (the key is printed once and only its hash is stored).

**Ledger:** `ledger_entries` is append-only (a PostgreSQL trigger blocks UPDATE and DELETE; consent, usage and payout
history tables too). A balance is the sum of a user's entries. A payout reserves its gross amount at request time, so
the same earnings can never be withdrawn twice; rejection adds one reversal row. Work for one user is serialized by
locking that user's row.

**Endpoints (user token):** `GET /sharing`, `POST /sharing/consent`, `POST /sharing/withdraw`, `PUT /sharing/settings`,
`GET /earnings/summary`, `GET /earnings/ledger`, `POST /payouts` (header `Idempotency-Key`), `GET /payouts`,
`GET /payouts/{id}`, `WS /ws/earnings` (first message `{"type":"auth","token":"<access token>"}`; closes when the token
expires; works for one server process only).
**Endpoints (admin, 2FA enforced):** `GET /admin/payouts`, `POST /admin/payouts/{id}/approve|reject|send`.
Every payout starts as `pending_review` and needs a human to approve it (flags: `first_payout`, `large_amount`).
An admin cannot review their own payout. Status history is in `payout_events`.

**Real money is off.** `send` refuses unless `PAYOUTS_ENABLED=true` AND a reviewed provider is registered in
`app/services/payout_providers.py` (none is). Providers must use the payout id as their idempotency key.
Destinations are stored encrypted (`PAYOUT_DATA_KEY`) and shown only as a masked hint.

**New settings:** `PAYOUT_DATA_KEY` (required outside development), `PAYOUTS_ENABLED`, `PAYOUT_PROVIDER`,
`SHARING_POLICY_VERSION`, `LARGE_PAYOUT_CENTS`, `PAYOUT_REQUEST_LIMIT`, `PARTNER_REQUEST_LIMIT`, `WS_MAX_PER_USER`.
Migration `004_ledger_payouts.py` adds the tables and triggers.

**Not built yet:** KYC and tax details (you must not enable real payouts without them), a payment provider, admin
revenue reconciliation, fraud scoring, account deletion/anonymisation (users with ledger rows cannot be deleted, by
design; GDPR erasure needs an anonymisation procedure), multi-process WebSocket fan-out, and PostgreSQL concurrency
tests for the user-row locking.
