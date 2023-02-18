from app.database import models  # noqa: F401
from app.database.base import Base


def test_core_security_tables_are_registered() -> None:
    expected_tables = {
        "users",
        "biometric_templates",
        "doors",
        "access_policies",
        "authentication_attempts",
        "audit_logs",
        "admin_overrides",
    }

    registered_tables = set(Base.metadata.tables.keys())

    assert expected_tables.issubset(registered_tables)