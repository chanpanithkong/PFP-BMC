"""The five relations in SRS section 23. Columns beyond its key fields are marked `+`."""
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


class Row:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Account(Row, Base):
    __tablename__ = "account"
    __table_args__ = (
        CheckConstraint("role in ('buyer','seller','moderator','admin')", name="ck_account_role"),
        CheckConstraint("status in ('new','pending','approved','rejected')", name="ck_account_status"),
    )
    phone: Mapped[str] = mapped_column(String(16), unique=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    contact: Mapped[str] = mapped_column(String(200), default="")
    role: Mapped[str] = mapped_column(String(12), default="buyer")
    # Staff verification of the farm or shop. Separate from the OTP-confirmed phone (FR-2).
    status: Mapped[str] = mapped_column(String(12), default="new")
    telegram: Mapped[str | None] = mapped_column(String(32), unique=True)


class Listing(Row, Base):
    __tablename__ = "listing"
    __table_args__ = (
        CheckConstraint(
            "status in ('pending','available','reserved','sold','rejected','expired')", name="ck_listing_status"
        ),
        CheckConstraint("total > 0 and usd >= 0 and rate > 0", name="ck_listing_money"),
        Index("ix_listing_place", "province", text("lower(district) text_pattern_ops"), text("lower(commune) text_pattern_ops")),
        Index("ix_listing_search", "search", postgresql_using="gin", postgresql_ops={"search": "gin_trgm_ops"}),
        Index("ix_listing_public", text("published_at DESC"), "id", postgresql_where=text("status = 'available'")),
        Index("ix_listing_status", "status"),
    )
    owner: Mapped[str] = mapped_column(ForeignKey("account.id", ondelete="RESTRICT"), index=True)
    species: Mapped[str] = mapped_column(String(16))  # +
    province: Mapped[str] = mapped_column(String(32))
    district: Mapped[str] = mapped_column(String(80))
    commune: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(12), default="pending")
    search: Mapped[str] = mapped_column(Text)
    certified: Mapped[bool] = mapped_column(Boolean, default=False)
    data: Mapped[dict] = mapped_column(JSONB)
    total: Mapped[Decimal] = mapped_column(Numeric(18, 2))  # whole lot, seller's own currency
    usd: Mapped[Decimal] = mapped_column(Numeric(18, 2))  # whole lot, converted at `rate`
    rate: Mapped[Decimal] = mapped_column(Numeric(12, 4))  # KHR per USD when the lot was created
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # +
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # +


class Offer(Row, Base):
    __tablename__ = "offer"
    __table_args__ = (
        CheckConstraint("status in ('open','closed','reserved','sold')", name="ck_offer_status"),
        CheckConstraint("amount > 0", name="ck_offer_amount"),
        Index("uq_offer_open", "lot", "buyer", unique=True, postgresql_where=text("status = 'open'")),
        # The database itself refuses a second winner (FR-12).
        Index("uq_offer_winner", "lot", unique=True, postgresql_where=text("status in ('reserved','sold')")),
    )
    lot: Mapped[str] = mapped_column(ForeignKey("listing.id", ondelete="RESTRICT"), index=True)
    buyer: Mapped[str] = mapped_column(ForeignKey("account.id", ondelete="RESTRICT"), index=True)
    turn: Mapped[str] = mapped_column(ForeignKey("account.id", ondelete="RESTRICT"))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    status: Mapped[str] = mapped_column(String(12), default="open")


class Media(Row, Base):
    __tablename__ = "media"
    owner: Mapped[str] = mapped_column(ForeignKey("account.id", ondelete="RESTRICT"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    mime: Mapped[str] = mapped_column(String(32))
    ready: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str | None] = mapped_column(String(200))  # + why inspection refused the file
    ref: Mapped[str | None] = mapped_column(String(36))  # + listing or offer that uses the file


class Event(Row, Base):
    """Append-only history. `target` is a listing, offer or account id, or the word `policy`."""

    __tablename__ = "event"
    __table_args__ = (Index("ix_event_target", "target", "created_at"), Index("ix_event_kind", "kind", "created_at"))
    actor: Mapped[str | None] = mapped_column(ForeignKey("account.id", ondelete="RESTRICT"), index=True)
    target: Mapped[str] = mapped_column(String(36))
    kind: Mapped[str] = mapped_column(String(20))
    body: Mapped[dict] = mapped_column(JSONB, default=dict)
