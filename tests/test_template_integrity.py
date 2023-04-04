from __future__ import annotations

import math
import uuid

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.encryption import TemplateProtectionError, TemplateProtector
from app.database.models.biometric_template import BiometricTemplate
from app.database.models.user import User
from app.schemas.enrollment import EnrollmentRequest, PrototypeBiometricVector
from app.services.audit_service import AuditService
from app.services.enrollment_service import EnrollmentService


def protector() -> TemplateProtector:
    return TemplateProtector(encryption_key=Fernet.generate_key().decode(), pepper="test-pepper")


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_serializer_rejects_nonfinite_values(bad: float) -> None:
    with pytest.raises(TemplateProtectionError):
        protector().serialize_vector([0.1, bad, 0.3])


def test_serializer_rejects_matrices() -> None:
    with pytest.raises(TemplateProtectionError):
        protector().serialize_vector([[0.1, 0.2], [0.3, 0.4]])  # type: ignore[list-item]


def test_tampered_ciphertext_is_rejected() -> None:
    p = protector()
    token = bytearray(p.protect_vector([0.1, 0.2, 0.3]).encrypted_template)
    token[-5] ^= 0x01

    with pytest.raises(TemplateProtectionError):
        p.decrypt_template(bytes(token))


def test_wrong_key_cannot_decrypt() -> None:
    encrypted = protector().protect_vector([0.1, 0.2, 0.3]).encrypted_template

    with pytest.raises(TemplateProtectionError):
        protector().decrypt_template(encrypted)


def _user(session: Session, name: str) -> User:
    user = User(username=name, full_name="Synthetic", role="EMPLOYEE", status="ACTIVE")
    session.add(user)
    session.flush()
    return user


def _template(user: User, reference_hash: str, active: bool = True) -> BiometricTemplate:
    return BiometricTemplate(
        user_id=user.id,
        modality="FACE",
        encrypted_template=b"ciphertext",
        model_name="test-model",
        reference_hash=reference_hash,
        is_active=active,
    )


def test_database_refuses_two_active_templates_with_one_reference(db_session: Session) -> None:
    reference = uuid.uuid4().hex
    first, second = _user(db_session, "first.ref"), _user(db_session, "second.ref")
    db_session.add(_template(first, reference))
    db_session.flush()

    db_session.add(_template(second, reference))

    with pytest.raises(IntegrityError):
        db_session.flush()


def test_inactive_template_does_not_block_the_reference(db_session: Session) -> None:
    reference = uuid.uuid4().hex
    first, second = _user(db_session, "old.ref"), _user(db_session, "new.ref")
    db_session.add(_template(first, reference, active=False))
    db_session.add(_template(second, reference))

    db_session.flush()


def test_failed_enrollment_leaves_no_partial_records(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _audit_unavailable(*_: object, **__: object) -> None:
        raise RuntimeError("audit store unavailable")

    monkeypatch.setattr(AuditService, "create_event", _audit_unavailable)
    request = EnrollmentRequest(
        username="half.enrolled",
        full_name="Synthetic Identity",
        biometrics=[
            PrototypeBiometricVector(modality="FACE", quality_score=0.9, vector=[0.4, 0.5, 0.6])
        ],
    )

    with pytest.raises(RuntimeError):
        EnrollmentService(db_session).enroll_user(request)

    assert db_session.scalar(select(func.count()).select_from(User)) == 0
    assert db_session.scalar(select(func.count()).select_from(BiometricTemplate)) == 0
