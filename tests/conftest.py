from pathlib import Path

import pytest

SYN = Path("data/synthetic/seed42/2024-06")


@pytest.fixture(scope="session")
def syn_dir() -> Path:
    if not (SYN / "bank_statement.csv").exists():
        pytest.fail(f"Synthetic documents missing at {SYN}. Run: python scripts/fetch_data.py && python -m core.seed.run (see docs/SETUP.md)")
    return SYN
