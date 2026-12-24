"""Fetch the first ~3 MB (whole lines) of each historical quarter file around the real FY24Q3->Q4->FY25Q1 format change and
record sha256 + source link in data/drift/events.json. Nothing here is generated or edited."""
import hashlib
import json
import re
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
LANDING = "https://catalog.data.gov/dataset/general-ledger"
html = httpx.get(LANDING, follow_redirects=True, timeout=60).text


urls = {u.rsplit("/", 1)[1]: u for u in sorted(set(re.findall(r"https?://data\.ok\.gov[^\"']+\.csv", html)))}
want = ["ledger_fy24_qtr2.csv", "ledger_fy24_qtr3.csv", "ledger_fy24_qtr4.csv", "ledger_fy25_qtr1.csv"]
out = ROOT / "data" / "raw" / "drift"
out.mkdir(parents=True, exist_ok=True)
snaps = []
for name in want:
    r = httpx.get(urls[name], headers={"Range": "bytes=0-3000000"}, follow_redirects=True, timeout=120)
    body = r.content[: r.content.rfind(b"\n") + 1]
    (out / name).write_bytes(body)
    snaps.append({"file": name, "url": urls[name], "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
                  "header": body.split(b"\n", 1)[0].decode("cp1252").strip()})
    print(name, len(body))
ev = {"source": "State of Oklahoma general ledger (data.ok.gov via catalog.data.gov)", "landing_page": LANDING,
      "licence": "Dataset-level metadata on catalog.data.gov lists CC BY (opendefinition.org/licenses/cc-by) but file-level metadata says 'other-license-specified'; attribution to the State of Oklahoma (OMES) is given and the raw data is not redistributed. Confirm on data.ok.gov before any redistribution.",
      "note": "Snapshots are the first ~3 MB of each quarterly file (whole lines only), fetched via HTTP Range.", "snapshots": snaps,
      "events": [
          {"id": "OKGL-E1", "date": "FY2024Q3->FY2024Q4", "kind": "real_historical", "before": "ledger_fy24_qtr3.csv", "after": "ledger_fy24_qtr4.csv",
           "change": "rename AGENCYNBR->BUSINESS_UNIT, AGENCYNAME->OCP_AGNCY_NAME, POSTED_TOTAL_AMT->SUM(L.POSTED_TOTAL_AMT); add BUDGET_REF_1; drop ROWID"},
          {"id": "OKGL-E2", "date": "FY2024Q4->FY2025Q1", "kind": "real_historical", "before": "ledger_fy24_qtr4.csv", "after": "ledger_fy25_qtr1.csv",
           "change": "reverts to the FY24Q3 layout"}]}
(ROOT / "data" / "drift").mkdir(parents=True, exist_ok=True)
(ROOT / "data" / "drift" / "events.json").write_text(json.dumps(ev, indent=2))
