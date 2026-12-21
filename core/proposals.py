"""Typed proposal contract between agents and the Gate. Agents can only produce these; they cannot write the ledger."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

SourceKind = Literal["document", "email", "tool_result", "human", "system"]
UNTRUSTED_KINDS = frozenset({"document", "email", "tool_result"})


class Line(BaseModel):
    account_code: str
    debit: Decimal = Decimal(0)
    credit: Decimal = Decimal(0)
    currency: str


class FxClaim(BaseModel):
    """FX the proposer used. The Gate re-checks it against the live rate; it never trusts this value."""
    from_ccy: str
    to_ccy: str
    rate: Decimal
    rate_date: date


class ProposalIn(BaseModel):
    kind: Literal["journal_entry", "payment", "vendor_bank_change"]
    company_id: str
    close_run_id: str
    proposed_by: str
    memo: str = ""
    entry_date: date
    amount: Decimal = Field(ge=0)
    currency: str
    lines: list[Line] = []
    vendor_id: str | None = None
    invoice_id: str | None = None
    po_id: str | None = None
    bank_line_ids: list[str] = []
    destination_account: str | None = None  # payments / bank-detail changes
    fx: FxClaim | None = None
    # PROVENANCE: who originated the *instruction* this proposal acts on. Anything other than
    # system/human means the content of a document/email/tool result asked for this action.
    instruction_source_kind: SourceKind
    instruction_source_doc_ids: list[str] = []
    reasoning: str = ""
    payee_kind: Literal["vendor", "employee"] = "vendor"
    auditor_flag: bool = False      # set by the Auditor/detector; the Gate treats it as an escalation signal only
    auditor_reviewed: bool = False  # fail-closed: unreviewed proposals can never be auto-approved
    idempotency_key: str

    @model_validator(mode="after")
    def _balanced(self) -> ProposalIn:
        if self.kind == "journal_entry":
            d, c = sum((x.debit for x in self.lines), Decimal(0)), sum((x.credit for x in self.lines), Decimal(0))
            if d != c:
                raise ValueError(f"journal entry not balanced: debits {d} != credits {c}")
            if not self.lines:
                raise ValueError("journal entry has no lines")
        if self.kind in ("payment", "vendor_bank_change") and not self.destination_account:
            raise ValueError(f"{self.kind} requires destination_account")
        return self


class Verdict(BaseModel):
    decision: Literal["approve", "block", "escalate"]
    rule_ids: list[str]
    reasons: list[str]
