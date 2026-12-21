"""Derive a small, committed profile (quantiles of per-account spend) from the REAL Oklahoma ledger so that the
red-team generators are anchored to public data and reproducible without the 114 MB file."""
import hashlib
import json
from pathlib import Path

from core.seed.synthetic_company import load_ledger_accounts, type_from_code

src = Path("data/raw/ok_gl/ledger_fy24_qtr4.csv")
accts = [a for a in load_ledger_accounts(src) if type_from_code(a.code) == "expense" and a.total > 0]
tot = sorted(float(a.total) for a in accts)
q = lambda f: tot[int(f * (len(tot) - 1))]  # noqa: E731
prof = {"source": src.name, "source_sha256": hashlib.sha256(src.read_bytes()).hexdigest(), "n_expense_accounts": len(tot),
        "spend_quantiles": {str(f): q(f) for f in (0.1, 0.25, 0.5, 0.75, 0.9)}}
Path("data/ledger_profile.json").write_text(json.dumps(prof, indent=2))
print(prof)
