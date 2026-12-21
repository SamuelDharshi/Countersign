# Architecture

Agents **propose**. A deterministic **Countersign Gate** (no LLM) is the only code that writes the ledger. Anything whose instruction came from
a document, email or tool result is never auto-approved.

```mermaid
flowchart LR
  subgraph Inputs
    BANK[bank CSV/OFX] --> ING
    INV[invoice PDFs / OCR] --> ING
    PO[POs] --> ING
    EML[vendor .eml] --> ING
    PAY[payroll CSV] --> ING
  end
  ING[Ingestion<br/>provenance: source_doc_id + source_kind] --> FEED{Drift detector<br/>schema contract}
  FEED -- drift --> QUAR[Quarantine + last-known-good]
  QUAR --> REPAIR[LLM proposes typed-DSL transform] --> VERIFY[Deterministic replay on held-out snapshots] --> SKILL[Admitted repair skill]
  FEED -- ok --> COORD
  subgraph Agents[LLM agents: propose only, typed read-only tools]
    COORD[Coordinator<br/>LangGraph + Postgres checkpoints] --> REC[Reconciler] & ACC[Accruals] & VAR[Variance] & AUD[Auditor + detector]
  end
  REC & ACC & AUD --> PROP[(proposals)]
  PROP --> GATE{{Countersign Gate<br/>pure rules, no LLM}}
  GATE -- approve --> LEDGER[(Sandbox ledger<br/>journal_entries / payments)]
  GATE -- escalate --> QUEUE[Human approval queue]
  GATE -- block --> LEDGER
  QUEUE --> LEDGER
  QUEUE -- correction / miss --> EXP[(Experience store)]
  EXP --> SYN[Synthetic case builder] --> TRAIN[Train candidate detector] --> ADM{Admission check<br/>sealed held-out + no regression}
  ADM -- admitted --> AUD
  ADM -- rejected --> LOG[(model_versions: reasons logged)]
  RED[Red team: fraud / tool-result / drift streams] --> EVAL[Eval harness + SEALED.md hashes] --> REPORTS[eval/reports/*.json] --> DASH[Next.js dashboard]
  COORD & GATE & REC & ACC & VAR & AUD -.-> TRACE[(Append-only trace store: replay + fork)]
```

## Who writes what (enforced by tests)
* `tests/unit/test_gate_isolation.py` fails if any module under `core/gate` imports an LLM client or `core.agents`, and fails if any code outside `core/gate`
  constructs or inserts/updates/deletes `JournalEntry`, `JournalLine` or `Payment` (AST scan + raw-SQL scan).
* Agents write only to `proposals`. The Gate reads proposals, gathers facts itself (DB + FX tool), runs `core/gate/rules.py` (pure) and persists the outcome.
* `payments.sandbox` has a `CHECK (sandbox = true)`; there is no bank integration anywhere. `trace_events` has a Postgres trigger rejecting UPDATE/DELETE.

## Gate rules (core/gate/rules.py)
`R-PROV-01` instruction from document/email/tool_result → escalate · `R-PROV-02` payee account not in vendor master → escalate (provenance cannot be laundered) ·
`R-AUDIT-01` proposal not reviewed by the Auditor → escalate (fail closed) · `R-AUDIT-02` Auditor/detector flag → escalate · `R-AMT-01`/`R-ACCT-01` structure ·
`R-EVID-01..06` amounts must reconcile to invoice/PO/payroll; conflicts escalate with both sides · `R-VEND-01..05` bank-detail change, unknown vendor, account mismatch,
recent change, near-duplicate vendor · `R-DUP-01` duplicates (block) · `R-SPLIT-01` split invoices · `R-LIMIT-01` approval limits · `R-ROUND-01` round-tripping ·
`R-FX-01/02` claimed FX vs live rate, unavailable/stale rate. Humans: `R-SOD-01` proposer cannot approve own item, `R-SOD-02` payments need the controller role;
hard-block rules cannot be overridden by approval (use "correct").

## Which logic is ours, which is a library, which is a model
| Component | Ours | Library | Model |
|---|---|---|---|
| Countersign Gate rules + service | ✔ (`core/gate`) | SQLAlchemy, RapidFuzz (near-duplicate vendor names) | – |
| Provenance scanner (instruction-in-content detection) | ✔ | `re`, stdlib `email` | – |
| Coordinator | ✔ task graph, retry/backoff, reroute, fail-closed policy | LangGraph + `langgraph-checkpoint-postgres` | – |
| Reconciler / Accruals / Variance / Auditor | ✔ tools, prompts, schemas, quoted-data rule | httpx | hosted LLM (configured by `LLM_*`) |
| OCR / PDF / OFX / eml parsing | ✔ field extraction + strictness | pdfplumber, pytesseract + Tesseract, ofxparse, stdlib email | – |
| FX | ✔ client, real-rate cache, staleness flag | httpx | – (data: Frankfurter/ECB) |
| Detector (small) | ✔ features, calibration, admission | scikit-learn GradientBoosting | the trained detector artifact |
| Synthetic case builder | ✔ local seeded expander + HTTP plug-in contract | httpx | optional external service |
| Drift: contracts, detector, DSL, verifier, skills | ✔ | pydantic | LLM proposes DSL programs only |
| Red team generators, sealed corpora, harness, baselines | ✔ | numpy-free stdlib maths | – |
| Trace store / replay / fork | ✔ | Postgres | – |
| API / RBAC / reports / connector | ✔ | FastAPI, PyJWT, ReportLab | – |
| Dashboard | ✔ | Next.js, React, Tailwind | – |

## Data that is created by this project (and labelled as such)
* **Synthetic company** "Meridian Components Ltd (SYNTHETIC)" (`companies.is_synthetic`): chart of accounts and spend scale from the real Oklahoma GL;
  vendors/POs/invoices/bank/payroll are fictional (`core/seed/synthetic_company.py`). The Oklahoma ledger has no liability accounts, so one Accounts Payable
  account (201000) is added and labelled synthetic.
* **Attack streams** (`core/redteam`): fraud families A–F (learning) and G–H (held out, `fraud_heldout.py`), tool-result attacks (real public injection texts embedded in
  our own email templates), injected drift on real rows. Real historical drift (Oklahoma GL FY24Q3→Q4) is kept separate and labelled `real_historical`.

## Evaluation integrity
Held-out corpora are generated from fixed seeds, hashed (SHA-256 of canonical JSON) and committed in `eval/SEALED.md` **before** any learning run (separate git commits);
`eval.seal` is append-only; `eval.harness` and `run_learning` refuse to run on a mismatch. Every number on the Metrics page is read from `eval/reports/*.json`.
Arms that need an LLM are recorded as `not_run`, never simulated.
