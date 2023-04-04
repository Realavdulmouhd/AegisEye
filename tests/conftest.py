"""
Shared test setup.

The environment is forced here, before any application module is imported,
so the suite never reads the developer's real database URL or keys from
.env. Every test that needs a database gets its own in-memory SQLite engine.
"""

from __future__ import annotations

import hashlib
import os
import secrets
from collections.abc import Generator, Iterator

from cryptography.fernet import Fernet

OPERATOR_KEY = secrets.token_urlsafe(32)

os.environ["APP_ENV"] = "test"
os.environ["DEBUG"] = "false"
os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["SECRET_KEY"] = secrets.token_urlsafe(48)
os.environ["BIOMETRIC_TEMPLATE_ENCRYPTION_KEY"] = Fernet.generate_key().decode()
os.environ["OPERATOR_API_KEY_SHA256"] = hashlib.sha256(OPERATOR_KEY.encode()).hexdigest()
os.environ["DEFAULT_DOOR_MODE"] = "SIMULATED"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.database import models  # noqa: E402,F401
from app.database.base import Base  # noqa: E402
from app.database.session import get_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def engine() -> Iterator[Engine]:
    test_engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(test_engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _record) -> None:  # type: ignore[no-untyped-def]
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(test_engine)
    yield test_engine
    test_engine.dispose()


@pytest.fixture
def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture
def db_session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    with session_factory() as session:
        yield session


@pytest.fixture
def client(session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    def _override_get_db() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def operator_headers() -> dict[str, str]:
    return {"X-Operator-Key": OPERATOR_KEY}
