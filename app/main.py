from fastapi import FastAPI

from app.api.routes import enrollment, health
from app.core.config import get_settings


settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description=(
        "AegisEye is a research-grade, multi-modal biometric access-control "
        "prototype focused on risk-aware authentication, secure template "
        "storage, audit logging, and simulated door access decisions."
    ),
    version="0.1.0",
    debug=settings.debug,
)

app.include_router(
    health.router,
    prefix=settings.api_prefix,
    tags=["Health"],
)

app.include_router(
    enrollment.router,
    prefix=settings.api_prefix,
    tags=["Enrollment"],
)