from __future__ import annotations

import hashlib
import secrets

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.core.config import Settings

CONFIG_VARIABLES = (
    "APP_ENV",
    "DEBUG",
    "DATABASE_URL",
    "SECRET_KEY",
    "BIOMETRIC_TEMPLATE_ENCRYPTION_KEY",
    "OPERATOR_API_KEY_SHA256",
    "DEFAULT_DOOR_MODE",
    "RISK_GRANT_THRESHOLD",
    "RISK_STEP_UP_THRESHOLD",
)


@pytest.fixture(autouse=True)
def _isolated_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in CONFIG_VARIABLES:
        monkeypatch.delenv(name, raising=False)


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "APP_ENV": "development",
        "DATABASE_URL": "sqlite+pysqlite:///:memory:",
        "SECRET_KEY": secrets.token_urlsafe(48),
        "BIOMETRIC_TEMPLATE_ENCRYPTION_KEY": Fernet.generate_key().decode(),
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


def test_valid_development_settings_load() -> None:
    settings = make_settings()

    assert settings.debug is False
    assert settings.default_door_mode == "SIMULATED"


def test_invalid_encryption_key_is_rejected_at_startup() -> None:
    with pytest.raises(ValidationError, match="BIOMETRIC_TEMPLATE_ENCRYPTION_KEY"):
        make_settings(BIOMETRIC_TEMPLATE_ENCRYPTION_KEY="generate-a-real-key-before-use")


def test_only_simulated_door_mode_is_supported() -> None:
    with pytest.raises(ValidationError):
        make_settings(DEFAULT_DOOR_MODE="LIVE")


@pytest.mark.parametrize(("grant", "step_up"), [(0.5, 0.7), (1.5, 0.5), (0.8, 0.0)])
def test_risk_thresholds_must_be_ordered_and_in_range(grant: float, step_up: float) -> None:
    with pytest.raises(ValidationError):
        make_settings(RISK_GRANT_THRESHOLD=grant, RISK_STEP_UP_THRESHOLD=step_up)


def test_operator_key_hash_must_be_sha256_hex() -> None:
    with pytest.raises(ValidationError, match="OPERATOR_API_KEY_SHA256"):
        make_settings(OPERATOR_API_KEY_SHA256="not-a-hash")


def test_production_rejects_example_secret_and_debug() -> None:
    key_hash = hashlib.sha256(b"operator").hexdigest()

    with pytest.raises(ValidationError, match="SECRET_KEY"):
        make_settings(
            APP_ENV="production",
            SECRET_KEY="change-this-secret-key-before-production",
            OPERATOR_API_KEY_SHA256=key_hash,
        )

    with pytest.raises(ValidationError, match="DEBUG"):
        make_settings(APP_ENV="production", DEBUG=True, OPERATOR_API_KEY_SHA256=key_hash)


def test_production_requires_operator_key() -> None:
    with pytest.raises(ValidationError, match="OPERATOR_API_KEY_SHA256"):
        make_settings(APP_ENV="production")
