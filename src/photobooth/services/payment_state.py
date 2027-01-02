"""Idempotent payment and refund state transitions for SePay bank transactions."""

import hashlib
import logging
import re
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database.database import engine
from ..database.models import PaymentOrder, PaymentRefund, PaymentTransaction

logger = logging.getLogger(__name__)
_INVOICE_PATTERN = re.compile(r"(?<![A-Z0-9])(?:VAIPB|VAI)[A-F0-9]{16}(?![A-Z0-9])", re.IGNORECASE)
_HO_CHI_MINH = timezone(timedelta(hours=7))


def parse_transaction(payload: dict, source: str) -> dict:
    """Normalize SePay webhook and API v2 transaction fields into one shape."""
    if "transferAmount" in payload:
        raw_amount = payload.get("transferAmount")
        transfer_type = str(payload.get("transferType", "")).lower()
        account_number = str(payload.get("accountNumber", "")).strip()
        bank_code = str(payload.get("gateway", "")).strip()
        content = str(payload.get("content", "") or "")
        reference_code = str(payload.get("referenceCode", "") or "").strip()
        provider_id = str(payload.get("id", "") or "").strip()
        transaction_date = payload.get("transactionDate")
    else:
        transfer_type = str(payload.get("transfer_type", "")).lower()
        raw_amount = payload.get("amount_in" if transfer_type == "in" else "amount_out")
        account_number = str(payload.get("account_number", "")).strip()
        bank_code = str(payload.get("bank_brand_name", "")).strip()
        content = str(payload.get("transaction_content", "") or "")
        reference_code = str(payload.get("reference_number", "") or "").strip()
        provider_id = str(payload.get("id", "") or "").strip()
        transaction_date = payload.get("transaction_date")

    try:
        amount_decimal = Decimal(str(raw_amount))
        if amount_decimal != amount_decimal.to_integral_value() or amount_decimal <= 0:
            raise InvalidOperation
        amount = int(amount_decimal)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("invalid_amount") from exc

    code = str(payload.get("code", "") or "").strip()
    match = _INVOICE_PATTERN.search(f"{code} {content}")
    invoice_number = match.group(0).upper() if match else None
    transaction_at = _parse_transaction_date(transaction_date)
    stable_reference = reference_code or provider_id
    if stable_reference:
        identity = f"{account_number}|{transfer_type}|{stable_reference}"
    else:
        identity = f"{account_number}|{transfer_type}|{amount}|{transaction_at}|{content.strip().upper()}"
    return {
        "dedupe_key": hashlib.sha256(identity.encode()).hexdigest(),
        "invoice_number": invoice_number,
        "sepay_transaction_id": provider_id or None,
        "reference_code": reference_code or None,
        "payment_code": code or (match.group(0).upper() if match else None),
        "transfer_type": transfer_type,
        "amount": amount,
        "bank_code": bank_code or None,
        "account_number": account_number or None,
        "transaction_at": transaction_at,
        "source": source,
    }


def record_sepay_transaction(payload: dict, source: str) -> str:
    """Persist and apply one SePay transfer. Returns the transaction ledger state."""
    transaction = parse_transaction(payload, source)
    try:
        with Session(engine) as session, session.begin():
            existing = session.scalar(select(PaymentTransaction).where(PaymentTransaction.dedupe_key == transaction["dedupe_key"]))
            if existing:
                return "duplicate"

            invoice = transaction["invoice_number"]
            order = session.get(PaymentOrder, invoice) if invoice else None
            row_status = "unmatched"
            failure_code = None
            applied_to_order = False
            if transaction["transfer_type"] not in {"in", "out"}:
                row_status, failure_code = "review_required", "invalid_transfer_type"
            elif not invoice:
                failure_code = "payment_code_missing"
            elif order is None:
                failure_code = "unknown_invoice"
            else:
                row_status = "review_required"
                if (
                    order.receiving_account_number
                    and transaction["account_number"]
                    and order.receiving_account_number != transaction["account_number"]
                ):
                    failure_code = "account_mismatch"
                    order.status = "review_required"
                    order.failure_code = failure_code
                    order.entitlement_status = "suspended"
                elif transaction["transfer_type"] == "in":
                    row_status, failure_code = _apply_incoming(order, transaction)
                    applied_to_order = True
                else:
                    row_status, failure_code = _apply_refund_transfer(session, order, transaction)
                    applied_to_order = row_status in {"refunded", "partially_refunded", "reversed"}

            ledger_row = PaymentTransaction(
                **transaction,
                status=row_status,
                failure_code=failure_code,
                applied_to_order=applied_to_order,
            )
            session.add(ledger_row)
            session.flush()
            return row_status
    except IntegrityError:
        # Two identical webhook/reconciliation deliveries may race on the unique dedupe key.
        logger.info("Ignored duplicate SePay transaction delivery")
        return "duplicate"


def apply_unmatched_transaction_to_order(transaction_id: int, invoice_number: str) -> str:
    """Admin-reviewed link for a valid incoming transfer that had no detected order code."""
    with Session(engine) as session, session.begin():
        transaction = session.get(PaymentTransaction, transaction_id)
        order = session.get(PaymentOrder, invoice_number)
        if transaction is None:
            raise ValueError("transaction_not_found")
        if order is None:
            raise ValueError("order_not_found")
        if transaction.applied_to_order:
            raise ValueError("transaction_already_applied")
        if transaction.transfer_type != "in":
            raise ValueError("transaction_is_not_incoming")
        if transaction.status not in {"unmatched", "review_required"}:
            raise ValueError("transaction_state_not_linkable")
        if order.receiving_account_number and transaction.account_number and order.receiving_account_number != transaction.account_number:
            raise ValueError("account_mismatch")

        normalized = {
            "amount": transaction.amount,
            "transaction_at": transaction.transaction_at,
            "sepay_transaction_id": transaction.sepay_transaction_id,
            "reference_code": transaction.reference_code,
        }
        state, failure_code = _apply_incoming(order, normalized)
        transaction.invoice_number = invoice_number
        transaction.status = state
        transaction.failure_code = failure_code
        transaction.applied_to_order = True
        return state


def expire_payment_order(invoice_number: str, now: datetime | None = None) -> None:
    now = now or datetime.now(UTC)
    with Session(engine) as session, session.begin():
        order = session.get(PaymentOrder, invoice_number)
        if order and order.status in {"pending", "partially_paid"} and order.expires_at is not None and _as_utc(order.expires_at) <= _as_utc(now):
            order.status = "expired"
            order.failure_code = "payment_timeout"


def _apply_incoming(order: PaymentOrder, transaction: dict) -> tuple[str, str | None]:
    payment_time = transaction["transaction_at"] or datetime.now(UTC)
    previous_status = order.status
    if order.status in {
        "cancelled",
        "refunded",
        "reversed",
        "refund_pending",
        "partially_refunded",
        "reversal_pending",
    }:
        order.status = "review_required"
        order.failure_code = "late_payment_after_terminal_state"
        order.paid_amount += transaction["amount"]
        return "review_required", order.failure_code

    is_late = order.expires_at is not None and _as_utc(payment_time) > _as_utc(order.expires_at)
    order.paid_amount += transaction["amount"]
    if is_late or previous_status == "review_required" or (previous_status == "expired" and is_late):
        order.status = "review_required"
        if is_late:
            order.failure_code = "late_payment"
        return "review_required", order.failure_code

    if order.paid_amount < order.amount:
        order.status = "expired" if previous_status == "expired" else "partially_paid"
        order.failure_code = "payment_timeout" if previous_status == "expired" else "underpaid"
        return "partially_paid", "underpaid"
    if order.paid_amount > order.amount:
        order.status = "overpaid"
        order.failure_code = "overpaid"
        return "overpaid", "overpaid"

    order.status = "paid"
    order.failure_code = None
    order.paid_at = datetime.now(UTC)
    if not order.sepay_transaction_id:
        order.sepay_transaction_id = (transaction["sepay_transaction_id"] or transaction["reference_code"] or "")[:128] or None
    if order.entitlement_status == "not_granted":
        order.entitlement_status = "available"
    return "accepted", None


def _apply_refund_transfer(session: Session, order: PaymentOrder, transaction: dict) -> tuple[str, str | None]:
    refundable_balance = order.paid_amount - order.refunded_amount
    if order.status == "reversal_pending":
        if transaction["amount"] == refundable_balance and refundable_balance > 0:
            order.refunded_amount += transaction["amount"]
            order.status = "reversed"
            order.entitlement_status = "revoked"
            order.failure_code = None
            return "reversed", None
        order.status = "review_required"
        order.failure_code = "reversal_amount_mismatch"
        order.entitlement_status = "suspended"
        return "review_required", order.failure_code

    outstanding_refunds = session.scalars(
        select(PaymentRefund)
        .where(
            PaymentRefund.invoice_number == order.invoice_number,
            PaymentRefund.status.in_(["refund_pending", "partially_refunded"]),
        )
        .order_by(PaymentRefund.requested_at, PaymentRefund.refund_number)
    ).all()
    refund = next((item for item in outstanding_refunds if item.amount - item.refunded_amount >= transaction["amount"]), None)
    if refund is None:
        order.status = "review_required"
        order.failure_code = "unexpected_outgoing_transfer"
        order.entitlement_status = "suspended"
        return "review_required", order.failure_code

    if transaction["amount"] > refundable_balance:
        order.status = "review_required"
        order.failure_code = "refund_exceeds_received_amount"
        order.entitlement_status = "suspended"
        return "review_required", order.failure_code

    refund.refunded_amount += transaction["amount"]
    refund.sepay_transaction_id = transaction["sepay_transaction_id"] or transaction["reference_code"]
    if refund.refunded_amount == refund.amount:
        refund.status = "refunded"
        refund.completed_at = datetime.now(UTC)
    else:
        refund.status = "partially_refunded"
    order.refunded_amount += transaction["amount"]
    remaining_refunds = session.scalar(
        select(PaymentRefund.amount - PaymentRefund.refunded_amount)
        .where(
            PaymentRefund.invoice_number == order.invoice_number,
            PaymentRefund.status.in_(["refund_pending", "partially_refunded"]),
        )
        .limit(1)
    )
    if remaining_refunds is not None and remaining_refunds > 0:
        order.status = "refund_pending"
        order.entitlement_status = "suspended"
        return refund.status, None
    net_received = order.paid_amount - order.refunded_amount
    if net_received <= 0:
        order.status = "refunded"
        order.entitlement_status = "revoked"
        order.entitlement_status_before_refund = None
        order.failure_code = None
    elif net_received == order.amount:
        order.status = "paid"
        prior_entitlement = order.entitlement_status_before_refund
        order.entitlement_status = prior_entitlement if prior_entitlement not in {None, "not_granted", "suspended"} else _entitlement_from_uses(order)
        order.entitlement_status_before_refund = None
        order.failure_code = None
    elif net_received > order.amount:
        order.status = "overpaid"
        order.entitlement_status = "suspended"
        order.failure_code = "overpaid"
    else:
        order.status = "partially_refunded"
        order.entitlement_status = "suspended"
    return refund.status, None


def _entitlement_from_uses(order: PaymentOrder) -> str:
    if order.remaining_uses <= 0:
        return "exhausted"
    return "available" if order.remaining_uses >= order.total_uses else "partially_used"


def _parse_transaction_date(value: object) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        raw = str(value).strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError:
            try:
                parsed = datetime.strptime(raw, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=_HO_CHI_MINH)
    return parsed.astimezone(UTC)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
