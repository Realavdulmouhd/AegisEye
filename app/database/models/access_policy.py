from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, JSON, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.database.models.door import Door


class AccessPolicy(Base):
    """
    Door-level access policy.

    Policies decide which role can access a door, what biometric modalities
    are required, and whether step-up authentication is needed.
    """

    __tablename__ = "access_policies"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    door_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("doors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    role: Mapped[str] = mapped_column(String(50), nullable=False)

    required_modalities: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    grant_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.78)
    step_up_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.55)

    time_window_start: Mapped[str | None] = mapped_column(String(5), nullable=True)
    time_window_end: Mapped[str | None] = mapped_column(String(5), nullable=True)

    requires_voice: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    requires_eye_challenge: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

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

    door: Mapped["Door"] = relationship(back_populates="access_policies")

    __table_args__ = (
        CheckConstraint(
            "role IN ('OWNER', 'ADMIN', 'SECURITY_OFFICER', 'EMPLOYEE', 'VISITOR')",
            name="access_policies_role_valid",
        ),
        CheckConstraint(
            "grant_threshold >= 0 AND grant_threshold <= 1",
            name="access_policies_grant_threshold_range",
        ),
        CheckConstraint(
            "step_up_threshold >= 0 AND step_up_threshold <= 1",
            name="access_policies_step_up_threshold_range",
        ),
        CheckConstraint(
            "step_up_threshold <= grant_threshold",
            name="access_policies_threshold_order",
        ),
        Index("ix_access_policies_door_role_active", "door_id", "role", "is_active"),
    )

    def normalized_modalities(self) -> list[str]:
        return [str(item).upper() for item in self.required_modalities]

    def __repr__(self) -> str:
        return (
            "AccessPolicy("
            f"door_id={self.door_id!s}, role={self.role!r}, "
            f"grant_threshold={self.grant_threshold!r})"
        )