# Idlepay — sale-ready software handover

Idlepay is a prototype platform for users to earn rewards by sharing idle internet bandwidth, with explicit consent.

## Repository layout

- `idlepay-src/backend/` — FastAPI backend, authentication, consent, usage reporting, ledger, payout-request logic, migrations and tests.
- `idlepay-src/web/` — Next.js frontend.
- `idlepay-src/deploy/` — Docker Compose examples and environment-variable template.
- `idlepay-src/docs/` — API, deployment, buyer due-diligence, crypto product and sale-package documentation.
- `.github/workflows/` — CI and handover-package workflows.

## Important operating limits

- This repository is source code and documentation, not proof of production readiness or legal ownership.
- Real-money and crypto payouts are not enabled for live operation. Keep payout execution disabled until legal/compliance review, provider approval, security review and end-to-end testing are complete.
- Email, payout and partner integrations require buyer-supplied credentials and explicit configuration.
- No production deployment is triggered by this repository. The Vercel production workflow from the private preparation repository was intentionally not copied.
- Never commit real API keys, database passwords, JWT secrets, customer data or production environment files. Use the supplied `.env.example` as a template.

## Checks

The prepared source revision passed the backend/frontend CI workflows and the handover ZIP build before transfer. Re-run the workflows in this public repository before relying on this mirror.

## Handover documents

Start with:
1. `idlepay-src/docs/SALE_PACKAGE.md`
2. `idlepay-src/docs/BUYER_DUE_DILIGENCE.md`
3. `idlepay-src/docs/OWNERSHIP_DECLARATION_TEMPLATE.md`
4. `idlepay-src/docs/DEPLOY.md`
5. `idlepay-src/docs/CRYPTO_PRODUCT_SPEC.md`

The ownership document is a template to be completed truthfully by the actual rights-holder. It is not a certificate or independent legal verification.
