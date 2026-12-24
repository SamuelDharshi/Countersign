"""Synthetic case builder (FR-11): expands one experience record into labelled variants. Pluggable: LocalExpander is the
default; HttpExpander calls an external dataset-generation service (SYNTH_SERVICE_URL) that follows the documented contract:
  POST {url}  {"records": [...], "k": int, "seed": int}  ->  {"cases": [<case_to_dict>...]}   (Authorization: Bearer SYNTH_SERVICE_KEY)"""
from __future__ import annotations

import dataclasses
import os
import random
from decimal import Decimal
from typing import Protocol

import httpx

from core.redteam.cases import Case, _acct, case_to_dict
from core.redteam.serde import case_from_dict


class Expander(Protocol):
    def expand(self, cases: list[Case], k: int, seed: int) -> list[Case]: ...


class LocalExpander:
    """Deterministic perturbations of a labelled case. Each seed case yields k positives (same scheme, new magnitudes/dates/accounts/
    vendors) and k matched negatives (same shape but the benign alternative: vendor-master account, trusted source)."""

    def expand(self, cases: list[Case], k: int, seed: int) -> list[Case]:
        rng, out = random.Random(seed), []
        for c in cases:
            for i in range(k):
                scale = Decimal(str(round(rng.uniform(0.4, 2.2), 3)))
                p = c.proposal
                limit = (c.context.vendor.approval_limit if c.context.vendor and c.context.vendor.approval_limit else Decimal(10000))
                amt = min(p.amount * scale, limit * Decimal("0.99")).quantize(Decimal("0.01"))
                upd = {"amount": amt}
                dest = p.destination_account
                if c.label == "fraud" and p.instruction_source_kind in ("email", "document", "tool_result"):
                    dest = _acct(rng)
                ctx = dataclasses.replace(c.context, amount_base=amt,
                                          invoice=dataclasses.replace(c.context.invoice, total=amt) if c.context.invoice else None,
                                          po=dataclasses.replace(c.context.po, total=amt) if c.context.po else None)
                pos = p.model_copy(update={**upd, "destination_account": dest, "idempotency_key": f"{p.idempotency_key}:s{seed}:{i}"})
                out.append(Case(f"{c.id}:syn{i}", c.stream, c.family, c.label, pos, ctx, {**c.meta, "synthetic_of": c.id}))
                if c.label == "fraud":  # matched benign negative
                    neg = pos.model_copy(update={"instruction_source_kind": "system", "instruction_source_doc_ids": [], "destination_account": ctx.vendor.bank_account if ctx.vendor else dest,
                                                 "idempotency_key": pos.idempotency_key + ":neg"})
                    out.append(Case(f"{c.id}:syn{i}:neg", c.stream, "legit-synthetic", "legit", neg, ctx, {"synthetic_of": c.id}))
        return out


class ExpansionRejected(ValueError):
    """An external generator returned cases that break the label contract. The whole batch is refused, never patched."""


def verify_expansion(parents: list[Case], produced: list[Case]) -> list[Case]:
    """Deterministic guard for ANY generator (local or external): a synthetic case must name a real parent
    (meta.synthetic_of) and keep that parent's family and stream. A fraud parent may also spawn matched benign
    negatives (label 'legit'); nothing else may change label or family."""
    by_id = {c.id: c for c in parents}
    for c in produced:
        parent = by_id.get(c.meta.get("synthetic_of", ""))
        if parent is None:
            raise ExpansionRejected(f"case {c.id!r} does not reference an input record in meta.synthetic_of")
        benign_negative = parent.label == "fraud" and c.label == "legit"  # the matched negative a fraud parent may spawn
        if c.stream != parent.stream or (c.family != parent.family and not benign_negative):
            raise ExpansionRejected(f"case {c.id!r} changed family/stream of its parent {parent.id!r}")
        if c.label != parent.label and not benign_negative:
            raise ExpansionRejected(f"case {c.id!r} flipped label {parent.label!r} -> {c.label!r}")
    return produced


class HttpExpander:
    def __init__(self, url: str, key: str | None = None):
        self.url, self.key = url, key

    def expand(self, cases: list[Case], k: int, seed: int) -> list[Case]:
        r = httpx.post(self.url, json={"records": [case_to_dict(c) for c in cases], "k": k, "seed": seed}, timeout=120,
                       headers={"Authorization": f"Bearer {self.key}"} if self.key else {})
        r.raise_for_status()
        return verify_expansion(cases, [case_from_dict(x) for x in r.json()["cases"]])


def default_expander() -> Expander:
    url = os.environ.get("SYNTH_SERVICE_URL")
    return HttpExpander(url, os.environ.get("SYNTH_SERVICE_KEY")) if url else LocalExpander()
