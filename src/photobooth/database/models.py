import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, get_args

from sqlalchemy import UUID, Boolean, Enum, ForeignKey, Integer, String, event
from sqlalchemy.dialects.sqlite import JSON
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.sql import false, func

from .types import DimensionTypes, MediaitemTypes, PathType, UtcDateTime


class Base(DeclarativeBase):
    pass


class UsageStats(Base):
    __tablename__ = "usagestats"

    action_id: Mapped[str] = mapped_column(String(8), primary_key=True)
    action_type: Mapped[str] = mapped_column(String)
    count: Mapped[int] = mapped_column(Integer, default=0)
    last_used_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=func.now())


class ShareLimits(Base):
    __tablename__ = "sharelimits"

    action_id: Mapped[str] = mapped_column(String(8), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)
    last_used_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=func.now())


class PaymentOrder(Base):
    __tablename__ = "paymentorders"

    invoice_number: Mapped[str] = mapped_column(String(64), primary_key=True)
    action: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    total_uses: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    remaining_uses: Mapped[int] = mapped_column(Integer, nullable=False)
    paid_amount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    refunded_amount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    entitlement_status: Mapped[str] = mapped_column(String(32), nullable=False, default="not_granted", index=True)
    entitlement_status_before_refund: Mapped[str | None] = mapped_column(String(32), default=None)
    fulfillment_status: Mapped[str] = mapped_column(String(32), nullable=False, default="not_started", index=True)
    failure_code: Mapped[str | None] = mapped_column(String(64), default=None)
    receiving_bank_code: Mapped[str | None] = mapped_column(String(32), default=None)
    receiving_account_number: Mapped[str | None] = mapped_column(String(64), default=None)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=func.now())
    expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None, index=True)
    paid_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    sepay_order_id: Mapped[str | None] = mapped_column(String(64), default=None)
    sepay_transaction_id: Mapped[str | None] = mapped_column(String(128), default=None)


class PaymentTransaction(Base):
    __tablename__ = "paymenttransactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dedupe_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    invoice_number: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    sepay_transaction_id: Mapped[str | None] = mapped_column(String(128), default=None, index=True)
    reference_code: Mapped[str | None] = mapped_column(String(128), default=None)
    payment_code: Mapped[str | None] = mapped_column(String(64), default=None, index=True)
    transfer_type: Mapped[str] = mapped_column(String(8), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    bank_code: Mapped[str | None] = mapped_column(String(32), default=None)
    account_number: Mapped[str | None] = mapped_column(String(64), default=None)
    transaction_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    failure_code: Mapped[str | None] = mapped_column(String(64), default=None)
    applied_to_order: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=func.now())


class PaymentRefund(Base):
    __tablename__ = "paymentrefunds"

    refund_number: Mapped[str] = mapped_column(String(64), primary_key=True)
    invoice_number: Mapped[str] = mapped_column(ForeignKey("paymentorders.invoice_number"), nullable=False, index=True)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    refunded_amount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="refund_pending", index=True)
    failure_code: Mapped[str | None] = mapped_column(String(64), default=None)
    requested_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    sepay_transaction_id: Mapped[str | None] = mapped_column(String(128), default=None)


class PaymentUse(Base):
    __tablename__ = "paymentuses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    invoice_number: Mapped[str] = mapped_column(ForeignKey("paymentorders.invoice_number"), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    failure_code: Mapped[str | None] = mapped_column(String(64), default=None)
    credit_restored: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)


class Mediaitem(Base):
    __tablename__ = "mediaitems"

    rowid: Mapped[int] = mapped_column(Integer, system=True)  # used to get last item (https://stackoverflow.com/a/78857439)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, primary_key=True)
    media_type: Mapped[MediaitemTypes] = mapped_column(Enum(*get_args(MediaitemTypes)))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=func.now())

    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # used for cache invalidation/browser cache busting

    job_identifier: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), default=None)

    # the original as captured from camera. Defaults to false because phase2 items (collage, animations) to not have a captured original
    captured_original: Mapped[Path | None] = mapped_column(PathType, default=None)
    # processed full-dimension, filter pipeline applied
    processed: Mapped[Path] = mapped_column(PathType)

    pipeline_config: Mapped[dict[str, Any]] = mapped_column(JSON)  # json config of pipeline
    show_in_gallery: Mapped[bool] = mapped_column(Boolean, default=True)
    has_audio: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}> ({self.processed.name})"


@event.listens_for(Mediaitem, "before_update")
def increment_revision(mapper, connection, target):
    target.revision = (target.revision or 0) + 1


class Cacheditem(Base):
    __tablename__ = "cacheditems"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)

    # following are the unique combination to identify if a cached obj is avail or no
    mediaitem_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("mediaitems.id"), index=True)
    dimension: Mapped[DimensionTypes] = mapped_column(Enum(*get_args(DimensionTypes)), index=True)
    processed: Mapped[bool] = mapped_column(Boolean, index=True)

    # revision is used to detect if the original mediaitem was updated (new filter applied, or something)
    # originally (before v9) we used updated_at/created_at but it has only 1s accuracy and can cause problems on fast systems
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    filepath: Mapped[Path] = mapped_column(PathType)

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}> filepath: {self.filepath}, dimension: {self.dimension}"
