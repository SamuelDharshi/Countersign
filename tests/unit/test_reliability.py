import pytest

from core.tools.reliability import ToolError, call_with_retry, idempotency_key


def test_retries_with_exponential_backoff_then_succeeds():
    calls, sleeps = [], []
    def fn():
        calls.append(1)
        if len(calls) < 3:
            raise OSError("boom")
        return "ok"
    assert call_with_retry(fn, sleep=sleeps.append, base_delay=1) == "ok"
    assert sleeps == [1, 2]


def test_raises_tool_error_after_exhaustion_never_returns_fake_value():
    with pytest.raises(ToolError):
        call_with_retry(lambda: (_ for _ in ()).throw(OSError("x")), attempts=2, sleep=lambda s: None)


def test_idempotency_key_is_stable_and_arg_sensitive():
    assert idempotency_key("pay", a=1, b=2) == idempotency_key("pay", b=2, a=1)
    assert idempotency_key("pay", a=1) != idempotency_key("pay", a=2)
