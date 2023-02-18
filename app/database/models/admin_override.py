from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.database.models.door import Door
    from app.database.models.user import User


class AdminOverride(Base):
    """
    Manual security override.

    Overrides are dangerous by nature. They are allowed only when they are
    explicit, justified, and recorded. Future services must always create an
    audit log entry when this table is used.
    """

    __tablename__ = "admin_overrides"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    admin_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    target_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    door_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("doors.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    action: Mapped[str] = mapped_column(String(60), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    admin: Mapped["User"] = relationship(
        foreign_keys=[admin_id],
        back_populates="admin_overrides_performed",
    )
    target_user: Mapped["User | None"] = relationship(
        foreign_keys=[target_user_id],
        back_populates="admin_overrides_as_target",
    )
    door: Mapped["Door | None"] = relationship(back_populates="admin_overrides")

    __table_args__ = (
        CheckConstraint(
            "action IN ('GRANT_ONCE', 'DENY_USER', 'LOCKDOWN_DOOR', 'CLEAR_LOCKDOWN', 'MARK_REVIEWED')",
            name="admin_overrides_action_valid",
        ),
        Index("ix_admin_overrides_admin_created", "admin_id", "created_at"),
    )

    def __repr__(self) -> str:
        return f"AdminOverride(admin_id={self.admin_id!s}, action={self.action!r})"
