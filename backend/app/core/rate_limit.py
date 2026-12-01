"""Single-process demo limiter. Use a shared gateway/Redis limiter for multiple workers."""
import time
from collections import OrderedDict, deque
from threading import Lock

from fastapi import HTTPException, Request

from app.core.config import settings

_buckets = OrderedDict()
_lock = Lock()


def limit_auth(request: Request):
    # Ignore untrusted forwarded IP headers.
    key = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _lock:
        cutoff = now - settings.AUTH_RATE_WINDOW_SECONDS
        # Evict expired buckets in last-access order, keeping memory bounded.
        for old_key in list(_buckets):
            if _buckets[old_key][-1] > cutoff:
                break
            del _buckets[old_key]
        if key not in _buckets and len(_buckets) >= 10000:
            raise HTTPException(429, "Authentication is busy. Please retry later.", headers={"Retry-After": "60"})
        bucket = _buckets.setdefault(key, deque())
        _buckets.move_to_end(key)
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= settings.AUTH_RATE_LIMIT:
            raise HTTPException(429, "Too many authentication attempts.",
                                headers={"Retry-After": str(settings.AUTH_RATE_WINDOW_SECONDS)})
        bucket.append(now)
