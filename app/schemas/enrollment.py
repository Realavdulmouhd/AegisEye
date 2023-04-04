from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field, field_validator

VALID_MODALITIES = frozenset(
    {"FACE", "EYE", "VOICE", "EYE_MOVEMENT", "FINGERPRINT_SIM", "GAIT_SIM"}
)

# Large enough for the experimental descriptors (64 to 128 values) and for
# common embedding sizes, small enough to bound request cost.
MAX_VECTOR_LENGTH = 2048

FiniteFloat = Annotated[float, Field(allow_inf_nan=False)]


class PrototypeBiometricVector(BaseModel):
    """
    A biometric template supplied as a numeric vector.

    Raw images and audio are never accepted here. The vector comes from the
    capture pipelines or, in tests, from synthetic data.
    """

    modality: str = Field(..., max_length=50, examples=["FACE", "EYE", "VOICE"])
    model_name: str = Field(
        default="prototype-vector-v1",
        min_length=3,
        max_length=120,
    )
    quality_score: FiniteFloat = Field(
        ...,
        ge=0,
        le=1,
        description="Capture quality between 0 and 1. It is not an identity score.",
    )
    vector: list[FiniteFloat] = Field(
        ...,
        min_length=3,
        max_length=MAX_VECTOR_LENGTH,
        description="Template vector. Raw biometric samples are not accepted here.",
    )

    @field_validator("modality")
    @classmethod
    def _normalize_modality(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized not in VALID_MODALITIES:
            raise ValueError(f"Unsupported biometric modality: {value}")
        return normalized


class EnrollmentRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=80)
    full_name: str = Field(..., min_length=3, max_length=160)
    role: str = Field(default="EMPLOYEE", max_length=50)

    biometrics: list[PrototypeBiometricVector] = Field(
        ...,
        min_length=1,
        max_length=len(VALID_MODALITIES),
        description="One template per modality.",
    )


class EnrolledTemplateResponse(BaseModel):
    modality: str
    model_name: str
    quality_score: float | None
    encrypted: bool


class EnrollmentResponse(BaseModel):
    user_id: str
    username: str
    status: str
    enrolled_templates: list[EnrolledTemplateResponse]
    message: str
