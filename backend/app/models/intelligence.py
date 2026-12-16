import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, GUID, JSONType
from app.models.tenant import utcnow


class SkuMapping(Base):
    __tablename__ = "sku_mappings"
    __table_args__ = (
        Index("ix_sku_mappings_tenant_status", "tenant_id", "status"),
        Index("ix_sku_mappings_tenant_source", "tenant_id", "source_sku"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    import_job_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("import_jobs.id", ondelete="SET NULL"), nullable=True)
    source_system: Mapped[str] = mapped_column(String(80), nullable=False, default="csv_upload")
    source_sku: Mapped[str] = mapped_column(String(120), nullable=False)
    source_barcode: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source_product_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    suggested_product_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    approved_product_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    match_reason: Mapped[str] = mapped_column(String(255), nullable=False, default="unmatched")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_review")  # pending_review | approved | rejected
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class DemandForecast(Base):
    __tablename__ = "demand_forecasts"
    __table_args__ = (
        Index("ix_demand_forecasts_tenant_scope", "tenant_id", "outlet_id", "product_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    outlet_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    method: Mapped[str] = mapped_column(String(64), nullable=False)  # moving_average | exponential_smoothing
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)  # 7 | 14 | 30
    lookback_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    history_days_available: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    data_status: Mapped[str] = mapped_column(String(32), nullable=False)  # sufficient | insufficient_history
    avg_daily_demand: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    forecast_total_qty: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    historical_daily_json: Mapped[list | None] = mapped_column(JSONType(), nullable=True)
    daily_forecast_json: Mapped[list | None] = mapped_column(JSONType(), nullable=True)
    methodology_note: Mapped[str] = mapped_column(Text, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class InventoryRisk(Base):
    __tablename__ = "inventory_risks"
    __table_args__ = (
        Index("ix_inventory_risks_tenant_sev", "tenant_id", "severity", "risk_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    outlet_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    risk_type: Mapped[str] = mapped_column(String(48), nullable=False)  # stockout | overstock | slow_moving | sales_spike | sales_drop | insufficient_data
    severity: Mapped[str] = mapped_column(String(24), nullable=False)  # critical | high | medium | low
    supporting_metrics: Mapped[dict] = mapped_column(JSONType(), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ReplenishmentRecommendation(Base):
    __tablename__ = "replenishment_recommendations"
    __table_args__ = (
        Index("ix_replen_rec_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    outlet_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    forecast_demand_qty: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    current_stock_qty: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    safety_stock_qty: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    moq: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("1.00"))
    suggested_reorder_qty: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    expected_coverage_days: Mapped[Decimal | None] = mapped_column(Numeric(10, 1), nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")  # pending | approved | dismissed
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
