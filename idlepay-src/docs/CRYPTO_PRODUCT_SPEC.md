# Idlepay Crypto Product Specification

Status: **design and integration preparation**. No live crypto provider is connected by this document. Crypto collection and payouts must remain disabled until the provider, legal route, test evidence and operational controls are approved.

## Product scope

Idlepay is intended to support two distinct flows:

1. **Customer crypto payments** — customers can pay for an Idlepay product or service using a provider-hosted checkout. Idlepay records an order and confirms it only from a verified provider notification or a server-side provider status check.
2. **User earnings withdrawals** — eligible users can request withdrawal of available, reconciled earnings to a supported crypto wallet. Requests enter the existing human review workflow. No automatic payout or private-key custody is introduced.

## Initial asset/network preference

- USDT on TRON (TRC-20)
- USDT on BNB Smart Chain (BEP-20)
- USDC only on a network explicitly supported by the selected provider and approved for the applicable market.

Do not assume USDC is available on TRON or BNB Smart Chain merely because USDT is. The provider's live merchant currency/network list is authoritative. The NOWPayments public supported-coins page currently lists USDT TRC20 and USDT BSC separately, while USDC appears as a separate supported asset; exact USDC network availability must be confirmed in the merchant account/API before enabling it.

## Proposed architecture

- Keep provider API keys and webhook secrets on the backend only.
- Use a provider adapter interface so a buyer can replace the provider without changing the ledger or UI.
- Use provider-hosted checkout; Idlepay must never ask for a seed phrase or private key.
- Persist a unique internal order/payment ID and a unique provider payment ID.
- Verify webhook signatures against the exact provider specification; reject unsigned or invalid callbacks.
- Make webhook processing idempotent. A repeated callback must never credit a balance or fulfil an order twice.
- Verify amount, asset, network, order reference and final provider status before marking an order paid.
- Never treat a browser redirect as proof of payment.
- Use decimal-safe amounts and store provider amounts, quoted fiat amount, network, transaction reference and status.
- Maintain append-only payment and payout event history and reconcile provider statements.
- Apply KYC/AML, sanctions screening, fraud review, transaction limits, refund handling and complaints processes as required by counsel and the provider.

## Feature gates

The release must have separate server-side switches:
- `CRYPTO_PAYMENTS_ENABLED=false`
- `CRYPTO_PAYOUTS_ENABLED=false`
- Existing `PAYOUTS_ENABLED=false` remains false.

The effective payout permission is the logical AND of every relevant gate. No frontend flag may override backend gates. Missing credentials, an unknown provider or a network/asset not on the provider's verified allowlist must fail closed.

## Provider candidates (not approved)

- [NOWPayments API](https://nowpayments.io/) advertises hosted/direct crypto payment and payout APIs. Its payout flow has account, wallet-whitelist and two-factor controls; these must not be weakened to make automation easier. Confirm onboarding eligibility, supported networks, fees, custody model, settlement, chargebacks/refunds and Nigerian regulatory status directly with the provider.
- [LuminPay stablecoin API for Nigeria](https://www.luminpay.co/developers/stablecoin-payments-api-nigeria) documents incoming USDT/USDC/BTC collection and NGN settlement. Its published asset/network table is not the same as a full crypto withdrawal service, so it should not be assumed to satisfy both flows.

Provider selection requires commercial and legal diligence. No provider is represented as approved or connected.

## Release gates

1. Written legal advice on the Idlepay business model and applicable CBN/SEC/AML/consumer rules.
2. Provider KYB approval and written confirmation of supported Nigerian business/customer flows.
3. Exact asset/network allowlist confirmed using the merchant account/API.
4. Test-mode payment creation, underpayment, expiry, overpayment, duplicate webhook, invalid signature, replay, refund and reconciliation tests.
5. Test-mode payout address validation, fee estimate, approval, 2FA, retry/idempotency, failure and reversal tests.
6. Security review of secrets, webhook endpoints, wallet address handling, admin permissions and audit trail.
7. Explicit owner approval before enabling either live crypto collection or live payouts.

## Current limitations

The existing project has a generic payout review workflow and an existing USDC destination option, but that does not constitute a complete crypto gateway. The repository's deployment checklist also records that no real bandwidth partner or consent-gated client/SDK exists yet. Consequently, user earnings are not currently backed by a verified live bandwidth revenue source. Do not market balances as withdrawable cash until that is true.
