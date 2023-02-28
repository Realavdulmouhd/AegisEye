from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models.biometric_template import BiometricTemplate
from app.database.models.user import User
from app.services.audit_service import AuditService

MAX_REASON_LENGTH = 500


class LifecycleError(RuntimeError):
    pass


class UserNotFoundError(LifecycleError):
    pass


class InvalidLifecycleRequestError(LifecycleError):
    pass


@dataclass(frozen=True)
class LifecycleResult:
    username: str
    status: str
    templates_affected: int
    modalities: list[str]


class TemplateLifecycleService:
    """
    Revokes access and erases biometric templates.

    Revoking keeps the encrypted templates but marks them inactive, so the
    revoked person cannot enroll again under another username. Erasing
    deletes the template rows entirely; after that the system holds no
    biometric data for the person, only the audit record that erasure
    happened. Each operation commits with its audit event or not at all.
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit_service = AuditService(db)

    def revoke_user(self, username: str, reason: str) -> LifecycleResult:
        reason = self._check_reason(reason)

        try:
            user = self._find_user(username)
            templates = self._templates(user)

            user.status = "REVOKED"
            for template in templates:
                template.is_active = False

            modalities = sorted(template.modality for template in templates)
            self.audit_service.create_event(
                event_type="USER_REVOKED",
                target_user_id=user.id,
                message=f"User {user.username} was revoked.",
                metadata_json={
                    "reason": reason,
                    "templates_deactivated": len(templates),
                    "modalities": modalities,
                },
            )
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

        return LifecycleResult(user.username, user.status, len(templates), modalities)

    def erase_biometrics(self, username: str, reason: str) -> LifecycleResult:
        reason = self._check_reason(reason)

        try:
            user = self._find_user(username)
            templates = self._templates(user)
            modalities = sorted(template.modality for template in templates)

            for template in templates:
                self.db.delete(template)

            # A user without templates cannot authenticate. Keep SUSPENDED and
            # REVOKED as they are so erasure never reactivates anyone.
            if user.status == "ACTIVE":
                user.status = "PENDING_ENROLLMENT"

            self.audit_service.create_event(
                event_type="BIOMETRICS_ERASED",
                target_user_id=user.id,
                message=f"Biometric templates for {user.username} were erased.",
                metadata_json={
                    "reason": reason,
                    "templates_deleted": len(templates),
                    "modalities": modalities,
                },
            )
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

        return LifecycleResult(user.username, user.status, len(templates), modalities)

    def _find_user(self, username: str) -> User:
        normalized = username.strip().lower()
        user = self.db.scalars(select(User).where(User.username == normalized)).one_or_none()

        if user is None:
            raise UserNotFoundError("No user with that username exists.")
        return user

    def _templates(self, user: User) -> list[BiometricTemplate]:
        return list(
            self.db.scalars(select(BiometricTemplate).where(BiometricTemplate.user_id == user.id))
        )

    @staticmethod
    def _check_reason(reason: str) -> str:
        cleaned = reason.strip()
        if not cleaned or len(cleaned) > MAX_REASON_LENGTH:
            raise InvalidLifecycleRequestError(
                f"A reason of 1 to {MAX_REASON_LENGTH} characters is required."
            )
        return cleaned
