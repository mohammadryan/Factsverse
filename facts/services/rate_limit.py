"""Thread-safe sliding-window rate limiter for public refresh and interaction APIs."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

_lock = threading.Lock()
_buckets: dict[str, deque[float]] = defaultdict(deque)


def check_rate_limit(key: str, *, max_requests: int, window_seconds: int) -> tuple[bool, int]:
    """
    Check and record an API call for `key`.
    Returns (allowed: bool, retry_after_seconds: int).
    """
    now = time.monotonic()
    cutoff = now - window_seconds

    with _lock:
        bucket = _buckets[key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

        if len(bucket) >= max_requests:
            retry_after = max(1, int(bucket[0] + window_seconds - now) + 1)
            return False, retry_after

        bucket.append(now)
        return True, 0


def reset_rate_limits() -> None:
    """Clear rate limit buckets (primarily for unit tests)."""
    with _lock:
        _buckets.clear()
