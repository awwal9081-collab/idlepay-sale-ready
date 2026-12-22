# Idlepay web app (Next.js 15.5.31, React 19.3.1, TypeScript, Tailwind)

Status: the frontend has passed the repository's GitHub Actions typecheck and production-build job on the recorded CI commit. That verifies the automated build, not a manual browser walkthrough or production deployment. Run the app locally and inspect the routes before presenting screenshots to a buyer.

## Run it
1. `npm install`, then run `npm audit` and confirm each pinned version exists.
2. `cp .env.example .env.local`
3. `npm run dev` and open http://localhost:3000. The default is **demo mode**: fake accounts in memory, simulated earnings.

## Pages
`/` landing and estimator · `/signup` · `/verify` (reads the token from the URL fragment, asks for the password) ·
`/login` · `/dashboard` · `/payouts` (with the approval animation) · `/transparency`

## How auth works
- The browser only talks to this app's `/api/auth/*` route, which proxies to the FastAPI service (`BACKEND_URL`), so no CORS is needed.
- The refresh token is moved into an httpOnly, SameSite=Strict cookie scoped to `/api/auth`; JavaScript never sees it.
- The access token lives in memory only. On page load the app calls refresh to restore the session.
- Cross-origin POSTs to the proxy are rejected, and only the endpoints in the allow-list are forwarded.

## Connecting to the backend (checklist, once Module 1e passes its tests)
Backend environment:
- `FRONTEND_URL` = this app's public URL, so verification emails link to `/verify#token=...`.
- `ALLOWED_HOSTS` must include the host used in `BACKEND_URL`.
- Rate limits use the client IP. Because requests arrive from this server, either set `TRUST_PROXY_HEADERS=true` here (only
  behind a proxy or CDN that overwrites `X-Forwarded-For`) **and** add this server's address to the backend `TRUSTED_PROXIES`,
  or every user will share one rate-limit bucket.
Frontend environment (`.env.local`): `NEXT_PUBLIC_AUTH_MODE=backend`, `BACKEND_URL=https://your-api`.
Smoke test: sign up, run `python -m app.dev_verify EMAIL` on the backend, open the printed link's token in `/verify`,
log in, reload the page (session should restore), log out.
`next start` sets Secure cookies, so test production mode over HTTPS (Chrome allows http://localhost; Safari does not).

## Modes
- `NEXT_PUBLIC_AUTH_MODE` and `NEXT_PUBLIC_EARNINGS_MODE`: `mock` (fake data in the browser, the default) or `backend` (real API).
- In `backend` mode the browser talks only to this app's `/api/auth/*` and `/api/backend/*` proxies. `/api/backend` forwards just the
  signed-in routes (sharing, earnings, payouts, admin payout approve/reject); the partner API and payout "send" are not reachable from the browser.
- Live balance: set `NEXT_PUBLIC_WS_URL` (for example `wss://api.yourdomain.com/ws/earnings`) and the browser connects to the API directly;
  leave it empty to poll every 5 seconds. The API's `CORS_ORIGINS` must include this site's origin.
- Real payouts always end as "Sent for review": a person approves each one in `/admin/payouts` (administrators only).

## Still mock or missing
- **The bandwidth-sharing client is not built.** A web page cannot share bandwidth; balances only grow when a partner reports usage.
- Referrals, password reset, self-service data export/delete (handled by email for now), a Content-Security-Policy, and automated tests.
