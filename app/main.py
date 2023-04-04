from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.routes import enrollment, health, users
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description=(
        "AegisEye is a research prototype for multi-modal biometric access "
        "control: risk-aware decisions, encrypted template storage, audit "
        "logging and a simulated door."
    ),
    version="0.2.0",
    debug=settings.debug,
)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    """
    Reports where a request was invalid without echoing what was sent.

    The default handler copies each rejected value into the response. For
    this API that value can be a biometric vector, and a NaN in it makes the
    response itself fail to serialize.
    """

    detail = [
        {"loc": list(error.get("loc", ())), "msg": error.get("msg", ""), "type": error.get("type", "")}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": detail})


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

app.include_router(
    users.router,
    prefix=settings.api_prefix,
    tags=["Template lifecycle"],
)
