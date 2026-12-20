# Deploy and launch checklist

## Deployment choices

This repository includes a Docker Compose deployment option. The project has also previously been prepared around a Vercel frontend and Railway API/database, but this handover repository does not promise that any hosting project, domain, database or production deployment is active or transferable. A buyer should choose and configure buyer-owned infrastructure.

The Docker instructions below apply only to the included Compose setup. They are not instructions for deploying to Vercel or Railway.

## What you need before you start (Docker option)

A server with Docker and Docker Compose, two DNS names pointing at it (for example `app.` and `api.`), and an email provider account (Resend or SMTP) so verification emails can be sent. Ports 80 and 443 must be open for automatic HTTPS.

## Docker deployment steps (manual)

1. From the repository root, enter the deployment directory: `cd idlepay-src/deploy`, then copy `.env.example` to `.env`.
2. Generate fresh secrets using the script path documented in the repository and paste the generated values into `.env`. Fill in the domains, `WEB_ORIGIN`, `NEXT_PUBLIC_WS_URL` and `SUPPORT_EMAIL`. Set buyer-owned Resend credentials or configure SMTP. Keep `.env` out of version control.
3. Review the Compose files, migrations and administrator provisioning guide before running anything.
4. Run the migration service and then the application services using the included Compose configuration. Start the proxy profile only after reviewing its configuration and confirming DNS/firewall settings.
5. Check the API health endpoint and open the web app.
6. Create the first administrator using the documented provisioning procedure.
7. Create a partner key only after a legitimate partner relationship and agreement exist.

These steps are a deployment guide, not evidence that a deployment has been completed or validated on a buyer's infrastructure. Confirm the actual file paths and commands against the checked-out commit before execution.

## Local trial

Use the local Compose override and development-only environment settings described in the included `.env.example` and Compose files. Review the smoke-test and simulation scripts before running them. Keep simulations local and never use simulated partner reports or balances as evidence of real user earnings.

## Before accepting real users or money (not complete)

- **A traffic source:** balances are based on partner reports. A signed partner and a consent-gated client app or SDK that actually shares bandwidth are not included in this handover. Real rates must come from a partner contract.
- **Payouts stay off:** keep `PAYOUTS_ENABLED=false` and crypto payment/payout gates disabled. Do not enable them until legal/compliance review, provider approval, required identity/tax processes, security review and end-to-end testing are complete.
- **Legal review:** review terms, privacy policy, consent wording, applicable local tax obligations, data retention and fee disclosures for each target market.
- **Testing evidence:** the recorded GitHub Actions CI run on the earlier prepared revision passed backend tests, PostgreSQL migration checks, frontend typecheck/build, deployment configuration validation and dependency audits. Documentation changes have since been committed; inspect the latest Actions runs and rerun all checks against the exact commit being deployed or sold. A passing CI run is not a production security certification.
- **Operational gaps:** referrals, password reset, account export/deletion tooling, fraud scoring, partner reconciliation, backups and monitoring require further review or implementation. Confirm current code behavior and buyer requirements rather than assuming these capabilities are complete.
- **Encryption-key continuity:** review the payout-destination encryption key backup and rotation procedure before handling real user data. Do not rotate it casually if existing encrypted values must remain readable.

## Buyer handover

Use buyer-owned hosting, database, email and payment-provider accounts. Generate new credentials at handover, keep production secrets out of Git and ZIP archives, verify backups and restore procedures, and remove former operator access after the agreed transition period.
