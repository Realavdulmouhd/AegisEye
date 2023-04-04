from __future__ import annotations

import re
from functools import lru_cache
from typing import Literal

from cryptography.fernet import Fernet
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

EXAMPLE_SECRET_KEYS = {
    "change-this-secret-key-before-production",
    "replace-with-a-long-random-value",
}

SHA256_HEX = re.compile(r"^[0-9a-f]{64}$")


class Settings(BaseSettings):
    """
    Central application configuration.

    Secrets and environment-specific values come from .env or the real
    deployment environment. Settings that would make the system unsafe are
    rejected at startup rather than discovered later.
    """

    app_name: str = Field(default="AegisEye", alias="APP_NAME")
    app_env: Literal["development", "test", "production"] = Field(
        default="development",
        alias="APP_ENV",
    )
    debug: bool = Field(default=False, alias="DEBUG")

    api_prefix: str = Field(default="/api/v1", alias="API_PREFIX")

    database_url: str = Field(alias="DATABASE_URL")

    # Used as the HMAC key for exact-duplicate template references. Changing
    # it changes every reference hash, so existing templates stop matching.
    secret_key: str = Field(alias="SECRET_KEY", min_length=16)

    biometric_template_encryption_key: str = Field(
        alias="BIOMETRIC_TEMPLATE_ENCRYPTION_KEY"
    )

    # SHA-256 of the operator key, never the key itself. Operator endpoints
    # are disabled while this is unset.
    operator_api_key_sha256: str | None = Field(
        default=None,
        alias="OPERATOR_API_KEY_SHA256",
    )

    risk_grant_threshold: float = Field(default=0.78, alias="RISK_GRANT_THRESHOLD")
    risk_step_up_threshold: float = Field(default=0.55, alias="RISK_STEP_UP_THRESHOLD")

    # Only the simulated door exists. Anything else is a configuration error.
    default_door_mode: Literal["SIMULATED"] = Field(
        default="SIMULATED",
        alias="DEFAULT_DOOR_MODE",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("biometric_template_encryption_key")
    @classmethod
    def _check_fernet_key(cls, value: str) -> str:
        try:
            Fernet(value.encode("utf-8"))
        except Exception as exc:
            raise ValueError(
                "BIOMETRIC_TEMPLATE_ENCRYPTION_KEY is not a valid Fernet key. Generate one "
                "with: python -c \"from cryptography.fernet import Fernet; "
                "print(Fernet.generate_key().decode())\""
            ) from exc
        return value

    @field_validator("operator_api_key_sha256")
    @classmethod
    def _check_operator_hash(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None

        normalized = value.strip().lower()
        if not SHA256_HEX.match(normalized):
            raise ValueError("OPERATOR_API_KEY_SHA256 must be 64 hexadecimal characters.")
        return normalized

    @model_validator(mode="after")
    def _check_consistency(self) -> Settings:
        if not 0 < self.risk_step_up_threshold <= self.risk_grant_threshold <= 1:
            raise ValueError(
                "Risk thresholds must satisfy 0 < RISK_STEP_UP_THRESHOLD "
                "<= RISK_GRANT_THRESHOLD <= 1."
            )

        if self.app_env == "production":
            if self.debug:
                raise ValueError("DEBUG must be false in production.")
            if self.secret_key in EXAMPLE_SECRET_KEYS or len(self.secret_key) < 32:
                raise ValueError(
                    "SECRET_KEY must be a random value of at least 32 characters in production."
                )
            if self.operator_api_key_sha256 is None:
                raise ValueError("OPERATOR_API_KEY_SHA256 is required in production.")

        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
