from __future__ import annotations

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.database.models.audit_log import AuditLog
from app.services.audit_service import AuditService


def write_events(session: Session, count: int) -> list[AuditLog]:
    service = AuditService(session)
    events = [
        service.create_event(event_type="TEST_EVENT", message=f"event {n}", metadata_json={"n": n})
        for n in range(count)
    ]
    session.commit()
    return events


def ordered_events(session: Session) -> list[AuditLog]:
    return list(session.scalars(select(AuditLog).order_by(AuditLog.created_at)))


def test_events_in_one_transaction_form_a_single_chain(db_session: Session) -> None:
    first, second, third = write_events(db_session, 3)

    assert first.previous_hash is None
    assert second.previous_hash == first.current_hash
    assert third.previous_hash == second.current_hash


def test_events_across_sessions_extend_the_chain(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as session:
        (first,) = write_events(session, 1)
    with session_factory() as session:
        (second,) = write_events(session, 1)

    assert second.previous_hash == first.current_hash


def test_untouched_chain_verifies(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as session:
        write_events(session, 5)

    # A fresh session reloads the rows, so timestamps come back from the
    # database exactly as a later verification run would see them.
    with session_factory() as session:
        report = AuditService(session).verify_chain()

    assert report.ok
    assert report.entries == 5
    assert report.problems == []
    assert report.head_hash == ordered_events(session)[-1].current_hash


def test_empty_chain_verifies(db_session: Session) -> None:
    report = AuditService(db_session).verify_chain()

    assert report.ok
    assert report.entries == 0
    assert report.head_hash is None


def test_edited_entry_is_detected(db_session: Session) -> None:
    events = write_events(db_session, 4)
    db_session.execute(
        update(AuditLog).where(AuditLog.id == events[1].id).values(message="nothing happened")
    )
    db_session.commit()

    report = AuditService(db_session).verify_chain()

    assert not report.ok
    assert any(str(events[1].id) in problem for problem in report.problems)


def test_deleted_middle_entry_is_detected(db_session: Session) -> None:
    events = write_events(db_session, 4)
    db_session.execute(delete(AuditLog).where(AuditLog.id == events[2].id))
    db_session.commit()

    report = AuditService(db_session).verify_chain()

    assert not report.ok
    assert any("missing" in problem for problem in report.problems)


def test_forked_chain_is_detected(db_session: Session) -> None:
    events = write_events(db_session, 3)
    db_session.execute(
        update(AuditLog)
        .where(AuditLog.id == events[2].id)
        .values(previous_hash=events[0].current_hash)
    )
    db_session.commit()

    report = AuditService(db_session).verify_chain()

    assert not report.ok


def test_truncated_tail_is_detected_against_a_recorded_head(db_session: Session) -> None:
    events = write_events(db_session, 3)
    recorded_head = events[-1].current_hash
    db_session.execute(delete(AuditLog).where(AuditLog.id == events[-1].id))
    db_session.commit()

    service = AuditService(db_session)

    assert service.verify_chain().ok
    assert not service.verify_chain(expected_head=recorded_head).ok


def test_metadata_with_identifiers_hashes_stably(session_factory: sessionmaker[Session]) -> None:
    import uuid

    with session_factory() as session:
        AuditService(session).create_event(
            event_type="TEST_EVENT",
            message="with ids",
            metadata_json={"template_id": str(uuid.uuid4()), "modalities": ["FACE", "EYE"]},
        )
        session.commit()

    with session_factory() as session:
        assert AuditService(session).verify_chain().ok
