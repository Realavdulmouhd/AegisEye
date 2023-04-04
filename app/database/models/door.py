from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Index, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database.base import Base

if TYPE_CHECKING:
    from app.database.models.access_policy import AccessPolicy
    from app.database.models.admin_override import AdminOverride
    from app.database.models.audit_log import AuditLog
    from app.database.models.authentication_attempt import AuthenticationAttempt


class Door(Base):
    __tablename__ = "doors"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
    )

    door_code: Mapped[str] = mapped_column(
        String(80),
        unique=True,
        index=True,
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    location: Mapped[str | None] = mapped_column(
        String(180),
        nullable=True,
    )

    security_level: Mapped[str] = mapped_column(
        String(40),
        default="standard",
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        onupdate=func.now(),
        nullable=True,
    )

    access_policies: Mapped[list[AccessPolicy]] = relationship(
        back_populates="door",
        cascade="all, delete-orphan",
    )

    authentication_attempts: Mapped[list[AuthenticationAttempt]] = relationship(
        back_populates="door",
    )

    audit_logs: Mapped[list[AuditLog]] = relationship(
        back_populates="door",
    )

    admin_overrides: Mapped[list[AdminOverride]] = relationship(
        back_populates="door",
    )

    __table_args__ = (
        Index("ix_doors_door_code_active", "door_code", "is_active"),
    )

    def __repr__(self) -> str:
        return f"Door(id={self.id!r}, door_code={self.door_code!r}, name={self.name!r})"
