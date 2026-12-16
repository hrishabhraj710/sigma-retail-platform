import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

ImportType = Literal["product_master", "historical_sales", "current_inventory"]


class ImportUploadResponse(BaseModel):
    id: uuid.UUID
    file_name: str
    file_type: str
    file_size_bytes: int
    import_type: str
    status: str
    total_rows: int
    detected_headers: List[str]
    suggested_mapping: Dict[str, Optional[str]]
    created_at: datetime


class ImportPreviewResponse(BaseModel):
    id: uuid.UUID
    file_name: str
    file_type: str
    import_type: str
    status: str
    total_rows: int
    detected_headers: List[str]
    column_mapping: Dict[str, Optional[str]]
    canonical_fields: List[Dict[str, Any]]
    preview_rows: List[Dict[str, Any]]


class ImportValidateRequest(BaseModel):
    column_mapping: Dict[str, Optional[str]]


class ImportErrorOut(BaseModel):
    id: uuid.UUID
    row_number: int
    field_name: Optional[str]
    error_code: str
    severity: str
    error_message: str
    raw_row_json: Optional[Dict[str, Any]] = None

    model_config = {"from_attributes": True}


class ImportValidationSummary(BaseModel):
    id: uuid.UUID
    status: str
    total_rows: int
    valid_rows: int
    warning_rows: int
    failed_rows: int
    duplicate_rows: int
    ready_to_import_rows: int
    errors: List[ImportErrorOut]
    sample_rows: List[Dict[str, Any]]


class ImportConfirmResponse(BaseModel):
    id: uuid.UUID
    status: str
    import_type: str
    total_rows: int
    successful_rows: int
    failed_rows: int
    duplicate_rows: int
    warning_rows: int
    processing_duration_ms: int
    completed_at: datetime


class ImportJobOut(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    outlet_id: Optional[uuid.UUID]
    file_name: str
    file_type: str
    file_size_bytes: int
    import_type: str
    status: str
    total_rows: int
    valid_rows: int
    warning_rows: int
    successful_rows: int
    failed_rows: int
    duplicate_rows: int
    processing_duration_ms: Optional[int]
    created_at: datetime
    completed_at: Optional[datetime]

    model_config = {"from_attributes": True}


class PaginatedImportJobs(BaseModel):
    items: List[ImportJobOut]
    total: int
    page: int
    page_size: int


class DashboardOverviewOut(BaseModel):
    outlets_count: int
    active_outlets_count: int
    active_skus_count: int
    sales_transactions_count: int
    sales_total_revenue: Decimal
    inventory_snapshots_count: int
    latest_inventory_snapshot_at: Optional[datetime]
    latest_import: Optional[ImportJobOut]
    data_quality: Dict[str, Any]
    recent_activity: List[Dict[str, Any]]
