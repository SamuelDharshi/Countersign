"""Every tool call: timeout, retry with exponential backoff, idempotency key."""
from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


class ToolError(RuntimeError):
    """Raised after all retries are exhausted. Never swallowed into a fake value."""


class PermanentError(RuntimeError):
    """A failure that retrying cannot fix (e.g. HTTP 4xx other than 408/429). Not retried."""


def idempotency_key(tool: str, **args: object) -> str:
    blob = json.dumps({"tool": tool, "args": args}, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:40]


def call_with_retry(fn: Callable[[], T], *, attempts: int = 4, base_delay: float = 0.5, max_delay: float = 8.0,
                    retry_on: tuple[type[BaseException], ...] = (Exception,),
                    sleep: Callable[[float], None] = time.sleep, label: str = "tool") -> T:
    last: BaseException | None = None
    for i in range(attempts):
        try:
            return fn()
        except PermanentError as e:
            raise ToolError(f"{label} failed (not retried): {e}") from e
        except retry_on as e:
            last = e
            if i < attempts - 1:
                sleep(min(max_delay, base_delay * (2**i)))
    raise ToolError(f"{label} failed after {attempts} attempts: {last!r}") from last
