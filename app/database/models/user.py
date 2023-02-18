from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Index, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.database.models.admin_override import AdminOverride
    from app.database.models.audit_log import AuditLog
    from app.database.models.authentication_attempt import AuthenticationAttempt
    from app.database.models.biometric_template import BiometricTemplate


class User(Base):
    """
    Human identity record.

    This table stores identity and access status. It does not store raw face
    images, raw voice recordings, iris photos, or fingerprint images.
    """

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    username: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)

    role: Mapped[str] = mapped_column(String(50), nullable=False, default="EMPLOYEE")
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="PENDING_ENROLLMENT",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    biometric_templates: Mapped[list["BiometricTemplate"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    authentication_attempts: Mapped[list["AuthenticationAttempt"]] = relationship(
        back_populates="user",
    )
    audit_logs_as_actor: Mapped[list["AuditLog"]] = relationship(
        foreign_keys="AuditLog.actor_id",
        back_populates="actor",
    )
    audit_logs_as_target: Mapped[list["AuditLog"]] = relationship(
        foreign_keys="AuditLog.target_user_id",
        back_populates="target_user",
    )
    admin_overrides_performed: Mapped[list["AdminOverride"]] = relationship(
        foreign_keys="AdminOverride.admin_id",
        back_populates="admin",
    )
    admin_overrides_as_target: Mapped[list["AdminOverride"]] = relationship(
        foreign_keys="AdminOverride.target_user_id",
        back_populates="target_user",
    )

    __table_args__ = (
        CheckConstraint(
            "role IN ('OWNER', 'ADMIN', 'SECURITY_OFFICER', 'EMPLOYEE', 'VISITOR')",
            name="users_role_valid",
        ),
        CheckConstraint(
            "status IN ('PENDING_ENROLLMENT', 'ACTIVE', 'SUSPENDED', 'REVOKED')",
            name="users_status_valid",
        ),
        Index("ix_users_username_status", "username", "status"),
    )

    def __repr__(self) -> str:
        return f"User(username={self.username!r}, role={self.role!r}, status={self.status!r})"
