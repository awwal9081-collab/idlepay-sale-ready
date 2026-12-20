# Idlepay API reference

Base URL: your API origin (for example `https://api.yourdomain.com`). JSON in and out. Errors look like `{"detail": "message"}`.
When the API runs with `ENVIRONMENT=development`, machine-generated docs are at `/docs`; export them with
`python -m app.export_openapi`.

Money: earnings are integer **micro-dollars** (1,000,000 = $1). Payouts are integer **cents**.
Rules (server-enforced): $0.10 per GB to the user; at most min(user cap, 100 GB) = $10 per user per UTC day;
payout minimum $5.00 (500 cents); 20% fee taken from the gross payout, rounded half up to the cent.

Auth: `Authorization: Bearer <access token>` (10-minute access tokens from `/auth/login` or `/auth/refresh`).
Rate limits return `429`. A `503` from any endpoint means the rate limiter or database was unavailable (fail closed).

## Accounts
| Method and path | Body | Notes |
|---|---|---|
| `POST /auth/register` | `{email, password (12+), age_confirmed: true, terms_version}` | Always `202` with the same message. Re-registering an unverified account replaces its password and sends a new link. |
| `POST /auth/resend-verification` | `{email}` | Always `202`. |
| `POST /auth/verify` | `{token, password}` | Token from the emailed link's `#token=` fragment. The password must match the registered one. |
| `POST /auth/login` | `{email, password, totp_code?}` | `401` for every failure. Admins without 2FA get `{requires_2fa_setup: true, setup_token}` instead of tokens. |
| `POST /auth/refresh` | `{refresh_token}` | Rotates the refresh token. Reusing an old one revokes the whole session family. |
| `POST /auth/logout` | `{refresh_token}` | Revokes the session family. |
| `GET /auth/me` | | `{id, email, role, email_verified}` |
| `POST /auth/admin/2fa/setup`, `/enable` | `{code}` for enable | Use the setup token as the bearer token. |

## Sharing consent and earnings (user token)
| | | |
|---|---|---|
| `GET /sharing` | | `{active, daily_cap_gb, current_policy_version, consented_policy_version}` |
| `POST /sharing/consent` | `{policy_version, daily_cap_gb?}` | `policy_version` must equal the current one. |
| `POST /sharing/withdraw` | | Takes effect immediately. |
| `PUT /sharing/settings` | `{daily_cap_gb: 1..100}` | |
| `GET /earnings/summary` | | `{balance_micros, today_micros, daily_cap_micros, shared_gb, used_today_gb, cap_gb}` |
| `GET /earnings/ledger?limit=50&before_id=` | | Newest first; `next_before_id` pages back. |
| `WS /ws/earnings` | first message `{"type":"auth","token":"<access token>"}` | Pushes `{"type":"balance", ...summary fields}`. Closes when the token expires; reconnect with a fresh one. One server process only. |

## Payouts (user token)
`POST /payouts` with header `Idempotency-Key: <8-100 chars of A-Z a-z 0-9 . _ : ->` and body
`{method: "PayPal"|"Bank transfer"|"USDC"|"USDT_TRON"|"USDT_BSC", destination, gross_cents}`. For crypto methods, `USDT_TRON` requires a TRON address and `USDT_BSC` requires a BNB Smart Chain EVM address. The `USDC` legacy method is provider-network-defined and must be explicitly verified before use.
Returns `201` with `{id, method, destination_hint, gross_cents, fee_cents, net_cents, status: "pending_review", review_reasons}`.
Repeating the same key and body returns `200` with the original payout; the same key with a different body is `409`.
Errors: `400` below the minimum, above the available balance, or with a malformed destination.
`GET /payouts`, `GET /payouts/{id}`: your own payouts only. Status flow: `pending_review` -> `approved` -> `sent`, or `rejected`
(the reserved amount returns to your balance). Every payout is reviewed by a person; `sent` only happens once a payout provider is configured.

## Admin (admin token, 2FA enforced in production)
`GET /admin/payouts?status=&limit=`, `POST /admin/payouts/{id}/approve`, `POST /admin/payouts/{id}/reject {reason}`,
`POST /admin/payouts/{id}/send` (refuses unless real payouts are enabled and a provider is registered; crypto methods additionally require `CRYPTO_PAYOUTS_ENABLED=true`). Admins cannot review their own payouts.

## Partner API (partner key, server to server)
`POST /partner/usage` with header `X-Partner-Key: ipk_...`:
```json
{"reports": [{"report_id": "abc-123", "user_ref": "<Idlepay user id>", "bytes": 2000000000,
              "period_start": "2026-11-22T10:00:00Z", "period_end": "2026-11-22T11:00:00Z"}]}
```
Up to 500 reports per call. `report_id` is your idempotency key (letters, digits, `. _ : -`, max 100). `bytes` 0 to 10^12.
Periods need a timezone, `period_end` no more than 5 minutes ahead, `period_start` no older than 7 days.
Response: `{"results": [{report_id, status, credited_micros, reason, original_status}]}` where status is
`credited`, `capped` (daily cap reached; `credited_micros` may be partial or 0), `rejected` (`reason` is `no_consent` or `unknown_user`; final)
or `duplicate` (already processed; `original_status` says how). Reports under 10 KB earn $0 but still count toward the user's cap, so send aggregated
periods (for example hourly).

## Crypto feature gates

Crypto customer payments and crypto withdrawals are separate capabilities. Both default to disabled with `CRYPTO_PAYMENTS_ENABLED=false` and `CRYPTO_PAYOUTS_ENABLED=false`. `CRYPTO_PROVIDER` identifies the approved provider, and `CRYPTO_ALLOWED_PAYOUT_ASSETS` is a comma-separated server-side allowlist (default: `USDC,USDT_TRON,USDT_BSC`). Provider onboarding, exact asset/network support, webhook verification, KYB and legal approval are required before either feature can be enabled. The current branch adds network-specific crypto payout request validation and a second server-side payout gate; it does **not** yet add a live checkout/invoice endpoint, provider webhook processor or provider payout adapter. Do not advertise crypto payments or withdrawals as operational.
