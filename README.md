# Countersign

A multi-agent month-end close where **no journal entry or payment is executed unless a deterministic gate (no LLM) approves it**, and no instruction inside a
document, email or tool result can ever be auto-approved. Hackathon entry; the company in the demo is **synthetic**; payments are sandbox only.

* How it works: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · Run it: [docs/SETUP.md](docs/SETUP.md) · Edge cases: [docs/EDGE_CASES.md](docs/EDGE_CASES.md)
* What you must provide (keys, datasets, binaries) and the exact errors you will see without them: [docs/NEEDS.md](docs/NEEDS.md)
* Handoff report (env vars, accounts, deploy, gaps): [docs/HANDOFF.md](docs/HANDOFF.md) · Attribution: [docs/ATTRIBUTION.md](docs/ATTRIBUTION.md)
* Results: `make eval` writes `eval/reports/summary.md`; sealed corpus hashes are in [eval/SEALED.md](eval/SEALED.md). No metric is typed by hand anywhere.
