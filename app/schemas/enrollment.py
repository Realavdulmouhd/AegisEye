from __future__ import annotations

from pydantic import BaseModel, Field


class PrototypeBiometricVector(BaseModel):
    """
    Prototype biometric vector.

    In the real biometric modules, this vector will come from face, eye, voice,
    fingerprint, gait, or eye-movement embedding logic. For now, we use numeric
    vectors to test the secure enrollment pipeline without storing raw images
    or raw audio.
    """

    modality: str = Field(
        ...,
        examples=["FACE", "EYE", "VOICE"],
    )
    model_name: str = Field(
        default="prototype-vector-v1",
        min_length=3,
        max_length=120,
    )
    quality_score: float = Field(
        ...,
        ge=0,
        le=1,
        description="Enrollment quality score between 0 and 1.",
    )
    vector: list[float] = Field(
        ...,
        min_length=3,
        description="Prototype embedding vector. Raw biometric samples are not accepted here.",
    )


class EnrollmentRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=80)
    full_name: str = Field(..., min_length=3, max_length=160)
    role: str = Field(default="EMPLOYEE")

    biometrics: list[PrototypeBiometricVector] = Field(
        ...,
        min_length=1,
        description="One or more protected biometric templates to enroll.",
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