from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.database.models.door import Door
    from app.database.models.user import User


class AuthenticationAttempt(Base):
    """
    One attempt to access a protected door.

    This table records the final decision and the evidence summary. It should
    not store raw biometric captures.
    """

    __tablename__ = "authentication_attempts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    door_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("doors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    decision: Mapped[str] = mapped_column(String(60), nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False)

    reason: Mapped[str] = mapped_column(Text, nullable=False)

    evidence_summary: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )

    liveness_passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    replay_risk: Mapped[str] = mapped_column(String(30), nullable=False, default="UNKNOWN")

    source_ip: Mapped[str | None] = mapped_column(String(80), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    user: Mapped[User | None] = relationship(back_populates="authentication_attempts")
    door: Mapped[Door] = relationship(back_populates="authentication_attempts")

    __table_args__ = (
        CheckConstraint(
            "decision IN ("
            "'ACCESS_GRANTED', "
            "'ACCESS_DENIED', "
            "'STEP_UP_REQUIRED', "
            "'LOCKDOWN_TRIGGERED', "
            "'ADMIN_REVIEW_REQUIRED', "
            "'USER_NOT_FOUND', "
            "'BIOMETRIC_DUPLICATE_BLOCKED', "
            "'SYSTEM_ERROR_SAFE_DENY'"
            ")",
            name="authentication_attempts_decision_valid",
        ),
        CheckConstraint(
            "risk_score >= 0 AND risk_score <= 1",
            name="authentication_attempts_risk_score_range",
        ),
        CheckConstraint(
            "replay_risk IN ('LOW', 'MEDIUM', 'HIGH', 'UNKNOWN')",
            name="authentication_attempts_replay_risk_valid",
        ),
        Index("ix_authentication_attempts_door_decision_created", "door_id", "decision", "created_at"),
        Index("ix_authentication_attempts_user_created", "user_id", "created_at"),
    )

    def __repr__(self) -> str:
        return (
            "AuthenticationAttempt("
            f"user_id={self.user_id!s}, door_id={self.door_id!s}, "
            f"decision={self.decision!r}, risk_score={self.risk_score!r})"
        )