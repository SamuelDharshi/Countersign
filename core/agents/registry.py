"""Agent registry: the four built-in agents (facts taken from core/agents/agents.py) and the rules for registering more.

Registration records an agent's identity and what it declares it will do. It never grants ledger access:
every agent, built-in or registered, can only submit proposals, and the Countersign Gate decides.
"""
from __future__ import annotations

PROPOSAL_KINDS = ("journal_entry", "payment", "vendor_bank_change")

# Read-only tools an agent may declare (core/tools/ledger_read.py, core/tools/fx.py).
TOOLS = (
    "accounts_by_type", "invoices_in_period", "bank_lines_in_period", "po_for_invoice", "vendor_for_invoice",
    "fuzzy_match_bank_to_invoice", "vendor_emails", "posted_lines_by_account", "existing_payments", "period_bounds", "fx_rate",
)

BUILTIN: list[dict] = [
    {"id": "reconciler", "name": "Reconciler", "kind": "reconciler",
     "summary": "Matches bank lines to invoices and proposes the payments and entries.",
     "proposes": ["journal_entry", "payment"],
     "tools": ["accounts_by_type", "bank_lines_in_period", "invoices_in_period", "fuzzy_match_bank_to_invoice", "po_for_invoice", "fx_rate"]},
    {"id": "accruals", "name": "Accruals", "kind": "accruals",
     "summary": "Accrues unpaid invoices at period end.",
     "proposes": ["journal_entry"],
     "tools": ["accounts_by_type", "period_bounds", "invoices_in_period", "po_for_invoice", "fx_rate"]},
    {"id": "variance", "name": "Variance", "kind": "variance",
     "summary": "Explains account movements against the prior period. Writes notes, proposes nothing.",
     "proposes": [],
     "tools": ["period_bounds", "posted_lines_by_account"]},
    {"id": "auditor", "name": "Auditor", "kind": "auditor",
     "summary": "Reads vendor emails and flags suspicious items. Its flag can only escalate, never approve.",
     "proposes": ["vendor_bank_change"],
     "tools": ["vendor_emails"]},
]
for _a in BUILTIN:
    _a.update(builtin=True, status="built-in", owner=None)
