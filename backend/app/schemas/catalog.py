import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field


class OutletCreate(BaseModel):
    outlet_name: str = Field(min_length=2, max_length=200)
    outlet_code: str = Field(min_length=1, max_length=64)
    address: Optional[str] = Field(default=None, max_length=500)
    city: Optional[str] = Field(default=None, max_length=120)
    status: Literal["active", "inactive"] = "active"


class OutletUpdate(BaseModel):
    outlet_name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    address: Optional[str] = Field(default=None, max_length=500)
    city: Optional[str] = Field(default=None, max_length=120)
    status: Optional[Literal["active", "inactive"]] = None


class OutletOut(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    outlet_name: str
    outlet_code: str
    address: Optional[str]
    city: Optional[str]
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ProductOut(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    outlet_id: Optional[uuid.UUID]
    sku: str
    barcode: Optional[str]
    product_name: str
    category: Optional[str]
    brand: Optional[str]
    unit_of_measure: str
    selling_price: Decimal
    cost_price: Decimal
    status: str
    source_system: Optional[str]
    source_record_id: Optional[str]
    last_import_job_id: Optional[uuid.UUID]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProductCreate(BaseModel):
    sku: str = Field(min_length=1, max_length=100)
    barcode: Optional[str] = Field(default=None, max_length=100)
    product_name: str = Field(min_length=1, max_length=255)
    category: Optional[str] = Field(default=None, max_length=120)
    brand: Optional[str] = Field(default=None, max_length=120)
    unit_of_measure: str = Field(min_length=1, max_length=32)
    selling_price: Decimal = Field(ge=0)
    cost_price: Decimal = Field(ge=0, default=Decimal("0.00"))
    outlet_id: Optional[uuid.UUID] = None
    status: Literal["active", "inactive"] = "active"


class PaginatedProducts(BaseModel):
    items: list[ProductOut]
    total: int
    page: int
    page_size: int
