-- MANUAL ONLY. Review counts and take a backup before executing.
-- Never invoked by the application, migrations, or tests. Adjust retention to your approved policy.

-- Expired email verification records.
DELETE FROM email_verification_tokens WHERE expires_at < CURRENT_TIMESTAMP;

-- Expired refresh tokens, and revoked ones older than 30 days.
DELETE FROM refresh_tokens
WHERE expires_at < CURRENT_TIMESTAMP
   OR revoked_at < CURRENT_TIMESTAMP - INTERVAL '30 days';

-- Stored grace-window ciphertext that has expired. The app also clears these opportunistically
-- on login and refresh, but only when traffic arrives, so schedule this yourself if you can.
UPDATE refresh_tokens
SET replacement_token_ciphertext = NULL, grace_until = NULL
WHERE grace_until IS NOT NULL AND grace_until < CURRENT_TIMESTAMP;

-- Old rate-limit buckets (keep longer than the longest rate window).
DELETE FROM rate_limit_buckets WHERE window_start < CURRENT_TIMESTAMP - INTERVAL '2 days';
