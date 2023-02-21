from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models.audit_log import AuditLog
from app.database.models.biometric_template import BiometricTemplate
from app.database.models.user import User
from app.schemas.enrollment import EnrollmentRequest, PrototypeBiometricVector
from app.services.enrollment_service import (
    DuplicateBiometricTemplateError,
    EnrollmentService,
)


def face_request(username: str, vector: list[float]) -> EnrollmentRequest:
    return EnrollmentRequest(
        username=username,
        full_name="Synthetic Test Identity",
        role="EMPLOYEE",
        biometrics=[
            PrototypeBiometricVector(
                modality="FACE",
                model_name="test-face-vector-v1",
                quality_score=0.92,
                vector=vector,
            )
        ],
    )


def test_enrollment_stores_encrypted_templates(db_session: Session) -> None:
    service = EnrollmentService(db_session)
    vector = [0.10, 0.20, 0.30, 0.40]

    response = service.enroll_user(face_request("test.enrollment.secure", vector))

    stored_user = db_session.scalars(
        select(User).where(User.username == "test.enrollment.secure")
    ).one()
    stored_template = db_session.scalars(
        select(BiometricTemplate).where(BiometricTemplate.user_id == stored_user.id)
    ).one()
    serialized = service.template_protector.serialize_vector(vector)

    assert response.username == "test.enrollment.secure"
    assert response.status == "ACTIVE"
    assert stored_template.encrypted_template != serialized
    assert serialized not in stored_template.encrypted_template
    assert service.template_protector.decrypt_template(stored_template.encrypted_template) == serialized
    assert stored_template.reference_hash is not None
    assert stored_template.modality == "FACE"


def test_enrollment_writes_an_audit_event(db_session: Session) -> None:
    EnrollmentService(db_session).enroll_user(face_request("audited.user", [0.3, 0.1, 0.9]))

    event = db_session.scalars(select(AuditLog)).one()

    assert event.event_type == "USER_ENROLLED"
    assert event.metadata_json["raw_biometric_storage"] is False
    assert "vector" not in str(event.metadata_json)


def test_duplicate_biometric_reference_is_blocked(db_session: Session) -> None:
    vector = [0.77, 0.66, 0.55, 0.44]
    service = EnrollmentService(db_session)
    service.enroll_user(face_request("test.duplicate.first", vector))

    with pytest.raises(DuplicateBiometricTemplateError, match="Enrollment blocked"):
        service.enroll_user(face_request("test.duplicate.second", vector))

    usernames = set(db_session.scalars(select(User.username)))
    events = [event.event_type for event in db_session.scalars(select(AuditLog))]

    assert usernames == {"test.duplicate.first"}
    assert "DUPLICATE_BIOMETRIC_BLOCKED" in events
