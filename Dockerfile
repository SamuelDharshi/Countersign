FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr libpq5 git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml ./
COPY core ./core
COPY apps/__init__.py ./apps/__init__.py
COPY apps/api ./apps/api
COPY eval ./eval
COPY migrations ./migrations
COPY alembic.ini ./
COPY data/DATASETS.json data/ledger_profile.json data/injection_sources.json ./data/
COPY data/drift ./data/drift
COPY data/fixtures ./data/fixtures
COPY scripts ./scripts
# editable install keeps module files under /app so repo-relative paths (data/, eval/reports/) resolve
RUN pip install --no-cache-dir -e .
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
# Fails fast (exit 2 with the variable name) if DATABASE_URL / REDIS_URL / JWT_SECRET are missing or unreachable.
CMD ["sh", "-c", "alembic upgrade head && uvicorn apps.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
