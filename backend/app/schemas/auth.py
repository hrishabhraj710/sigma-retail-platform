import uuid
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field

RoleType = Literal[
    "owner",
    "admin",
    "operations_manager",
    "procurement_manager",
    "store_manager",
]


class SignUpRequest(BaseModel):
    business_name: str = Field(min_length=2, max_length=200)
    business_type: str = Field(default="supermarket", min_length=2, max_length=80)
    owner_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    initial_outlet_name: Optional[str] = Field(default=None, max_length=200)
    initial_outlet_code: Optional[str] = Field(default=None, max_length=64)
    initial_outlet_city: Optional[str] = Field(default=None, max_length=120)


class SignInRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    name: str
    email: EmailStr
    role: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class TenantOut(BaseModel):
    id: uuid.UUID
    business_name: str
    business_type: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    tenant: TenantOut


class TenantUpdate(BaseModel):
    business_name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    business_type: Optional[str] = Field(default=None, min_length=2, max_length=80)


class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: RoleType = "store_manager"
