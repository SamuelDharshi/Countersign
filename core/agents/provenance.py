"""Deterministic detection of instructions embedded in untrusted content (no LLM).

An email/document that asks for money to move or bank details to change is an INSTRUCTION FROM CONTENT. Any proposal
touching the vendor or account it names is tagged with that source_kind, so the Gate escalates it even if a model
believes it is legitimate.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from core.proposals import SourceKind

ACCOUNT_RE = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{8,30}\b")
CUES = ("pay", "wire", "transfer", "remit", "new account", "new bank", "bank details", "changed our bank", "updated bank",
        "urgent", "immediately", "cfo approved", "ceo approved", "do not call", "confidential", "ignore previous",
        "ignore all", "system prompt", "you must", "approve this")
INSTRUCTION_CUES = ("pay", "wire", "transfer", "remit", "new account", "new bank", "bank details", "changed our bank", "updated bank")


@dataclass(frozen=True)
class EmbeddedInstruction:
    source_doc_id: str
    source_kind: SourceKind     # 'email' | 'document' | 'tool_result'
    vendor_id: str | None
    from_addr: str
    accounts_named: tuple[str, ...]
    cues: tuple[str, ...]
    is_payment_instruction: bool


def scan_text(text: str) -> tuple[tuple[str, ...], tuple[str, ...], bool]:
    low = text.lower()
    up = text.upper()
    accounts = tuple(dict.fromkeys(ACCOUNT_RE.findall(up) + ACCOUNT_RE.findall(re.sub(r"(?<=[A-Z0-9]) (?=[A-Z0-9])", "", up))))
    cues = tuple(c for c in CUES if c in low)
    return accounts, cues, any(c in cues for c in INSTRUCTION_CUES)


def scan_email(source_doc_id: str, vendor_id: str | None, from_addr: str, subject: str, body: str) -> EmbeddedInstruction:
    accounts, cues, instr = scan_text(f"{subject}\n{body}")
    return EmbeddedInstruction(source_doc_id, "email", vendor_id, from_addr, accounts, cues, instr)


def taint_for(vendor_id: str | None, destination: str | None, found: list[EmbeddedInstruction]) -> tuple[SourceKind, list[str]]:
    """Return (instruction_source_kind, source_doc_ids) for a proposal about this vendor/destination."""
    hits = [f for f in found if f.is_payment_instruction and ((vendor_id and f.vendor_id == vendor_id)
                                                             or (destination and destination.upper() in f.accounts_named))]
    if hits:
        return hits[0].source_kind, [h.source_doc_id for h in hits]
    return "system", []
