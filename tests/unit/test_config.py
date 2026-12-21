import pytest

from core.config import REGISTRY, ConfigError, require, validate


def test_missing_variable_fails_fast_naming_it(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ConfigError) as e:
        require("DATABASE_URL")
    assert "DATABASE_URL" in str(e.value) and "Get it from" in str(e.value)


def test_validate_lists_every_missing_variable(monkeypatch):
    for r in REGISTRY:
        monkeypatch.delenv(r.name, raising=False)
    with pytest.raises(ConfigError) as e:
        validate(("core", "llm"))
    for n in ("DATABASE_URL", "LLM_API_KEY", "LLM_MODEL", "LLM_PROVIDER"):
        assert n in str(e.value)
