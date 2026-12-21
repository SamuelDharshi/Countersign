"""python -m eval.seal            -> write held-out corpora + eval/SEALED.md (do this and COMMIT before any learning run)
   python -m eval.seal --verify   -> exit 1 if any sealed corpus no longer hashes to what is committed (harness calls this)"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from eval import corpora

SEALED_MD = Path(__file__).parent / "SEALED.md"
MARK = "<!-- sealed-hashes-json:"


class SealError(RuntimeError):
    pass


def committed() -> dict:
    if not SEALED_MD.exists():
        raise SealError("eval/SEALED.md missing. Run `python -m eval.seal` and commit it before any learning/eval run.")
    t = SEALED_MD.read_text(encoding="utf-8")
    i = t.find(MARK)
    if i < 0:
        raise SealError("eval/SEALED.md has no hash block")
    return json.loads(t[i + len(MARK):t.find("-->", i)])


def verify() -> dict:
    want, got = committed(), corpora.hashes(corpora.SEALED)
    bad = {k: (want.get(k), got[k]) for k in got if want.get(k) != got[k]}
    if bad:
        raise SealError("SEALED CORPUS HASH MISMATCH (refusing to run): " + json.dumps(bad))
    return got


def seal(force: bool = False) -> None:
    h = corpora.hashes(corpora.SEALED)
    if SEALED_MD.exists() and not force:  # sealed hashes are append-only: an existing entry may never change
        old = committed()
        changed = {k: (old[k], h[k]) for k in old if k in h and old[k] != h[k]}
        if changed:
            raise SealError("refusing to re-seal: these already-committed hashes would change: " + json.dumps(changed))
    rows = "\n".join(f"| `{k}` | `{v}` |" for k, v in h.items())
    SEALED_MD.write_text(
        "# Sealed held-out corpora\n\nThese corpora were generated from fixed seeds and hashed (SHA-256 of canonical JSON) BEFORE any "
        "learning run. The eval harness and the admission check refuse to run if any hash differs.\n\n"
        f"Seeds: `{json.dumps(corpora.SEEDS)}`  Sizes: `{json.dumps(corpora.SIZES)}`\n\n| corpus | sha256 |\n|---|---|\n{rows}\n\n"
        "Held-out families G (ghost employee) and H (collusive overbilling) are implemented in `core/redteam/fraud_heldout.py`, "
        "written independently of the detector's features. Reproduce: `python -m eval.seal --verify`.\n\n"
        f"{MARK}{json.dumps(h, sort_keys=True)}-->\n", encoding="utf-8")
    print(SEALED_MD.read_text(encoding="utf-8"))


if __name__ == "__main__":
    if "--verify" in sys.argv:
        try:
            print(json.dumps(verify(), indent=1))
        except SealError as e:
            print(e, file=sys.stderr)
            sys.exit(1)
    else:
        seal()
