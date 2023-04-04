from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.security import require_operator
from app.database.session import get_db
from app.schemas.enrollment import EnrollmentRequest, EnrollmentResponse
from app.services.enrollment_service import (
    PRIVILEGED_ROLES,
    DuplicateBiometricTemplateError,
    EnrollmentConflictError,
    EnrollmentService,
    InvalidEnrollmentInputError,
)

router = APIRouter(dependencies=[Depends(require_operator)])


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
    Enrolls a user with encrypted biometric templates.

    Requires the operator key. Only EMPLOYEE and VISITOR accounts can be
    created here, so a leaked operator key cannot mint administrators.
    """

    if request.role.strip().upper() in PRIVILEGED_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Privileged roles cannot be enrolled through the API.",
        )

    service = EnrollmentService(db)

    try:
        return service.enroll_user(request)

    except (DuplicateBiometricTemplateError, EnrollmentConflictError) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    except InvalidEnrollmentInputError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
