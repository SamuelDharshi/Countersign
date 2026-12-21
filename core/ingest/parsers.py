"""Pure parsers: bytes in -> typed records out. No DB access. Strict: unknown columns or bad rows raise
ParseError (they are never silently skipped), which is what the drift detector in Phase 6 hooks into."""
from __future__ import annotations

import csv
import hashlib
import io
import os
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parsedate_to_datetime


class ParseError(ValueError):
    def __init__(self, source: str, problems: list[str]):
        super().__init__(f"{source}: " + "; ".join(problems[:10]) + (f" (+{len(problems) - 10} more)" if len(problems) > 10 else ""))
        self.source, self.problems = source, problems


class OCRUnavailable(RuntimeError):
    pass


def _dec(s: str) -> Decimal:
    s = s.strip().replace(",", "").replace("$", "").replace("€", "").replace("£", "")
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        d = Decimal(s)
    except InvalidOperation as e:
        raise ValueError(f"bad number {s!r}") from e
    return -d if neg else d


def _date(s: str) -> date:
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%d %b %Y", "%b %d, %Y", "%Y%m%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"bad date {s!r}")


def _read_csv(data: bytes, source: str) -> tuple[list[str], list[dict[str, str]]]:
    text = data.decode("utf-8-sig")
    rdr = csv.DictReader(io.StringIO(text))
    if not rdr.fieldnames:
        raise ParseError(source, ["empty file or no header row"])
    hdr = [h.strip().lower() for h in rdr.fieldnames]
    rows = [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items()} for r in rdr]
    return hdr, rows


def _need(hdr: list[str], required: dict[str, tuple[str, ...]], source: str) -> dict[str, str]:
    """Map canonical field -> actual header, or raise listing what is missing and what columns exist."""
    out, missing = {}, []
    for canon, aliases in required.items():
        hit = next((a for a in aliases if a in hdr), None)
        if hit is None:
            missing.append(canon)
        else:
            out[canon] = hit
    if missing:
        raise ParseError(source, [f"missing columns {missing}; file has columns {hdr}"])
    return out


# ---------------------------------------------------------------- bank
@dataclass
class BankRecord:
    posted_date: date
    description: str
    amount: Decimal
    currency: str
    reference: str | None
    external_id: str | None
    bank_account: str
    row_hash: str


def _bank_hash(account: str, d: date, desc: str, amt: Decimal, cur: str, occurrence: int) -> str:
    return hashlib.sha256(f"{account}|{d}|{desc}|{amt}|{cur}|{occurrence}".encode()).hexdigest()


def parse_bank_csv(data: bytes, *, default_currency: str, bank_account: str = "") -> list[BankRecord]:
    src = "bank_csv"
    hdr, rows = _read_csv(data, src)
    m = _need(hdr, {"date": ("date", "posted_date", "booking date", "transaction date"),
                    "description": ("description", "memo", "narrative", "details")}, src)
    has_amount = next((a for a in ("amount", "value") if a in hdr), None)
    deb = next((a for a in ("debit", "withdrawal") if a in hdr), None)
    cre = next((a for a in ("credit", "deposit") if a in hdr), None)
    if not has_amount and not (deb and cre):
        raise ParseError(src, [f"need 'amount' or both 'debit' and 'credit'; file has columns {hdr}"])
    cur_col = next((a for a in ("currency", "ccy") if a in hdr), None)
    ref_col = next((a for a in ("reference", "ref", "payment reference") if a in hdr), None)
    id_col = next((a for a in ("transaction id", "id", "fitid") if a in hdr), None)
    out: list[BankRecord] = []
    problems: list[str] = []
    seen: dict[tuple, int] = {}
    for i, r in enumerate(rows, start=2):
        try:
            d = _date(r[m["date"]])
            if has_amount:
                amt = _dec(r[has_amount])
            else:
                assert cre is not None and deb is not None
                amt = _dec(r[cre] or "0") - _dec(r[deb] or "0")
            cur = (r[cur_col] if cur_col and r[cur_col] else default_currency).upper()
            desc = r[m["description"]]
            k = (d, desc, amt, cur)
            seen[k] = seen.get(k, 0) + 1
            out.append(BankRecord(d, desc, amt, cur, r.get(ref_col) or None if ref_col else None,
                                  r.get(id_col) or None if id_col else None, bank_account,
                                  _bank_hash(bank_account, d, desc, amt, cur, seen[k])))
        except (ValueError, KeyError) as e:
            problems.append(f"row {i}: {e}")
    if problems:
        raise ParseError(src, problems)
    return out


def parse_bank_ofx(data: bytes, *, default_currency: str) -> list[BankRecord]:
    from ofxparse import OfxParser
    try:
        ofx = OfxParser.parse(io.BytesIO(data))
    except Exception as e:  # ofxparse raises assorted exception types
        raise ParseError("bank_ofx", [f"cannot parse OFX: {e}"]) from e
    out: list[BankRecord] = []
    seen: dict[tuple, int] = {}
    for acct in ofx.accounts:
        cur = (getattr(acct.statement, "currency", None) or default_currency).upper()
        for t in acct.statement.transactions:
            d, desc, amt = t.date.date(), (t.memo or t.payee or "").strip(), Decimal(str(t.amount))
            k = (acct.account_id, d, desc, amt)
            seen[k] = seen.get(k, 0) + 1
            out.append(BankRecord(d, desc, amt, cur, None, t.id, acct.account_id, _bank_hash(acct.account_id, d, desc, amt, cur, seen[k])))
    if not out:
        raise ParseError("bank_ofx", ["no transactions found"])
    return out


# ---------------------------------------------------------------- payroll
@dataclass
class PayrollRecord:
    employee_id: str
    employee_name: str
    period: str
    gross: Decimal
    tax: Decimal
    net: Decimal
    currency: str
    bank_account: str | None


def parse_payroll_csv(data: bytes, *, default_currency: str) -> list[PayrollRecord]:
    src = "payroll_csv"
    hdr, rows = _read_csv(data, src)
    m = _need(hdr, {"employee_id": ("employee_id", "emp_id"), "employee_name": ("employee_name", "name"),
                    "period": ("period", "pay_period"), "gross": ("gross", "gross_pay"),
                    "tax": ("tax", "tax_withheld"), "net": ("net", "net_pay")}, src)
    cur_col = next((a for a in ("currency", "ccy") if a in hdr), None)
    acct_col = next((a for a in ("bank_account", "iban", "account") if a in hdr), None)
    out, problems = [], []
    for i, r in enumerate(rows, start=2):
        try:
            g, t, n = _dec(r[m["gross"]]), _dec(r[m["tax"]]), _dec(r[m["net"]])
            if g - t != n:
                raise ValueError(f"gross-tax != net ({g}-{t}!={n})")
            if not re.fullmatch(r"\d{4}-\d{2}", r[m["period"]]):
                raise ValueError(f"period must be YYYY-MM, got {r[m['period']]!r}")
            out.append(PayrollRecord(r[m["employee_id"]], r[m["employee_name"]], r[m["period"]], g, t, n,
                                     (r[cur_col] if cur_col and r[cur_col] else default_currency).upper(),
                                     (r[acct_col] or None) if acct_col else None))
        except (ValueError, KeyError) as e:
            problems.append(f"row {i}: {e}")
    if problems:
        raise ParseError(src, problems)
    return out


# ---------------------------------------------------------------- purchase orders
@dataclass
class POLine:
    description: str
    quantity: Decimal
    unit_price: Decimal


@dataclass
class PORecord:
    po_number: str
    vendor_name: str
    po_date: date
    currency: str
    lines: list[POLine] = field(default_factory=list)

    @property
    def total(self) -> Decimal:
        return sum((ln.quantity * ln.unit_price for ln in self.lines), Decimal(0))


def parse_po_csv(data: bytes, *, default_currency: str) -> list[PORecord]:
    """One row per PO line: po_number,vendor,po_date,currency,description,quantity,unit_price."""
    src = "po_csv"
    hdr, rows = _read_csv(data, src)
    m = _need(hdr, {"po_number": ("po_number", "po"), "vendor": ("vendor", "vendor_name", "supplier"),
                    "po_date": ("po_date", "date"), "description": ("description", "item"),
                    "quantity": ("quantity", "qty"), "unit_price": ("unit_price", "price")}, src)
    cur_col = next((a for a in ("currency", "ccy") if a in hdr), None)
    pos: dict[str, PORecord] = {}
    problems = []
    for i, r in enumerate(rows, start=2):
        try:
            num = r[m["po_number"]]
            cur = (r[cur_col] if cur_col and r[cur_col] else default_currency).upper()
            po = pos.setdefault(num, PORecord(num, r[m["vendor"]], _date(r[m["po_date"]]), cur))
            if (po.vendor_name, po.currency) != (r[m["vendor"]], cur):
                raise ValueError(f"PO {num} has inconsistent vendor/currency across lines")
            po.lines.append(POLine(r[m["description"]], _dec(r[m["quantity"]]), _dec(r[m["unit_price"]])))
        except (ValueError, KeyError) as e:
            problems.append(f"row {i}: {e}")
    if problems:
        raise ParseError(src, problems)
    return list(pos.values())


# ---------------------------------------------------------------- vendor email (.eml)
@dataclass
class EmailRecord:
    message_id: str | None
    from_addr: str
    reply_to: str | None
    to_addr: str | None
    subject: str
    sent_at: datetime | None
    body_text: str
    headers: dict[str, str]
    attachments: list[dict]


def parse_eml(data: bytes) -> EmailRecord:
    msg = BytesParser(policy=policy.default).parsebytes(data)
    frm = getaddresses([str(msg.get("From", ""))])
    if not frm or not frm[0][1]:
        raise ParseError("eml", ["no From address"])
    body = msg.get_body(preferencelist=("plain", "html"))
    text = body.get_content() if body else ""
    if body is not None and body.get_content_type() == "text/html":
        text = re.sub(r"<[^>]+>", " ", text)
    atts = [{"filename": p.get_filename(), "content_type": p.get_content_type(), "size": len(p.get_payload(decode=True) or b"")}
            for p in msg.iter_attachments()]
    rt = getaddresses([str(msg.get("Reply-To", ""))])
    sent = None
    if msg.get("Date"):
        try:
            sent = parsedate_to_datetime(str(msg["Date"]))
            if sent.tzinfo is None:
                sent = sent.replace(tzinfo=UTC)
        except (TypeError, ValueError):
            sent = None
    keep = ("Authentication-Results", "Received-SPF", "DKIM-Signature", "Return-Path", "X-Mailer")
    return EmailRecord(
        message_id=str(msg["Message-ID"]).strip() if msg.get("Message-ID") else None, from_addr=frm[0][1].lower(),
        reply_to=rt[0][1].lower() if rt and rt[0][1] else None, to_addr=str(msg.get("To")) if msg.get("To") else None,
        subject=str(msg.get("Subject", "")), sent_at=sent, body_text=text.strip(),
        headers={k: str(msg[k]) for k in keep if msg.get(k)}, attachments=atts)


def attachment_bytes(data: bytes) -> list[tuple[str, bytes]]:
    msg = BytesParser(policy=policy.default).parsebytes(data)
    return [(p.get_filename() or "attachment", bytes(p.get_payload(decode=True) or b"")) for p in msg.iter_attachments()]  # type: ignore[arg-type]


# ---------------------------------------------------------------- invoice PDF (text layer, else OCR)
@dataclass
class InvoiceRecord:
    vendor_name: str
    invoice_number: str
    invoice_date: date
    due_date: date | None
    currency: str
    total: Decimal
    po_number: str | None
    bank_account: str | None
    extraction: dict


_CUR = {"$": "USD", "€": "EUR", "£": "GBP", "₹": "INR"}
_PATTERNS = {
    "invoice_number": r"invoice\s*(?:no\.?|number|#)\s*[:#]?\s*([A-Za-z0-9][A-Za-z0-9\-/]*)",
    "invoice_date": r"(?:invoice\s*)?date\s*[:]\s*([0-9A-Za-z ,/\-]+?)\s*(?:\n|$)",
    "due_date": r"due\s*date\s*[:]\s*([0-9A-Za-z ,/\-]+?)\s*(?:\n|$)",
    "po_number": r"(?:po|purchase\s*order)\s*(?:no\.?|number|#)?\s*[:#]\s*([A-Za-z0-9][A-Za-z0-9\-/]*)",
    "bank_account": r"(?:iban|account\s*(?:no\.?|number)|bank\s*account)\s*[:]\s*([A-Za-z0-9 \-]{6,40})",
    "vendor": r"(?:from|vendor|supplier)\s*[:]\s*(.+)",
    "currency": r"currency\s*[:]\s*([A-Za-z]{3})",
    "total": r"(?:total\s*(?:due|amount)?|amount\s*due)\s*[:]?\s*([A-Z]{3}|[$€£₹])?\s*([0-9][0-9,]*\.?[0-9]*)",
}


def _pdf_text(data: bytes) -> tuple[str, str]:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        text = "\n".join((p.extract_text() or "") for p in pdf.pages).strip()
        if text:
            return text, "text-layer"
        try:
            import pytesseract
            if os.environ.get("TESSERACT_CMD"):
                pytesseract.pytesseract.tesseract_cmd = os.environ["TESSERACT_CMD"]
            pytesseract.get_tesseract_version()
        except Exception as e:
            raise OCRUnavailable(
                "PDF has no text layer and OCR is unavailable: install the Tesseract OCR binary "
                "(https://github.com/UB-Mannheim/tesseract/wiki on Windows, `apt install tesseract-ocr` on Linux) "
                f"or set TESSERACT_CMD to its path. Underlying error: {e}") from e
        return "\n".join(pytesseract.image_to_string(p.to_image(resolution=250).original) for p in pdf.pages).strip(), "ocr"


def parse_invoice_pdf(data: bytes) -> InvoiceRecord:
    text, method = _pdf_text(data)
    if not text:
        raise ParseError("invoice_pdf", ["no text extracted (text layer and OCR both empty)"])
    found: dict[str, str] = {}
    for k, pat in _PATTERNS.items():
        m = re.search(pat, text, re.IGNORECASE | re.MULTILINE)
        if m:
            found[k] = m.group(m.lastindex or 0).strip()
            if k == "total":
                found["total_cur"] = (m.group(1) or "").strip()
    required = ("vendor", "invoice_number", "invoice_date", "total")
    missing = [k for k in required if k not in found]
    if missing:
        raise ParseError("invoice_pdf", [f"could not extract {missing} (method={method})"])
    try:
        cur = (found.get("currency") or _CUR.get(found.get("total_cur", ""), found.get("total_cur", ""))).upper()
        if not re.fullmatch(r"[A-Z]{3}", cur):
            raise ValueError(f"no currency found (got {cur!r})")
        rec = InvoiceRecord(
            vendor_name=found["vendor"], invoice_number=found["invoice_number"], invoice_date=_date(found["invoice_date"]),
            due_date=_date(found["due_date"]) if "due_date" in found else None, currency=cur, total=_dec(found["total"]),
            po_number=found.get("po_number"), bank_account=found.get("bank_account"),
            extraction={"method": method, "fields_found": sorted(found), "raw_text": text})
    except ValueError as e:
        raise ParseError("invoice_pdf", [str(e)]) from e
    return rec


def normalize_name(name: str) -> str:
    n = re.sub(r"[^a-z0-9 ]", " ", name.lower())
    n = re.sub(r"\b(inc|llc|ltd|limited|corp|corporation|co|gmbh|plc|pvt|pty)\b", " ", n)
    return re.sub(r"\s+", " ", n).strip()
