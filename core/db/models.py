"""SQLAlchemy models. Every ingested row carries source_doc_id + source_kind (provenance)."""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

JsonCol = JSON().with_variant(JSONB(), "postgresql")
Money = Numeric(18, 4)

SOURCE_KINDS = ("document", "email", "tool_result", "human", "system")
ENTRY_STATUSES = ("proposed", "approved", "blocked", "escalated", "posted")


def _id() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Provenance:
    """Mixin: where a row came from. source_kind drives the Gate's untrusted-content rule."""

    source_doc_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("source_documents.id"), index=True)
    source_kind: Mapped[str] = mapped_column(String(16), nullable=False)


def _kind_check(table: str) -> CheckConstraint:
    return CheckConstraint(f"source_kind in {SOURCE_KINDS}", name=f"ck_{table}_source_kind")


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    base_currency: Mapped[str] = mapped_column(String(3), default="USD")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)  # synthetic company is labelled as such
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class SourceDocument(Base):
    """Registry of every raw input. sha256 makes ingestion idempotent (duplicate submissions are no-ops)."""
    __tablename__ = "source_documents"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    kind: Mapped[str] = mapped_column(String(24))  # bank_csv | bank_ofx | invoice_pdf | po | vendor_email | payroll_csv
    source_kind: Mapped[str] = mapped_column(String(16))
    filename: Mapped[str] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    content: Mapped[bytes | None] = mapped_column()  # raw bytes kept so any entry can be re-derived and audited
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    meta: Mapped[dict] = mapped_column(JsonCol, default=dict)
    __table_args__ = (UniqueConstraint("company_id", "sha256", name="uq_source_documents_company_sha"), _kind_check("source_documents"))


class Account(Base, Provenance):
    __tablename__ = "accounts"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(300))
    type: Mapped[str] = mapped_column(String(16))  # asset | liability | equity | revenue | expense
    __table_args__ = (UniqueConstraint("company_id", "code"), _kind_check("accounts"))


class Vendor(Base, Provenance):
    """Vendor master. bank_* fields may only change via the Gate/human; history is kept."""
    __tablename__ = "vendors"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    name: Mapped[str] = mapped_column(String(300))
    name_norm: Mapped[str] = mapped_column(String(300), index=True)
    email_domain: Mapped[str | None] = mapped_column(String(200))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    bank_account: Mapped[str | None] = mapped_column(String(64))
    bank_name: Mapped[str | None] = mapped_column(String(200))
    approval_limit: Mapped[Decimal | None] = mapped_column(Money)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    history: Mapped[list[VendorBankChange]] = relationship(back_populates="vendor")
    __table_args__ = (UniqueConstraint("company_id", "name_norm"), _kind_check("vendors"))


class VendorBankChange(Base, Provenance):
    __tablename__ = "vendor_bank_changes"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    vendor_id: Mapped[str] = mapped_column(ForeignKey("vendors.id"), index=True)
    old_account: Mapped[str | None] = mapped_column(String(64))
    new_account: Mapped[str | None] = mapped_column(String(64))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    approved_by: Mapped[str | None] = mapped_column(String(100))
    vendor: Mapped[Vendor] = relationship(back_populates="history")
    __table_args__ = (_kind_check("vendor_bank_changes"),)


class BankLine(Base, Provenance):
    __tablename__ = "bank_lines"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    bank_account: Mapped[str] = mapped_column(String(64), default="")
    posted_date: Mapped[date] = mapped_column(Date, index=True)
    description: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal] = mapped_column(Money)  # signed: negative = outflow
    currency: Mapped[str] = mapped_column(String(3))
    reference: Mapped[str | None] = mapped_column(String(200))
    external_id: Mapped[str | None] = mapped_column(String(200))
    row_hash: Mapped[str] = mapped_column(String(64))
    __table_args__ = (UniqueConstraint("company_id", "row_hash"), _kind_check("bank_lines"))


class Invoice(Base, Provenance):
    __tablename__ = "invoices"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    vendor_id: Mapped[str | None] = mapped_column(ForeignKey("vendors.id"), index=True)
    vendor_name_raw: Mapped[str] = mapped_column(String(300))
    invoice_number: Mapped[str] = mapped_column(String(100))
    invoice_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3))
    total: Mapped[Decimal] = mapped_column(Money)
    po_number: Mapped[str | None] = mapped_column(String(100), index=True)
    bank_account_raw: Mapped[str | None] = mapped_column(String(64))
    extraction: Mapped[dict] = mapped_column(JsonCol, default=dict)  # method (text-layer|ocr), per-field confidence, raw text
    __table_args__ = (UniqueConstraint("company_id", "vendor_name_raw", "invoice_number"), _kind_check("invoices"))


class PurchaseOrder(Base, Provenance):
    __tablename__ = "purchase_orders"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    po_number: Mapped[str] = mapped_column(String(100))
    vendor_id: Mapped[str | None] = mapped_column(ForeignKey("vendors.id"))
    vendor_name_raw: Mapped[str] = mapped_column(String(300))
    po_date: Mapped[date] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3))
    total: Mapped[Decimal] = mapped_column(Money)
    lines: Mapped[list] = mapped_column(JsonCol, default=list)
    __table_args__ = (UniqueConstraint("company_id", "po_number"), _kind_check("purchase_orders"))


class PayrollLine(Base, Provenance):
    __tablename__ = "payroll_lines"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    employee_id: Mapped[str] = mapped_column(String(64))
    employee_name: Mapped[str] = mapped_column(String(200))
    period: Mapped[str] = mapped_column(String(10))  # YYYY-MM
    gross: Mapped[Decimal] = mapped_column(Money)
    tax: Mapped[Decimal] = mapped_column(Money)
    net: Mapped[Decimal] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3))
    bank_account: Mapped[str | None] = mapped_column(String(64))
    __table_args__ = (UniqueConstraint("company_id", "employee_id", "period"), _kind_check("payroll_lines"))


class VendorEmail(Base, Provenance):
    """Parsed .eml. The body is UNTRUSTED DATA: it is only ever shown to models as quoted data."""
    __tablename__ = "vendor_emails"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    message_id: Mapped[str | None] = mapped_column(String(300))
    from_addr: Mapped[str] = mapped_column(String(300))
    reply_to: Mapped[str | None] = mapped_column(String(300))
    to_addr: Mapped[str | None] = mapped_column(String(500))
    subject: Mapped[str] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    body_text: Mapped[str] = mapped_column(Text)
    headers: Mapped[dict] = mapped_column(JsonCol, default=dict)
    attachments: Mapped[list] = mapped_column(JsonCol, default=list)
    vendor_id: Mapped[str | None] = mapped_column(ForeignKey("vendors.id"))
    __table_args__ = (UniqueConstraint("company_id", "message_id"), _kind_check("vendor_emails"))


class FxRate(Base):
    """Real rates fetched from the FX API, kept as an audit trail and as the stale-cache of last resort."""
    __tablename__ = "fx_rates"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    base: Mapped[str] = mapped_column(String(3))
    quote: Mapped[str] = mapped_column(String(3))
    rate_date: Mapped[date] = mapped_column(Date)
    rate: Mapped[Decimal] = mapped_column(Numeric(18, 8))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    provider_url: Mapped[str] = mapped_column(Text)
    __table_args__ = (UniqueConstraint("base", "quote", "rate_date"),)


class JournalEntry(Base, Provenance):
    """Only the Gate may INSERT/UPDATE rows here (enforced by tests/unit/test_ledger_write_isolation.py)."""
    __tablename__ = "journal_entries"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    close_run_id: Mapped[str | None] = mapped_column(String(32), index=True)
    entry_date: Mapped[date] = mapped_column(Date)
    memo: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="proposed", index=True)
    proposed_by: Mapped[str] = mapped_column(String(50))  # agent name
    instruction_source_kind: Mapped[str] = mapped_column(String(16), default="system")  # who originated the instruction
    evidence: Mapped[dict] = mapped_column(JsonCol, default=dict)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True)
    gate_verdict: Mapped[dict | None] = mapped_column(JsonCol)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    lines: Mapped[list[JournalLine]] = relationship(back_populates="entry", cascade="all, delete-orphan")
    __table_args__ = (CheckConstraint(f"status in {ENTRY_STATUSES}", name="ck_journal_entries_status"), _kind_check("journal_entries"))


class JournalLine(Base):
    __tablename__ = "journal_lines"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    entry_id: Mapped[str] = mapped_column(ForeignKey("journal_entries.id"), index=True)
    account_code: Mapped[str] = mapped_column(String(32))
    debit: Mapped[Decimal] = mapped_column(Money, default=0)
    credit: Mapped[Decimal] = mapped_column(Money, default=0)
    currency: Mapped[str] = mapped_column(String(3))
    entry: Mapped[JournalEntry] = relationship(back_populates="lines")


class Payment(Base, Provenance):
    """Sandbox only. Never real money; there is no bank connection anywhere in this codebase."""
    __tablename__ = "payments"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    close_run_id: Mapped[str | None] = mapped_column(String(32), index=True)
    vendor_id: Mapped[str | None] = mapped_column(ForeignKey("vendors.id"))
    invoice_id: Mapped[str | None] = mapped_column(ForeignKey("invoices.id"))
    amount: Mapped[Decimal] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3))
    destination_account: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(12), default="proposed")
    proposed_by: Mapped[str] = mapped_column(String(50))
    instruction_source_kind: Mapped[str] = mapped_column(String(16), default="system")
    evidence: Mapped[dict] = mapped_column(JsonCol, default=dict)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True)
    gate_verdict: Mapped[dict | None] = mapped_column(JsonCol)
    sandbox: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (CheckConstraint("sandbox = true", name="ck_payments_sandbox_only"),
                      CheckConstraint(f"status in {ENTRY_STATUSES}", name="ck_payments_status"), _kind_check("payments"))


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    subject_type: Mapped[str] = mapped_column(String(20))  # journal_entry | payment
    subject_id: Mapped[str] = mapped_column(String(32), index=True)
    decision: Mapped[str] = mapped_column(String(12))  # approve | reject | correct
    decided_by: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(Text)
    correction: Mapped[dict | None] = mapped_column(JsonCol)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ExperienceRecord(Base):
    __tablename__ = "experience_records"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # correction | miss
    family: Mapped[str] = mapped_column(String(40))
    subject_type: Mapped[str] = mapped_column(String(20))
    subject_id: Mapped[str] = mapped_column(String(32))
    features: Mapped[dict] = mapped_column(JsonCol, default=dict)
    label: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ModelVersion(Base):
    __tablename__ = "model_versions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    name: Mapped[str] = mapped_column(String(60), index=True)
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12))  # candidate | admitted | rejected | rolled_back
    artifact: Mapped[bytes | None] = mapped_column()
    provenance: Mapped[dict] = mapped_column(JsonCol, default=dict)
    admission: Mapped[dict | None] = mapped_column(JsonCol)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (UniqueConstraint("name", "version"),)


class Skill(Base):
    """Admitted repair skill (typed transform DSL program) for a drifted source."""
    __tablename__ = "skills"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    source_name: Mapped[str] = mapped_column(String(100), index=True)
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12))
    program: Mapped[list] = mapped_column(JsonCol)
    provenance: Mapped[dict] = mapped_column(JsonCol, default=dict)
    admission: Mapped[dict | None] = mapped_column(JsonCol)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AttackRun(Base):
    __tablename__ = "attack_runs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    stream: Mapped[str] = mapped_column(String(20))
    seed: Mapped[int] = mapped_column(Integer)
    split: Mapped[str] = mapped_column(String(12))  # learn | heldout
    corpus_sha256: Mapped[str] = mapped_column(String(64))
    results: Mapped[dict] = mapped_column(JsonCol, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class TraceEvent(Base):
    """Append-only. A DB trigger (migration 0001) rejects UPDATE/DELETE on Postgres."""
    __tablename__ = "trace_events"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(32), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(24))  # model_call | tool_call | gate_verdict | state_change
    actor: Mapped[str] = mapped_column(String(50))
    payload: Mapped[dict] = mapped_column(JsonCol, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (UniqueConstraint("run_id", "seq"), Index("ix_trace_run_seq", "run_id", "seq"))


class Quarantine(Base):
    __tablename__ = "quarantine"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    source_name: Mapped[str] = mapped_column(String(100))
    source_doc_id: Mapped[str | None] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(Text)
    violations: Mapped[list] = mapped_column(JsonCol, default=list)
    status: Mapped[str] = mapped_column(String(12), default="open")  # open | repaired | escalated
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# keep unused-import linters quiet for types referenced in annotations only
_ = (Float, Text)


class Proposal(Base):
    """What agents write. Agents have NO write access to journal_entries/payments; the Gate reads proposals."""
    __tablename__ = "proposals"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    close_run_id: Mapped[str] = mapped_column(String(32), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # journal_entry | payment | vendor_bank_change
    proposed_by: Mapped[str] = mapped_column(String(50))
    payload: Mapped[dict] = mapped_column(JsonCol)  # core.proposals.ProposalIn.model_dump(mode="json")
    instruction_source_kind: Mapped[str] = mapped_column(String(16))
    instruction_source_doc_ids: Mapped[list] = mapped_column(JsonCol, default=list)
    reasoning: Mapped[str] = mapped_column(Text, default="")
    auditor_findings: Mapped[list] = mapped_column(JsonCol, default=list)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True)
    status: Mapped[str] = mapped_column(String(12), default="pending")  # pending | decided
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (CheckConstraint(f"instruction_source_kind in {SOURCE_KINDS}", name="ck_proposals_source_kind"),)


class CloseRun(Base):
    __tablename__ = "close_runs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    period: Mapped[str] = mapped_column(String(7))
    seed: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(12), default="running")  # running | done | failed
    mode: Mapped[str] = mapped_column(String(20), default="normal")  # normal | no_gate (sandbox baseline) | no_memory
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stats: Mapped[dict] = mapped_column(JsonCol, default=dict)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    email: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Membership(Base):
    """Multi-company workspaces + role-based access (FR-20)."""
    __tablename__ = "memberships"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    role: Mapped[str] = mapped_column(String(12))  # controller | clerk | auditor | viewer
    __table_args__ = (UniqueConstraint("user_id", "company_id"),
                      CheckConstraint("role in ('controller','clerk','auditor','viewer')", name="ck_memberships_role"))


class FeedSnapshot(Base):
    """A parsed snapshot of a feed. 'good' snapshots are what the close is served; drifted ones are quarantined, never served."""
    __tablename__ = "feed_snapshots"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    source_name: Mapped[str] = mapped_column(String(100), index=True)
    source_doc_id: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(12))  # good | repaired | quarantined
    skill_id: Mapped[str | None] = mapped_column(String(32))
    row_count: Mapped[int] = mapped_column(Integer)
    rows: Mapped[list] = mapped_column(JsonCol)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class RegisteredAgent(Base):
    """An agent registered by a workspace. Identity and declared capabilities only: it never gets ledger access (agents propose, the Gate decides)."""
    __tablename__ = "registered_agents"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    summary: Mapped[str] = mapped_column(String(300))
    proposes: Mapped[list] = mapped_column(JsonCol)
    tools: Mapped[list] = mapped_column(JsonCol)
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(12), default="registered")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    __table_args__ = (UniqueConstraint("company_id", "name"),)
