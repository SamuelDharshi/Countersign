# Setup (target: under 10 minutes)

## Option A: Docker (recommended)
```bash
cp .env.example .env            # set JWT_SECRET (and LLM_* to enable the agents)
docker compose up --build       # db, redis, api (runs migrations), web
docker compose --profile seed run --rm seed     # downloads public datasets, seeds the SYNTHETIC company (needs internet for live FX)
CREATE_USER_PASSWORD='choose-a-long-password' docker compose exec api python -m apps.api.cli create-user --email you@example.com --name You --role controller
```
Open http://localhost:3000, sign in, press **Simulate vendor fraud** on the Close run page.

## Option B: local without Docker
```bash
python -m venv .venv && .venv/Scripts/pip install -e ".[dev]"      # Windows; use .venv/bin on Linux/macOS
python scripts/db_local.py &            # a REAL PostgreSQL 16 (bundled by `pgserver`); prints DATABASE_URL — put it in .env
# Redis is required by the API: run one locally (or point REDIS_URL at Upstash/Redis Cloud). Not needed for the tests/CLI below.
python scripts/fetch_data.py && python scripts/fetch_drift.py && python scripts/fetch_injection.py
python -m alembic upgrade head
python -m core.seed.run                  # synthetic company + generated documents, ingested through the real parsers
CREATE_USER_PASSWORD='choose-a-long-password' python -m apps.api.cli create-user --email you@example.com --name You --role controller
uvicorn apps.api.main:app --port 8000    # fails fast (exit 2) naming any missing variable
cd apps/web && npm ci && npm run dev     # http://localhost:3000  (API_URL defaults to http://localhost:8000)
```
Run a close from the CLI (needs `LLM_*`; without them Accruals/Auditor are rerouted as degraded and the Gate fails closed): `python -m core.agents.coordinator --period 2024-06`.

## Tests and evaluation
```bash
make test            # unit tests: pure logic on real recorded data (Gate rules, DSL, admission maths, eval maths, parsers)
make integration     # run with DATABASE_URL pointing at a separate database named *_test (enforced; migrate + seed it first). Real Postgres / FX API (+ Redis, Tesseract, LLM when configured; missing ones FAIL with the exact message in docs/NEEDS.md)
make typecheck lint  # mypy (deterministic packages) + ruff
make seal-verify     # refuses on any sealed-corpus hash mismatch
make eval            # reproduces every reported number into eval/reports/*.json and eval/reports/summary.md
cd apps/web && E2E_BASE_URL=... E2E_EMAIL=... E2E_PASSWORD=... npx playwright test    # one end-to-end UI flow against a running stack
```
Reproduce the learning loop: `python -m core.learning.pipeline` (verifies the seal, trains, applies the deterministic admission check, logs the decision).
Re-seal only when adding NEW corpora, before any learning run: `python -m eval.seal` (existing hashes cannot change).

## Pages
Public: `/` (landing, 3D scroll scene), `/agents` (agent marketplace), `/agents/register` (needs sign-in), `/login`.
Dashboard (needs sign-in): `/close`, `/queue`, `/journal`, `/attacks`, `/learning`, `/metrics`, `/traces`.
Registering an agent records its identity and declared read-only tools. It grants no ledger access; every agent only proposes and the Gate decides.

## LLM: NVIDIA NIM
The only supported LLM is NVIDIA NIM (OpenAI-compatible). `LLM_BASE_URL` defaults to `https://integrate.api.nvidia.com/v1`; set `LLM_MODEL=<a chat model id from GET /v1/models>`, `LLM_API_KEY=<key from build.nvidia.com>`.
Reasoning models are slow (tens of seconds per call), so a full close takes a long time. Never paste a key into chat or commit it; `.env` is git-ignored.

## Keeping Redis alive on Windows (WSL)
WSL shuts down when idle and takes Redis with it. Run `wsl -d Ubuntu-24.04 -u root -- redis-server --bind 127.0.0.1 --save "" --daemonize no` in a terminal you keep open.
