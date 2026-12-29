"""Configuration with fail-fast validation.

There is no fallback to fake behaviour: if a required variable is missing the process exits with an
error that names the variable and where to get it. The same REGISTRY generates docs/NEEDS.md, so the
documented error text is exactly what you will see.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from functools import lru_cache


class ConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class Requirement:
    name: str
    purpose: str
    where: str
    scope: str  # 'core' = needed by every process; others are needed only by the named feature
    example: str = ""
    blocks_features: tuple[str, ...] = field(default_factory=tuple)
    blocks_tests: tuple[str, ...] = field(default_factory=tuple)

    def error(self) -> str:
        return (
            f"Missing required environment variable {self.name} ({self.purpose}). "
            f"Get it from: {self.where}. Set it in .env (see .env.example) and restart. See docs/NEEDS.md."
        )


REGISTRY: tuple[Requirement, ...] = (
    Requirement(
        "DATABASE_URL", "PostgreSQL connection string for ledger, experience and trace stores",
        "docker compose up db (local), or a hosted Postgres such as Neon / Supabase / Railway; "
        "locally without Docker run `make db-local`", "core",
        "postgresql+psycopg://user:pass@host:5432/countersign",
        ("everything: API, ingestion, gate, trace, learning", ), ("all tests marked integration",),
    ),
    Requirement(
        "REDIS_URL", "Redis for the task queue and distributed locks",
        "docker compose up redis (local), or Upstash / Redis Cloud free tier", "queue",
        "redis://localhost:6379/0", ("close-run queue and locks", "idempotency locks"),
        ("tests/integration/test_queue.py",),
    ),
    Requirement(
        "LLM_MODEL", "pinned model id used for every agent call",
        "GET https://integrate.api.nvidia.com/v1/models (catalog: https://build.nvidia.com/models)", "llm",
        "nvidia/nemotron-3.5-lightning-30b-a3b", ("all agents",), ("tests/integration/test_llm.py",),
    ),
    Requirement(
        "LLM_API_KEY", "NVIDIA API key for the LLM",
        "https://build.nvidia.com (sign in, open any model, Get API Key)", "llm",
        "nvapi-...", ("all agents",), ("tests/integration/test_llm.py", "eval baselines with LLM"),
    ),
    Requirement(
        "JWT_SECRET", "signing key for API auth tokens and roles",
        "generate: python -c \"import secrets;print(secrets.token_urlsafe(32))\"", "api",
        "random 32+ bytes", ("API auth, role-based access",), ("tests/integration/test_api_hero_attack.py",),
    ),
)

_BY_NAME = {r.name: r for r in REGISTRY}


def require(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if not val:
        raise ConfigError(_BY_NAME[name].error())
    return val


def validate(scopes: tuple[str, ...]) -> None:
    """Raise ConfigError listing every missing variable for the given scopes."""
    missing = [r.error() for r in REGISTRY if r.scope in scopes and not os.environ.get(r.name, "").strip()]
    if missing:
        raise ConfigError("\n".join(missing))


def validate_or_exit(scopes: tuple[str, ...]) -> None:
    try:
        validate(scopes)
    except ConfigError as e:
        print(f"CONFIG ERROR:\n{e}", file=sys.stderr)
        raise SystemExit(2) from e


def load_dotenv(path: str = ".env") -> None:
    """Minimal .env loader (does not override variables already set in the environment)."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = "" if raw.lstrip().startswith("#") else raw.split(" #", 1)[0].strip()
            if "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


@lru_cache
def fx_api_base() -> str:
    return os.environ.get("FX_API_BASE", "https://api.frankfurter.dev/v1").rstrip("/")


def database_url() -> str:
    """Hosts such as Render/Heroku hand out postgres:// or postgresql://; SQLAlchemy needs the psycopg (v3) driver name."""
    url = require("DATABASE_URL")
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def apply_database_override() -> None:
    """Some hosts fill and lock DATABASE_URL with their own database. COUNTERSIGN_DATABASE_URL, when set, wins over it."""
    override = os.environ.get("COUNTERSIGN_DATABASE_URL", "").strip()
    if override:
        os.environ["DATABASE_URL"] = override
    _report_database_host(bool(override))


def _report_database_host(overridden: bool) -> None:
    """One log line naming which variable supplied the database and its host (never the user, password or path)."""
    from urllib.parse import urlparse

    url = os.environ.get("DATABASE_URL", "").strip()
    host = urlparse(url).hostname if url else None
    print(f"config: database host={host or 'unset'} source={'COUNTERSIGN_DATABASE_URL' if overridden else 'DATABASE_URL'}",
          file=sys.stderr, flush=True)


load_dotenv()
apply_database_override()
