from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.enrollment import EnrollmentRequest, EnrollmentResponse
from app.services.enrollment_service import (
    DuplicateBiometricTemplateError,
    EnrollmentService,
    InvalidEnrollmentInputError,
)


router = APIRouter()


@router.post(
    "/enrollments",
    response_model=EnrollmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def enroll_user(
    request: EnrollmentRequest,
    db: Session = Depends(get_db),
) -> EnrollmentResponse:
    """
    Enrolls a user with protected biometric templates.

    This endpoint accepts prototype biometric vectors only. It does not accept
    raw face images, raw iris images, raw voice recordings, or fingerprint
    images. The vectors are encrypted before storage.
    """

    service = EnrollmentService(db)

    try:
        return service.enroll_user(request)

    except DuplicateBiometricTemplateError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    except InvalidEnrollmentInputError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc