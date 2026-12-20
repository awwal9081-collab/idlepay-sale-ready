# Idlepay Module 1e: Authentication Threat Model

## Assets
Credentials, password hashes, verification and refresh token hashes, access JWTs, encrypted grace replacements,
admin TOTP secrets, consent records, auth event logs.

## Mitigations
- Password theft: Argon2id; one Argon2 check on every login and verify path, including unknown users.
- Account enumeration: identical registration and resend responses; generic login and verify failures.
- Pre-registration takeover: a later registration replaces an unverified ordinary account, and verification
  requires the stored password. An attacker who overwrites a victim's pending registration cannot verify it
  without the victim's new password (this can still cause denial of service: see gaps).
- Brute force: IP and email+IP counters commit even on failure; TOTP has its own per-user limit; DB errors fail closed.
- Token theft and replay: opaque refresh tokens stored as SHA-256 hashes, families, replay revokes the family,
  logout revokes the family. Stored grace replacement ciphertext uses a dedicated key (`REFRESH_GRACE_KEY`) and is
  wiped on revocation and opportunistically after the grace window.
- TOTP replay: a matched 30-second step is recorded with an atomic conditional update; reuse is rejected.
- Proxy spoofing: forwarded IPs are used only when the socket peer is in `TRUSTED_PROXIES`.
- Misconfiguration: production refuses weak or placeholder secrets, a missing or equal grace key, and a missing email provider.
- Auditability: structured auth events, no secrets or full emails.

## Known gaps
- No real email provider; an attacker can still repeatedly overwrite someone's unverified registration (denial of service),
  limited only by rate limits.
- Grace ciphertext of the most recent rotation stays in the database until the next login/refresh sweep or a manual
  cleanup. Anyone with database access and `REFRESH_GRACE_KEY` could read it for that window.
- TOTP secrets are unencrypted; no recovery codes; first admin enrollment is protected only by the password.
- Access tokens cannot be revoked before expiry (10 minutes).
- No password reset, breached-password check, device/session management, or alerting on log events.
- Concurrency (refresh races, atomic limiter) is not tested against PostgreSQL.
- Docs/OpenAPI are disabled outside development only by configuration; no automated test covers that.


## Modules 2 to 5 (consent, ledger, payouts)
Mitigations: earnings only from authenticated partner reports (user tokens rejected); per-report idempotency; server-side
caps ($10/day, user cap) and consent checks; append-only ledger with sign constraints and DB triggers; payouts reserve the
balance atomically under a per-user row lock; one reversal per payout (unique constraint); server-computed fee; idempotency
keys with request hashing; admin review, separation of duties and status history; destinations encrypted at rest and masked;
real sending disabled by default; WebSocket auth by first message (no token in URLs), origin check, per-user connection limit,
close on token expiry.
Known gaps: a compromised partner key can credit any consenting user up to the caps (rotate keys; add per-partner volume
alerts and reconciliation); partner reports are trusted for byte counts (no independent verification); no fraud scoring
or KYC; single-process WebSocket hub; admin approval is by one person (consider two-person approval for large amounts);
`PAYOUT_DATA_KEY` rotation is not implemented; no PostgreSQL concurrency tests; user deletion needs an anonymisation procedure.
