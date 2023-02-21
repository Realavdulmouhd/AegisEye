from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db

router = APIRouter()


@router.get("/health")
def health_check() -> dict:
    """Reports that the API is up and which door mode it runs in."""

    settings = get_settings()

    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.app_env,
        "door_mode": settings.default_door_mode,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health/database")
def database_health_check(db: Session = Depends(get_db)) -> dict:
    """
    Checks that the API can reach the database.

    A failure returns 503 with a fixed message. The driver error is not
    included because it can contain host names and user names.
    """

    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Database is not reachable.",
        ) from exc

    return {
        "status": "ok",
        "database": "connected",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
