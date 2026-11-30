import time
from collections import defaultdict


class ResponseCache:
    """Simple in-memory TTL cache for repeated (mode, prompt) queries."""

    def __init__(self, ttl_seconds: int = 300):
        self.ttl_seconds = ttl_seconds
        self._store: dict[tuple[str, str], tuple[float, dict]] = {}

    def get(self, mode: str, prompt: str) -> dict | None:
        key = (mode, prompt.strip().lower())
        entry = self._store.get(key)
        if not entry:
            return None
        expires_at, value = entry
        if time.time() > expires_at:
            del self._store[key]
            return None
        return value

    def set(self, mode: str, prompt: str, value: dict) -> None:
        key = (mode, prompt.strip().lower())
        self._store[key] = (time.time() + self.ttl_seconds, value)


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
