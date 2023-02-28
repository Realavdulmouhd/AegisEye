from __future__ import annotations

from pydantic import BaseModel, Field

from app.services.template_lifecycle import MAX_REASON_LENGTH


class LifecycleRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=MAX_REASON_LENGTH)


class LifecycleResponse(BaseModel):
    username: str
    status: str
    templates_affected: int
    modalities: list[str]
