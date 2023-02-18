from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Central application configuration.

    Secrets and environment-specific values must come from .env or the real
    deployment environment. Nothing sensitive should be hardcoded in source code.
    """

    app_name: str = Field(default="AegisEye", alias="APP_NAME")
    app_env: str = Field(default="development", alias="APP_ENV")
    debug: bool = Field(default=True, alias="DEBUG")

    api_prefix: str = Field(default="/api/v1", alias="API_PREFIX")

    database_url: str = Field(alias="DATABASE_URL")

    secret_key: str = Field(alias="SECRET_KEY")
    access_token_expire_minutes: int = Field(
        default=30,
        alias="ACCESS_TOKEN_EXPIRE_MINUTES",
    )

    biometric_template_encryption_key: str = Field(
        alias="BIOMETRIC_TEMPLATE_ENCRYPTION_KEY"
    )

    risk_grant_threshold: float = Field(default=0.78, alias="RISK_GRANT_THRESHOLD")
    risk_step_up_threshold: float = Field(default=0.55, alias="RISK_STEP_UP_THRESHOLD")

    default_door_mode: str = Field(default="SIMULATED", alias="DEFAULT_DOOR_MODE")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()