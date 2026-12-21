"""Format-drift logic on the REAL Oklahoma GL snapshots (data/raw/drift, fetched by scripts/fetch_drift.py)."""
import csv
import io
from pathlib import Path

import pytest

from core.drift import dsl
from core.drift.contract import learn_contract
from core.drift.detect import breaks, detect
from core.drift.verify import verify

D = Path("data/raw/drift")
KEY = ["AGENCYNBR", "AGENCYNAME", "LEDGER", "FISCAL_YEAR", "ACCOUNTING_PERIOD", "FUND_CODE", "ACCOUNT", "ACCTDESCR", "POSTED_TOTAL_AMT"]


def load(name: str, n: int = 4000) -> list[dict]:
    p = D / name
    if not p.exists():
        pytest.fail(f"Missing {p}. Run: python scripts/fetch_drift.py (see docs/NEEDS.md)")
    rows = csv.DictReader(io.StringIO(p.read_bytes().decode("cp1252", errors="replace")))
    return [r for _, r in zip(range(n), rows, strict=False)]


@pytest.fixture(scope="module")
def v1():
    return load("ledger_fy24_qtr2.csv"), load("ledger_fy24_qtr3.csv")


@pytest.fixture(scope="module")
def contract(v1):
    return learn_contract("ok_gl", list(v1), required=KEY)


RENAMES = dsl.parse_program({"ops": [{"op": "rename", "from": "BUSINESS_UNIT", "to": "AGENCYNBR"}, {"op": "rename", "from": "OCP_AGNCY_NAME", "to": "AGENCYNAME"},
                                     {"op": "rename", "from": "SUM(L.POSTED_TOTAL_AMT)", "to": "POSTED_TOTAL_AMT"}]})


def test_known_good_snapshots_have_no_breaks(contract, v1):
    assert not breaks(detect(contract, v1[1]))


def test_real_format_change_fy24q4_is_detected_with_the_exact_missing_columns(contract):
    miss = {v.column for v in breaks(detect(contract, load("ledger_fy24_qtr4.csv")))}
    assert {"AGENCYNBR", "AGENCYNAME", "POSTED_TOTAL_AMT"} <= miss


def test_real_revert_in_fy25q1_raises_no_false_alarm(contract):
    assert not breaks(detect(contract, load("ledger_fy25_qtr1.csv")))


def test_real_repair_verifies_on_held_out_part_of_the_drifted_snapshot(contract):
    q4 = load("ledger_fy24_qtr4.csv", 9000)
    sample, held_out = q4[:1000], [q4[1000:5000], q4[5000:]]
    assert sample and all(held_out)
    res = verify(RENAMES, contract, held_out)
    assert res.ok, res.reasons


def test_verifier_rejects_a_repair_that_would_silently_corrupt_amounts(contract):
    q4 = load("ledger_fy24_qtr4.csv", 3000)
    bad = dsl.parse_program({"ops": [*RENAMES.model_dump(by_alias=True)["ops"], {"op": "scale", "column": "POSTED_TOTAL_AMT", "factor": "1000"}]})
    res = verify(bad, contract, [q4])
    assert not res.ok and any("magnitude_shift" in r for r in res.reasons)


def test_verifier_rejects_incomplete_repair_naming_what_is_still_broken(contract):
    q4 = load("ledger_fy24_qtr4.csv", 2000)
    partial = dsl.parse_program({"ops": [{"op": "rename", "from": "BUSINESS_UNIT", "to": "AGENCYNBR"}]})
    res = verify(partial, contract, [q4])
    assert not res.ok and any("AGENCYNAME" in r for r in res.reasons)


def test_dsl_cast_real_v1_numeric_strings_and_refuses_lossy_cast():
    rows = load("ledger_fy24_qtr3.csv", 50)
    assert rows[0]["FISCAL_YEAR"].startswith("2024.000")
    out = dsl.apply(dsl.parse_program({"ops": [{"op": "cast", "column": "FISCAL_YEAR", "to": "int"}]}), rows)
    assert out[0]["FISCAL_YEAR"] == 2024
    lossy = next(r for r in rows if "." in r["POSTED_TOTAL_AMT"] and not r["POSTED_TOTAL_AMT"].rstrip("0").endswith("."))
    with pytest.raises(dsl.TransformError, match="lose information"):
        dsl.apply(dsl.parse_program({"ops": [{"op": "cast", "column": "POSTED_TOTAL_AMT", "to": "int"}]}), [lossy])


def test_dsl_rejects_unknown_operations_and_unmapped_enums():
    with pytest.raises(ValueError):
        dsl.parse_program({"ops": [{"op": "exec", "code": "import os"}]})
    with pytest.raises(dsl.TransformError, match="unmapped"):
        dsl.apply(dsl.parse_program({"ops": [{"op": "enum_map", "column": "LEDGER", "mapping": {"X": "Y"}}]}), [{"LEDGER": "ACTUALS"}])


def test_rename_refuses_to_overwrite_existing_column():
    with pytest.raises(dsl.TransformError, match="already exists"):
        dsl.apply(dsl.parse_program({"ops": [{"op": "rename", "from": "a", "to": "b"}]}), [{"a": 1, "b": 2}])
