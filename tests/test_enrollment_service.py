from __future__ import annotations

from sqlalchemy import delete

from app.database.models.biometric_template import BiometricTemplate
from app.database.models.user import User
from app.database.session import SessionLocal
from app.schemas.enrollment import EnrollmentRequest, PrototypeBiometricVector
from app.services.enrollment_service import (
    DuplicateBiometricTemplateError,
    EnrollmentService,
)


def _cleanup_user(username: str) -> None:
    with SessionLocal() as db:
        user = db.query(User).filter(User.username == username).first()

        if user is not None:
            db.query(BiometricTemplate).filter(BiometricTemplate.user_id == user.id).delete()
            db.delete(user)
            db.commit()


def test_enrollment_stores_encrypted_templates() -> None:
    username = "test.enrollment.secure"
    _cleanup_user(username)

    request = EnrollmentRequest(
        username=username,
        full_name="Secure Enrollment Test",
        role="EMPLOYEE",
        biometrics=[
            PrototypeBiometricVector(
                modality="FACE",
                model_name="test-face-vector-v1",
                quality_score=0.92,
                vector=[0.10, 0.20, 0.30, 0.40],
            )
        ],
    )

    with SessionLocal() as db:
        service = EnrollmentService(db)
        response = service.enroll_user(request)

        stored_user = db.query(User).filter(User.username == username).one()
        stored_template = (
            db.query(BiometricTemplate)
            .filter(BiometricTemplate.user_id == stored_user.id)
            .one()
        )

        serialized = service.template_protector.serialize_vector([0.10, 0.20, 0.30, 0.40])

        assert response.username == username
        assert response.status == "ACTIVE"
        assert stored_template.encrypted_template != serialized
        assert stored_template.reference_hash is not None
        assert stored_template.modality == "FACE"

    _cleanup_user(username)


def test_duplicate_biometric_reference_is_blocked() -> None:
    first_username = "test.duplicate.first"
    second_username = "test.duplicate.second"

    _cleanup_user(first_username)
    _cleanup_user(second_username)

    first_request = EnrollmentRequest(
        username=first_username,
        full_name="Duplicate First",
        role="EMPLOYEE",
        biometrics=[
            PrototypeBiometricVector(
                modality="FACE",
                model_name="test-face-vector-v1",
                quality_score=0.91,
                vector=[0.77, 0.66, 0.55, 0.44],
            )
        ],
    )

    second_request = EnrollmentRequest(
        username=second_username,
        full_name="Duplicate Second",
        role="EMPLOYEE",
        biometrics=[
            PrototypeBiometricVector(
                modality="FACE",
                model_name="test-face-vector-v1",
                quality_score=0.91,
                vector=[0.77, 0.66, 0.55, 0.44],
            )
        ],
    )

    with SessionLocal() as db:
        service = EnrollmentService(db)
        service.enroll_user(first_request)

    with SessionLocal() as db:
        service = EnrollmentService(db)

        try:
            service.enroll_user(second_request)
        except DuplicateBiometricTemplateError as exc:
            assert "Enrollment blocked" in str(exc)
        else:
            raise AssertionError("Duplicate biometric reference was not blocked.")

    _cleanup_user(first_username)
    _cleanup_user(second_username)