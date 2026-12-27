"""Free, dependency-free, thread-safe in-memory sliding-window rate limiter.

Limitations:
    State lives inside the process memory, so this limiter is effective only when
    running a single server worker (matching DSARegistry's single-worker model).
    In a multi-worker deployment, replace with Redis or a reverse-proxy limit.
"""

from collections import deque
from math import ceil
from threading import Lock
from time import monotonic

from fastapi import Request, status

from app.core.exceptions import AppException


class RateLimitExceededError(AppException):
    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__(
            detail="Too many requests. Please wait before trying again.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            error_code="RATE_LIMIT_EXCEEDED",
            headers={"Retry-After": str(max(1, retry_after_seconds))},
        )


class SlidingWindowRateLimiter:
    """Thread-safe per-key sliding-window request limiter."""

    def __init__(self, max_requests: int, window_seconds: int) -> None:
        if max_requests < 1 or window_seconds < 1:
            raise ValueError("max_requests and window_seconds must be positive integers.")
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._lock = Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check(self, key: str) -> None:
        now = monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = deque()
                self._buckets[key] = bucket
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = ceil(self.window_seconds - (now - bucket[0]))
                raise RateLimitExceededError(retry_after_seconds=retry_after)
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


def client_ip_from_request(request: Request) -> str:
    """Return client IP (do not blindly trust X-Forwarded-For without a trusted proxy)."""
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


# Conservative defaults for local/academic deployment
login_rate_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=60)
register_rate_limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=60)


def reset_auth_rate_limiters() -> None:
    """Clear auth limiter windows (used by test fixtures)."""
    login_rate_limiter.reset()
    register_rate_limiter.reset()
