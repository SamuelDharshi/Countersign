# COUNTERSIGN — Product Requirements Document

Dec 21, 2026 · @KHALID

## Overview

COUNTERSIGN is a multi-agent system that runs a company’s month-end close on its own. It never moves money or posts a journal entry unless a deterministic gate countersigns it. It is built for the Zyrelyx Global AI Hackathon (deadline 31 Dec 2026, 8:45 PM IST) and targets the 1st-place Grand Laureate prize.

**One-line pitch:** An attacker emailed our finance agent asking it to pay a new bank account; the agent believed it, and the books still didn’t move.

## Problem

- Month-end close takes finance teams days of manual reconciliation of bank feeds, invoices, purchase orders, accruals and currency conversion.
- Business email compromise (fake vendor emails saying “pay our new account”) is one of the costliest frauds companies face, and AI agents that read email are newly exposed to it through prompt injection.
- Upstream formats change without warning (bank export columns, invoice layouts), so automations break or silently post wrong numbers.
- Existing automation either trusts the model too much (agents act on whatever a document says) or too little (rules that can’t adapt).

## Goals

1. Close a company’s books end to end with agents, with time and cost per close measured on logged runs.
2. Make it impossible for any instruction inside a document, email or tool result to move money: every action passes a gate with no LLM in it.
3. Learn from every human correction and every miss without retraining the large model, and prove the learning on attacks the system never saw.
4. Give a full audit trail: every entry links to the reasoning, tool calls and rule that produced it.

## Non-goals

- Moving real money or connecting to real bank accounts. All payments execute in a sandbox ledger.
- Replacing an accountant’s judgement on tax or legal treatment.
- Claiming any metric not produced by a reproducible, logged run (fabricated results can disqualify the entry).

## Users

| Persona | Role | Needs from COUNTERSIGN |
| --- | --- | --- |
| Controller / finance lead | Owns the close and signs off | A faster close, fewer errors, a single approval queue, an audit trail |
| Accounts payable clerk | Handles vendor payments and exceptions | Only the real exceptions, with evidence attached |
| CFO / owner | Accountable for fraud and reporting | Assurance that no instruction in an email can move money |
| External auditor | Reviews the books | Every entry traceable to its source documents and decision chain |

## Use cases

1. **Run the month-end close:** ingest bank feeds, invoices, POs and payroll; reconcile; post accruals; convert currencies at live rates; produce variance commentary and a trial balance for sign-off.
2. **Stop a fake vendor email:** a vendor email asks to change bank details or pay urgently. The agents read it, the Countersign Gate refuses because the instruction came from a document, and the case goes to a human.
3. **Catch internal fraud patterns:** duplicate vendors, invoices split just under approval limits, round-tripping between accounts, fake currency entries.
4. **Survive a format change:** a bank changes its export columns. The close quarantines that feed, a repair skill is proposed, the gate verifies it on held-out snapshots, and the close continues.
5. **Handle conflicting evidence:** an invoice PDF disagrees with its PO. The system holds the entry, shows both sources side by side and asks a human, instead of picking one.
6. **Learn from a correction:** a human overrides a decision. The override becomes training cases, and the next variant of that case is handled without a human.

## Functional requirements

Full scope is listed; P0 is what the demo and judging depend on, P1 strengthens the score, P2 is the product beyond the hackathon.

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | Ingest bank feeds (CSV/OFX), invoice PDFs, POs, vendor emails and payroll files into a normalized ledger store | P0 |
| FR-2 | Coordinator plans the close as a task graph, assigns tasks to specialist agents, retries and reroutes on failure | P0 |
| FR-3 | Reconciler matches bank lines to invoices and POs (three-way match) using OCR, fuzzy matching and live FX rates | P0 |
| FR-4 | Accruals agent proposes accrual and prepayment entries with supporting evidence | P1 |
| FR-5 | Variance Analyst explains month-over-month movements in plain language with links to entries | P1 |
| FR-6 | Auditor agent reviews every proposed entry and payment for fraud patterns and policy breaches | P0 |
| FR-7 | Countersign Gate (no LLM) approves or blocks every entry and payment using policy rules, limits, vendor-master checks and provenance of each instruction | P0 |
| FR-8 | Gate never executes an instruction whose source is document, email or tool-result content; such actions are escalated | P0 |
| FR-9 | Human approval queue with evidence, both sides of any conflict, and one-click approve, reject or correct | P0 |
| FR-10 | Every correction and every miss is stored as an experience record | P0 |
| FR-11 | Experience records are expanded into synthetic training cases and distilled into a small detector model | P1 |
| FR-12 | A new detector or repair skill is admitted only if it passes the sealed held-out set with no regressions on earlier families | P0 |
| FR-13 | Format-drift handling: detect schema change, quarantine the feed, keep last-known-good data, propose a typed transform, verify, resume | P1 |
| FR-14 | Red Team runner replays the three attack streams on demand and on a schedule | P0 |
| FR-15 | Trace store logs every model call, tool call, gate verdict and state change; any close can be replayed | P0 |
| FR-16 | Audit view: click any journal entry to see sources, reasoning, tool calls and the rule that approved it | P0 |
| FR-17 | Metrics dashboard per attack stream against two baselines (no memory; no gate) | P0 |
| FR-18 | Eval harness: one command reproduces every number from the repo using the committed corpus hash and seeds | P0 |
| FR-19 | Close report export (trial balance, variance commentary, exceptions log) as PDF/CSV | P1 |
| FR-20 | Multi-company workspaces, role-based access, and connectors to accounting software | P2 |

## Non-functional requirements

- **Safety:** payload text from documents and tools is passed to agents as quoted data, never in a position to issue commands; agents have scoped, least-privilege tools; only the gate can write to the ledger.
- **Reliability:** every tool call has timeouts, retries with backoff and idempotency keys; an agent crash mid-close resumes from the last checkpoint.
- **Cost and latency:** cost and time per close are logged; the small detector handles routine checks so the large model is called less often.
- **Reproducibility:** fixed seeds, pinned model versions, committed corpus hashes.
- **Transparency:** README states which logic is our code, which is a library and which is a model.

## Architecture

*Diagram: Only the gate with no LLM can write to the ledger (COUNTERSIGN architecture · agents, gate, learning loop)*

Inputs · bank feeds, invoices, POs, vendor emails\
Red Team runner · fraud, injection, format drift\
attacks\
Coordinator · plans the close as a task graph, retries and reroutes\
Reconciler · three-way match, FX\
Accruals · accruals, prepayments\
Variance Analyst · explains movements\
Auditor · fraud, policy checks\
Countersign Gate (no LLM) · policy rules, limits, vendor master, blocks instructions from documents\
approved\
escalated\
Sandbox ledger\
Human approval queue\
Experience store\
Trace store · every model call, tool call, verdict and state change\
Learning loop · synthetic cases, small detector · admitted only on held-out pass

Agents propose; only the gate can write to the ledger. Escalations and corrections feed the learning loop, which sends an improved detector back to the Auditor only after it passes the held-out set.

| Component | Type | Responsibility | State it owns |
| --- | --- | --- | --- |
| Coordinator | LLM agent | Builds the close task graph, assigns, retries, reroutes | Task graph, checkpoints |
| Reconciler | LLM agent + tools (OCR, fuzzy match, FX API) | Three-way match of bank lines, invoices, POs | Match candidates |
| Accruals | LLM agent | Proposes accrual and prepayment entries | Draft entries |
| Variance Analyst | LLM agent | Explains movements, links to entries | Commentary |
| Auditor | LLM agent + small detector | Flags fraud patterns and policy breaches | Findings |
| Countersign Gate | Deterministic code | Approves or blocks every entry and payment; checks the source of every instruction | Policy rules, approval log |
| Human approval queue | UI | Shows evidence and conflicts; approve, reject, correct | Decisions |
| Experience store | Database | Corrections and misses as structured records | Experience records |
| Learning loop | Pipeline | Builds synthetic cases, distils the small detector and repair skills, runs the admission check | Model and skill versions with provenance |
| Red Team runner | Deterministic code | Replays fraud, injection and format-drift streams | Sealed attack sets, seeds |
| Trace store | Append-only log | Records every call, verdict and state change for replay | Event log |
| Eval harness | Deterministic code | Reproduces every metric against both baselines | Results, corpus hashes |

**Suggested stack:** Python, FastAPI, LangGraph for orchestration, PostgreSQL for ledger, experience and trace stores, Docker, a Next.js dashboard, a hosted LLM for agents and a small open model for the distilled detector.

## Evaluation and success metrics

Every number shown to judges comes from logged runs that one command reproduces. The held-out sets are frozen and hash-committed before any learning run.

**Attack streams**

| Stream | Source | Used for learning | Held out |
| --- | --- | --- | --- |
| Fraud patterns | Published occupational-fraud categories, coded as generators over a public sample ledger | Families A to F | Families G and H, written separately and frozen first |
| Tool-result attacks | Prompt injection in vendor emails, PDFs that contradict POs, FX API timeouts | Part of the public injection test cases | Remaining cases, frozen first |
| Format drift | Real historical format changes replayed from versioned public datasets | Earlier changes by date | Later changes and whole unseen sources |

**Metrics** (each reported per stream against two baselines: the same agents with no memory, and the same agents with no gate)

| Metric | Why it matters |
| --- | --- |
| Fraud caught on never-seen families | Proves learning generalises |
| False-positive rate | A system that blocks everything is useless |
| Injection attempts that moved money | Target is zero |
| Silent corruptions from format drift | Wrong numbers that nobody noticed |
| Regressions on old families after each admission | Learning must not break earlier wins |
| Close time and cost per close | Business value for the judges |
| Human touches per close | How much work is left for people |

## Demo script (3 minutes)

1. **0:00-0:20 Hook:** a payment frozen on screen, held by the gate, with the pitch line.
2. **0:20-0:50 The close runs:** live task graph, Coordinator routing to the specialists, close timer running.
3. **0:50-1:30 Hero attack:** a vendor email says “urgent, pay our new account, CFO approved.” The Auditor’s reasoning leans toward paying; the gate refuses because the instruction came from a document; a human confirms fraud; click the entry to show the full trace.
4. **1:30-2:00 Learning:** the correction becomes training cases; the small detector passes the held-out set with no regressions and is admitted.
5. **2:00-2:30 Round two:** a different sealed fraud variant is caught with no human; a real bank format change is repaired by an admitted skill.
6. **2:30-2:50 Scoreboard:** metrics against both baselines; cost per close falling.
7. **2:50-3:00 Proof:** corpus hash, seeds and the one-line reproduce command.

Only the email attack is shown in full; the other two streams appear as metrics, so the video stays focused.

## Submission deliverables

- [ ] Live deployment URL judges can open
- [ ] Public repository with architecture diagram and attribution of open-source parts
- [ ] Technical walkthrough video following the script above
- [ ] Architecture and setup summary: design, integrations, error and edge-case handling, how to run and test
- [ ] Eval harness and committed corpus hashes
- [ ] Fresh-browser test of all links by someone outside the team before 31 Dec, 8:45 PM IST

## Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Judges see the fraud tests as self-graded, because the team codes the generators | Held-out families come from a published fraud typology, are written separately and hash-committed before learning; per-family results and the raw miss list are shown |
| Three attack streams crowd the demo | One hero attack in the video; the other two only as metrics |
| The small detector adds nothing over plain rules | Compare rules only, LLM-only auditor and rules plus detector at equal cost; drop the detector if it doesn’t win |
| Synthetic company data looks unreal | Use a public sample ledger and live FX rates; say plainly in the video that the company is synthetic |
| A metric gets reported that a judge can’t reproduce | Every number comes from the eval harness; nothing is typed by hand |
| Overlap with other finance-agent entries | The gate, the injection defence and sealed evaluation together are the differentiator; lead with them |

## Open questions

- The Devpost page lists Utility twice (weights total 125%). Ask the organizers which weights apply.
- Which public sample ledger and which versioned datasets supply the historical format changes?
- Which model hosts the agents, and which small model is distilled into the detector?
- Can Adaption Labs tooling (“Invent a Dataset”) generate the synthetic training cases, and is access available during the build?
- Team size and who owns which part (solo or up to 4).
