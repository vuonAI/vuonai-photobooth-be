"""Admin-only SePay connectivity and payment reconciliation endpoints."""

from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from ...database.database import engine
from ...database.models import PaymentOrder, PaymentRefund, PaymentTransaction, PaymentUse
from ...services.payment_state import apply_unmatched_transaction_to_order
from ...services.sepay import SepayAPIError, list_bank_accounts

router = APIRouter(prefix="/sepay", tags=["admin", "sepay"])


class CreateRefundRequest(BaseModel):
    amount: int | None = Field(default=None, ge=1)


class FailRefundRequest(BaseModel):
    failure_code: str = Field(min_length=3, max_length=64)


class LinkTransactionRequest(BaseModel):
    invoice_number: str = Field(min_length=8, max_length=64)


def _entitlement_from_uses(order: PaymentOrder) -> str:
    if order.remaining_uses <= 0:
        return "exhausted"
    return "available" if order.remaining_uses >= order.total_uses else "partially_used"


@router.get("/connection")
def sepay_connection():
    try:
        mode, bank_accounts = list_bank_accounts()
    except SepayAPIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"connected": True, "mode": mode, "bank_accounts": bank_accounts}


@router.get("/payment-orders")
def list_payment_orders(status: str | None = None, limit: int = Query(default=100, ge=1, le=500)):
    with Session(engine) as session:
        query = select(PaymentOrder).order_by(desc(PaymentOrder.created_at)).limit(limit)
        if status:
            query = query.where(PaymentOrder.status == status)
        orders = session.scalars(query).all()
        return [
            {
                "invoice_number": order.invoice_number,
                "action": order.action,
                "amount": order.amount,
                "paid_amount": order.paid_amount,
                "refunded_amount": order.refunded_amount,
                "payment_status": order.status,
                "total_uses": order.total_uses,
                "entitlement_status": order.entitlement_status,
                "fulfillment_status": order.fulfillment_status,
                "failure_code": order.failure_code,
                "remaining_uses": order.remaining_uses,
                "created_at": order.created_at.isoformat() if order.created_at else None,
                "expires_at": order.expires_at.isoformat() if order.expires_at else None,
                "paid_at": order.paid_at.isoformat() if order.paid_at else None,
            }
            for order in orders
        ]


@router.get("/payment-transactions")
def list_payment_transactions(
    status: str | None = None,
    invoice_number: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
):
    with Session(engine) as session:
        query = select(PaymentTransaction).order_by(desc(PaymentTransaction.created_at)).limit(limit)
        if status:
            query = query.where(PaymentTransaction.status == status)
        if invoice_number:
            query = query.where(PaymentTransaction.invoice_number == invoice_number)
        transactions = session.scalars(query).all()
        return [
            {
                "id": transaction.id,
                "invoice_number": transaction.invoice_number,
                "sepay_transaction_id": transaction.sepay_transaction_id,
                "reference_code": transaction.reference_code,
                "payment_code": transaction.payment_code,
                "transfer_type": transaction.transfer_type,
                "amount": transaction.amount,
                "bank_code": transaction.bank_code,
                "account_number": transaction.account_number,
                "transaction_at": transaction.transaction_at.isoformat() if transaction.transaction_at else None,
                "source": transaction.source,
                "status": transaction.status,
                "failure_code": transaction.failure_code,
                "applied_to_order": transaction.applied_to_order,
                "created_at": transaction.created_at.isoformat() if transaction.created_at else None,
            }
            for transaction in transactions
        ]


@router.get("/payment-refunds")
def list_payment_refunds(status: str | None = None, limit: int = Query(default=100, ge=1, le=500)):
    with Session(engine) as session:
        query = select(PaymentRefund).order_by(desc(PaymentRefund.requested_at)).limit(limit)
        if status:
            query = query.where(PaymentRefund.status == status)
        refunds = session.scalars(query).all()
        return [
            {
                "refund_number": refund.refund_number,
                "invoice_number": refund.invoice_number,
                "amount": refund.amount,
                "refunded_amount": refund.refunded_amount,
                "status": refund.status,
                "failure_code": refund.failure_code,
                "requested_at": refund.requested_at.isoformat() if refund.requested_at else None,
                "completed_at": refund.completed_at.isoformat() if refund.completed_at else None,
                "sepay_transaction_id": refund.sepay_transaction_id,
            }
            for refund in refunds
        ]


@router.get("/payment-uses")
def list_payment_uses(status: str | None = None, invoice_number: str | None = None, limit: int = Query(default=100, ge=1, le=500)):
    with Session(engine) as session:
        query = select(PaymentUse).order_by(desc(PaymentUse.created_at)).limit(limit)
        if status:
            query = query.where(PaymentUse.status == status)
        if invoice_number:
            query = query.where(PaymentUse.invoice_number == invoice_number)
        uses = session.scalars(query).all()
        return [
            {
                "id": use.id,
                "invoice_number": use.invoice_number,
                "action": use.action,
                "status": use.status,
                "failure_code": use.failure_code,
                "credit_restored": use.credit_restored,
                "created_at": use.created_at.isoformat() if use.created_at else None,
                "started_at": use.started_at.isoformat() if use.started_at else None,
                "finished_at": use.finished_at.isoformat() if use.finished_at else None,
            }
            for use in uses
        ]


@router.post("/payment-orders/{invoice_number}/refunds")
def create_refund_request(invoice_number: str, body: CreateRefundRequest):
    with Session(engine) as session, session.begin():
        order = session.get(PaymentOrder, invoice_number)
        if order is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn thanh toán")
        if order.status not in {"paid", "partially_refunded", "refund_pending", "overpaid"}:
            raise HTTPException(status_code=409, detail="Đơn chưa ở trạng thái có thể hoàn tiền")
        pending_amount = session.scalar(
            select(func.coalesce(func.sum(PaymentRefund.amount - PaymentRefund.refunded_amount), 0)).where(
                PaymentRefund.invoice_number == invoice_number,
                PaymentRefund.status.in_(["refund_pending", "partially_refunded"]),
            )
        )
        refundable = order.paid_amount - order.refunded_amount - int(pending_amount or 0)
        amount = body.amount if body.amount is not None else refundable
        if amount <= 0 or amount > refundable:
            raise HTTPException(status_code=409, detail=f"Số tiền hoàn vượt số tiền còn có thể hoàn ({max(refundable, 0)} VND)")

        refund = PaymentRefund(
            refund_number=f"RFD{uuid4().hex[:16].upper()}",
            invoice_number=invoice_number,
            amount=amount,
            refunded_amount=0,
            status="refund_pending",
        )
        session.add(refund)
        if order.entitlement_status_before_refund is None:
            order.entitlement_status_before_refund = order.entitlement_status
        order.status = "refund_pending"
        order.entitlement_status = "suspended"
        order.failure_code = None
        return {
            "refund_number": refund.refund_number,
            "invoice_number": invoice_number,
            "amount": amount,
            "status": refund.status,
            "transfer_description": invoice_number,
            "instruction": "Chuyển khoản hoàn tiền thủ công và ghi mã đơn trong nội dung để webhook đối soát.",
        }


@router.post("/payment-refunds/{refund_number}/fail")
def fail_refund_request(refund_number: str, body: FailRefundRequest):
    with Session(engine) as session, session.begin():
        refund = session.get(PaymentRefund, refund_number)
        if refund is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy yêu cầu hoàn tiền")
        if refund.status not in {"refund_pending", "partially_refunded"}:
            raise HTTPException(status_code=409, detail="Yêu cầu hoàn tiền đã kết thúc")
        order = session.get(PaymentOrder, refund.invoice_number)
        refund.status = "refund_failed"
        refund.failure_code = body.failure_code
        if order:
            pending_amount = session.scalar(
                select(func.coalesce(func.sum(PaymentRefund.amount - PaymentRefund.refunded_amount), 0)).where(
                    PaymentRefund.invoice_number == refund.invoice_number,
                    PaymentRefund.status.in_(["refund_pending", "partially_refunded"]),
                )
            )
            if not pending_amount:
                order.failure_code = body.failure_code
                net_received = order.paid_amount - order.refunded_amount
                if net_received <= 0:
                    order.status = "refunded"
                    order.entitlement_status = "revoked"
                    order.entitlement_status_before_refund = None
                elif net_received == order.amount:
                    order.status = "paid"
                    order.entitlement_status = order.entitlement_status_before_refund or _entitlement_from_uses(order)
                    order.entitlement_status_before_refund = None
                elif net_received > order.amount:
                    order.status = "overpaid"
                    order.entitlement_status = order.entitlement_status_before_refund or "not_granted"
                    order.entitlement_status_before_refund = None
                else:
                    order.status = "partially_refunded"
                    order.entitlement_status = "suspended"
        return {"refund_number": refund_number, "status": refund.status, "failure_code": refund.failure_code}


@router.post("/payment-transactions/{transaction_id}/link")
def link_payment_transaction(transaction_id: int, body: LinkTransactionRequest):
    try:
        state = apply_unmatched_transaction_to_order(transaction_id, body.invoice_number)
    except ValueError as exc:
        message = str(exc)
        code = 404 if message in {"transaction_not_found", "order_not_found"} else 409
        raise HTTPException(status_code=code, detail=message) from exc
    return {"transaction_id": transaction_id, "invoice_number": body.invoice_number, "status": state}


@router.post("/payment-orders/{invoice_number}/review/confirm-paid")
def confirm_reviewed_payment(invoice_number: str):
    with Session(engine) as session, session.begin():
        order = session.get(PaymentOrder, invoice_number)
        if order is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn thanh toán")
        if order.status != "review_required" or order.paid_amount != order.amount:
            raise HTTPException(status_code=409, detail="Chỉ xác nhận thủ công khi đơn cần rà soát và đã nhận đúng đủ tiền")
        order.status = "paid"
        order.failure_code = None
        order.paid_at = order.paid_at or datetime.now(UTC)
        order.entitlement_status = (
            "exhausted" if order.remaining_uses <= 0 else "available" if order.remaining_uses >= order.total_uses else "partially_used"
        )
        entitlement_status = order.entitlement_status
    return {"invoice_number": invoice_number, "payment_status": "paid", "entitlement_status": entitlement_status}


@router.post("/payment-orders/{invoice_number}/cancel")
def cancel_unpaid_order(invoice_number: str):
    with Session(engine) as session, session.begin():
        order = session.get(PaymentOrder, invoice_number)
        if order is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn thanh toán")
        if order.status != "pending" or order.paid_amount != 0:
            raise HTTPException(status_code=409, detail="Chỉ hủy được đơn chưa nhận khoản tiền nào")
        order.status = "cancelled"
        order.failure_code = "cancelled_by_admin"
    return {"invoice_number": invoice_number, "payment_status": "cancelled"}


@router.post("/payment-orders/{invoice_number}/reversal/request")
def request_payment_reversal(invoice_number: str):
    with Session(engine) as session, session.begin():
        order = session.get(PaymentOrder, invoice_number)
        if order is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn thanh toán")
        if order.status not in {"paid", "partially_refunded", "overpaid", "review_required"} or order.paid_amount <= order.refunded_amount:
            raise HTTPException(status_code=409, detail="Đơn không có khoản tiền còn có thể đảo")
        order.status = "reversal_pending"
        order.entitlement_status = "suspended"
        order.failure_code = "bank_reversal_pending"
        amount = order.paid_amount - order.refunded_amount
    return {
        "invoice_number": invoice_number,
        "payment_status": "reversal_pending",
        "amount": amount,
        "transfer_description": invoice_number,
        "instruction": "Hoàn khoản tiền bằng giao dịch tiền ra, ghi mã đơn trong nội dung để webhook đối soát.",
    }
