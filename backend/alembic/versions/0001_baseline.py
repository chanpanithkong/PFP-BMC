"""Baseline: account, listing, offer, media and event (SRS section 23)."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def row() -> list[sa.Column]:
    return [
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    ]


def ref(name: str, table: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(36), sa.ForeignKey(f"{table}.id", ondelete="RESTRICT"), nullable=nullable)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_table(
        "account",
        *row(),
        sa.Column("phone", sa.String(16), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("contact", sa.String(200), nullable=False),
        sa.Column("role", sa.String(12), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("telegram", sa.String(32), unique=True),
        sa.CheckConstraint("role in ('buyer','seller','moderator','admin')", name="ck_account_role"),
        sa.CheckConstraint("status in ('new','pending','approved','rejected')", name="ck_account_status"),
    )
    op.create_table(
        "listing",
        *row(),
        ref("owner", "account"),
        sa.Column("species", sa.String(16), nullable=False),
        sa.Column("province", sa.String(32), nullable=False),
        sa.Column("district", sa.String(80), nullable=False),
        sa.Column("commune", sa.String(80), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("search", sa.Text, nullable=False),
        sa.Column("certified", sa.Boolean, nullable=False),
        sa.Column("data", postgresql.JSONB, nullable=False),
        sa.Column("total", sa.Numeric(18, 2), nullable=False),
        sa.Column("usd", sa.Numeric(18, 2), nullable=False),
        sa.Column("rate", sa.Numeric(12, 4), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status in ('pending','available','reserved','sold','rejected','expired')", name="ck_listing_status"
        ),
        sa.CheckConstraint("total > 0 and usd >= 0 and rate > 0", name="ck_listing_money"),
    )
    op.create_index("ix_listing_owner", "listing", ["owner"])
    op.create_index("ix_listing_status", "listing", ["status"])
    op.create_index(
        "ix_listing_place",
        "listing",
        ["province", sa.text("lower(district) text_pattern_ops"), sa.text("lower(commune) text_pattern_ops")],
    )
    op.create_index(
        "ix_listing_search", "listing", ["search"], postgresql_using="gin", postgresql_ops={"search": "gin_trgm_ops"}
    )
    op.create_index(
        "ix_listing_public",
        "listing",
        [sa.text("published_at DESC"), "id"],
        postgresql_where=sa.text("status = 'available'"),
    )
    op.create_table(
        "offer",
        *row(),
        ref("lot", "listing"),
        ref("buyer", "account"),
        ref("turn", "account"),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.CheckConstraint("status in ('open','closed','reserved','sold')", name="ck_offer_status"),
        sa.CheckConstraint("amount > 0", name="ck_offer_amount"),
    )
    op.create_index("ix_offer_lot", "offer", ["lot"])
    op.create_index("ix_offer_buyer", "offer", ["buyer"])
    op.create_index("uq_offer_open", "offer", ["lot", "buyer"], unique=True, postgresql_where=sa.text("status = 'open'"))
    op.create_index(
        "uq_offer_winner", "offer", ["lot"], unique=True, postgresql_where=sa.text("status in ('reserved','sold')")
    )
    op.create_table(
        "media",
        *row(),
        ref("owner", "account"),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("mime", sa.String(32), nullable=False),
        sa.Column("ready", sa.Boolean, nullable=False),
        sa.Column("error", sa.String(200)),
        sa.Column("ref", sa.String(36)),
    )
    op.create_index("ix_media_owner", "media", ["owner"])
    op.create_table(
        "event",
        *row(),
        ref("actor", "account", nullable=True),
        sa.Column("target", sa.String(36), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("body", postgresql.JSONB, nullable=False),
    )
    op.create_index("ix_event_actor", "event", ["actor"])
    op.create_index("ix_event_target", "event", ["target", "created_at"])
    op.create_index("ix_event_kind", "event", ["kind", "created_at"])
    # History is append-only, even for code that has a database connection.
    op.execute(
        """
        CREATE FUNCTION event_is_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'event rows cannot be changed'; END $$
        """
    )
    op.execute(
        "CREATE TRIGGER event_append_only BEFORE UPDATE OR DELETE ON event "
        "FOR EACH ROW EXECUTE FUNCTION event_is_append_only()"
    )


def downgrade() -> None:
    for table in ("event", "media", "offer", "listing", "account"):
        op.drop_table(table)
    op.execute("DROP FUNCTION event_is_append_only()")
