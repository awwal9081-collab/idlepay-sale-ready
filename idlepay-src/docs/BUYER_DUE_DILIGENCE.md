# Idlepay Buyer Due-Diligence and Handover Checklist

Use this checklist during a sale. A checked item means evidence has been supplied and reviewed, not merely that a task is planned.

## Ownership and IP
- [ ] Confirm seller identity and authority to sell.
- [ ] Confirm GitHub repository ownership and contributor assignments.
- [ ] Review all third-party libraries, licences, fonts, images and templates.
- [ ] Confirm rights to the Idlepay name, logo, domains and marketing assets.
- [ ] Identify any contractor, freelancer or external code contributions and obtain assignments.
- [ ] Confirm there are no undisclosed liens, licences or ownership disputes.

## Product and operations
- [ ] Buyer can access and build the repository from a clean environment.
- [ ] Backend tests pass against PostgreSQL.
- [ ] Frontend typecheck and production build pass.
- [ ] Alembic migrations apply cleanly to a fresh database.
- [ ] Buyer can deploy to buyer-owned Vercel/Railway (or replacement) accounts.
- [ ] Health checks, email verification and account flows are tested.
- [ ] Backup restore has been tested.
- [ ] Runtime logs, error monitoring and incident ownership are agreed.

## Revenue and product claims
- [ ] Provide evidence for any claimed revenue, costs, active users or traffic.
- [ ] Do not represent simulated/demo balances as actual user earnings.
- [ ] Verify a signed bandwidth/traffic partner agreement exists before claiming partner revenue.
- [ ] Verify a real consent-gated client/SDK exists before claiming users can share bandwidth.
- [ ] Review partner report authenticity, reconciliation and abuse controls.

## Crypto and financial compliance
- [ ] Obtain legal advice for the actual countries and customer flows.
- [ ] Verify the payment/payout provider's KYB approval and service permissions.
- [ ] Verify exact supported asset/network pairs from the provider account.
- [ ] Review KYC/AML, sanctions, transaction monitoring, refunds and complaints.
- [ ] Review webhook signatures, replay protection, idempotency and reconciliation.
- [ ] Confirm all live payment and payout switches remain disabled until formally approved.
- [ ] Confirm no seed phrases or private keys are collected or stored by Idlepay.

## Security
- [ ] Rotate all secrets and credentials at transfer.
- [ ] Rotate database password, JWT secret, refresh-grace key, payout-data encryption key, email API key and provider credentials.
- [ ] Confirm no secrets are present in Git history, CI logs or documentation.
- [ ] Review administrator access and enforce 2FA.
- [ ] Review data retention, deletion, export and privacy obligations.
- [ ] Commission an independent security review/penetration test.

## Closing and transfer
- [ ] Execute a written asset purchase/IP assignment agreement.
- [ ] Agree the exact source commit/tag being sold.
- [ ] Transfer repository ownership or deliver an immutable source archive.
- [ ] Transfer domains and DNS only after buyer acceptance.
- [ ] Transfer cloud projects by account ownership change or redeploy to buyer accounts.
- [ ] Export and securely transfer required data only where lawful; otherwise provide a clean database.
- [ ] Rotate all credentials and remove seller access after the agreed support period.
- [ ] Record the final asset inventory, credentials handoff method and acceptance sign-off.

## Known material dependencies to disclose

The current deployment documentation states that a real bandwidth partner and consent-gated client app/SDK are not yet in place; real user earnings therefore are not established. Tests and production builds must be run and their results retained as evidence. Crypto integration is a gated roadmap item until provider and regulatory approval.
