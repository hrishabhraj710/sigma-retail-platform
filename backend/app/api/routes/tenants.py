from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.core.security import hash_password
from app.models.tenant import Tenant, User
from app.schemas.auth import TenantOut, TenantUpdate, UserCreate, UserOut
from app.services.audit import record_audit_event

router = APIRouter(prefix="/tenants", tags=["Workspaces"])


@router.get("/current", response_model=TenantOut)
def get_current_tenant(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TenantOut:
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")
    return TenantOut.model_validate(tenant)


@router.patch("/current", response_model=TenantOut)
def update_current_tenant(
    payload: TenantUpdate,
    current_user: User = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> TenantOut:
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")
    if payload.business_name is not None:
        tenant.business_name = payload.business_name.strip()
    if payload.business_type is not None:
        tenant.business_type = payload.business_type.strip()

    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        action="tenant.updated",
        entity_type="tenant",
        entity_id=str(tenant.id),
    )
    db.commit()
    db.refresh(tenant)
    return TenantOut.model_validate(tenant)


@router.get("/users", response_model=List[UserOut])
def list_tenant_users(
    current_user: User = Depends(require_roles("owner", "admin", "operations_manager")),
    db: Session = Depends(get_db),
) -> List[UserOut]:
    users = (
        db.query(User)
        .filter(User.tenant_id == current_user.tenant_id)
        .order_by(User.created_at.asc())
        .all()
    )
    return [UserOut.model_validate(u) for u in users]


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_tenant_user(
    payload: UserCreate,
    current_user: User = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> UserOut:
    existing = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered.")

    user = User(
        tenant_id=current_user.tenant_id,
        name=payload.name.strip(),
        email=payload.email.lower().strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    db.flush()
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        action="user.created",
        entity_type="user",
        entity_id=str(user.id),
        metadata={"role": user.role},
    )
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)
