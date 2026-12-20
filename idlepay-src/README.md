# Idlepay

- `backend/` FastAPI + PostgreSQL service: accounts, consent, partner usage ledger, earnings API and live balance, payouts and admin review.
- `web/` Next.js app: sign up, log in, dashboard, payouts, admin queue, transparency and privacy pages.
- `deploy/` Docker Compose, Caddy (HTTPS) and `.env.example`.
- `scripts/` secret generator, local smoke test and sandbox partner simulator.
- `docs/` `API.md` (reference) and `DEPLOY.md` (setup and launch checklist).

Start with `docs/DEPLOY.md`. Everything was written without being able to run it: run the tests and builds listed there first.

## Free automated checks
`.github/workflows/ci.yml` runs the backend tests (with a real PostgreSQL), the migration checks, the web typecheck and build, both dependency
audits and a compose-file check on every push. Put this folder in a GitHub repository (public repositories run free; private ones use a monthly
free allowance) and open the Actions tab. Never commit a real `.env`.
