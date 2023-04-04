from __future__ import annotations

import hashlib
import hmac
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import Header, HTTPException, Request, status

from app.core.config import get_settings


class FailedAttemptLimiter:
    """
    Counts failed operator-key attempts per client inside a sliding window.

    State lives in process memory, so it resets on restart and is not shared
    between worker processes. Clients are keyed by the connecting address;
    behind a reverse proxy every request shares the proxy's address, so the
    limit then applies to all callers together.
    """

    def __init__(
        self,
        max_failures: int = 10,
        window_seconds: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._clock = clock
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, client: str) -> deque[float]:
        attempts = self._failures[client]
        cutoff = self._clock() - self.window_seconds
        while attempts and attempts[0] <= cutoff:
            attempts.popleft()
        return attempts

    def is_blocked(self, client: str) -> bool:
        with self._lock:
            return len(self._prune(client)) >= self.max_failures

    def record_failure(self, client: str) -> None:
        with self._lock:
            self._prune(client).append(self._clock())

    def reset(self, client: str) -> None:
        with self._lock:
            self._failures.pop(client, None)

    def clear(self) -> None:
        with self._lock:
            self._failures.clear()


operator_limiter = FailedAttemptLimiter()


def require_operator(
    request: Request,
    x_operator_key: str | None = Header(default=None, alias="X-Operator-Key"),
) -> None:
    """
    Allows a request only when it carries the configured operator key.

    The server stores only the SHA-256 digest of the key and compares digests
    in constant time. With no digest configured, operator endpoints are off
    entirely rather than open. Repeated wrong keys from one client are
    refused with 429 for a while, even if a later key is correct.
    """

    expected = get_settings().operator_api_key_sha256

    if expected is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Operator authentication is not configured.",
        )

    client = request.client.host if request.client else "unknown"

    if operator_limiter.is_blocked(client):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed operator key attempts. Try again later.",
            headers={"Retry-After": str(int(operator_limiter.window_seconds))},
        )

    supplied = hashlib.sha256((x_operator_key or "").encode("utf-8")).hexdigest()

    if x_operator_key is None or not hmac.compare_digest(supplied, expected):
        operator_limiter.record_failure(client)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid operator key is required.",
            headers={"WWW-Authenticate": "X-Operator-Key"},
        )

    operator_limiter.reset(client)
