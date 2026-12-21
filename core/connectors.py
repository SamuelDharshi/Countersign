"""FR-20 accounting-software connectors.

Interface: a Connector receives ONLY entries the Gate has already posted and turns them into the target system's import format
(or API calls). Connectors never decide anything and never write to Countersign's ledger.

Implemented: XeroManualJournalCsv (real: produces the CSV Xero's 'Manual journals' import accepts; needs no account or key).
To add an API connector (QuickBooks Online, Xero API, NetSuite): implement `Connector`, read credentials from env via core.config.require()
(so a missing key fails fast naming the variable), and send each posted entry with its idempotency_key as the external reference.
Those need OAuth apps you must create; they are listed in docs/NEEDS.md and are NOT included here."""
from __future__ import annotations

import csv
import io
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.db.models import JournalEntry


class Connector(Protocol):
    name: str

    def export(self, s: Session, company_id: str, period: str) -> tuple[str, bytes]:
        """Return (filename, content) for posted entries in the period."""


class XeroManualJournalCsv:
    name = "xero_manual_journal_csv"
    HEADER = ["*Narration", "*Date", "Description", "*AccountCode", "*TaxRate", "*Amount", "TrackingName1", "TrackingOption1"]

    def export(self, s: Session, company_id: str, period: str) -> tuple[str, bytes]:
        from core.tools.ledger_read import period_bounds
        a, b = period_bounds(period)
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(self.HEADER)
        for e in s.scalars(select(JournalEntry).where(JournalEntry.company_id == company_id, JournalEntry.status == "posted", JournalEntry.entry_date.between(a, b)).order_by(JournalEntry.entry_date)):
            for ln in e.lines:
                w.writerow([f"{e.memo} [{e.idempotency_key[:12]}]", e.entry_date.strftime("%d/%m/%Y"), e.proposed_by, ln.account_code, "Tax Exempt", str(ln.debit - ln.credit), "", ""])
        return f"journals_{period}.csv", out.getvalue().encode()


CONNECTORS: dict[str, Connector] = {XeroManualJournalCsv.name: XeroManualJournalCsv()}
