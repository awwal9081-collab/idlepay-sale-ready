# Draft Marketplace Listing — Idlepay

## Title
Early-stage bandwidth-rewards SaaS codebase with FastAPI, Next.js, PostgreSQL ledger and consent controls

## Short description
Idlepay is an early-stage software platform concept for consent-based bandwidth sharing and partner-reported user rewards. The codebase includes a FastAPI/PostgreSQL backend, Next.js frontend, authentication foundation, consent tracking, partner usage-report API, earnings ledger and human-reviewed payout workflow.

## Description
Idlepay is a software asset for a buyer who wants to continue building a bandwidth-sharing rewards product or reuse its partner-ledger infrastructure.

The repository includes:
- Next.js web application and FastAPI backend.
- PostgreSQL schema and Alembic migrations.
- User registration and authentication foundation.
- Explicit sharing-consent records and user-configurable daily limits.
- Partner usage-report API with idempotent report handling.
- Append-only earnings ledger and earnings dashboard API.
- Payout requests with balance reservation, human review and rejection reversal.
- Resend email adapter and Docker/GitHub Actions deployment materials.

## Current stage
Development-stage software asset. No verified revenue, paying customers, active bandwidth partner or production bandwidth-sharing client/SDK is claimed. Real payouts are disabled. Crypto payments and payouts are not live and require provider onboarding, legal review, implementation verification and testing.

## Ideal buyer
- SaaS founder with a bandwidth/traffic partner network.
- Developer or agency seeking a consent/usage/ledger foundation.
- Rewards or connectivity business looking to adapt the codebase.

## Included
Source repository, backend/frontend code, migrations, API/deployment docs and buyer handover checklist. Domains, cloud accounts, data and third-party accounts are included only if specifically listed in the signed purchase agreement and transferable.


## Demo and verification disclosure

- The web frontend's default mode is a local/mock demo with simulated accounts and earnings; it must not be presented as evidence of real users, partner traffic or payable balances.
- The included web README describes backend mode separately. A buyer must configure buyer-owned backend and provider credentials to exercise a connected deployment.
- No active public production demo URL is promised in this sale package. Use the repository and a recorded walkthrough of the current code rather than implying a live production service exists.
- The public repository's recorded CI run for commit `41689f1cf792b711003c6c93e851891e09906db0` passed backend tests/PostgreSQL migrations, frontend typecheck/production build, and deployment-configuration validation: https://github.com/awwal9081-collab/idlepay-sale-ready/actions/runs/50635638685
- The handover ZIP workflow also passed for that commit: https://github.com/awwal9081-collab/idlepay-sale-ready/actions/runs/50635638698
- These CI results are not a penetration test, production deployment, partner validation or certification. Re-run checks on the exact commit transferred.

## Seller notes
Add only verified figures here before publishing:
- Monthly revenue: **Not supplied / not verified**
- Monthly profit: **Not supplied / not verified**
- Active users: **Not supplied / not verified**
- Traffic: **Not supplied / not verified**
- Partner contracts: **Not supplied / not verified**
- Asking price: **To be determined**

Do not publish this listing with invented revenue, user metrics, valuation, provider approvals or claims of production readiness.
