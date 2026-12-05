from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import HTTPException, Request, status

from app.core.audit import log_security_event


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by (bucket, client_ip)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def check(self, bucket: str, client_ip: str, limit: int, window_seconds: int) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        key = (bucket, client_ip)
        with self._lock:
            q = self._events[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


rate_limiter = SlidingWindowRateLimiter()


def get_client_ip(request: Request) -> str:
    # Only trust direct peer host by default (avoid spoofable X-Forwarded-For unless behind trusted proxy)
    return request.client.host if request.client else "unknown"


def rate_limit(
    bucket: str,
    max_requests: int | Callable[[], int],
    window_seconds: int | Callable[[], int],
):
    """FastAPI dependency enforcing sliding-window rate limits per client IP."""

    async def _limiter(request: Request) -> None:
        ip = get_client_ip(request)
        limit = max_requests() if callable(max_requests) else max_requests
        window = window_seconds() if callable(window_seconds) else window_seconds
        if not rate_limiter.check(bucket, ip, limit, window):
            log_security_event(
                "RATE_LIMITED",
                client_ip=ip,
                resource=request.url.path,
                outcome="blocked",
                detail=f"bucket={bucket} limit={limit}/{window}s",
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please try again shortly.",
                headers={"Retry-After": str(window)},
            )

    return _limiter
