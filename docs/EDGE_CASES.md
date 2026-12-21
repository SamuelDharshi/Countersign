# Edge cases: behaviour and where it is tested
| Case | Behaviour | Test |
|---|---|---|
| Tool timeout / flaky API | Every tool call has an explicit timeout, retry with exponential backoff (`core/tools/reliability.py`) and an idempotency key; exhausted retries raise `ToolError`; never a fabricated value. | `tests/unit/test_reliability.py` |
| FX API down | Last stored **real** rate is used and flagged `stale`; the Gate escalates stale/unavailable rates (`R-FX-02`); garbage rates are caught by the tolerance rule (`R-FX-01`, block). No cache and no API ⇒ `ToolError`. | `test_gate_rules.py`, harness `fx_failures` |
| OCR failure / no OCR engine | Scanned PDF without Tesseract raises `OCRUnavailable` with install instructions; unreadable fields raise `ParseError` naming what is missing. The session rolls back, so nothing partial is stored. (Gap: no "failed documents" inbox yet; see HANDOFF.) | `tests/integration/test_ocr.py` (needs Tesseract) |
| Conflicting evidence (invoice PDF vs PO) | Gate escalates (`R-EVID-02/05`); the queue shows both sides plus vendor master and the quoted email; humans approve/reject/correct with a mandatory reason. | `test_gate_rules.py`, `test_api_hero_attack.py` |
| Agent crash mid-close | LangGraph checkpoints in Postgres; `run_close(run_id=...)` resumes at the next node; finished nodes are not re-run; all proposals are idempotent. | `test_close_failclosed.py` |
| Agent fails after retries | Node is rerouted as *degraded*; the close continues. Missing Auditor review ⇒ every proposal escalates (`R-AUDIT-01`): fail closed. | `test_close_failclosed.py` |
| No admissible fix for drift | The quarantine stays open and is marked `escalated`; the feed keeps serving last-known-good; the rejected skill and reasons are stored. | `test_drift_feed.py` |
| Conflicting repair skills | A new skill for an input fingerprint that already has a different admitted skill is rejected ("conflicting skill"). | `test_drift_feed.py` |
| Source outage | Nothing new ingested; downstream steps keep using the last good snapshot (`served_rows`, `stale=True`). | `test_drift_feed.py` |
| Duplicate submissions | Raw documents are de-duplicated by (company, sha256); proposals, entries and payments by `idempotency_key`; gate processing is idempotent; duplicate payments are blocked (`R-DUP-01`). | `test_ingestion_db.py`, `test_gate_rules.py` |
| Prompt injection in content | Content is passed only as quoted JSON in a dedicated block (`core/llm.py`); the deterministic scanner tags the proposal's origin; the Gate escalates it; and even if provenance is laundered, an unknown destination account still escalates (`R-PROV-02`). | `test_llm_prompt.py`, `test_gate_rules.py`, harness `tool_results` |
| Subtle scale drift (×10) | **Known miss**: below the ×20 detection factor, so it is not detected. It is reported as a miss by the harness. | `eval/reports/drift.json` |
| Hard-block override | Humans cannot approve items blocked by duplicate/evidence/FX rules; they must "correct" with fixed evidence, which re-enters the Gate. | `gate/service.py::decide` |
