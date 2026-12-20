"""Partners, consent history, usage reports, append-only ledger, payouts and payout history."""
from alembic import op
import sqlalchemy as sa

revision = "004_ledger_payouts"
down_revision = "003_auth_hardening"
branch_labels = None
depends_on = None

NOW = sa.func.now()


def upgrade():
    op.create_table(
        "partners",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("api_key_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
    )
    op.create_table(
        "sharing_settings",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("daily_cap_gb", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.CheckConstraint("daily_cap_gb >= 1 AND daily_cap_gb <= 100", name="ck_sharing_cap_range"),
    )
    op.create_table(
        "consent_records",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("policy_version", sa.String(50), nullable=False),
        sa.Column("granted", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
    )
    op.create_index("ix_consent_user_kind", "consent_records", ["user_id", "kind", "id"])
    op.create_table(
        "usage_reports",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("partner_id", sa.Uuid(), sa.ForeignKey("partners.id"), nullable=False),
        sa.Column("report_id", sa.String(100), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("bytes_reported", sa.BigInteger(), nullable=False),
        sa.Column("bytes_credited", sa.BigInteger(), nullable=False),
        sa.Column("micros_credited", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(40)),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.UniqueConstraint("partner_id", "report_id", name="uq_usage_partner_report"),
    )
    op.create_index("ix_usage_reports_user_id", "usage_reports", ["user_id"])
    op.create_table(
        "payouts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("method", sa.String(20), nullable=False),
        sa.Column("destination_ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("destination_hint", sa.String(40), nullable=False),
        sa.Column("gross_cents", sa.Integer(), nullable=False),
        sa.Column("fee_cents", sa.Integer(), nullable=False),
        sa.Column("net_cents", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("review_reasons", sa.String(200), nullable=False),
        sa.Column("external_id", sa.String(100)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_payout_user_key"),
        sa.CheckConstraint("gross_cents > 0 AND net_cents = gross_cents - fee_cents AND fee_cents >= 0", name="ck_payout_amounts"),
    )
    op.create_index("ix_payouts_user_id", "payouts", ["user_id"])
    op.create_table(
        "ledger_entries",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("amount_micros", sa.BigInteger(), nullable=False),
        sa.Column("bytes_credited", sa.BigInteger(), nullable=False),
        sa.Column("day", sa.Date()),
        sa.Column("usage_report_id", sa.BigInteger(), sa.ForeignKey("usage_reports.id"), unique=True),
        sa.Column("payout_id", sa.Uuid(), sa.ForeignKey("payouts.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.UniqueConstraint("payout_id", "kind", name="uq_ledger_payout_kind"),
        sa.CheckConstraint("(kind = 'earning' AND amount_micros >= 0) OR (kind = 'payout_reserve' AND amount_micros < 0) "
                           "OR (kind = 'payout_reversal' AND amount_micros > 0)", name="ck_ledger_kind_sign"),
    )
    op.create_index("ix_ledger_user_id_id", "ledger_entries", ["user_id", "id"])
    op.create_index("ix_ledger_user_day", "ledger_entries", ["user_id", "day"])
    op.create_table(
        "payout_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("payout_id", sa.Uuid(), sa.ForeignKey("payouts.id"), nullable=False),
        sa.Column("from_status", sa.String(20)),
        sa.Column("to_status", sa.String(20), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("note", sa.String(200)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
    )
    op.create_index("ix_payout_events_payout_id", "payout_events", ["payout_id"])

    if op.get_bind().dialect.name == "postgresql":
        # History tables are append-only: block UPDATE and DELETE at the database level.
        op.execute("""
            CREATE FUNCTION forbid_row_mutation() RETURNS trigger AS $$
            BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END;
            $$ LANGUAGE plpgsql
        """)
        for table in ("ledger_entries", "consent_records", "usage_reports", "payout_events"):
            op.execute(f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table} "
                       "FOR EACH ROW EXECUTE FUNCTION forbid_row_mutation()")


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        for table in ("ledger_entries", "consent_records", "usage_reports", "payout_events"):
            op.execute(f"DROP TRIGGER IF EXISTS {table}_append_only ON {table}")
        op.execute("DROP FUNCTION IF EXISTS forbid_row_mutation()")
    for table in ("payout_events", "ledger_entries", "payouts", "usage_reports", "consent_records", "sharing_settings", "partners"):
        op.drop_table(table)
