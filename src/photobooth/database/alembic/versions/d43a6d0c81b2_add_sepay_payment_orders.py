"""Add SePay checkout orders for VuonAI paid AI actions."""

import sqlalchemy as sa
from alembic import op

revision = "d43a6d0c81b2"
down_revision = "c3f1a7d94e52"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "paymentorders",
        sa.Column("invoice_number", sa.String(64), primary_key=True),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("remaining_uses", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sepay_order_id", sa.String(64), nullable=True),
        sa.Column("sepay_transaction_id", sa.String(64), nullable=True),
    )
    op.create_index("ix_paymentorders_action", "paymentorders", ["action"])
    op.create_index("ix_paymentorders_status", "paymentorders", ["status"])


def downgrade() -> None:
    op.drop_index("ix_paymentorders_status", table_name="paymentorders")
    op.drop_index("ix_paymentorders_action", table_name="paymentorders")
    op.drop_table("paymentorders")
