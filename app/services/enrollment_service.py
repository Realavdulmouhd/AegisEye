from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.encryption import TemplateProtector
from app.database.models.biometric_template import BiometricTemplate
from app.database.models.user import User
from app.schemas.enrollment import (
    VALID_MODALITIES,
    EnrolledTemplateResponse,
    EnrollmentRequest,
    EnrollmentResponse,
)
from app.services.audit_service import AuditService

VALID_ROLES = {
    "OWNER",
    "ADMIN",
    "SECURITY_OFFICER",
    "EMPLOYEE",
    "VISITOR",
}

# Roles that can change what other people may do. The HTTP API refuses to
# create them; only someone with direct database access can, through this
# service.
PRIVILEGED_ROLES = {"OWNER", "ADMIN", "SECURITY_OFFICER"}


class EnrollmentError(RuntimeError):
    pass


class DuplicateBiometricTemplateError(EnrollmentError):
    pass


class InvalidEnrollmentInputError(EnrollmentError):
    pass


class EnrollmentConflictError(EnrollmentError):
    pass


@dataclass(frozen=True)
class PreparedTemplate:
    modality: str
    model_name: str
    quality_score: float
    encrypted_template: bytes
    reference_hash: str


class EnrollmentService:
    """
    Handles privacy-first biometric enrollment.

    The service accepts prototype embedding vectors, encrypts them, checks
    whether the same protected reference already exists, creates the user, and
    writes audit evidence.

    It does not store raw face images, raw eye images, raw audio, or raw
    fingerprint scans.
    """

    def __init__(
        self,
        db: Session,
        template_protector: TemplateProtector | None = None,
    ) -> None:
        self.db = db
        self.template_protector = template_protector or TemplateProtector()
        self.audit_service = AuditService(db)

    def enroll_user(self, request: EnrollmentRequest) -> EnrollmentResponse:
        """
        Creates the user, templates and audit event in one transaction.

        Any failure rolls the whole transaction back, so an enrollment either
        completes or leaves nothing behind.
        """

        try:
            return self._enroll_user(request)
        except IntegrityError as exc:
            # The unique index on active reference hashes can fire at any
            # flush, including the one the audit service makes, when another
            # enrollment of the same template commits first.
            self.db.rollback()
            raise EnrollmentConflictError(
                "Enrollment failed because the username or a biometric reference already exists."
            ) from exc
        except BaseException:
            self.db.rollback()
            raise

    def _enroll_user(self, request: EnrollmentRequest) -> EnrollmentResponse:
        role = request.role.upper().strip()

        if role not in VALID_ROLES:
            raise InvalidEnrollmentInputError(f"Unsupported role: {request.role}")

        prepared_templates = self._prepare_templates(request)

        self._block_duplicate_templates(prepared_templates)

        user = User(
            username=request.username.strip().lower(),
            full_name=request.full_name.strip(),
            role=role,
            status="ACTIVE",
        )

        self.db.add(user)

        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise EnrollmentConflictError(
                "Enrollment failed because the username is already taken."
            ) from exc

        stored_templates: list[BiometricTemplate] = []

        for prepared in prepared_templates:
            template = BiometricTemplate(
                user_id=user.id,
                modality=prepared.modality,
                encrypted_template=prepared.encrypted_template,
                template_version="v1",
                model_name=prepared.model_name,
                quality_score=prepared.quality_score,
                reference_hash=prepared.reference_hash,
                is_active=True,
            )
            self.db.add(template)
            stored_templates.append(template)

        self.audit_service.create_event(
            event_type="USER_ENROLLED",
            actor_id=None,
            target_user_id=user.id,
            message=f"User {user.username} was enrolled with protected biometric templates.",
            metadata_json={
                "username": user.username,
                "role": user.role,
                "template_modalities": [template.modality for template in stored_templates],
                "raw_biometric_storage": False,
            },
        )

        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise EnrollmentConflictError(
                "Enrollment failed because the username or a biometric reference already exists."
            ) from exc

        self.db.refresh(user)

        return EnrollmentResponse(
            user_id=str(user.id),
            username=user.username,
            status=user.status,
            enrolled_templates=[
                EnrolledTemplateResponse(
                    modality=template.modality,
                    model_name=template.model_name,
                    quality_score=template.quality_score,
                    encrypted=True,
                )
                for template in stored_templates
            ],
            message="User enrolled successfully with encrypted biometric templates.",
        )

    def _prepare_templates(self, request: EnrollmentRequest) -> list[PreparedTemplate]:
        prepared: list[PreparedTemplate] = []
        seen_modalities: set[str] = set()

        for item in request.biometrics:
            modality = item.modality.upper().strip()

            if modality not in VALID_MODALITIES:
                raise InvalidEnrollmentInputError(f"Unsupported biometric modality: {item.modality}")

            if modality in seen_modalities:
                raise InvalidEnrollmentInputError(
                    f"Duplicate modality in one enrollment request: {modality}"
                )

            seen_modalities.add(modality)

            protected = self.template_protector.protect_vector(item.vector)

            prepared.append(
                PreparedTemplate(
                    modality=modality,
                    model_name=item.model_name.strip(),
                    quality_score=item.quality_score,
                    encrypted_template=protected.encrypted_template,
                    reference_hash=protected.reference_hash,
                )
            )

        return prepared

    def _block_duplicate_templates(self, prepared_templates: list[PreparedTemplate]) -> None:
        reference_hashes = [template.reference_hash for template in prepared_templates]

        # Inactive templates belong to revoked users. Matching them too stops
        # a revoked person from enrolling again under a new username. Erasing
        # a user's templates is what releases their references.
        statement = select(BiometricTemplate).where(
            BiometricTemplate.reference_hash.in_(reference_hashes),
        )

        existing = self.db.execute(statement).scalars().first()

        if existing is not None:
            self.audit_service.create_event(
                event_type="DUPLICATE_BIOMETRIC_BLOCKED",
                message="Enrollment was blocked because a protected biometric reference already exists.",
                target_user_id=existing.user_id,
                metadata_json={
                    "matched_modality": existing.modality,
                    "template_id": str(existing.id),
                },
            )
            self.db.commit()

            raise DuplicateBiometricTemplateError(
                "Enrollment blocked. A protected biometric reference already exists."
            )