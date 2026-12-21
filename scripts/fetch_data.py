"""Download the public datasets into data/raw and verify their SHA-256 (see data/DATASETS.json)."""
import hashlib
import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
manifest = json.loads((ROOT / "data" / "DATASETS.json").read_text())
ok = True
for d in manifest["datasets"]:
    dest = ROOT / "data" / "raw" / d["folder"] / d["filename"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        print(f"downloading {d['url']}")
        with httpx.stream("GET", d["url"], follow_redirects=True, timeout=300) as r:
            r.raise_for_status()
            with open(dest, "wb") as f:
                f.writelines(r.iter_bytes())
    sha = hashlib.sha256(dest.read_bytes()).hexdigest()
    if d.get("sha256") and sha != d["sha256"]:
        print(f"HASH MISMATCH {dest}: expected {d['sha256']} got {sha}", file=sys.stderr)
        ok = False
    else:
        print(f"ok {dest} {sha}")
sys.exit(0 if ok else 1)
