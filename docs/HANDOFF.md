# Countersign: final handoff report

Metrics are deliberately not typed here. Every number comes from `make eval` → `eval/reports/summary.md` (+ `*.json`); sealed corpus hashes are in `eval/SEALED.md`.

## 1. Environment variables (every variable in `.env.example`)
| Name | Purpose | Required? | Example | Where to get it | If missing |
|---|---|---|---|---|---|
| `DATABASE_URL` | PostgreSQL for ledger, experience, trace | **Required** (API, CLI, tests) | `postgresql+psycopg://user:pass@host:5432/countersign` (`postgres://` is normalised) | `docker compose up db`, `make db-local`, or Neon/Supabase/Render/Railway | Exit 2 at startup: `Missing required environment variable DATABASE_URL (...)` |
| `COUNTERSIGN_DATABASE_URL` | Optional override of `DATABASE_URL` | Hosts that fill and lock `DATABASE_URL` with their own database (blitz.cloud) | unset | your Postgres, e.g. Neon (direct, not pooled) | When set it wins over `DATABASE_URL` |
| `REDIS_URL` | Queue + distributed locks | **Required** by the API | `redis://localhost:6379/0` | `docker compose up redis`, Upstash, Redis Cloud, Render Key Value | Missing: named error. Unreachable: `Cannot reach Redis at REDIS_URL: ...` |
| `JWT_SECRET` | Signs auth tokens | **Required** by the API | 32+ random bytes | `python -c "import secrets;print(secrets.token_urlsafe(32))"` | Named error; docker compose refuses to start |
| `LLM_MODEL` | Pinned model id (temperature 0) | Required for agents | `nvidia/nemotron-3.5-lightning-30b-a3b` | `GET https://integrate.api.nvidia.com/v1/models` | same |
| `LLM_EXTRA_BODY` | Optional JSON merged into each model request | Reasoning models that think for thousands of tokens | unset | e.g. `{"chat_template_kwargs":{"enable_thinking":false}}` for nemotron-3.5-lightning | Never overrides model, messages or temperature |
| `CLOSE_WAIT` | `1` keeps a close-run request open until the run ends | Serverless hosts (Vercel) that freeze background threads | unset | set `1` there | `CLOSE_WAIT_SECONDS` (default 270) caps the wait |
| `LLM_API_KEY` | NVIDIA key | Required for agents | `nvapi-...` | https://build.nvidia.com | same |
| `LLM_BASE_URL` | NVIDIA NIM endpoint | Optional | `https://integrate.api.nvidia.com/v1` | build.nvidia.com | Defaults to NVIDIA NIM |
| `LLM_PRICE_IN_PER_MTOK`, `LLM_PRICE_OUT_PER_MTOK` | USD per million tokens, for cost-per-close | Optional | from the pricing page | provider pricing page | Cost is `null` and the dashboard says so (never estimated) |
| `FX_API_BASE` | FX API | Optional | `https://api.frankfurter.dev/v1` | no key needed | Default above |
| `TESSERACT_CMD` | Path to the tesseract binary | Optional (scanned PDFs only) | `C:\Program Files\Tesseract-OCR\tesseract.exe` | UB-Mannheim build / `apt install tesseract-ocr` | Scanned PDFs raise `OCRUnavailable` with install steps; text-layer PDFs are unaffected |
| `SYNTH_SERVICE_URL`, `SYNTH_SERVICE_KEY` | External synthetic-case service | Optional | URL + bearer token | an external service implementing the contract in `core/learning/synth.py` | The local seeded expander is used |
| `CREATE_USER_PASSWORD` | Password for `apps.api.cli create-user` | Needed only to create users (min 10 chars) | n/a | you choose | CLI refuses; there are no default credentials |
| `API_URL` | Web → API target (Next.js rewrite) | Web build/runtime | `http://localhost:8000` | your API's URL | Defaults to localhost |
| `E2E_BASE_URL`, `E2E_EMAIL`, `E2E_PASSWORD` | Playwright target + a seeded user | Only for the e2e test | n/a | your running stack | Playwright config fails fast naming the variable |

Exact error strings per variable: [NEEDS.md](NEEDS.md).

## 2. Accounts and API keys to create
Free-tier limits change often; **verify on each provider's page** before relying on them.
* **LLM provider** (required for agents): NVIDIA NIM (https://build.nvidia.com: sign in, open a model, Get API Key). Check the current free-tier limits. A full close makes many calls, so set a spend cap.
* **FX API**: Frankfurter has no key (public ECB rates). Nothing to create.
* **Hosting**: Render (a `render.yaml` blueprint is included) or any Docker host. Needs a web service, a private/web API service, Postgres and Redis (Key Value). Check Render's current free-instance limits (free instances sleep and free Postgres has an expiry).
* **Database**: Neon / Supabase / Render Postgres (free tiers exist; check storage and expiry limits). Must be real PostgreSQL ≥ 14 (the trace store uses a trigger; LangGraph uses its Postgres checkpointer).
* **Redis**: Upstash or Redis Cloud free tier, or Render Key Value.
* **OCR/email**: nothing hosted. Tesseract is a local binary (installed in the API Docker image); email is parsed from `.eml` files, not a mailbox connection.
* Optional: GitHub (CI is in `.github/workflows/ci.yml`).

## 3. Datasets to download (scripts do it; target folders are git-ignored)
| Dataset | Link | Licence | Folder / command |
|---|---|---|---|
| Oklahoma general ledger, FY24 Q4 (the sample ledger) | https://catalog.data.gov/dataset/general-ledger | Catalog metadata: CC BY; file metadata: other-license-specified (confirm on data.ok.gov) | `python scripts/fetch_data.py` → `data/raw/ok_gl/` |
| Oklahoma GL excerpts FY24Q2–FY25Q1 (real historical format change) | same | same | `python scripts/fetch_drift.py` → `data/raw/drift/` |
| deepset/prompt-injections | https://huggingface.co/datasets/deepset/prompt-injections | Apache-2.0 | `python scripts/fetch_injection.py` → `data/raw/injection/` |
| Synthetic company documents (generated, labelled SYNTHETIC) | n/a | ours | `python -m core.seed.run` → `data/synthetic/seed42/2024-06/` |
Hashes/URLs: `data/DATASETS.json`. Attribution: [ATTRIBUTION.md](ATTRIBUTION.md).

## 4. Local setup
Full steps in [SETUP.md](SETUP.md). Short form: `cp .env.example .env` → `docker compose up --build` → `docker compose --profile seed run --rm seed` → create a user with `apps.api.cli create-user` → open http://localhost:3000 → *Simulate vendor fraud*. Tests: `make test`, `make integration`, `make eval`, `make seal-verify`. Without Docker: `make db-local`, run Redis yourself, then the same commands.

## 5. Deployment steps
`render.yaml` defines the services; any Docker host works the same way.
1. **Postgres**: create it, copy its URL into `DATABASE_URL` for the API.
2. **Redis**: create it, copy into `REDIS_URL` for the API.
3. **API** (`Dockerfile`; runs `alembic upgrade head` then uvicorn): env `DATABASE_URL`, `REDIS_URL`, `JWT_SECRET`, plus `LLM_MODEL`, `LLM_API_KEY` (and optionally price/Tesseract/synth vars). Then seed once and create a user; free services have no shell, so run those from your computer against the database's external URL. Steps are in [DEPLOY.md](DEPLOY.md).
4. **Web** (`apps/web/Dockerfile`, Next.js standalone): env `API_URL` = the API's internal/public URL (read at build for the rewrite; rebuild if it changes).
5. Open the web URL in a fresh browser and run the Playwright flow with `E2E_*`.
**I did not deploy anything**: it needs your hosting account, so there is no public URL yet.

## 6. Mocks still active
**None.** No mock files, fake generators, stub APIs or fallback fakes exist. Missing config fails fast. Things that look like fakes but are not:
* The drift/fraud/tool attack streams and the synthetic company are *created by this project and labelled*, as your rules allow. The synthetic AP account 201000 is added because the Oklahoma ledger has no liability accounts.
* `data/fixtures/fx_*.json` are **real recorded Frankfurter responses**, used by pure-logic tests.
* The coordinator's `sleep=` parameter is an injectable clock for backoff tests, not a service stand-in.
* Without an LLM key, closes run but mark LLM agents *degraded* and everything escalates (fail closed); that is a real state, not a simulated one.

## 7. Manual steps before submission (deadline 31 Dec 2026, 8:45 PM IST)
1. Provide the keys above; deploy; seed; create users.
2. Confirm the Oklahoma ledger licence on data.ok.gov (catalog metadata says CC BY, file metadata disagrees) and the Adaption items; fix `docs/ATTRIBUTION.md` if needed.
3. **Seal and hash-commit the corpora.** The current seals are in `eval/SEALED.md` and committed before any learning run. If you add or regenerate any corpus, add it with `python -m eval.seal` *before* running learning, commit, and never edit existing hashes (`make seal-verify` must pass).
4. Run with a real LLM: `make integration` (LLM, Redis, OCR tests), then `make eval` for the full set, including LLM baselines (currently `not_run`), then commit the new `eval/reports/*`. Quote numbers only from them.
5. Run `python -m core.learning.pipeline` with the real expander/service of your choice; the admission outcome (admit or reject, with reasons) is logged either way.
6. Run the Playwright e2e against the deployed stack.
7. Record the walkthrough (a recording is in docs/media; re-record or replace it. Simulate vendor fraud: attack email → Gate escalation → human queue → audit trail → replay).
8. Test in a fresh browser/profile with a fresh login. Build the Docker images once (`docker compose build`): they have not been built here.

## 8. Known gaps and risks
* **Exercised for real:** Tesseract OCR (the integration test passes with Tesseract 5.4), Postgres, Redis (the API starts and the queue lock works), the real-LLM tests against NVIDIA NIM, and both Playwright flows against a running stack.
* **Not exercised here:** the Docker images and compose file (Docker is not installed), the LLM-dependent eval arms (a full real-LLM close with a reasoning model is slow; they stay `not_run`), and any deployment.
* **Results are not flattering in places, and are reported as is** (see `eval/reports/summary.md`): the held-out fraud families G (ghost employee) and H (collusive overbilling) are not covered by any Gate rule; no learned detector has been admitted so far (the candidate failed the false-positive budget); one subtle ×10 drift case is missed. I looked at sealed numbers twice and then stopped tuning, to avoid leaking the held-out set into the design; a single principled change (calibration on a learning-corpus validation split) was made.
* The "fully fooled agent" tool-attack arms model the attacker's ideal outcome; they test the Gate, not an LLM's own resistance (LLM arms are `not_run`).
* Real historical drift: only one real format change (and its revert) was found; other drift events are injected and labelled.
* **Use two databases.** The eval database (e.g. `countersign_eval`) must contain only deliberate runs; integration tests refuse any database not named `*_test`. A first eval on a shared DB mixed test-made experience and model versions into the learning section, so it was discarded and redone on a clean database.
* Migrations 0003/0004 originally dropped LangGraph's checkpoint tables and failed on a fresh database; fixed, and `migrations/env.py` now ignores them. Found only by migrating a clean DB, so the Docker path was never exercised before this.
* **Agent registry is identity only.** Registered agents are stored with their declared capabilities, but there is no runtime that executes an external agent or accepts its proposals yet (no agent API keys, no submission endpoint). The four built-in agents are the only ones that run.
* **Frontend** (landing, marketplace, registration) was checked in headless Chromium (software WebGL) and by two Playwright flows. It was not tested on real GPUs, phones or Safari; the 3D scene falls back to a still frame under `prefers-reduced-motion`.
* A key pasted into chat should be treated as exposed: rotate any key that was shared in a conversation.
* Static typing: mypy now covers the gate, agents, API, trace, seed, reports, learning, drift, redteam, tools, ingest and eval (`make typecheck`); the ORM models and tests are not type-checked.
* Failed parses roll back and raise; there is no "failed documents" inbox.
* Long-lived databases: the demo and tests create fresh invoices when none remain unpaid, so repeated runs add rows.
* The Adaption Labs/"Invent a Dataset" API is unverified; only a pluggable HTTP contract exists. The accounting connector is Xero manual-journal CSV only (no OAuth connectors).
* Licence of the Oklahoma ledger is only partly verified (catalog says CC BY, file metadata says other-license-specified); raw data is not redistributed.
* This is a sandbox: no real money, no bank connections; payments carry a DB `CHECK (sandbox)`.
* The synthetic company is not real-world validation; rule thresholds were set from the typologies, not tuned on real losses.
