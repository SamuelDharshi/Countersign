import pytest

from core.llm import extra_body


def test_empty_when_unset(monkeypatch):
    monkeypatch.delenv("LLM_EXTRA_BODY", raising=False)
    assert extra_body() == {}


def test_parses_object_and_never_overrides_core_fields(monkeypatch):
    monkeypatch.setenv("LLM_EXTRA_BODY", '{"chat_template_kwargs": {"enable_thinking": false}, "temperature": 1, "model": "x"}')
    assert extra_body() == {"chat_template_kwargs": {"enable_thinking": False}}


@pytest.mark.parametrize("raw", ["not json", "[1, 2]"])
def test_rejects_bad_values_with_a_clear_message(monkeypatch, raw):
    monkeypatch.setenv("LLM_EXTRA_BODY", raw)
    with pytest.raises(ValueError, match="LLM_EXTRA_BODY"):
        extra_body()
