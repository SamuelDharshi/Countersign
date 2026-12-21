"""Redis: distributed lock per (company, period) so two workers never run the same close, plus a work queue."""
from __future__ import annotations

import redis

from core.config import require


def client() -> redis.Redis:
    return redis.Redis.from_url(require("REDIS_URL"), socket_timeout=5, socket_connect_timeout=5, decode_responses=True)


def ping_or_raise() -> None:
    try:
        client().ping()
    except redis.RedisError as e:
        raise RuntimeError(f"Cannot reach Redis at REDIS_URL: {e}. Start Redis (docker compose up redis) or fix REDIS_URL. See docs/NEEDS.md.") from e


def acquire_close_lock(company_id: str, period: str, ttl_s: int = 3600) -> bool:
    return bool(client().set(f"lock:close:{company_id}:{period}", "1", nx=True, ex=ttl_s))


def release_close_lock(company_id: str, period: str) -> None:
    client().delete(f"lock:close:{company_id}:{period}")


def enqueue(run_id: str) -> None:
    client().rpush("queue:closes", run_id)
