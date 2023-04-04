from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models.audit_log import AuditLog
from app.database.models.biometric_template import BiometricTemplate
from app.database.models.user import User
from app.schemas.enrollment import EnrollmentRequest, PrototypeBiometricVector
from app.services.audit_service import AuditService
from app.services.enrollment_service import DuplicateBiometricTemplateError, EnrollmentService
from app.services.template_lifecycle import (
    InvalidLifecycleRequestError,
    TemplateLifecycleService,
    UserNotFoundError,
)

FACE = [0.31, 0.62, 0.93, 0.14]
VOICE = [0.25, 0.5, 0.75, 0.05]


def enroll(session: Session, username: str, face=FACE, voice=VOICE) -> None:
    EnrollmentService(session).enroll_user(
        EnrollmentRequest(
            username=username,
            full_name="Synthetic Identity",
            biometrics=[
                PrototypeBiometricVector(modality="FACE", quality_score=0.9, vector=face),
                PrototypeBiometricVector(modality="VOICE", quality_score=0.9, vector=voice),
            ],
        )
    )


def templates_for(session: Session, username: str) -> list[BiometricTemplate]:
    user = session.scalars(select(User).where(User.username == username)).one()
    return list(session.scalars(select(BiometricTemplate).where(BiometricTemplate.user_id == user.id)))


def test_revoke_disables_user_and_templates(db_session: Session) -> None:
    enroll(db_session, "to.revoke")

    result = TemplateLifecycleService(db_session).revoke_user("to.revoke", "Left the organisation")

    user = db_session.scalars(select(User).where(User.username == "to.revoke")).one()
    assert result.status == "REVOKED"
    assert result.templates_affected == 2
    assert user.status == "REVOKED"
    assert all(not template.is_active for template in templates_for(db_session, "to.revoke"))


def test_revoked_template_still_blocks_reenrollment_under_new_name(db_session: Session) -> None:
    enroll(db_session, "revoked.person")
    TemplateLifecycleService(db_session).revoke_user("revoked.person", "Access withdrawn")

    with pytest.raises(DuplicateBiometricTemplateError):
        enroll(db_session, "fresh.alias")


def test_erase_deletes_templates_and_frees_the_reference(db_session: Session) -> None:
    enroll(db_session, "to.erase")

    result = TemplateLifecycleService(db_session).erase_biometrics("to.erase", "Consent withdrawn")

    assert result.templates_affected == 2
    assert sorted(result.modalities) == ["FACE", "VOICE"]
    assert result.status == "PENDING_ENROLLMENT"
    assert templates_for(db_session, "to.erase") == []
    assert db_session.scalar(select(func.count()).select_from(BiometricTemplate)) == 0

    enroll(db_session, "reenrolled.person")


def test_erase_keeps_a_revoked_status(db_session: Session) -> None:
    enroll(db_session, "revoked.then.erased")
    service = TemplateLifecycleService(db_session)
    service.revoke_user("revoked.then.erased", "Access withdrawn")

    result = service.erase_biometrics("revoked.then.erased", "Retention period ended")

    assert result.status == "REVOKED"


def test_lifecycle_events_are_audited_without_template_data(db_session: Session) -> None:
    enroll(db_session, "audited.person")
    service = TemplateLifecycleService(db_session)
    service.revoke_user("audited.person", "Access withdrawn")
    service.erase_biometrics("audited.person", "Consent withdrawn")

    events = {event.event_type: event for event in db_session.scalars(select(AuditLog))}

    assert {"USER_ENROLLED", "USER_REVOKED", "BIOMETRICS_ERASED"} <= set(events)
    erased = events["BIOMETRICS_ERASED"].metadata_json
    assert erased["templates_deleted"] == 2
    assert erased["reason"] == "Consent withdrawn"
    assert "0.31" not in str(erased)
    assert AuditService(db_session).verify_chain().ok


def test_unknown_user_is_reported(db_session: Session) -> None:
    with pytest.raises(UserNotFoundError):
        TemplateLifecycleService(db_session).revoke_user("nobody.here", "Access withdrawn")


@pytest.mark.parametrize("reason", ["", "  ", "x" * 501])
def test_reason_is_required_and_bounded(db_session: Session, reason: str) -> None:
    enroll(db_session, "needs.reason")

    with pytest.raises(InvalidLifecycleRequestError):
        TemplateLifecycleService(db_session).revoke_user("needs.reason", reason)


def test_chain_stays_valid_after_a_blocked_duplicate(db_session: Session) -> None:
    enroll(db_session, "original.person")
    with pytest.raises(DuplicateBiometricTemplateError):
        enroll(db_session, "copycat.person")
    enroll(db_session, "other.person", face=[0.9, 0.1, 0.4], voice=[0.2, 0.2, 0.9])

    assert AuditService(db_session).verify_chain().ok


def test_api_requires_operator_key(client: TestClient) -> None:
    response = client.post("/api/v1/users/someone/revoke", json={"reason": "Access withdrawn"})

    assert response.status_code == 401


def test_api_revoke_and_erase(
    client: TestClient,
    db_session: Session,
    operator_headers: dict[str, str],
) -> None:
    enroll(db_session, "api.lifecycle")

    revoked = client.post(
        "/api/v1/users/API.Lifecycle/revoke",
        json={"reason": "Access withdrawn"},
        headers=operator_headers,
    )
    erased = client.post(
        "/api/v1/users/api.lifecycle/biometrics/erase",
        json={"reason": "Consent withdrawn"},
        headers=operator_headers,
    )

    assert revoked.status_code == 200
    assert revoked.json()["status"] == "REVOKED"
    assert erased.status_code == 200
    assert erased.json()["templates_affected"] == 2


def test_api_unknown_user_returns_404(client: TestClient, operator_headers: dict[str, str]) -> None:
    response = client.post(
        "/api/v1/users/ghost.user/biometrics/erase",
        json={"reason": "Consent withdrawn"},
        headers=operator_headers,
    )

    assert response.status_code == 404
