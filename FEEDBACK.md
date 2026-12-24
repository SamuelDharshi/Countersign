# FEEDBACK: technology pain points we hit, and the fixes we built

> **For judges, in 30 seconds.** While building Countersign we hit a real design problem in a core dependency: **the LangGraph Postgres checkpointer creates its own database schema at runtime, in a way no migration tool can see or own.** In our project that produced a migration that would have *dropped every saved checkpoint*, and broke every fresh deployment. We fixed it in our repo (Alembic now owns the schema, a contract test guards it, the app only verifies), and we describe the upstream change that would remove the problem for everyone.
> We also report a second, smaller finding about the Adaption Labs "Invent a Dataset" integration, and the guard we added on our side. **We mark clearly what we tested and what we did not.**

| | Finding 1: LangGraph Postgres checkpointer | Finding 2: Adaption Labs "Invent a Dataset" |
|---|---|---|
| Kind | Architectural: schema ownership | Integration contract and design fit |
| Evidence level | **First-hand, reproduced, fixed, tested** | **First-hand for the documentation gap; the design-fit point is our inference. We never called the service.** |
| Fix in this repo | Yes: migration `0006`, verify-only startup, contract test | Yes (partial): label-contract verifier for any generator |
| Upstream change we propose | Yes (section 1.6) | Yes (section 2.4) |

**Scope note.** The PRD names one sponsor technology explicitly: Adaption Labs ("Invent a Dataset", PRD open questions). It names **LangGraph** as the suggested orchestration layer. We could not confirm from the PRD whether LangGraph is an official sponsor, so Finding 1 should be read as feedback on a core dependency of the suggested stack.

---

## Contents
1. [Finding 1: who owns the checkpoint schema?](#1-finding-1-who-owns-the-checkpoint-schema)
2. [Finding 2: seedless dataset generation vs label-preserving expansion](#2-finding-2-seedless-dataset-generation-vs-label-preserving-expansion)
3. [Summary](#3-summary)
4. [How to verify everything yourself](#4-how-to-verify-everything-yourself)
5. [Honest limits](#5-honest-limits)
6. [Sources](#6-sources)

---

## 1. Finding 1: who owns the checkpoint schema?

### 1.1 Context
Countersign runs a month-end close as a LangGraph graph (`ingest -> reconcile -> accruals -> variance -> audit -> gate -> report`). The coordinator uses `langgraph-checkpoint-postgres` (`PostgresSaver`) so that a crashed close can **resume from its last checkpoint** instead of starting over. That feature matters to us: it is what makes "agent crashed mid-close" a non-event.

The rest of our database (ledger, proposals, users, trace store) is managed with **Alembic**, the standard SQLAlchemy migration tool, so that a new environment is built by `alembic upgrade head` alone.

### 1.2 The problem, as it happened
`PostgresSaver` does not ship a schema you can import. Its `setup()` method **creates the tables at runtime**, from an internal list of SQL statements, and records progress in a private table called `checkpoint_migrations`. The library's own documentation says `setup()` *"MUST be called directly by the user the first time the checkpointer is used."*

So our database had two schema owners that did not know about each other:

```
   BEFORE                                         what each side believes
   ------------------------------------------------------------------------------
   Alembic  --- owns: companies, ledger,   --->   "any table not in my models
                proposals, users ...                should not exist"
   PostgresSaver.setup()  --- owns:        --->   "I create and version my own
                checkpoints, checkpoint_blobs,       tables, tracked privately
                checkpoint_writes,                   in checkpoint_migrations"
                checkpoint_migrations
```

When we ran `alembic revision --autogenerate` for our own new tables (users, then feed snapshots), Alembic saw four tables in the database that were not in our models and generated **`DROP TABLE checkpoints`, `DROP TABLE checkpoint_blobs`, `DROP TABLE checkpoint_writes`, `DROP TABLE checkpoint_migrations`** (plus their indexes) inside the *same* revisions. Those landed in our migrations `0003` and `0004`.

Two things went wrong:

1. **On a fresh database those revisions failed** (`index "checkpoint_writes_thread_id_idx" does not exist`), because the tables had never been created: `alembic upgrade head` alone cannot create the checkpoint schema. It only exists after the app has started once. We found this only when we first migrated a *clean* database, which is why our Docker/deploy path had silently been broken until then.
2. **On an existing database the same revisions would have succeeded**, silently deleting every saved checkpoint, which is exactly the data the resume feature exists to protect.

### 1.3 The real pain point
The symptom is a bad migration. **The cause is that the schema has no single, inspectable owner.** Specifically:

* **DDL is imperative and hidden.** The tables exist only as strings inside a method (`BasePostgresSaver.MIGRATIONS`, ten statements in version 3.3.0). There is no declarative schema (no SQLAlchemy metadata, no `.sql` files, no CLI that prints the DDL) that a host application's migration tool can import, diff, or version.
* **Versioning is private.** The library tracks applied statements in its own `checkpoint_migrations` table. If you copy the SQL into your migration framework, you must also keep that table in sync, or a later `setup()` may re-run statements. (This caveat appears in a community forum thread, not in the reference docs.)
* **Runtime DDL needs elevated rights at application start.** `setup()` runs `CREATE TABLE`, `ALTER TABLE` and `CREATE INDEX CONCURRENTLY` from the application's own database user. Many production setups deliberately deny that to the app role.
* **`CREATE INDEX CONCURRENTLY` cannot run inside a transaction**, which is how most migration tools run revisions. Anyone copying the statements by hand hits this next.
* **It is a recurring complaint, not just ours.** Forum threads ask for [service-owned migrations in Node.js](https://forum.langchain.com/t/production-use-of-postgressaver-service-owned-migrations-and-checkpoint-retention-in-node-js/4481) and for a [Django-managed PostgresSaver](https://forum.langchain.com/t/potential-enhancement-django-managed-postgressaver/3810), where the workaround was calling `setup()` inside a migration step.

### 1.4 Why it matters
* It turns **"add a table to your own app"** into a data-loss risk, silently, through a tool people trust.
* It makes **"build a new environment from scratch"** (CI, a judge's laptop, a first deploy) fail or behave differently from long-lived environments.
* It pushes **schema changes into application startup**, which is the wrong place for them in any system that cares about least-privilege and reproducibility.

### 1.5 What could have been done (upstream, in increasing effort)
1. **Document it.** One paragraph: "If you use Alembic/Flyway/Django migrations, exclude `checkpoint*` from autogenerate and apply the SQL yourself." Cheapest, still valuable.
2. **Make the DDL a public, stable artefact.** Promote `MIGRATIONS` to a documented API, or ship the statements as versioned `.sql` files in the package.
3. **Provide the tooling.** A command such as `python -m langgraph.checkpoint.postgres print-sql --from-version N` and a ready-made Alembic `include_object` filter.
4. **Separate "create" from "verify".** Keep `setup()` for quick starts, but add a `verify()` that checks the schema version and raises with the fix, so production can run with a DDL-free application role.
5. **Let the host name the schema and prefix** (`schema="langgraph"`, `table_prefix="lg_"`), so a migration tool can treat the whole schema as foreign and ignore it with one rule.

### 1.6 Near-perfect solution (what we would propose upstream)

```
   AFTER (target design)
   ------------------------------------------------------------------------------
   langgraph-checkpoint-postgres ships:   migrations/0000.sql ... 0009.sql   (immutable, versioned)
                                          PostgresSaver.migrations() -> [(version, sql, needs_autocommit)]
                                          PostgresSaver.verify()     -> raises "schema is vN, need vM"
                                          alembic_include_object     -> one-line filter for hosts
   Host app (Alembic):   revision N applies the shipped SQL, records versions in checkpoint_migrations
   App startup:          verify() only. No DDL. Least-privilege database role.
   Library upgrade:      a new .sql file appears -> host adds one revision (a test tells them)
```

The properties that make it "near perfect": **one owner** (the host's migration tool), **immutable** history (statements never change after release), **no privileged work at app start**, **a loud, early, actionable error** when the schema is behind, and **no private bookkeeping** the host has to guess at.

### 1.7 What we built in this repository (tested)
We cannot change upstream, so we implemented the target design on our side, with the library's own SQL and its own version table:

| Piece | File | What it does |
|---|---|---|
| Alembic owns the schema | [`migrations/versions/0006_langgraph_checkpoint_schema.py`](migrations/versions/0006_langgraph_checkpoint_schema.py) | Applies a **frozen copy** of the library's ten statements, runs `CREATE INDEX CONCURRENTLY` inside `autocommit_block`, records each version in `checkpoint_migrations` so `setup()` finds nothing to do. Downgrade is deliberately a no-op (dropping would destroy checkpoints). |
| Autogenerate can no longer drop them | [`core/db/alembic_filters.py`](core/db/alembic_filters.py), used by [`migrations/env.py`](migrations/env.py) | Excludes `checkpoint*` tables and indexes from autogenerate. |
| Earlier bad revisions repaired | `0003`, `0004` | The `DROP TABLE checkpoint*` operations were removed (see git history: `git log -S"checkpoint_writes_thread_id_idx" -- migrations`). |
| App verifies, never creates | [`core/db/checkpoint_schema.py`](core/db/checkpoint_schema.py), called from [`core/agents/coordinator.py`](core/agents/coordinator.py) | Replaces `cp.setup()` with `require_current()`, which fails fast with `Run: alembic upgrade head`. |
| Upgrade safety net | [`tests/unit/test_checkpoint_contract.py`](tests/unit/test_checkpoint_contract.py) | **Fails the build if the installed library ships any statement our frozen list does not contain**, and says to add a *new* revision (never edit `0006`). |
| End-to-end proof | [`tests/integration/test_checkpoint_owned_by_alembic.py`](tests/integration/test_checkpoint_owned_by_alembic.py) | On a brand-new real Postgres database: `alembic upgrade head` alone creates the schema; the library's `setup()` then changes nothing; autogenerate proposes **no** table or index removal; and an unmigrated database fails fast with the fix. |

Why frozen SQL instead of calling the library's list from the migration? **A migration must never change because a dependency was upgraded.** The contract test is what keeps "frozen" from turning into "stale".

### 1.8 Trade-offs and what this does *not* solve
* We **duplicate** ten SQL statements that upstream owns. The contract test makes drift loud, but the duplication is real; only the upstream change in 1.6 removes it.
* We tested the **synchronous** `PostgresSaver` on PostgreSQL. The async saver uses the same list, but we did not test it.
* We did not contact the maintainers or open an upstream issue. This document is the write-up we would attach to one.

---

## 2. Finding 2: seedless dataset generation vs label-preserving expansion

> **Evidence level: lower.** We never made a call to the service. Everything below is either something we experienced while trying to integrate, or a design observation that follows from our use case. Please weigh it accordingly.

### 2.1 Context
Countersign's learning loop (PRD FR-11) turns each human decision into extra **labelled** training cases, trains a small fraud detector, and admits it only if a deterministic check on a sealed held-out set passes. The PRD's open question was whether Adaption Labs' "Invent a Dataset" could generate those cases.

### 2.2 What we hit
* **We could not establish the API contract.** Third-party write-ups describe a hosted call that takes a text description, a domain, a target size and an output type, and returns a dataset id; one calls it `datasets.invent`. Public API listings (for example on apis.io) show create / status / evaluate / run / download paths, but we could **not confirm** whether "invent" is a REST path or an SDK convenience method, and we could not reach the official documentation from our environment. Without a verifiable contract we could not honestly claim an integration, so ours is a **pluggable HTTP contract** (`SYNTH_SERVICE_URL`) that has **never been exercised against the real service**. The default is our own deterministic generator.
* **A design-fit gap (our inference).** "Invent a Dataset" is described as generating from **zero seed data**, from an instruction alone. Our use case is the opposite: *expand a specific, human-labelled incident* into variants whose **label is guaranteed to be preserved** (a fraud case must stay a fraud case; its matched benign twin must stay benign). Seedless generation optimises for diversity; our loop needs **provenance and label fidelity**, because one mislabelled synthetic case can cause the detector to be admitted or rejected for the wrong reason.

### 2.3 The real pain point
For any pipeline where synthetic data feeds a **safety decision**, the generator is part of the trusted computing base, but today it is a black box that returns rows. There is no standard way to ask the generator "which real record did this come from, and what did you change?", and no standard way for the consumer to check the answer.

### 2.4 What could have been done, and the near-perfect solution
Proposal for the provider (not something we could test):
1. **A seeded mode**: accept real records plus an instruction, and return variants.
2. **Provenance fields on every row**: `parent_id`, `transformation`, `label_preserved` (bool), `seed`.
3. **A published, versioned request/response schema** with an official example, and one canonical name for the operation across REST and SDK.
4. **A consumer-side validation hook** or schema so the receiver can reject a batch deterministically.

### 2.5 What we built in this repository (tested)
Regardless of which generator is plugged in, we should not trust its output blindly. We added a **deterministic contract check** that runs on every batch from an external generator:

* [`core/learning/synth.py`](core/learning/synth.py) `verify_expansion()`: every produced case must reference a real input record (`meta.synthetic_of`), must keep that record's stream (and family, except for the matched benign negative a fraud parent may spawn), and must not flip a label. A violating batch is **refused whole** (`ExpansionRejected`), never patched.
* `HttpExpander` now calls it before returning anything.
* [`tests/unit/test_synth_contract.py`](tests/unit/test_synth_contract.py) checks it on the project's own attack cases: our local generator passes; a flipped label, an orphan case and a fraud variant from a legit parent are all refused.

**Limit:** this guards the *structure and labels* of synthetic data, not its realism or diversity. It cannot tell us whether Adaption's generator would be good for our task. That remains untested.

---

## 3. Summary

| | Problem | Real pain point | Ideal fix (upstream) | Our fix (built and tested) |
|---|---|---|---|---|
| **LangGraph Postgres checkpointer** | Autogenerated migrations dropped the checkpoint tables and broke fresh databases | Schema is created imperatively at runtime with private versioning, so no migration tool can own it | Ship versioned SQL + `verify()` + a host filter; let the host own the DDL | Alembic revision `0006` with frozen SQL, `include_object` filter, verify-only startup, contract test, real-DB test |
| **Adaption "Invent a Dataset"** | Could not confirm the API contract; seedless generation does not fit label-preserving expansion | A black-box generator sits inside a safety-critical training loop with no provenance | Seeded mode, per-row provenance, one published schema | A deterministic label-contract verifier that refuses bad batches |

**Takeaway.** Both findings are the same lesson: *when a dependency's behaviour touches data you cannot afford to lose or to get wrong, make ownership and contracts explicit, and make the build fail loudly when they drift.* That is also the design principle of Countersign itself.

---

## 4. How to verify everything yourself

```bash
# Finding 1: the bug, then the fix, in git history
git log --oneline -S"checkpoint_writes_thread_id_idx" -- migrations       # shows where the drops were removed
python -m pytest tests/unit/test_checkpoint_contract.py                    # pure logic, no database

# Finding 1: end to end on a brand-new real Postgres (database name must end in _test)
export DATABASE_URL=postgresql+psycopg://USER:PASS@HOST:5432/countersign_test
python -m pytest -m integration tests/integration/test_checkpoint_owned_by_alembic.py

# Reproduce the original failure (on the commit before the fix) on an empty database:
#   alembic upgrade head   ->  fails at 0003 with: index "checkpoint_writes_thread_id_idx" does not exist

# Finding 2
python -m pytest tests/unit/test_synth_contract.py
```

---

## 5. Honest limits
* We found Finding 1 **by being bitten by it**, then confirmed against the installed library (`langgraph-checkpoint-postgres 3.3.0`) and public docs and forum threads. We did not test other versions.
* The upstream proposals are proposals. We have not discussed them with maintainers and cannot promise they fit the library's constraints.
* Finding 2's first half is a **documentation and contract gap we ran into**; the second half is **our reasoning**, not a tested claim about the product. We would be glad to be corrected by the team that built it.
* No performance or quality numbers are claimed anywhere in this document.

---

## 6. Sources
* LangGraph `PostgresSaver.setup()` reference: https://reference.langchain.com/python/langgraph.checkpoint.postgres/PostgresSaver/setup
* Forum: service-owned migrations and retention: https://forum.langchain.com/t/production-use-of-postgressaver-service-owned-migrations-and-checkpoint-retention-in-node-js/4481
* Forum: Django-managed PostgresSaver: https://forum.langchain.com/t/potential-enhancement-django-managed-postgressaver/3810
* Adaption Datasets API listing: https://apis.io/apis/adaption/adaption-datasets-api/
* Third-party descriptions of "Invent a Dataset" (unverified against official docs): https://explainx.ai/blog/adaption-invent-api-synthetic-training-data-zero-seed-2026 and https://runtimewire.com/article/adaption-invent-a-dataset-custom-model-training
