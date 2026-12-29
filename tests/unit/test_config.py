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
    for n in ("DATABASE_URL", "LLM_API_KEY", "LLM_MODEL"):
        assert n in str(e.value)


def test_database_override_wins_over_host_managed_url(monkeypatch):
    from core.config import apply_database_override
    monkeypatch.setenv("DATABASE_URL", "postgresql://host-managed/db")
    monkeypatch.setenv("COUNTERSIGN_DATABASE_URL", "postgresql://own/db")
    apply_database_override()
    assert require("DATABASE_URL") == "postgresql://own/db"


def test_database_url_untouched_without_override(monkeypatch):
    from core.config import apply_database_override
    monkeypatch.setenv("DATABASE_URL", "postgresql://host-managed/db")
    monkeypatch.delenv("COUNTERSIGN_DATABASE_URL", raising=False)
    apply_database_override()
    assert require("DATABASE_URL") == "postgresql://host-managed/db"
