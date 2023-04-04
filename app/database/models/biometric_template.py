from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.database.models.user import User


class BiometricTemplate(Base):
    """
    Protected biometric template.

    This table stores encrypted templates, not raw biometric samples.

    A raw biometric sample is a face image, eye image, voice recording, or
    fingerprint scan. A biometric template is a model-derived representation
    such as an embedding vector. Templates are still sensitive, so they must
    be encrypted before storage.
    """

    __tablename__ = "biometric_templates"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    modality: Mapped[str] = mapped_column(String(50), nullable=False)
    encrypted_template: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)

    template_version: Mapped[str] = mapped_column(String(50), nullable=False, default="v1")
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)

    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)

    reference_hash: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
        index=True,
    )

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

    user: Mapped[User] = relationship(back_populates="biometric_templates")

    __table_args__ = (
        CheckConstraint(
            "modality IN ('FACE', 'EYE', 'VOICE', 'EYE_MOVEMENT', 'FINGERPRINT_SIM', 'GAIT_SIM')",
            name="biometric_templates_modality_valid",
        ),
        CheckConstraint(
            "quality_score IS NULL OR (quality_score >= 0 AND quality_score <= 1)",
            name="biometric_templates_quality_score_range",
        ),
        Index("ix_biometric_templates_user_modality", "user_id", "modality"),
        # Final guard against two concurrent enrollments of the same template.
        Index(
            "uq_biometric_templates_active_reference_hash",
            "reference_hash",
            unique=True,
            postgresql_where=text("is_active"),
            sqlite_where=text("is_active"),
        ),
    )

    def __repr__(self) -> str:
        return (
            "BiometricTemplate("
            f"user_id={self.user_id!s}, modality={self.modality!r}, "
            f"model_name={self.model_name!r}, active={self.is_active!r})"
        )