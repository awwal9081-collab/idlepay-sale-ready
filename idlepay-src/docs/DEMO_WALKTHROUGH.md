# Idlepay Demo Walkthrough and Screenshot Checklist

## Purpose

This guide helps the seller prepare an honest visual preview for a prospective buyer. It is a capture plan, not evidence that a live production service exists. Capture the actual application running from the transferred commit; do not create substitute UI images or edit screenshots to imply real customers, partner traffic, earnings or payouts.

## Important demo disclosure

The frontend defaults to local/mock mode. Mock mode uses simulated accounts and earnings. It does not demonstrate real bandwidth sharing, partner-reported traffic, payable balances or completed payouts. The bandwidth-sharing client/SDK is not included. No public production demo URL is currently promised.

Place this disclosure beside any screenshot gallery or video:

> Screenshots show the local mock/demo interface for product review. Accounts and earnings shown are simulated. No active bandwidth-sharing client, verified partner traffic, real customer activity or live payouts are represented.

## Before recording

1. Choose the exact Git commit being offered to the buyer and record its short SHA.
2. Follow the setup instructions in `../web/README.md`; install dependencies and run the app locally.
3. Run the documented typecheck and production build commands. Record any errors; do not hide or silently work around them.
4. Use only the app's built-in mock/demo mode for this visual tour. Do not enter real personal, customer, bank or wallet information.
5. Use a clean browser window at desktop width. Close unrelated tabs and notifications.
6. If a route fails, skip it and record that it could not be demonstrated. Do not fabricate a replacement screen.

## Suggested screenshot set

Capture the real browser window, with the browser address bar visible where practical. Use PNG or high-quality JPEG, crop only browser chrome or unrelated desktop areas, and do not alter app content.

| Order | Page | What the buyer should be able to inspect |
|---|---|---|
| 1 | `/` | Landing page, product explanation and estimator (if it renders correctly). |
| 2 | `/signup` or `/login` | Account-entry interface; do not show a real email address or password. |
| 3 | `/dashboard` | Dashboard layout and any sample/demo figures, clearly labelled simulated. |
| 4 | `/payouts` | Payout request interface and review-state explanation; do not imply money was sent. |
| 5 | `/transparency` | Consent, usage or transparency information shown by the actual page. |

Suggested filenames: `01-landing-demo.png`, `02-account-entry-demo.png`, `03-dashboard-simulated.png`, `04-payouts-demo.png`, and `05-transparency-demo.png`.

## 60–90 second walkthrough recording

1. Start on the landing page and explain that Idlepay is an early-stage bandwidth-rewards software concept.
2. Show the estimator, if working, and state that its output is illustrative.
3. Show the account-entry screen without entering personal credentials.
4. Show the dashboard and explicitly identify every displayed earning figure as simulated mock data.
5. Show the payout screen and explain that real payouts are disabled and the workflow is not proof of a completed payment.
6. Show the transparency page and explain that a real bandwidth-sharing client and partner integration remain buyer-side development work.
7. End by showing the repository's documentation and CI checks. Explain that passing CI is not a security certification or production-readiness guarantee.

## What not to claim

- Do not claim real users, revenue, profit, active partners or production traffic without verifiable evidence.
- Do not call mock balances payable money or describe a payout animation as a completed transfer.
- Do not say the browser shares bandwidth; the client/SDK is not included.
- Do not call the product production-ready or security-certified based only on CI.
- Do not show secrets, API keys, email addresses, tokens, private customer information or account credentials.

## Completion record

Fill this in only after capturing the materials:

- Commit shown in the demo: `[enter short commit SHA]`
- Local setup completed: `[yes/no]`
- Typecheck result: `[pass/fail/not run]`
- Production build result: `[pass/fail/not run]`
- Screenshots captured: `[list filenames or none]`
- Walkthrough video captured: `[yes/no]`
- Known issues observed during capture: `[list or none]`

Do not mark this checklist complete until the actual screenshots/video exist and have been reviewed.
