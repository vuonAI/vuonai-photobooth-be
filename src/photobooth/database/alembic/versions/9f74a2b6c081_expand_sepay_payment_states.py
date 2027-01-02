"""Expand SePay payment lifecycle and add transaction/refund ledgers."""

import sqlalchemy as sa
from alembic import op

revision = "9f74a2b6c081"
down_revision = "d43a6d0c81b2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("paymentorders") as batch_op:
        batch_op.alter_column("status", existing_type=sa.String(16), type_=sa.String(32), existing_nullable=False)
        batch_op.alter_column("sepay_transaction_id", existing_type=sa.String(64), type_=sa.String(128), existing_nullable=True)
        batch_op.add_column(sa.Column("total_uses", sa.Integer(), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("paid_amount", sa.Integer(), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("refunded_amount", sa.Integer(), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("entitlement_status", sa.String(32), nullable=False, server_default="not_granted"))
        batch_op.add_column(sa.Column("entitlement_status_before_refund", sa.String(32), nullable=True))
        batch_op.add_column(sa.Column("fulfillment_status", sa.String(32), nullable=False, server_default="not_started"))
        batch_op.add_column(sa.Column("failure_code", sa.String(64), nullable=True))
        batch_op.add_column(sa.Column("receiving_bank_code", sa.String(32), nullable=True))
        batch_op.add_column(sa.Column("receiving_account_number", sa.String(64), nullable=True))
        batch_op.add_column(sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_index("ix_paymentorders_entitlement_status", ["entitlement_status"])
        batch_op.create_index("ix_paymentorders_fulfillment_status", ["fulfillment_status"])
        batch_op.create_index("ix_paymentorders_expires_at", ["expires_at"])

    op.execute("UPDATE paymentorders SET paid_amount = amount WHERE status IN ('paid', 'consumed')")
    op.execute("UPDATE paymentorders SET total_uses = CASE action WHEN 'hoa_trang' THEN 4 WHEN 'tet' THEN 6 ELSE remaining_uses END")
    op.execute(
        """UPDATE paymentorders SET entitlement_status = CASE
            WHEN status = 'consumed' OR (status = 'paid' AND remaining_uses = 0) THEN 'exhausted'
            WHEN status = 'paid' THEN 'available'
            ELSE 'not_granted'
        END"""
    )
    op.execute("UPDATE paymentorders SET status = 'paid' WHERE status = 'consumed'")

    op.create_table(
        "paymenttransactions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("dedupe_key", sa.String(64), nullable=False),
        sa.Column("invoice_number", sa.String(64), nullable=True),
        sa.Column("sepay_transaction_id", sa.String(128), nullable=True),
        sa.Column("reference_code", sa.String(128), nullable=True),
        sa.Column("payment_code", sa.String(64), nullable=True),
        sa.Column("transfer_type", sa.String(8), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("bank_code", sa.String(32), nullable=True),
        sa.Column("account_number", sa.String(64), nullable=True),
        sa.Column("transaction_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("failure_code", sa.String(64), nullable=True),
        sa.Column("applied_to_order", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("dedupe_key", name="uq_paymenttransactions_dedupe_key"),
    )
    op.create_index("ix_paymenttransactions_invoice_number", "paymenttransactions", ["invoice_number"])
    op.create_index("ix_paymenttransactions_sepay_transaction_id", "paymenttransactions", ["sepay_transaction_id"])
    op.create_index("ix_paymenttransactions_payment_code", "paymenttransactions", ["payment_code"])
    op.create_index("ix_paymenttransactions_status", "paymenttransactions", ["status"])

    op.create_table(
        "paymentrefunds",
        sa.Column("refund_number", sa.String(64), primary_key=True),
        sa.Column("invoice_number", sa.String(64), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("refunded_amount", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(32), nullable=False, server_default="refund_pending"),
        sa.Column("failure_code", sa.String(64), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sepay_transaction_id", sa.String(128), nullable=True),
        sa.ForeignKeyConstraint(["invoice_number"], ["paymentorders.invoice_number"]),
    )
    op.create_index("ix_paymentrefunds_invoice_number", "paymentrefunds", ["invoice_number"])
    op.create_index("ix_paymentrefunds_status", "paymentrefunds", ["status"])

    op.create_table(
        "paymentuses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("invoice_number", sa.String(64), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column("failure_code", sa.String(64), nullable=True),
        sa.Column("credit_restored", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["invoice_number"], ["paymentorders.invoice_number"]),
    )
    op.create_index("ix_paymentuses_invoice_number", "paymentuses", ["invoice_number"])
    op.create_index("ix_paymentuses_status", "paymentuses", ["status"])


def downgrade() -> None:
    op.drop_index("ix_paymentuses_status", table_name="paymentuses")
    op.drop_index("ix_paymentuses_invoice_number", table_name="paymentuses")
    op.drop_table("paymentuses")
    op.drop_index("ix_paymentrefunds_status", table_name="paymentrefunds")
    op.drop_index("ix_paymentrefunds_invoice_number", table_name="paymentrefunds")
    op.drop_table("paymentrefunds")
    op.drop_index("ix_paymenttransactions_status", table_name="paymenttransactions")
    op.drop_index("ix_paymenttransactions_payment_code", table_name="paymenttransactions")
    op.drop_index("ix_paymenttransactions_sepay_transaction_id", table_name="paymenttransactions")
    op.drop_index("ix_paymenttransactions_invoice_number", table_name="paymenttransactions")
    op.drop_table("paymenttransactions")
    with op.batch_alter_table("paymentorders") as batch_op:
        batch_op.drop_index("ix_paymentorders_expires_at")
        batch_op.drop_index("ix_paymentorders_fulfillment_status")
        batch_op.drop_index("ix_paymentorders_entitlement_status")
        batch_op.drop_column("expires_at")
        batch_op.drop_column("receiving_account_number")
        batch_op.drop_column("receiving_bank_code")
        batch_op.drop_column("failure_code")
        batch_op.drop_column("fulfillment_status")
        batch_op.drop_column("entitlement_status")
        batch_op.drop_column("entitlement_status_before_refund")
        batch_op.drop_column("refunded_amount")
        batch_op.drop_column("paid_amount")
        batch_op.drop_column("total_uses")
        batch_op.alter_column("sepay_transaction_id", existing_type=sa.String(128), type_=sa.String(64), existing_nullable=True)
        batch_op.alter_column("status", existing_type=sa.String(32), type_=sa.String(16), existing_nullable=False)
