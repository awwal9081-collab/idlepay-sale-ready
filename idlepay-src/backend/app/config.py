import base64
import secrets

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PLACEHOLDER_SECRETS = {
    "CHANGE_ME",
    "REPLACE_WITH_RANDOM_SECRET",
    "REPLACE_WITH_A_RANDOM_SECRET_AT_LEAST_32_BYTES",
    "REPLACE_WITH_RANDOM_SECRET_OF_AT_LEAST_32_CHARACTERS",
    "YOUR_SECRET_HERE",
    "SECRET",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    DATABASE_URL: str
    JWT_SECRET: str
    # Base64 of exactly 32 random bytes. Required outside development. In
    # development a random per-process key is generated when this is blank.
    REFRESH_GRACE_KEY: str | None = None
    ENVIRONMENT: str = "development"
    ACCESS_TOKEN_MINUTES: int = 10
    REFRESH_TOKEN_DAYS: int = 7
    REFRESH_GRACE_SECONDS: int = 5
    # Base64 of 32 random bytes; encrypts stored payout destinations. Required outside development.
    PAYOUT_DATA_KEY: str | None = None
    PAYOUTS_ENABLED: bool = False  # real money movement stays off until you switch it on
    PAYOUT_PROVIDER: str = ""
    # Crypto features are separately gated; provider configuration alone never enables them.
    CRYPTO_PROVIDER: str = ""
    CRYPTO_PAYMENTS_ENABLED: bool = False
    CRYPTO_PAYOUTS_ENABLED: bool = False
    CRYPTO_ALLOWED_PAYOUT_ASSETS: str = "USDC,USDT_TRON,USDT_BSC"
    SHARING_POLICY_VERSION: str = "1.0"
    LARGE_PAYOUT_CENTS: int = 10_000
    PAYOUT_REQUEST_LIMIT: int = 5
    PARTNER_REQUEST_LIMIT: int = 600
    WS_MAX_PER_USER: int = 5
    TERMS_VERSION: str = "1.0"
    FRONTEND_URL: str = "http://localhost:3000"
    CORS_ORIGINS: str = "http://localhost:3000"
    ALLOWED_HOSTS: str = "localhost,127.0.0.1"
    TRUSTED_PROXIES: str = ""
    EMAIL_PROVIDER: str = ""
    RESEND_API_KEY: str = ""
    RESEND_FROM: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    SMTP_STARTTLS: bool = True
    REGISTER_LIMIT: int = 5
    LOGIN_LIMIT: int = 10
    VERIFY_LIMIT: int = 10
    RESEND_LIMIT: int = 3
    TOTP_LIMIT: int = 5
    RATE_WINDOW_SECONDS: int = 900
    ADMIN_2FA_REQUIRED: bool | None = None

    @field_validator("JWT_SECRET")
    @classmethod
    def nonempty_secret(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("JWT_SECRET is required")
        return value

    @field_validator("REFRESH_GRACE_KEY", "PAYOUT_DATA_KEY", mode="before")
    @classmethod
    def blank_grace_key_is_unset(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def validate_security(self):
        development = self.ENVIRONMENT == "development"
        if not development:
            if self.JWT_SECRET in PLACEHOLDER_SECRETS or len(self.JWT_SECRET) < 32:
                raise ValueError("Production JWT_SECRET must be at least 32 characters and not a placeholder")
        if self.ACCESS_TOKEN_MINUTES <= 0 or self.REFRESH_TOKEN_DAYS <= 0:
            raise ValueError("Token lifetimes must be positive")
        if self.REFRESH_GRACE_SECONDS < 0 or self.RATE_WINDOW_SECONDS <= 0:
            raise ValueError("Invalid grace period or rate-limit window")
        if min(self.REGISTER_LIMIT, self.LOGIN_LIMIT, self.VERIFY_LIMIT, self.RESEND_LIMIT, self.TOTP_LIMIT) <= 0:
            raise ValueError("Rate limits must be positive")
        if self.REFRESH_GRACE_KEY is None:
            if not development:
                raise ValueError("REFRESH_GRACE_KEY is required outside development")
            self.REFRESH_GRACE_KEY = base64.b64encode(secrets.token_bytes(32)).decode("ascii")
        try:
            key = base64.b64decode(self.REFRESH_GRACE_KEY, validate=True)
        except Exception as exc:
            raise ValueError("REFRESH_GRACE_KEY must be valid base64") from exc
        if len(key) != 32:
            raise ValueError("REFRESH_GRACE_KEY must decode to exactly 32 bytes")
        if self.REFRESH_GRACE_KEY == self.JWT_SECRET:
            raise ValueError("REFRESH_GRACE_KEY must differ from JWT_SECRET")
        if self.PAYOUT_DATA_KEY is None:
            if not development:
                raise ValueError("PAYOUT_DATA_KEY is required outside development")
            self.PAYOUT_DATA_KEY = base64.b64encode(secrets.token_bytes(32)).decode("ascii")
        try:
            payout_key = base64.b64decode(self.PAYOUT_DATA_KEY, validate=True)
        except Exception as exc:
            raise ValueError("PAYOUT_DATA_KEY must be valid base64") from exc
        if len(payout_key) != 32:
            raise ValueError("PAYOUT_DATA_KEY must decode to exactly 32 bytes")
        if len({self.JWT_SECRET, self.REFRESH_GRACE_KEY, self.PAYOUT_DATA_KEY}) != 3:
            raise ValueError("JWT_SECRET, REFRESH_GRACE_KEY and PAYOUT_DATA_KEY must all differ")
        if min(self.PAYOUT_REQUEST_LIMIT, self.PARTNER_REQUEST_LIMIT, self.WS_MAX_PER_USER, self.LARGE_PAYOUT_CENTS) <= 0:
            raise ValueError("Payout, partner and websocket limits must be positive")
        if self.ADMIN_2FA_REQUIRED is None:
            self.ADMIN_2FA_REQUIRED = not development
        return self

    @property
    def refresh_grace_key_bytes(self) -> bytes:
        return base64.b64decode(self.REFRESH_GRACE_KEY)

    @property
    def payout_data_key_bytes(self) -> bytes:
        return base64.b64decode(self.PAYOUT_DATA_KEY)

    @property
    def crypto_allowed_payout_assets(self) -> set[str]:
        return {part.strip().upper() for part in self.CRYPTO_ALLOWED_PAYOUT_ASSETS.split(",") if part.strip()}

    @property
    def cors_origins(self) -> list[str]:
        return [part.strip() for part in self.CORS_ORIGINS.split(",") if part.strip()]

    @property
    def allowed_hosts(self) -> list[str]:
        return [part.strip() for part in self.ALLOWED_HOSTS.split(",") if part.strip()]

    @property
    def trusted_proxy_entries(self) -> list[str]:
        return [part.strip() for part in self.TRUSTED_PROXIES.split(",") if part.strip()]


settings = Settings()
