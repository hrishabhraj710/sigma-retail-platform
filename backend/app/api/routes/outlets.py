import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.tenant import Outlet, User
from app.schemas.catalog import OutletCreate, OutletOut, OutletUpdate
from app.services.audit import record_audit_event

router = APIRouter(prefix="/outlets", tags=["Outlets"])


@router.get("", response_model=List[OutletOut])
def list_outlets(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[OutletOut]:
    q = db.query(Outlet).filter(Outlet.tenant_id == current_user.tenant_id)
    if status_filter:
        q = q.filter(Outlet.status == status_filter)
    outlets = q.order_by(Outlet.created_at.asc()).all()
    return [OutletOut.model_validate(o) for o in outlets]


@router.post("", response_model=OutletOut, status_code=status.HTTP_201_CREATED)
def create_outlet(
    payload: OutletCreate,
    current_user: User = Depends(require_roles("owner", "admin", "operations_manager")),
    db: Session = Depends(get_db),
) -> OutletOut:
    code = payload.outlet_code.strip().upper()
    existing = (
        db.query(Outlet)
        .filter(Outlet.tenant_id == current_user.tenant_id, Outlet.outlet_code == code)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Outlet code '{code}' already exists in this workspace.",
        )

    outlet = Outlet(
        tenant_id=current_user.tenant_id,
        outlet_name=payload.outlet_name.strip(),
        outlet_code=code,
        address=payload.address.strip() if payload.address else None,
        city=payload.city.strip() if payload.city else None,
        status=payload.status,
    )
    db.add(outlet)
    db.flush()
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        action="outlet.created",
        entity_type="outlet",
        entity_id=str(outlet.id),
        metadata={"outlet_code": code},
    )
    db.commit()
    db.refresh(outlet)
    return OutletOut.model_validate(outlet)


@router.get("/{outlet_id}", response_model=OutletOut)
def get_outlet(
    outlet_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OutletOut:
    outlet = (
        db.query(Outlet)
        .filter(Outlet.id == outlet_id, Outlet.tenant_id == current_user.tenant_id)
        .first()
    )
    if not outlet:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outlet not found.")
    return OutletOut.model_validate(outlet)


@router.patch("/{outlet_id}", response_model=OutletOut)
def update_outlet(
    outlet_id: uuid.UUID,
    payload: OutletUpdate,
    current_user: User = Depends(require_roles("owner", "admin", "operations_manager")),
    db: Session = Depends(get_db),
) -> OutletOut:
    outlet = (
        db.query(Outlet)
        .filter(Outlet.id == outlet_id, Outlet.tenant_id == current_user.tenant_id)
        .first()
    )
    if not outlet:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outlet not found.")

    if payload.outlet_name is not None:
        outlet.outlet_name = payload.outlet_name.strip()
    if payload.address is not None:
        outlet.address = payload.address.strip() or None
    if payload.city is not None:
        outlet.city = payload.city.strip() or None
    if payload.status is not None:
        outlet.status = payload.status

    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        action="outlet.updated",
        entity_type="outlet",
        entity_id=str(outlet.id),
        metadata={"status": outlet.status},
    )
    db.commit()
    db.refresh(outlet)
    return OutletOut.model_validate(outlet)
