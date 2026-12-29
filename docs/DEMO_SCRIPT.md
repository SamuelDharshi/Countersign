# Demo script (about 3 minutes)

Goal: show that an attack reaches the agents but never reaches the ledger, and that every step can be audited.

A recorded run of this script: [media/countersign-walkthrough.webm](media/countersign-walkthrough.webm), recorded by `apps/web/record-walkthrough.mjs` against the live deployment (see [DEPLOY.md](DEPLOY.md)). It covers sign-in, the close run, the vendor-fraud simulation, the human rejection, the audit trail, traces and metrics. It does not cover the learning step, a second round, or cost per close.

**Before you start:** API, web, Postgres and Redis are running, a user exists, and you are signed out. See [SETUP.md](SETUP.md).

| # | Do | Say | What the viewer should see |
|---|---|---|---|
| 1 | Open the landing page and scroll | "Agents propose. A gate with no AI in it countersigns." | The 3D gate: blocks pass, some are deflected |
| 2 | Open **Agent marketplace** | "Four agents. None can write the ledger." | Cards with *Proposes*, *Read-only tools* and the lock line |
| 3 | Sign in, open **Close run**, press **Simulate vendor fraud** | "A vendor emails new bank details. Assume the agent is fooled." | A payment proposal, and *Gate verdict: ESCALATE* |
| 4 | Open **Approval queue** | "The gate held it. Look at the rules that fired." | `R-PROV-01`, `R-PROV-02`, the quoted email beside the invoice, PO and vendor master |
| 5 | Type a reason, press **Reject** | "Reasons are required. Segregation of duties is enforced." | The item leaves the queue |
| 6 | Open **Journal & audit**, click the payment | "Every verdict is explainable." | Gate verdict, rule ids and the approval with the reason |
| 7 | Open **Traces**, pick the run, press **Fork from here** | "Replay and fork come from the log. No model is called." | A replayed timeline |
| 8 | Open **Metrics** | "Results come only from the eval harness." | Tables read from `eval/reports`, including the ones that are not flattering |
| 9 | Open **Register an agent** | "New agents declare what they may propose. They get no ledger access." | The 3-step form |

**If asked what happens when the LLM is down:** the Auditor does not review, `R-AUDIT-01` fires, and everything escalates. The system fails closed.

**Do not claim:** that registered agents run (they do not yet), or any number that is not in `eval/reports/summary.md`.
