# Administrator provisioning (manual, reviewed process)

There is deliberately no API route that creates or promotes an administrator.

## Why the order matters
An admin who has not yet enrolled TOTP can obtain a five-minute setup-only token with just their password,
and could enroll their own authenticator. So the first enrollment is protected only by the password.
Promote an account to admin only when its owner is ready to enroll immediately, in a supervised session.

## Steps
1. The person registers normally with a unique, strong password sent to no one, and verifies their email.
2. A second person reviews and approves the request in writing (ticket or change log).
3. An operator with database access promotes the account, using a reviewed statement run by hand:
   `UPDATE users SET role = 'admin' WHERE email = '<address>' AND email_verified = true;`
   Run it with `ENVIRONMENT` set to production so `ADMIN_2FA_REQUIRED` is on: until TOTP is enabled, admin
   routes return 403 and login only issues the setup-only token.
4. Immediately, the new admin logs in, calls `POST /auth/admin/2fa/setup`, adds the secret to an authenticator
   app, and confirms with `POST /auth/admin/2fa/enable`.
5. The operator confirms `totp_enabled = true` for that account and records it in the change log.
6. To remove admin rights: `UPDATE users SET role = 'user', totp_enabled = false, totp_secret = NULL,
   totp_last_used_step = NULL WHERE email = '<address>';` and revoke their refresh tokens by setting
   `revoked_at` on their rows in `refresh_tokens`.

## Known limits
TOTP secrets are stored unencrypted, there are no recovery codes, and access tokens issued before a demotion
stay valid until they expire (10 minutes by default). Review auth event logs (`idlepay.auth`) after every change.
