import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, GUID, JSONType
from app.models.tenant import utcnow


class DataSource(Base):
    __tablename__ = "data_sources"
    __table_args__ = (
        Index("ix_data_sources_tenant_id", "tenant_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    source_name: Mapped[str] = mapped_column(String(150), nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)  # csv_upload | xlsx_upload | pos_api
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    configuration_metadata: Mapped[dict | None] = mapped_column(JSONType(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ImportJob(Base):
    __tablename__ = "import_jobs"
    __table_args__ = (
        Index("ix_import_jobs_tenant_created", "tenant_id", "created_at"),
        Index("ix_import_jobs_tenant_hash", "tenant_id", "file_sha256"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    outlet_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("outlets.id", ondelete="SET NULL"), nullable=True)
    data_source_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(16), nullable=False)  # csv | xlsx
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    import_type: Mapped[str] = mapped_column(String(40), nullable=False)  # product_master | historical_sales | current_inventory
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="uploaded")
    detected_headers: Mapped[list | None] = mapped_column(JSONType(), nullable=True)
    column_mapping: Mapped[dict | None] = mapped_column(JSONType(), nullable=True)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warning_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    successful_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processing_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    errors = relationship("ImportError", back_populates="import_job", cascade="all, delete-orphan")
    staged_rows = relationship("ImportStagedRow", back_populates="import_job", cascade="all, delete-orphan")


class ImportError(Base):
    __tablename__ = "import_errors"
    __table_args__ = (
        Index("ix_import_errors_job", "tenant_id", "import_job_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    import_job_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("import_jobs.id", ondelete="CASCADE"), nullable=False)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    field_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_code: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="error")  # error | warning | duplicate
    error_message: Mapped[str] = mapped_column(Text, nullable=False)
    raw_row_json: Mapped[dict | None] = mapped_column(JSONType(), nullable=True)

    import_job = relationship("ImportJob", back_populates="errors")


class ImportStagedRow(Base):
    __tablename__ = "import_staged_rows"
    __table_args__ = (
        Index("ix_import_staged_job_row", "tenant_id", "import_job_id", "row_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    import_job_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("import_jobs.id", ondelete="CASCADE"), nullable=False)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_data: Mapped[dict] = mapped_column(JSONType(), nullable=False)
    normalized_data: Mapped[dict | None] = mapped_column(JSONType(), nullable=True)
    validation_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")  # pending | valid | warning | error | duplicate
    idempotency_key: Mapped[str | None] = mapped_column(String(255), nullable=True)

    import_job = relationship("ImportJob", back_populates="staged_rows")
