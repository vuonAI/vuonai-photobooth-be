"""SePay QR checkout for paid AI actions in the VuonAI guest flow."""

import base64
import hashlib
import hmac
import json
import logging
import os
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import case, update
from sqlalchemy.orm import Session

from ...database.database import engine
from ...database.models import PaymentOrder, PaymentUse
from ...services.payment_state import expire_payment_order, record_sepay_transaction
from ...services.sepay import SepayAPIError, find_transactions, get_payment_qr_account

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/payments", tags=["payments"])

_ACTIONS = {
    "hoa_trang": {"title": "Hóa trang bằng AI", "price_env": "VUONAI_PRICE_HOA_TRANG_VND", "uses": 4},
    "tet": {"title": "Bộ 6 ảnh Tết bằng AI", "price_env": "VUONAI_PRICE_TET_VND", "uses": 6},
}
_CHECKOUT_URL = "https://pay-sandbox.sepay.vn/v1/checkout/init"


class CreatePaymentOrder(BaseModel):
    action: str
    return_url: str = Field(min_length=8, max_length=2048)


class CreateQrPaymentOrder(BaseModel):
    action: str


def _amount(action: str) -> int | None:
    price_env = str(_ACTIONS[action]["price_env"])
    raw = os.environ.get(price_env, "").strip()
    if not raw:
        return None
    try:
        amount = int(raw)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=f"Giá cấu hình {_ACTIONS[action]['price_env']} không hợp lệ") from exc
    if amount < 1000 or amount > 100_000_000:
        raise HTTPException(status_code=503, detail=f"Giá cấu hình {_ACTIONS[action]['price_env']} phải từ 1.000 đến 100.000.000 VND")
    return amount


def _order_expiration() -> datetime:
    raw_ttl = os.environ.get("VUONAI_PAYMENT_ORDER_TTL_MINUTES", "15").strip()
    try:
        ttl = int(raw_ttl)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail="VUONAI_PAYMENT_ORDER_TTL_MINUTES phải là số nguyên") from exc
    if not 1 <= ttl <= 1440:
        raise HTTPException(status_code=503, detail="VUONAI_PAYMENT_ORDER_TTL_MINUTES phải trong khoảng 1–1440")
    return datetime.now(UTC) + timedelta(minutes=ttl)


def _return_url(candidate: str, invoice: str, result: str) -> str:
    parsed = urlsplit(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
        raise HTTPException(status_code=400, detail="return_url không hợp lệ")
    origin = f"{parsed.scheme}://{parsed.netloc}"
    allowed = {item.strip().rstrip("/") for item in os.environ.get("VUONAI_PAYMENT_RETURN_ORIGINS", "").split(",") if item.strip()}
    allowed.update({"http://localhost:8080", "http://127.0.0.1:8080"})
    if origin.rstrip("/") not in allowed:
        raise HTTPException(status_code=400, detail="return_url phải cùng origin với màn hình khách hoặc nằm trong VUONAI_PAYMENT_RETURN_ORIGINS")
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query.update({"payment_order": invoice, "payment_result": result})
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(query), ""))


@router.get("/actions")
def payment_actions():
    return {
        action: {"title": config["title"], "price_vnd": _amount(action), "uses": config["uses"], "available": _amount(action) is not None}
        for action, config in _ACTIONS.items()
    }


@router.get("/environment")
def payment_environment():
    mode = os.environ.get("SEPAY_MODE", "sandbox").strip().lower()
    if mode not in {"sandbox", "live"}:
        raise HTTPException(status_code=503, detail="SEPAY_MODE phải là sandbox hoặc live")
    return {"mode": mode, "real_money": mode == "live"}


@router.post("/qr-orders")
def create_qr_payment_order(body: CreateQrPaymentOrder):
    if body.action not in _ACTIONS:
        raise HTTPException(status_code=400, detail="Gói thanh toán không tồn tại")
    mode = os.environ.get("SEPAY_MODE", "sandbox").strip().lower()
    if mode not in {"sandbox", "live"}:
        raise HTTPException(status_code=503, detail="SEPAY_MODE phải là sandbox hoặc live")
    if mode == "live" and not os.environ.get("SEPAY_BANK_WEBHOOK_SECRET", "").strip():
        raise HTTPException(status_code=503, detail="SEPAY_BANK_WEBHOOK_SECRET is required in live mode")
    price = _amount(body.action)
    if price is None:
        raise HTTPException(status_code=503, detail=f"Chưa cấu hình giá {_ACTIONS[body.action]['price_env']}")

    invoice = f"VAIPB{uuid4().hex[:16].upper()}"
    description = f"SEVQR {invoice}"
    expires_at = _order_expiration()
    try:
        account = get_payment_qr_account()
    except SepayAPIError as exc:
        raise HTTPException(status_code=503, detail=f"Không lấy được tài khoản ngân hàng SePay để tạo QR: {exc}") from exc
    qr_query = urlencode({"amount": price, "addInfo": description})
    qr_url = f"https://img.vietqr.io/image/{account['bank_code']}-{account['account_number']}-compact2.png?{qr_query}"

    with Session(engine) as session, session.begin():
        session.add(
            PaymentOrder(
                invoice_number=invoice,
                action=body.action,
                amount=price,
                status="pending",
                total_uses=_ACTIONS[body.action]["uses"],
                remaining_uses=_ACTIONS[body.action]["uses"],
                expires_at=expires_at,
                receiving_bank_code=account["bank_code"],
                receiving_account_number=account["account_number"],
            )
        )

    return {
        "invoice_number": invoice,
        "amount": price,
        "currency": "VND",
        "transfer_description": description,
        "qr_url": qr_url,
        "bank_code": account["bank_code"],
        "account_number": account["account_number"],
        "expires_at": expires_at.isoformat(),
        "total_uses": _ACTIONS[body.action]["uses"],
    }


@router.post("/sepay/bank-webhook")
async def sepay_bank_webhook(request: Request):
    expected_secret = os.environ.get("SEPAY_BANK_WEBHOOK_SECRET", "").strip()
    mode = os.environ.get("SEPAY_MODE", "sandbox").strip().lower()
    if mode not in {"sandbox", "live"}:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="SEPAY_MODE must be sandbox or live")
    if not expected_secret and mode != "sandbox":
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="SEPAY_BANK_WEBHOOK_SECRET is required outside sandbox mode")

    try:
        raw_body = await request.body()
        if expected_secret:
            signature = request.headers.get("x-sepay-signature", "")
            timestamp = request.headers.get("x-sepay-timestamp", "")
            authorization = request.headers.get("authorization", "")
            custom_key = request.headers.get("x-secret-key", "")
            if signature and timestamp:
                try:
                    signed_at = int(timestamp)
                except ValueError as exc:
                    raise HTTPException(status_code=401, detail="Invalid webhook timestamp") from exc
                if abs(int(time.time()) - signed_at) > 300:
                    raise HTTPException(status_code=401, detail="Webhook timestamp expired")
                digest = hmac.new(expected_secret.encode(), timestamp.encode() + b"." + raw_body, hashlib.sha256).hexdigest()
                if not hmac.compare_digest(signature, f"sha256={digest}"):
                    raise HTTPException(status_code=401, detail="Webhook signature verification failed")
            elif authorization.startswith("Apikey "):
                if not hmac.compare_digest(authorization[7:], expected_secret):
                    raise HTTPException(status_code=401, detail="Webhook API key verification failed")
            elif custom_key:
                if not hmac.compare_digest(custom_key, expected_secret):
                    raise HTTPException(status_code=401, detail="Webhook API key verification failed")
            else:
                raise HTTPException(status_code=401, detail="Missing SePay webhook authentication")
        payload = json.loads(raw_body)
        if not isinstance(payload, dict):
            raise TypeError
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail="SePay bank webhook payload không hợp lệ") from exc
    try:
        ledger_status = record_sepay_transaction(payload, "webhook")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="SePay bank webhook payload không hợp lệ") from exc
    if ledger_status in {"unmatched", "review_required", "overpaid"}:
        logger.warning("SePay webhook recorded with ledger state %s", ledger_status)
    return {"success": True}


@router.post("/orders")
def create_payment_order(body: CreatePaymentOrder):
    if body.action not in _ACTIONS:
        raise HTTPException(status_code=400, detail="Gói thanh toán không tồn tại")
    price = _amount(body.action)
    if price is None:
        raise HTTPException(status_code=503, detail=f"Chưa cấu hình giá {_ACTIONS[body.action]['price_env']}")
    merchant = os.environ.get("SEPAY_MERCHANT_ID", "").strip()
    secret = os.environ.get("SEPAY_SECRET_KEY", "").strip()
    if not merchant or not secret:
        raise HTTPException(status_code=503, detail="Chưa cấu hình SEPAY_MERCHANT_ID và SEPAY_SECRET_KEY")
    if os.environ.get("SEPAY_ENV", "sandbox").lower() != "sandbox":
        raise HTTPException(status_code=503, detail="Luồng này chỉ bật SePay Sandbox")

    invoice = f"VAI-{uuid4().hex[:24].upper()}"
    description = f"VuonAI {_ACTIONS[body.action]['title']} {invoice}"[:255]
    success_url = _return_url(body.return_url, invoice, "success")
    error_url = _return_url(body.return_url, invoice, "error")
    cancel_url = _return_url(body.return_url, invoice, "cancel")
    fields = {
        "merchant": merchant,
        "operation": "PURCHASE",
        "payment_method": "BANK_TRANSFER",
        "order_amount": str(price),
        "currency": "VND",
        "order_invoice_number": invoice,
        "order_description": description,
        "success_url": success_url,
        "error_url": error_url,
        "cancel_url": cancel_url,
    }
    signing_names = (
        "merchant",
        "operation",
        "payment_method",
        "order_amount",
        "currency",
        "order_invoice_number",
        "order_description",
        "success_url",
        "error_url",
        "cancel_url",
    )
    message = ",".join(f"{name}={fields[name]}" for name in signing_names)
    fields["signature"] = base64.b64encode(hmac.new(secret.encode(), message.encode(), hashlib.sha256).digest()).decode()

    with Session(engine) as session, session.begin():
        session.add(
            PaymentOrder(
                invoice_number=invoice,
                action=body.action,
                amount=price,
                status="pending",
                total_uses=_ACTIONS[body.action]["uses"],
                remaining_uses=_ACTIONS[body.action]["uses"],
                expires_at=_order_expiration(),
            )
        )

    return {"invoice_number": invoice, "checkout_url": _CHECKOUT_URL, "fields": fields, "amount": price, "currency": "VND"}


@router.get("/orders/{invoice_number}")
def get_payment_order(invoice_number: str):
    _reconcile_payment_order(invoice_number)
    expire_payment_order(invoice_number)
    with Session(engine) as session:
        order = session.get(PaymentOrder, invoice_number)
    if order is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn thanh toán")
    return {
        "invoice_number": order.invoice_number,
        "action": order.action,
        "amount": order.amount,
        "paid_amount": order.paid_amount,
        "remaining_amount": max(order.amount - order.paid_amount, 0),
        "refunded_amount": order.refunded_amount,
        "status": order.status,
        "payment_status": order.status,
        "entitlement_status": order.entitlement_status,
        "fulfillment_status": order.fulfillment_status,
        "failure_code": order.failure_code,
        "total_uses": order.total_uses,
        "remaining_uses": order.remaining_uses,
        "expires_at": order.expires_at.isoformat() if order.expires_at else None,
    }


def _reconcile_payment_order(invoice_number: str) -> None:
    with Session(engine) as session:
        order = session.get(PaymentOrder, invoice_number)
        if order is None or order.status not in {
            "pending",
            "partially_paid",
            "expired",
            "review_required",
            "overpaid",
            "refund_pending",
            "partially_refunded",
            "reversal_pending",
        }:
            return

    try:
        _, transactions = find_transactions(invoice_number)
    except SepayAPIError as exc:
        logger.warning("Could not reconcile pending SePay order %s: %s", invoice_number, exc)
        error = str(exc).lower()
        failure_code = (
            "sepay_auth_failed"
            if "http 401" in error or "http 403" in error
            else "sepay_rate_limited"
            if "http 429" in error
            else "sepay_unavailable"
            if "connect" in error or "timeout" in error
            else "sepay_api_error"
        )
        with Session(engine) as session, session.begin():
            order = session.get(PaymentOrder, invoice_number)
            if order and order.status not in {"paid", "refunded", "reversed"}:
                order.failure_code = failure_code
        return

    with Session(engine) as session, session.begin():
        order = session.get(PaymentOrder, invoice_number)
        if order and order.failure_code and order.failure_code.startswith("sepay_"):
            order.failure_code = None
    for transaction in transactions:
        try:
            record_sepay_transaction(transaction, "reconciliation")
        except ValueError as exc:
            logger.warning("Ignoring invalid SePay transaction during reconciliation: %s", exc)


@router.post("/sepay/ipn")
async def sepay_ipn(request: Request):
    expected_secret = os.environ.get("SEPAY_IPN_SECRET_KEY", "").strip()
    if expected_secret and not hmac.compare_digest(request.headers.get("x-secret-key", ""), expected_secret):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="IPN authentication failed")
    if not expected_secret and os.environ.get("SEPAY_ENV", "sandbox").lower() != "sandbox":
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="SEPAY_IPN_SECRET_KEY is required outside sandbox mode")
    try:
        payload = await request.json()
        order_data = payload["order"]
        transaction = payload["transaction"]
        invoice = str(order_data["order_invoice_number"])
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=400, detail="IPN payload không hợp lệ") from exc

    if payload.get("notification_type") == "TRANSACTION_VOID":
        return {"success": True}
    if payload.get("notification_type") != "ORDER_PAID":
        return {"success": True}
    try:
        sent_at = int(payload["timestamp"])
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="IPN timestamp không hợp lệ") from exc
    if abs(int(datetime.now(UTC).timestamp()) - sent_at) > 300:
        raise HTTPException(status_code=401, detail="IPN đã hết thời hạn xác thực")
    try:
        order_amount = Decimal(str(order_data["order_amount"]))
        paid_amount = Decimal(str(transaction["transaction_amount"]))
    except (KeyError, InvalidOperation) as exc:
        raise HTTPException(status_code=400, detail="IPN amount không hợp lệ") from exc
    if (
        order_data.get("order_status") != "CAPTURED"
        or transaction.get("transaction_status") != "APPROVED"
        or order_data.get("order_currency") != "VND"
        or transaction.get("transaction_currency") != "VND"
        or order_amount != paid_amount
    ):
        raise HTTPException(status_code=400, detail="IPN không khớp trạng thái hoặc số tiền")

    with Session(engine) as session, session.begin():
        order = session.get(PaymentOrder, invoice)
        if order is None:
            logger.warning("SePay IPN for unknown invoice %s", invoice)
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn thanh toán")
        if order.amount != int(paid_amount):
            raise HTTPException(status_code=400, detail="Số tiền IPN không khớp đơn hàng")
        if order.status in {"pending", "partially_paid"} and (order.expires_at is None or datetime.now(UTC) <= order.expires_at):
            order.status = "paid"
            order.paid_amount = int(paid_amount)
            order.entitlement_status = "available"
            order.failure_code = None
            order.paid_at = datetime.now(UTC)
            order.sepay_order_id = str(order_data.get("order_id", ""))[:64] or None
            order.sepay_transaction_id = str(transaction.get("transaction_id", ""))[:128] or None
        else:
            order.status = "review_required"
            order.failure_code = "late_checkout_confirmation"
            order.paid_amount = max(order.paid_amount, int(paid_amount))
    return {"success": True}


def consume_payment_use(invoice_number: str, action: str) -> str | None:
    """Atomically consume one paid generation and return its auditable use ID."""
    if action not in _ACTIONS:
        return None
    use_id = str(uuid4())
    with Session(engine) as session, session.begin():
        result = session.execute(
            update(PaymentOrder)
            .where(
                PaymentOrder.invoice_number == invoice_number,
                PaymentOrder.action == action,
                PaymentOrder.status == "paid",
                PaymentOrder.entitlement_status.in_(["available", "partially_used"]),
                PaymentOrder.remaining_uses > 0,
            )
            .values(
                remaining_uses=PaymentOrder.remaining_uses - 1,
                entitlement_status=case((PaymentOrder.remaining_uses == 1, "exhausted"), else_="partially_used"),
            )
            .returning(PaymentOrder.invoice_number)
        )
        if result.scalar_one_or_none() is None:
            return None
        session.add(PaymentUse(id=use_id, invoice_number=invoice_number, action=action, status="queued"))
        order = session.get(PaymentOrder, invoice_number)
        if order:
            order.fulfillment_status = "queued"
    return use_id


def update_payment_use_status(invoice_number: str, use_id: str, next_status: str, failure_code: str | None = None) -> bool:
    transitions = {
        "queued": {"processing", "retryable_failure", "terminal_failure"},
        "processing": {"succeeded", "partial_success", "retryable_failure", "terminal_failure"},
    }
    if next_status not in {"processing", "succeeded", "partial_success", "retryable_failure", "terminal_failure"}:
        return False
    with Session(engine) as session, session.begin():
        use = session.get(PaymentUse, use_id)
        if use is None or use.invoice_number != invoice_number:
            return False
        if use.status == next_status:
            return True
        if next_status not in transitions.get(use.status, set()):
            return False
        order = session.get(PaymentOrder, invoice_number)
        if order is None:
            return False
        use.status = next_status
        use.failure_code = failure_code
        if next_status in {"succeeded", "partial_success", "retryable_failure", "terminal_failure"}:
            use.finished_at = datetime.now(UTC)
        if next_status == "processing":
            use.started_at = datetime.now(UTC)
        order.fulfillment_status = next_status
    return True


def refund_payment_use(invoice_number: str, use_id: str, failure_code: str = "ai_generation_failed") -> bool:
    with Session(engine) as session, session.begin():
        use = session.get(PaymentUse, use_id)
        order = session.get(PaymentOrder, invoice_number)
        if use is None or order is None or use.invoice_number != invoice_number:
            return False
        if use.credit_restored:
            return True
        if order.status != "paid" or use.status not in {"queued", "processing"}:
            return False
        order.remaining_uses += 1
        order.entitlement_status = "available" if order.remaining_uses >= order.total_uses else "partially_used"
        order.fulfillment_status = "retryable_failure"
        use.status = "retryable_failure"
        use.failure_code = failure_code
        use.credit_restored = True
        use.finished_at = datetime.now(UTC)
    return True
