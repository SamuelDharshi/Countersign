PY=.venv/Scripts/python
.PHONY: test lint integration seed db-local needs eval
test: ; $(PY) -m pytest -q
# DATABASE_URL must point at a database whose name ends in _test (enforced), so tests never pollute the eval DB.
integration: ; $(PY) -m pytest -q -m integration
lint: ; $(PY) -m ruff check core apps tests scripts
db-local: ; $(PY) scripts/db_local.py
seed: ; $(PY) scripts/fetch_data.py && $(PY) -m alembic upgrade head && $(PY) -m core.seed.run
needs: ; $(PY) -m core.needs
eval: ; $(PY) -m eval.harness
typecheck: ; $(PY) -m mypy core/gate core/proposals.py core/drift core/learning core/redteam core/llm.py core/tools core/ingest core/agents core/trace core/seed core/audit.py core/reports.py core/db/checkpoint_schema.py core/db/session.py apps/api eval --ignore-missing-imports --check-untyped-defs
up: ; docker compose up --build
migrate: ; $(PY) -m alembic upgrade head
seal-verify: ; $(PY) -m eval.seal --verify
