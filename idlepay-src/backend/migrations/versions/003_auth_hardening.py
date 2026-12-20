"""TOTP replay tracking, grace-expiry index, and unique email index matching the model."""
from alembic import op
import sqlalchemy as sa

revision = "003_auth_hardening"
down_revision = "002_auth_security"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("totp_last_used_step", sa.BigInteger(), nullable=True))
    op.create_index("ix_refresh_tokens_grace_until", "refresh_tokens", ["grace_until"])
    # The model declares one UNIQUE index named ix_users_email. 001 created a
    # unique constraint plus a separate non-unique index; replace both.
    op.drop_index("ix_users_email", table_name="users")
    op.drop_constraint("uq_users_email", "users", type_="unique")
    op.create_index("ix_users_email", "users", ["email"], unique=True)


def downgrade():
    op.drop_index("ix_users_email", table_name="users")
    op.create_unique_constraint("uq_users_email", "users", ["email"])
    op.create_index("ix_users_email", "users", ["email"], unique=False)
    op.drop_index("ix_refresh_tokens_grace_until", table_name="refresh_tokens")
    op.drop_column("users", "totp_last_used_step")
