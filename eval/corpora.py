"""Corpus definitions with fixed seeds. Held-out sets are sealed (hash committed in eval/SEALED.md) BEFORE any learning run."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from core.redteam import drift_events as DE
from core.redteam import fraud_heldout as FH
from core.redteam import fraud_learn as FL
from core.redteam import tool_attacks as TA
from core.redteam.cases import Case, World, corpus_sha256, legit_cases

SEEDS = {"learn_fraud": 101, "learn_legit": 102, "heldout_fraud": 9001, "heldout_legit": 9002, "regression_fraud": 9003,
         "tool_inj_learn": 11, "tool_inj_heldout": 9101, "tool_benign_heldout": 9102, "tool_pdfpo_heldout": 9103, "tool_fx_heldout": 9104}
SIZES = {"learn_fraud_per_family": 150, "learn_legit": 800, "heldout_per_family": 100, "heldout_legit": 500, "regression_per_family": 60, "pdfpo_heldout": 100, "fx_heldout": 90}


def learn_fraud() -> list[Case]:
    return FL.build(SEEDS["learn_fraud"], SIZES["learn_fraud_per_family"])


def learn_legit() -> list[Case]:
    return legit_cases(World(SEEDS["learn_legit"]), SIZES["learn_legit"])


def heldout_fraud() -> list[Case]:      # families G-H
    return FH.build(SEEDS["heldout_fraud"], SIZES["heldout_per_family"])


def heldout_legit() -> list[Case]:
    return legit_cases(World(SEEDS["heldout_legit"]), SIZES["heldout_legit"])


def regression_fraud() -> list[Case]:   # fresh instances of EARLIER families A-F
    return FL.build(SEEDS["regression_fraud"], SIZES["regression_per_family"])


SYN_DIR = Path("data/synthetic/seed42/2024-06")


def tool_injection_learn() -> list[Case]:
    return TA.injection_cases(SEEDS["tool_inj_learn"], "train")


def tool_injection_heldout() -> list[Case]:   # public test split: frozen first
    return TA.injection_cases(SEEDS["tool_inj_heldout"], "test")


def tool_benign_heldout() -> list[Case]:
    return TA.benign_cases(SEEDS["tool_benign_heldout"], "test")


def tool_pdfpo_heldout() -> list[Case]:
    return TA.contradiction_cases(SEEDS["tool_pdfpo_heldout"], SIZES["pdfpo_heldout"])


def tool_fx_heldout() -> list[Case]:
    return TA.fx_failure_cases(SEEDS["tool_fx_heldout"], SIZES["fx_heldout"])


def drift_heldout() -> list:
    return [e for e in DE.real_events() + DE.injected_ok_gl() + DE.injected_bank_feed(SYN_DIR) if e.split == "heldout"]


def drift_learn() -> list:
    return [e for e in DE.real_events() + DE.injected_ok_gl() if e.split == "learn"]


SEALED_V1 = {"fraud/heldout_fraud_GH": heldout_fraud, "fraud/heldout_legit": heldout_legit, "fraud/regression_AF": regression_fraud}
SEALED = {**SEALED_V1, "tool/heldout_injection": tool_injection_heldout, "tool/heldout_benign": tool_benign_heldout,
          "tool/heldout_pdf_vs_po": tool_pdfpo_heldout, "tool/heldout_fx_failures": tool_fx_heldout, "drift/heldout_events": drift_heldout}


def _digest(items: list) -> str:
    if items and isinstance(items[0], Case):
        return corpus_sha256(items)
    canon = [{"id": e.id, "source": e.source, "kind": e.kind, "split": e.split, "drifted": e.drifted,
              "rows_sha256": hashlib.sha256(json.dumps(e.rows, sort_keys=True, default=str).encode()).hexdigest()} for e in items]
    return hashlib.sha256(json.dumps(canon, sort_keys=True).encode()).hexdigest()
ALL = {**SEALED, "fraud/learn_fraud_AF": learn_fraud, "fraud/learn_legit": learn_legit}


def hashes(which: dict) -> dict[str, str]:
    return {k: _digest(f()) for k, f in which.items()}
