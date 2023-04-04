from __future__ import annotations

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.database.models.audit_log import AuditLog
from app.services.audit_service import AuditService
from scripts.verify_audit_chain import run


def test_script_passes_on_an_intact_chain(db_session: Session, capsys: pytest.CaptureFixture[str]) -> None:
    AuditService(db_session).create_event(event_type="TEST_EVENT", message="one")
    db_session.commit()

    assert run(db_session) == 0
    assert "Audit chain verified." in capsys.readouterr().out


def test_script_fails_on_a_tampered_chain(db_session: Session, capsys: pytest.CaptureFixture[str]) -> None:
    event = AuditService(db_session).create_event(event_type="TEST_EVENT", message="one")
    db_session.commit()
    db_session.execute(update(AuditLog).where(AuditLog.id == event.id).values(message="edited"))
    db_session.commit()

    assert run(db_session) == 1
    assert "FAILED" in capsys.readouterr().out
