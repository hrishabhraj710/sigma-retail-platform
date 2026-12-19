import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, GUID, JSONType
from app.models.tenant import utcnow


class CatalogProduct(Base):
    __tablename__ = "catalog_products"
    __table_args__ = (
        UniqueConstraint("normalized_barcode", name="uq_catalog_products_norm_barcode"),
        Index("ix_catalog_products_barcode", "barcode"),
        Index("ix_catalog_products_name", "product_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    barcode: Mapped[str] = mapped_column(String(100), nullable=False)
    normalized_barcode: Mapped[str] = mapped_column(String(100), nullable=False)
    product_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    pack_size: Mapped[str | None] = mapped_column(String(64), nullable=True)
    unit: Mapped[str] = mapped_column(String(32), nullable=False, default="pcs")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str | None] = mapped_column(String(80), nullable=True)  # openfoodfacts/manual/import
    source_product_id: Mapped[str | None] = mapped_column(String(150), nullable=True)
    source_product_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unverified")  # unverified/verified/rejected/unknown
    last_lookup_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lookup_payload: Mapped[dict | None] = mapped_column(JSONType(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    images = relationship("CatalogProductImage", back_populates="catalog_product", cascade="all, delete-orphan")

    @property
    def primary_image(self):
        imgs = list(self.images or [])
        for img in imgs:
            if img.is_primary and img.verification_status in ("approved", "verified"):
                return img
        for img in imgs:
            if img.verification_status in ("approved", "verified"):
                return img
        return None

    @property
    def primary_image_url(self) -> str | None:
        img = self.primary_image
        return img.image_url if img else None

    @property
    def primary_image_source(self) -> str | None:
        img = self.primary_image
        return img.source_name if img else None

    @property
    def primary_image_attribution(self) -> str | None:
        img = self.primary_image
        return img.attribution if img else None


class CatalogProductImage(Base):
    __tablename__ = "catalog_product_images"
    __table_args__ = (
        Index("ix_catalog_product_images_product", "catalog_product_id"),
        Index("ix_catalog_product_images_primary", "catalog_product_id", "is_primary"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    catalog_product_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("catalog_products.id", ondelete="CASCADE"), nullable=False)
    image_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    storage_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    image_type: Mapped[str] = mapped_column(String(32), nullable=False, default="front")
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    source_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    license: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attribution: Mapped[str | None] = mapped_column(Text, nullable=True)
    uploaded_by_tenant_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="approved")  # approved/pending/rejected
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    catalog_product = relationship("CatalogProduct", back_populates="images")


class ProductImage(Base):
    __tablename__ = "product_images"
    __table_args__ = (
        Index("ix_product_images_tenant_product", "tenant_id", "product_id"),
        Index("ix_product_images_primary", "product_id", "is_primary"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    content_type: Mapped[str] = mapped_column(String(80), nullable=False, default="image/jpeg")
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    share_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="private")  # private/pending/approved/rejected
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    product = relationship("Product", back_populates="images")

    @property
    def file_url(self) -> str:
        from app.core.config import get_settings

        return f"{get_settings().PUBLIC_API_BASE_URL.rstrip('/')}/api/v1/products/images/{self.id}/file"


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("tenant_id", "sku", name="uq_products_tenant_sku"),
        Index("ix_products_tenant_id", "tenant_id"),
        Index("ix_products_tenant_barcode", "tenant_id", "barcode"),
        Index("ix_products_tenant_category", "tenant_id", "category"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    outlet_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("outlets.id", ondelete="SET NULL"), nullable=True)
    catalog_product_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("catalog_products.id", ondelete="SET NULL"), nullable=True)
    sku: Mapped[str] = mapped_column(String(100), nullable=False)
    barcode: Mapped[str | None] = mapped_column(String(100), nullable=True)
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    pack_size: Mapped[str | None] = mapped_column(String(64), nullable=True)
    unit_of_measure: Mapped[str] = mapped_column(String(32), nullable=False)
    selling_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    cost_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    image_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    image_source: Mapped[str | None] = mapped_column(String(120), nullable=True)
    image_attribution: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_system: Mapped[str | None] = mapped_column(String(80), nullable=True)
    source_record_id: Mapped[str | None] = mapped_column(String(150), nullable=True)
    last_import_job_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    tenant = relationship("Tenant", back_populates="products")
    catalog_product = relationship("CatalogProduct")
    images = relationship("ProductImage", back_populates="product", cascade="all, delete-orphan")
