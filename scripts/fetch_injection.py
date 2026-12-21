"""Fetch the public deepset/prompt-injections dataset (Apache-2.0) via the Hugging Face datasets-server, unmodified, with hashes."""
import hashlib
import json
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
out = ROOT / "data" / "raw" / "injection"
out.mkdir(parents=True, exist_ok=True)
meta = {"dataset": "deepset/prompt-injections", "licence": "apache-2.0", "landing_page": "https://huggingface.co/datasets/deepset/prompt-injections", "splits": {}}
for split in ("train", "test"):
    rows, off = [], 0
    while True:
        r = httpx.get("https://datasets-server.huggingface.co/rows", params={"dataset": "deepset/prompt-injections", "config": "default", "split": split, "offset": off, "length": 100}, timeout=60)
        r.raise_for_status()
        j = r.json()
        rows += [x["row"] for x in j["rows"]]
        off += 100
        if off >= j["num_rows_total"]:
            break
    body = "".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in rows).encode()
    (out / f"{split}.jsonl").write_bytes(body)
    meta["splits"][split] = {"rows": len(rows), "injections": sum(x["label"] == 1 for x in rows), "sha256": hashlib.sha256(body).hexdigest()}
    print(split, meta["splits"][split])
(ROOT / "data" / "injection_sources.json").write_text(json.dumps(meta, indent=2))
