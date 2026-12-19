import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, GUID, JSONType
from app.models.tenant import utcnow


class SalesTransaction(Base):
    __tablename__ = "sales_transactions"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "outlet_id",
            "source_system",
            "source_transaction_id",
            name="uq_sales_tx_idempotency",
        ),
        Index("ix_sales_tx_tenant_outlet_ts", "tenant_id", "outlet_id", "transaction_timestamp"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    outlet_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False)
    source_system: Mapped[str] = mapped_column(String(80), nullable=False, default="csv_upload")
    source_transaction_id: Mapped[str] = mapped_column(String(150), nullable=False)
    transaction_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    import_job_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    items = relationship("SalesTransactionItem", back_populates="transaction", cascade="all, delete-orphan")


class SalesTransactionItem(Base):
    __tablename__ = "sales_transaction_items"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "transaction_id",
            "product_id",
            name="uq_sales_tx_item_tx_product",
        ),
        Index("ix_sales_tx_items_tenant_tx", "tenant_id", "transaction_id"),
        Index("ix_sales_tx_items_tenant_product", "tenant_id", "product_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    transaction_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("sales_transactions.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    discount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    transaction = relationship("SalesTransaction", back_populates="items")


class InventorySnapshot(Base):
    __tablename__ = "inventory_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "outlet_id",
            "product_id",
            "snapshot_timestamp",
            "source_system",
            name="uq_inventory_snapshot_idempotency",
        ),
        Index("ix_inv_snap_tenant_outlet_ts", "tenant_id", "outlet_id", "snapshot_timestamp"),
        Index("ix_inv_snap_tenant_product", "tenant_id", "product_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    outlet_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    quantity_on_hand: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    snapshot_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_system: Mapped[str] = mapped_column(String(80), nullable=False, default="csv_upload")
    import_job_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class InventoryBatch(Base):
    __tablename__ = "inventory_batches"
    __table_args__ = (
        Index("ix_inv_batch_tenant_outlet_product", "tenant_id", "outlet_id", "product_id"),
        Index("ix_inv_batch_tenant_expiry", "tenant_id", "expiry_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    outlet_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    batch_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    expiry_date = mapped_column(Date, nullable=True)
    quantity_on_hand: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, default=Decimal("0.0000"))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    source_system: Mapped[str] = mapped_column(String(80), nullable=False, default="manual_adjustment")
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_tenant_created", "tenant_id", "created_at"),
        Index("ix_audit_entity", "tenant_id", "entity_type", "entity_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(100), nullable=False)
    metadata_json: Mapped[dict | None] = mapped_column("metadata", JSONType(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
