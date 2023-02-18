from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.database.session import SessionLocal


router = APIRouter()


@router.get("/health")
def health_check() -> dict:
    """
    Basic API health check.

    This endpoint proves that the backend can start, load configuration,
    and respond correctly before biometric logic is added.
    """

    settings = get_settings()

    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.app_env,
        "door_mode": settings.default_door_mode,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health/database")
def database_health_check() -> dict:
    """
    Database health check.

    This proves the API can reach PostgreSQL. If the database is down, the
    endpoint fails safely instead of pretending the system is healthy.
    """

    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))

        return {
            "status": "ok",
            "database": "connected",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Database is not reachable.",
        ) from exc