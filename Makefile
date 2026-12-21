PY=.venv/Scripts/python
.PHONY: test lint integration seed db-local needs eval
test: ; $(PY) -m pytest -q
integration: ; $(PY) -m pytest -q -m integration
lint: ; $(PY) -m ruff check core apps tests scripts
db-local: ; $(PY) scripts/db_local.py
seed: ; $(PY) scripts/fetch_data.py && $(PY) -m alembic upgrade head && $(PY) -m core.seed.run
needs: ; $(PY) -m core.needs
eval: ; $(PY) -m eval.harness
