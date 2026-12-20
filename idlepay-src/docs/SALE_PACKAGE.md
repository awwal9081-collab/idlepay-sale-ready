# Idlepay — Buyer Information Pack

**Asset type:** Early-stage software product / SaaS codebase  
**Transaction sought:** Sale of the software and associated intellectual property, subject to ownership verification and a written asset-transfer agreement.  
**Operating status:** Development-stage. Not represented as a profitable, revenue-generating or fully production-validated business.

## Executive summary

Idlepay is a proposed platform where users can earn rewards by voluntarily sharing idle internet bandwidth, subject to explicit consent and usage limits. The software concept combines account registration, consent records, partner-reported usage, an append-only earnings ledger, user dashboards and a human-reviewed payout workflow.

The intended commercial model depends on signing bandwidth/traffic partners and deploying a consent-gated client application or SDK. Those are material dependencies, not completed capabilities.

## What is in the codebase

- FastAPI backend and PostgreSQL data model.
- Next.js web frontend.
- Authentication foundation, email verification, refresh-token handling and administrator two-factor authentication.
- Sharing consent and daily-cap settings.
- Partner usage-report API with idempotency and a ledger-based earnings summary.
- Payout request, reservation, administrator review and rejection/reversal workflow.
- Resend email-provider configuration in the backend.
- Docker deployment configuration and GitHub Actions CI workflow.
- API and deployment documentation.

## What is not yet proven or included

- No signed commercial bandwidth partner is documented in this package.
- No production consent-gated bandwidth-sharing desktop/mobile client or SDK is included.
- No verified recurring revenue, paying customer count, active user count or profit is claimed.
- No live crypto payment provider is approved or connected by this package.
- Real payouts remain disabled. Crypto payment and payout release gates are described in `CRYPTO_PRODUCT_SPEC.md`.
- No independent penetration test, legal opinion, financial audit or production-readiness certification is claimed.
- CI checks passed for the recorded repository revision before this documentation update. Buyers should inspect the latest Actions runs and rerun checks on the exact commit they acquire.

## Technical architecture

| Layer | Technology |
|---|---|
| Web | Next.js, React, TypeScript |
| API | Python, FastAPI |
| Database | PostgreSQL, SQLAlchemy, Alembic |
| Authentication | Argon2 password hashing, JWT access tokens, rotating refresh tokens, administrator TOTP controls |
| Email | Resend adapter; sender/domain and API account require buyer-controlled credentials |
| Deployment options | Docker Compose configuration is included. Vercel frontend / Railway API hosting may be configured separately by the buyer; no active production deployment is promised by this package. |
| Automation | GitHub Actions CI and handover ZIP workflow |

## Commercial opportunity

Potential directions for a buyer include:
- Contracting with legitimate bandwidth/traffic partners and implementing the required client software.
- Selling a bandwidth-sharing rewards service in markets where the model is lawful and commercially viable.
- Reusing the consent, usage-reporting and ledger components in a different partner-rewards product.
- Adding provider-approved stablecoin payment and payout methods after legal and operational approval.

These are opportunities, not guaranteed outcomes.

## Included handover assets

- Public handover repository: https://github.com/awwal9081-collab/idlepay-sale-ready
- Branch: `main`
- Buyer documentation: `idlepay-src/docs/SALE_PACKAGE.md`, `BUYER_DUE_DILIGENCE.md`, `DEPLOY.md`, `CRYPTO_PRODUCT_SPEC.md` and `OWNERSHIP_DECLARATION_TEMPLATE.md`.
- CI and packaging history: https://github.com/awwal9081-collab/idlepay-sale-ready/actions

A final transfer should include the source repository, domain(s) if owned and transferable, hosting project ownership, database/backup export, environment-variable rotation, provider-account transfer or replacement, IP assignment and a signed acceptance/handover record. Never transfer plaintext production secrets in a ZIP or email.

## Sale terms to agree in writing

- Exact assets and excluded assets.
- Seller's authority and chain of title to all code, designs, names, domains and third-party assets.
- Purchase price, currency and payment/escrow method.
- Whether the buyer receives an assignment of IP or a licence.
- Treatment of user data and privacy obligations; do not transfer personal data without a lawful basis and required notices/consents.
- Liability for pre-transfer obligations, taxes, refunds and provider accounts.
- Acceptance period, handover support and cutover date.
- Crypto settlement terms, including asset, chain, confirmations, fees, escrow, wallet verification and dispute process, if the parties choose crypto.

## Important seller disclosure

The seller should not promise earnings, bandwidth availability, user growth, regulatory approval, crypto payout readiness, or production security certification. Buyers should independently review the code, run tests, inspect cloud accounts and obtain legal/security advice before closing.
