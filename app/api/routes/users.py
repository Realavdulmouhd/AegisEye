from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session

from app.api.security import require_operator
from app.database.session import get_db
from app.schemas.lifecycle import LifecycleRequest, LifecycleResponse
from app.services.template_lifecycle import (
    InvalidLifecycleRequestError,
    LifecycleResult,
    TemplateLifecycleService,
    UserNotFoundError,
)

router = APIRouter(dependencies=[Depends(require_operator)])

Username = Path(..., min_length=3, max_length=80)


def _respond(result: LifecycleResult) -> LifecycleResponse:
    return LifecycleResponse(
        username=result.username,
        status=result.status,
        templates_affected=result.templates_affected,
        modalities=result.modalities,
    )


def _run(operation, username: str, reason: str) -> LifecycleResponse:  # type: ignore[no-untyped-def]
    try:
        return _respond(operation(username, reason))
    except UserNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidLifecycleRequestError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/users/{username}/revoke", response_model=LifecycleResponse)
def revoke_user(
    request: LifecycleRequest,
    username: str = Username,
    db: Session = Depends(get_db),
) -> LifecycleResponse:
    """Revokes a user and deactivates their templates. Requires the operator key."""

    return _run(TemplateLifecycleService(db).revoke_user, username, request.reason)


@router.post("/users/{username}/biometrics/erase", response_model=LifecycleResponse)
def erase_biometrics(
    request: LifecycleRequest,
    username: str = Username,
    db: Session = Depends(get_db),
) -> LifecycleResponse:
    """Deletes every stored template for a user. Requires the operator key."""

    return _run(TemplateLifecycleService(db).erase_biometrics, username, request.reason)
