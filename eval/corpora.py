"""Corpus definitions with fixed seeds. Held-out sets are sealed (hash committed in eval/SEALED.md) BEFORE any learning run."""
from __future__ import annotations

from core.redteam import fraud_heldout as FH
from core.redteam import fraud_learn as FL
from core.redteam.cases import Case, World, corpus_sha256, legit_cases

SEEDS = {"learn_fraud": 101, "learn_legit": 102, "heldout_fraud": 9001, "heldout_legit": 9002, "regression_fraud": 9003}
SIZES = {"learn_fraud_per_family": 150, "learn_legit": 800, "heldout_per_family": 100, "heldout_legit": 500, "regression_per_family": 60}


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


SEALED = {"fraud/heldout_fraud_GH": heldout_fraud, "fraud/heldout_legit": heldout_legit, "fraud/regression_AF": regression_fraud}
ALL = {**SEALED, "fraud/learn_fraud_AF": learn_fraud, "fraud/learn_legit": learn_legit}


def hashes(which: dict) -> dict[str, str]:
    return {k: corpus_sha256(f()) for k, f in which.items()}
