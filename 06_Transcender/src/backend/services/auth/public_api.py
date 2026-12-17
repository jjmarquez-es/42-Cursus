"""Validate the public API key and enforce a shared in-memory request limit."""

import hmac
import math
import time
from collections import deque
from threading import Lock
from typing import Annotated

from fastapi import HTTPException, Security, status, Depends
from fastapi.security import APIKeyHeader

from services.core.config import settings


public_api_key_header = APIKeyHeader(
    name        = "X-API-Key",
    scheme_name = "PublicAPIKey",
    description = "Integration API key. A valid user JWT is also required.",
    auto_error  = False,
)


class PublicAPI:
    """Protect public routes using one API key and a shared sliding window."""

    _requests: deque[float] = deque()
    # jointly protects the verification and recording of requests.
    _lock = Lock()

    @staticmethod
    def require_access(api_key: Annotated[str | None, Security(public_api_key_header)]) -> None:
        """Validate the API key before consuming the shared request quota."""

        PublicAPI._validate_api_key(api_key)
        PublicAPI._check_rate_limit()

    @staticmethod
    def _validate_api_key(api_key: str | None) -> None:
        """Compare the supplied API key with the required Vault-backed key."""

        if not api_key:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing API key.",
                headers={"WWW-Authenticate": "APIKey"})

        expected_key = settings.PUBLIC_API_KEY

        # Compare bytes so the operation also supports non-ASCII input.
        if not hmac.compare_digest(api_key.encode("utf-8"), expected_key.encode("utf-8")):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing API key.",
                headers={"WWW-Authenticate": "APIKey"})

    @staticmethod
    def _check_rate_limit() -> None:
        """Atomically check and update the process-local sliding window."""

        max_requests    = settings.PUBLIC_API_RATE_LIMIT_REQUESTS
        window_seconds  = settings.PUBLIC_API_RATE_LIMIT_SECONDS

        # Keep expiration, quota checking, and registration atomic.
        with PublicAPI._lock:
            # elapsed time, independent of changes to the system date or time
            now = time.monotonic()

            while (PublicAPI._requests and PublicAPI._requests[0] <= now - window_seconds):
                PublicAPI._requests.popleft()

            if len(PublicAPI._requests) >= max_requests:
                retry_after = max(1, math.ceil(PublicAPI._requests[0] + window_seconds - now))
                raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Public API request limit exceeded.",
                    headers={"Retry-After": str(retry_after)})

            PublicAPI._requests.append(now)

# PUBLIC API -> Shared dependencies for public API router registration.
public_api_dependencies = [Depends(PublicAPI.require_access)]