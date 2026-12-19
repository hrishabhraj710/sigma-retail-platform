import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.catalog import Product
from app.models.operations import InventorySnapshot
from app.models.tenant import Outlet, User
from app.schemas.catalog import PaginatedProducts, ProductCreate, ProductOut
from app.services.audit import record_audit_event

router = APIRouter(prefix="/products", tags=["Products"])


@router.get("", response_model=PaginatedProducts)
def list_products(
    search: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    outlet_id: Optional[uuid.UUID] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedProducts:
    q = db.query(Product).filter(Product.tenant_id == current_user.tenant_id)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Product.sku.ilike(term),
                Product.barcode.ilike(term),
                Product.product_name.ilike(term),
            )
        )
    if category:
        q = q.filter(Product.category == category)
    if outlet_id:
        q = q.filter(Product.outlet_id == outlet_id)
    if status_filter:
        q = q.filter(Product.status == status_filter)

    total = q.count()
    items = (
        q.order_by(Product.updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return PaginatedProducts(
        items=[ProductOut.model_validate(p) for p in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/categories", response_model=List[str])
def list_categories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[str]:
    rows = (
        db.query(Product.category)
        .filter(
            Product.tenant_id == current_user.tenant_id,
            Product.category.isnot(None),
            Product.category != "",
        )
        .distinct()
        .order_by(Product.category.asc())
        .all()
    )
    return [r[0] for r in rows if r[0]]


@router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    current_user: User = Depends(
        require_roles("owner", "admin", "operations_manager", "procurement_manager")
    ),
    db: Session = Depends(get_db),
) -> ProductOut:
    sku = payload.sku.strip()
    existing = (
        db.query(Product)
        .filter(Product.tenant_id == current_user.tenant_id, Product.sku == sku)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"SKU '{sku}' already exists in this workspace.",
        )

    barcode = payload.barcode.strip() if payload.barcode else None
    if barcode:
        existing_barcode = (
            db.query(Product)
            .filter(Product.tenant_id == current_user.tenant_id, Product.barcode == barcode)
            .first()
        )
        if existing_barcode:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Barcode '{barcode}' is already linked to {existing_barcode.product_name}.",
            )

    if payload.outlet_id is not None:
        outlet = (
            db.query(Outlet)
            .filter(
                Outlet.id == payload.outlet_id,
                Outlet.tenant_id == current_user.tenant_id,
            )
            .first()
        )
        if not outlet:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Outlet not found in this workspace.",
            )

    product = Product(
        tenant_id=current_user.tenant_id,
        outlet_id=payload.outlet_id,
        sku=sku,
        barcode=barcode,
        product_name=payload.product_name.strip(),
        category=payload.category.strip() if payload.category else None,
        brand=payload.brand.strip() if payload.brand else None,
        unit_of_measure=payload.unit_of_measure.strip().lower(),
        selling_price=payload.selling_price,
        cost_price=payload.cost_price,
        status=payload.status,
        source_system="manual_ui",
    )
    db.add(product)
    db.flush()
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        action="product.created",
        entity_type="product",
        entity_id=str(product.id),
        metadata={"sku": sku},
    )
    db.commit()
    db.refresh(product)
    return ProductOut.model_validate(product)


@router.get("/{product_id}", response_model=dict)
def get_product_detail(
    product_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    product = (
        db.query(Product)
        .filter(Product.id == product_id, Product.tenant_id == current_user.tenant_id)
        .first()
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

    snapshots = (
        db.query(InventorySnapshot, Outlet.outlet_code, Outlet.outlet_name)
        .join(Outlet, Outlet.id == InventorySnapshot.outlet_id)
        .filter(
            InventorySnapshot.tenant_id == current_user.tenant_id,
            InventorySnapshot.product_id == product.id,
        )
        .order_by(InventorySnapshot.snapshot_timestamp.desc())
        .limit(20)
        .all()
    )
    return {
        "product": ProductOut.model_validate(product),
        "recent_snapshots": [
            {
                "id": str(s.InventorySnapshot.id),
                "outlet_id": str(s.InventorySnapshot.outlet_id),
                "outlet_code": s.outlet_code,
                "outlet_name": s.outlet_name,
                "quantity_on_hand": str(s.InventorySnapshot.quantity_on_hand),
                "snapshot_timestamp": s.InventorySnapshot.snapshot_timestamp.isoformat(),
                "source_system": s.InventorySnapshot.source_system,
            }
            for s in snapshots
        ],
    }
