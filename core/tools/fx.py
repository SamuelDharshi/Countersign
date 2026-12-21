"""Live FX rates from a real public API (Frankfurter, ECB reference rates; no key required).

Every successful response is stored in fx_rates. If the API is unreachable after retries we may use a
previously stored REAL rate, and the result is flagged stale=True with its original date so callers (and the
Gate's FX-tolerance rule) can see it. We never invent a rate: no cache + no API => ToolError.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from core.config import fx_api_base
from core.db.models import FxRate
from core.tools.reliability import ToolError, call_with_retry

TIMEOUT = httpx.Timeout(10.0, connect=5.0)


@dataclass(frozen=True)
class Rate:
    base: str
    quote: str
    rate: Decimal
    rate_date: date
    stale: bool
    provider_url: str


def _fetch(base: str, quote: str, on: date | None) -> tuple[Decimal, date, str]:
    path = on.isoformat() if on else "latest"
    url = f"{fx_api_base()}/{path}"
    r = httpx.get(url, params={"base": base, "symbols": quote}, timeout=TIMEOUT)
    r.raise_for_status()
    data = r.json()
    if quote not in data.get("rates", {}):
        raise ValueError(f"FX API response has no rate for {base}->{quote}: {data!r}")
    return Decimal(str(data["rates"][quote])), date.fromisoformat(data["date"]), str(r.url)


def get_rate(session: Session, base: str, quote: str, on: date | None = None) -> Rate:
    if base == quote:
        return Rate(base, quote, Decimal(1), on or date.today(), False, "identity")
    try:
        rate, rdate, url = call_with_retry(lambda: _fetch(base, quote, on), retry_on=(httpx.HTTPError, ValueError),
                                           label=f"fx {base}->{quote}")
    except ToolError:
        row = session.execute(select(FxRate).where(FxRate.base == base, FxRate.quote == quote)
                              .order_by(FxRate.rate_date.desc()).limit(1)).scalar_one_or_none()
        if row is None:
            raise
        return Rate(base, quote, row.rate, row.rate_date, True, row.provider_url)
    stmt = pg_insert(FxRate).values(base=base, quote=quote, rate_date=rdate, rate=rate, provider_url=url).on_conflict_do_nothing(
        index_elements=["base", "quote", "rate_date"])
    session.execute(stmt)
    return Rate(base, quote, rate, rdate, False, url)


def convert(session: Session, amount: Decimal, base: str, quote: str, on: date | None = None) -> tuple[Decimal, Rate]:
    r = get_rate(session, base, quote, on)
    return (amount * r.rate).quantize(Decimal("0.0001")), r
