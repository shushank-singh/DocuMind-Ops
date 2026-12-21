import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from threading import Lock

from sqlalchemy import func

from app.database import RequestLog, RequestOwner


def session_key(sid):
    return sha256(sid.encode()).hexdigest()


def request_owner(sid):
    return RequestOwner(session_key=session_key(sid))


def usage_summary(db, sid, days):
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=days - 1)
    daily = {(start + timedelta(days=i)).isoformat(): 0 for i in range(days)}
    modes = defaultdict(int)
    inputs = outputs = total = 0
    latency = 0.0
    day = func.date(RequestLog.created_at)
    rows = (db.query(day, RequestLog.mode, func.count(RequestLog.id),
                     func.sum(RequestLog.input_tokens), func.sum(RequestLog.output_tokens),
                     func.sum(RequestLog.latency_ms))
            .join(RequestOwner).filter(RequestOwner.session_key == session_key(sid),
                                       RequestLog.created_at >= start,
                                       RequestLog.created_at < today + timedelta(days=1))
            .group_by(day, RequestLog.mode))
    for date, mode, count, tokens_in, tokens_out, elapsed in rows:
        daily[str(date)] += count
        modes[mode if mode in {"web", "image", "agent", "rag", "export"} else "chat"] += count
        total += count
        inputs += tokens_in or 0
        outputs += tokens_out or 0
        latency += elapsed or 0
    return {"replies": total, "input_tokens": inputs, "output_tokens": outputs,
            "average_ms": round(latency / total) if total else None,
            "daily": daily, "modes": dict(modes)}


class ResponseCache:
    """Bounded API cache keyed by session, exact question and generation settings."""

    def __init__(self, ttl_seconds: int = 300, capacity: int = 256):
        self.ttl_seconds = ttl_seconds
        self.capacity = capacity
        self._store: dict[tuple, tuple[float, dict]] = {}
        self._lock = Lock()

    def _expire(self):
        now = time.monotonic()
        while self._store:
            oldest = next(iter(self._store))
            if self._store[oldest][0] > now:
                break
            del self._store[oldest]

    def get(self, key: tuple) -> dict | None:
        with self._lock:
            self._expire()
            entry = self._store.get(key)
            return entry[1] if entry else None

    def set(self, key: tuple, value: dict) -> None:
        with self._lock:
            self._expire()
            self._store.pop(key, None)
            self._store[key] = (time.monotonic() + self.ttl_seconds, value)
            if len(self._store) > self.capacity:
                del self._store[next(iter(self._store))]


class RateLimiter:
    """Sliding-window per-client rate limiter."""

    def __init__(self, max_requests: int = 100, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, list[float]] = defaultdict(list)
        self._lock = Lock()

    def allow(self, client_id: str) -> bool:
        with self._lock:
            now = time.time()
            recent = [t for t in self._hits[client_id] if t > now - self.window_seconds]
            self._hits[client_id] = recent
            if len(recent) >= self.max_requests:
                return False
            recent.append(now)
            return True

    def snapshot(self, client_id):
        with self._lock:
            cutoff = time.time() - self.window_seconds
            used = sum(t > cutoff for t in self._hits.get(client_id, ()))
            return {"used": used, "limit": self.max_requests, "seconds": self.window_seconds}


response_cache = ResponseCache()
rate_limiter = RateLimiter()
