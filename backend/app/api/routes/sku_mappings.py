import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.catalog import Product
from app.models.intelligence import SkuMapping
from app.models.tenant import User
from app.services.sku_matching import approve_sku_mapping, reject_sku_mapping

router = APIRouter(prefix="/sku-mappings", tags=["SKU Matching"])


class ApproveMappingRequest(BaseModel):
    product_id: uuid.UUID


@router.get("", response_model=List[dict])
def list_sku_mappings(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict]:
    q = db.query(SkuMapping).filter(SkuMapping.tenant_id == current_user.tenant_id)
    if status_filter:
        q = q.filter(SkuMapping.status == status_filter)
    rows = q.order_by(SkuMapping.created_at.desc()).all()

    products = {
        p.id: p
        for p in db.query(Product).filter(Product.tenant_id == current_user.tenant_id).all()
    }
    return [
        {
            "id": str(m.id),
            "source_system": m.source_system,
            "source_sku": m.source_sku,
            "source_barcode": m.source_barcode,
            "source_product_name": m.source_product_name,
            "suggested_product_id": str(m.suggested_product_id) if m.suggested_product_id else None,
            "suggested_sku": products[m.suggested_product_id].sku
            if m.suggested_product_id and m.suggested_product_id in products
            else None,
            "suggested_name": products[m.suggested_product_id].product_name
            if m.suggested_product_id and m.suggested_product_id in products
            else None,
            "approved_product_id": str(m.approved_product_id) if m.approved_product_id else None,
            "approved_sku": products[m.approved_product_id].sku
            if m.approved_product_id and m.approved_product_id in products
            else None,
            "confidence_score": m.confidence_score,
            "match_reason": m.match_reason,
            "status": m.status,
            "created_at": m.created_at.isoformat(),
        }
        for m in rows
    ]


@router.post("/{mapping_id}/approve", response_model=dict)
def approve_mapping(
    mapping_id: uuid.UUID,
    payload: ApproveMappingRequest,
    current_user: User = Depends(
        require_roles("owner", "admin", "operations_manager", "procurement_manager")
    ),
    db: Session = Depends(get_db),
) -> dict:
    mapping = (
        db.query(SkuMapping)
        .filter(SkuMapping.id == mapping_id, SkuMapping.tenant_id == current_user.tenant_id)
        .first()
    )
    if not mapping:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="SKU mapping not found.")
    try:
        updated = approve_sku_mapping(
            db,
            tenant_id=current_user.tenant_id,
            user_id=current_user.id,
            mapping=mapping,
            product_id=payload.product_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return {"id": str(updated.id), "status": updated.status, "approved_product_id": str(updated.approved_product_id)}


@router.post("/{mapping_id}/reject", response_model=dict)
def reject_mapping(
    mapping_id: uuid.UUID,
    current_user: User = Depends(
        require_roles("owner", "admin", "operations_manager", "procurement_manager")
    ),
    db: Session = Depends(get_db),
) -> dict:
    mapping = (
        db.query(SkuMapping)
        .filter(SkuMapping.id == mapping_id, SkuMapping.tenant_id == current_user.tenant_id)
        .first()
    )
    if not mapping:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="SKU mapping not found.")
    updated = reject_sku_mapping(
        db, tenant_id=current_user.tenant_id, user_id=current_user.id, mapping=mapping
    )
    return {"id": str(updated.id), "status": updated.status}
