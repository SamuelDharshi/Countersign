"""REAL Redis (REDIS_URL). Distributed lock: only one close per (company, period) at a time."""
import secrets

import pytest

from core.config import require
from core.queue import acquire_close_lock, ping_or_raise, release_close_lock

pytestmark = pytest.mark.integration


def test_close_lock_is_exclusive_and_releasable():
    require("REDIS_URL")
    ping_or_raise()
    co = secrets.token_hex(4)
    assert acquire_close_lock(co, "2024-06") is True
    assert acquire_close_lock(co, "2024-06") is False   # a second worker must not start the same close
    release_close_lock(co, "2024-06")
    assert acquire_close_lock(co, "2024-06") is True
    release_close_lock(co, "2024-06")
