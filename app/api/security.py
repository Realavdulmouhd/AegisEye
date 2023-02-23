from __future__ import annotations

import hashlib
import hmac

from fastapi import Header, HTTPException, status

from app.core.config import get_settings


def require_operator(
    x_operator_key: str | None = Header(default=None, alias="X-Operator-Key"),
) -> None:
    """
    Allows a request only when it carries the configured operator key.

    The server stores only the SHA-256 digest of the key and compares digests
    in constant time. With no digest configured, operator endpoints are off
    entirely rather than open.
    """

    expected = get_settings().operator_api_key_sha256

    if expected is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Operator authentication is not configured.",
        )

    supplied = hashlib.sha256((x_operator_key or "").encode("utf-8")).hexdigest()

    if x_operator_key is None or not hmac.compare_digest(supplied, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid operator key is required.",
            headers={"WWW-Authenticate": "X-Operator-Key"},
        )
