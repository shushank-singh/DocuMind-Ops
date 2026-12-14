import time
from collections import defaultdict
from threading import Lock


class ResponseCache:
    """Bounded API cache keyed by session, exact question and generation settings."""

    def __init__(self, ttl_seconds: int = 300, capacity: int = 256):
        self.ttl_seconds = ttl_seconds
        self.capacity = capacity
        self._store: dict[tuple[str, str, float, int], tuple[float, dict]] = {}
        self._lock = Lock()

    def _expire(self):
        now = time.monotonic()
        while self._store:
            oldest = next(iter(self._store))
            if self._store[oldest][0] > now:
                break
            del self._store[oldest]

    def get(self, key: tuple[str, str, float, int]) -> dict | None:
        with self._lock:
            self._expire()
            entry = self._store.get(key)
            return entry[1] if entry else None

    def set(self, key: tuple[str, str, float, int], value: dict) -> None:
        with self._lock:
            self._expire()
            self._store.pop(key, None)
            self._store[key] = (time.monotonic() + self.ttl_seconds, value)
            if len(self._store) > self.capacity:
                del self._store[next(iter(self._store))]


class RateLimiter:
    """Sliding-window per-client rate limiter."""

    def __init__(self, max_requests: int = 20, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, list[float]] = defaultdict(list)

    def allow(self, client_id: str) -> bool:
        now = time.time()
        cutoff = now - self.window_seconds
        recent = [t for t in self._hits[client_id] if t > cutoff]
        if len(recent) >= self.max_requests:
            self._hits[client_id] = recent
            return False
        recent.append(now)
        self._hits[client_id] = recent
        return True


response_cache = ResponseCache()
rate_limiter = RateLimiter()
