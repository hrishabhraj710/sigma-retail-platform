import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.catalog import Product
from app.models.procurement import (
    GoodsReceivedNote,
    InventoryMovement,
    PurchaseOrder,
    Supplier,
    SupplierProduct,
)
from app.models.tenant import Outlet, User
from app.services.audit import record_audit_event
from app.services.procurement_service import (
    create_draft_po_from_recommendation,
    create_purchase_order,
    get_procurement_dashboard,
    record_goods_receipt,
)

router = APIRouter(tags=["Procurement & Store Operations"])


class SupplierCreate(BaseModel):
    supplier_name: str = Field(min_length=2, max_length=200)
    supplier_code: str = Field(min_length=1, max_length=64)
    contact_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    payment_terms: Optional[str] = None
    default_lead_time_days: int = Field(default=3, ge=0, le=120)


class SupplierUpdate(BaseModel):
    supplier_name: Optional[str] = None
    contact_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    payment_terms: Optional[str] = None
    default_lead_time_days: Optional[int] = Field(default=None, ge=0, le=120)
    status: Optional[str] = Field(default=None, pattern="^(active|inactive)$")


class SupplierProductCreate(BaseModel):
    product_id: uuid.UUID
    supplier_sku: Optional[str] = None
    unit_cost: Decimal = Field(ge=0)
    lead_time_days: int = Field(default=3, ge=0, le=120)
    moq: Decimal = Field(default=Decimal("1.00"), ge=1)
    is_preferred: bool = False


class POItemIn(BaseModel):
    product_id: uuid.UUID
    ordered_qty: Decimal = Field(gt=0)
    unit_cost: Decimal = Field(ge=0)


class POCreate(BaseModel):
    outlet_id: uuid.UUID
    supplier_id: uuid.UUID
    expected_delivery_date: Optional[date] = None
    tax_rate_percent: Decimal = Field(default=Decimal("0.00"), ge=0, le=100)
    notes: Optional[str] = None
    items: List[POItemIn]


class POFromRecRequest(BaseModel):
    supplier_id: Optional[uuid.UUID] = None
    tax_rate_percent: Decimal = Field(default=Decimal("0.00"), ge=0, le=100)


class PORejectRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=500)


class GRNLineIn(BaseModel):
    po_item_id: uuid.UUID
    accepted_qty: Decimal = Field(default=Decimal("0.00"), ge=0)
    damaged_qty: Decimal = Field(default=Decimal("0.00"), ge=0)
    missing_qty: Decimal = Field(default=Decimal("0.00"), ge=0)
    rejected_qty: Decimal = Field(default=Decimal("0.00"), ge=0)
    batch_code: Optional[str] = None
    expiry_date: Optional[date] = None


class GRNCreate(BaseModel):
    purchase_order_id: uuid.UUID
    idempotency_key: str = Field(min_length=4, max_length=150)
    allow_over_receipt: bool = False
    notes: Optional[str] = None
    items: List[GRNLineIn]


def _serialize_po(po: PurchaseOrder, outlets: dict, suppliers: dict, products: dict) -> dict:
    return {
        "id": str(po.id),
        "po_number": po.po_number,
        "outlet_id": str(po.outlet_id),
        "outlet_code": outlets[po.outlet_id].outlet_code if po.outlet_id in outlets else "—",
        "outlet_name": outlets[po.outlet_id].outlet_name if po.outlet_id in outlets else "—",
        "supplier_id": str(po.supplier_id),
        "supplier_name": suppliers[po.supplier_id].supplier_name if po.supplier_id in suppliers else "—",
        "status": po.status,
        "expected_delivery_date": po.expected_delivery_date.isoformat() if po.expected_delivery_date else None,
        "tax_rate_percent": float(po.tax_rate_percent),
        "subtotal_amount": float(po.subtotal_amount),
        "tax_amount": float(po.tax_amount),
        "total_amount": float(po.total_amount),
        "notes": po.notes,
        "approved_at": po.approved_at.isoformat() if po.approved_at else None,
        "rejection_reason": po.rejection_reason,
        "created_at": po.created_at.isoformat(),
        "items": [
            {
                "id": str(i.id),
                "product_id": str(i.product_id),
                "sku": products[i.product_id].sku if i.product_id in products else "—",
                "product_name": products[i.product_id].product_name if i.product_id in products else "—",
                "ordered_qty": float(i.ordered_qty),
                "received_qty": float(i.received_qty),
                "unit_cost": float(i.unit_cost),
                "line_total": float(i.line_total),
            }
            for i in po.items
        ],
    }


@router.get("/suppliers")
def list_suppliers(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict]:
    rows = (
        db.query(Supplier)
        .filter(Supplier.tenant_id == current_user.tenant_id)
        .order_by(Supplier.created_at.desc())
        .all()
    )
    products = {p.id: p for p in db.query(Product).filter(Product.tenant_id == current_user.tenant_id).all()}
    return [
        {
            "id": str(s.id),
            "supplier_name": s.supplier_name,
            "supplier_code": s.supplier_code,
            "contact_name": s.contact_name,
            "email": s.email,
            "phone": s.phone,
            "payment_terms": s.payment_terms,
            "default_lead_time_days": s.default_lead_time_days,
            "status": s.status,
            "products": [
                {
                    "id": str(sp.id),
                    "product_id": str(sp.product_id),
                    "sku": products[sp.product_id].sku if sp.product_id in products else "—",
                    "product_name": products[sp.product_id].product_name if sp.product_id in products else "—",
                    "supplier_sku": sp.supplier_sku,
                    "unit_cost": float(sp.unit_cost),
                    "lead_time_days": sp.lead_time_days,
                    "moq": float(sp.moq),
                    "is_preferred": sp.is_preferred,
                }
                for sp in s.supplier_products
            ],
        }
        for s in rows
    ]


@router.post("/suppliers", status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: SupplierCreate,
    current_user: User = Depends(
        require_roles("owner", "admin", "procurement_manager", "operations_manager")
    ),
    db: Session = Depends(get_db),
) -> dict:
    code = payload.supplier_code.strip().upper()
    exists = (
        db.query(Supplier)
        .filter(Supplier.tenant_id == current_user.tenant_id, Supplier.supplier_code == code)
        .first()
    )
    if exists:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Supplier code already exists.")

    s = Supplier(
        tenant_id=current_user.tenant_id,
        supplier_name=payload.supplier_name.strip(),
        supplier_code=code,
        contact_name=payload.contact_name,
        email=payload.email,
        phone=payload.phone,
        payment_terms=payload.payment_terms,
        default_lead_time_days=payload.default_lead_time_days,
        status="active",
    )
    db.add(s)
    db.flush()
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        action="supplier.created",
        entity_type="supplier",
        entity_id=str(s.id),
    )
    db.commit()
    db.refresh(s)
    return {"id": str(s.id), "supplier_code": s.supplier_code, "supplier_name": s.supplier_name, "status": s.status}


@router.patch("/suppliers/{supplier_id}")
def update_supplier(
    supplier_id: uuid.UUID,
    payload: SupplierUpdate,
    current_user: User = Depends(
        require_roles("owner", "admin", "procurement_manager", "operations_manager")
    ),
    db: Session = Depends(get_db),
) -> dict:
    s = (
        db.query(Supplier)
        .filter(Supplier.id == supplier_id, Supplier.tenant_id == current_user.tenant_id)
        .first()
    )
    if not s:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found.")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(s, field, val)
    db.commit()
    db.refresh(s)
    return {"id": str(s.id), "status": s.status, "supplier_name": s.supplier_name}


@router.post("/suppliers/{supplier_id}/products", status_code=status.HTTP_201_CREATED)
def map_supplier_product(
    supplier_id: uuid.UUID,
    payload: SupplierProductCreate,
    current_user: User = Depends(
        require_roles("owner", "admin", "procurement_manager", "operations_manager")
    ),
    db: Session = Depends(get_db),
) -> dict:
    s = (
        db.query(Supplier)
        .filter(Supplier.id == supplier_id, Supplier.tenant_id == current_user.tenant_id)
        .first()
    )
    p = (
        db.query(Product)
        .filter(Product.id == payload.product_id, Product.tenant_id == current_user.tenant_id)
        .first()
    )
    if not s or not p:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier or product not found.")

    sp = (
        db.query(SupplierProduct)
        .filter(
            SupplierProduct.tenant_id == current_user.tenant_id,
            SupplierProduct.supplier_id == s.id,
            SupplierProduct.product_id == p.id,
        )
        .first()
    )
    if sp:
        sp.unit_cost = payload.unit_cost
        sp.lead_time_days = payload.lead_time_days
        sp.moq = payload.moq
        sp.is_preferred = payload.is_preferred
        sp.supplier_sku = payload.supplier_sku
    else:
        sp = SupplierProduct(
            tenant_id=current_user.tenant_id,
            supplier_id=s.id,
            product_id=p.id,
            supplier_sku=payload.supplier_sku,
            unit_cost=payload.unit_cost,
            lead_time_days=payload.lead_time_days,
            moq=payload.moq,
            is_preferred=payload.is_preferred,
        )
        db.add(sp)
    db.commit()
    db.refresh(sp)
    return {"id": str(sp.id), "supplier_id": str(s.id), "product_id": str(p.id)}


@router.get("/purchase-orders")
def list_purchase_orders(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict]:
    q = db.query(PurchaseOrder).filter(PurchaseOrder.tenant_id == current_user.tenant_id)
    if status_filter:
        q = q.filter(PurchaseOrder.status == status_filter)
    pos = q.order_by(PurchaseOrder.created_at.desc()).all()
    outlets = {o.id: o for o in db.query(Outlet).filter(Outlet.tenant_id == current_user.tenant_id).all()}
    suppliers = {s.id: s for s in db.query(Supplier).filter(Supplier.tenant_id == current_user.tenant_id).all()}
    products = {p.id: p for p in db.query(Product).filter(Product.tenant_id == current_user.tenant_id).all()}
    return [_serialize_po(po, outlets, suppliers, products) for po in pos]


@router.post("/purchase-orders", status_code=status.HTTP_201_CREATED)
def create_po_manual(
    payload: POCreate,
    current_user: User = Depends(
        require_roles("owner", "admin", "procurement_manager", "operations_manager")
    ),
    db: Session = Depends(get_db),
) -> dict:
    try:
        po = create_purchase_order(
            db,
            tenant_id=current_user.tenant_id,
            user_id=current_user.id,
            outlet_id=payload.outlet_id,
            supplier_id=payload.supplier_id,
            items=[i.model_dump() for i in payload.items],
            expected_delivery_date=payload.expected_delivery_date,
            tax_rate_percent=payload.tax_rate_percent,
            notes=payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {"id": str(po.id), "po_number": po.po_number, "status": po.status, "total_amount": float(po.total_amount)}


@router.post("/purchase-orders/from-recommendation/{rec_id}", status_code=status.HTTP_201_CREATED)
def create_po_from_rec(
    rec_id: uuid.UUID,
    payload: POFromRecRequest,
    current_user: User = Depends(
        require_roles("owner", "admin", "procurement_manager", "operations_manager")
    ),
    db: Session = Depends(get_db),
) -> dict:
    try:
        po = create_draft_po_from_recommendation(
            db,
            tenant_id=current_user.tenant_id,
            user_id=current_user.id,
            recommendation_id=rec_id,
            supplier_id=payload.supplier_id,
            tax_rate_percent=payload.tax_rate_percent,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {"id": str(po.id), "po_number": po.po_number, "status": po.status, "total_amount": float(po.total_amount)}


def _get_tenant_po(db: Session, tenant_id: uuid.UUID, po_id: uuid.UUID) -> PurchaseOrder:
    po = (
        db.query(PurchaseOrder)
        .filter(PurchaseOrder.id == po_id, PurchaseOrder.tenant_id == tenant_id)
        .first()
    )
    if not po:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Purchase order not found.")
    return po


@router.post("/purchase-orders/{po_id}/submit")
def submit_po(
    po_id: uuid.UUID,
    current_user: User = Depends(
        require_roles("owner", "admin", "procurement_manager", "operations_manager")
    ),
    db: Session = Depends(get_db),
) -> dict:
    po = _get_tenant_po(db, current_user.tenant_id, po_id)
    if po.status != "draft":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only draft POs can be submitted.")
    po.status = "pending_approval"
    po.submitted_by_user_id = current_user.id
    po.submitted_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": str(po.id), "status": po.status}


@router.post("/purchase-orders/{po_id}/approve")
def approve_po(
    po_id: uuid.UUID,
    current_user: User = Depends(require_roles("owner", "admin", "procurement_manager")),
    db: Session = Depends(get_db),
) -> dict:
    po = _get_tenant_po(db, current_user.tenant_id, po_id)
    if po.status != "pending_approval":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="PO must be pending_approval.")
    po.status = "approved"
    po.approved_by_user_id = current_user.id
    po.approved_at = datetime.now(timezone.utc)
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        action="po.approved",
        entity_type="purchase_order",
        entity_id=str(po.id),
    )
    db.commit()
    return {"id": str(po.id), "status": po.status}


@router.post("/purchase-orders/{po_id}/reject")
def reject_po(
    po_id: uuid.UUID,
    payload: PORejectRequest,
    current_user: User = Depends(require_roles("owner", "admin", "procurement_manager")),
    db: Session = Depends(get_db),
) -> dict:
    po = _get_tenant_po(db, current_user.tenant_id, po_id)
    if po.status != "pending_approval":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="PO must be pending_approval.")
    po.status = "draft"
    po.rejection_reason = payload.reason
    po.approved_by_user_id = current_user.id
    po.approved_at = datetime.now(timezone.utc)
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        action="po.rejected",
        entity_type="purchase_order",
        entity_id=str(po.id),
        metadata={"reason": payload.reason},
    )
    db.commit()
    return {"id": str(po.id), "status": po.status}


@router.post("/purchase-orders/{po_id}/mark-sent")
def mark_po_sent(
    po_id: uuid.UUID,
    current_user: User = Depends(require_roles("owner", "admin", "procurement_manager")),
    db: Session = Depends(get_db),
) -> dict:
    po = _get_tenant_po(db, current_user.tenant_id, po_id)
    if po.status != "approved":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only approved POs can be marked sent.")
    po.status = "sent"
    po.sent_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": str(po.id), "status": po.status}


@router.post("/purchase-orders/{po_id}/cancel")
def cancel_po(
    po_id: uuid.UUID,
    current_user: User = Depends(require_roles("owner", "admin", "procurement_manager")),
    db: Session = Depends(get_db),
) -> dict:
    po = _get_tenant_po(db, current_user.tenant_id, po_id)
    if po.status in ("completed", "partially_received"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot cancel PO with received goods.")
    po.status = "cancelled"
    db.commit()
    return {"id": str(po.id), "status": po.status}


@router.get("/grns")
def list_grns(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict]:
    grns = (
        db.query(GoodsReceivedNote)
        .filter(GoodsReceivedNote.tenant_id == current_user.tenant_id)
        .order_by(GoodsReceivedNote.received_at.desc())
        .all()
    )
    return [
        {
            "id": str(g.id),
            "grn_number": g.grn_number,
            "purchase_order_id": str(g.purchase_order_id),
            "outlet_id": str(g.outlet_id),
            "received_at": g.received_at.isoformat(),
            "notes": g.notes,
            "items": [
                {
                    "id": str(i.id),
                    "product_id": str(i.product_id),
                    "accepted_qty": float(i.accepted_qty),
                    "damaged_qty": float(i.damaged_qty),
                    "missing_qty": float(i.missing_qty),
                    "rejected_qty": float(i.rejected_qty),
                }
                for i in g.items
            ],
        }
        for g in grns
    ]


@router.post("/grns", status_code=status.HTTP_201_CREATED)
def create_grn(
    payload: GRNCreate,
    current_user: User = Depends(
        require_roles("owner", "admin", "operations_manager", "procurement_manager", "store_manager")
    ),
    db: Session = Depends(get_db),
) -> dict:
    try:
        grn = record_goods_receipt(
            db,
            tenant_id=current_user.tenant_id,
            user=current_user,
            purchase_order_id=payload.purchase_order_id,
            idempotency_key=payload.idempotency_key,
            items=[i.model_dump() for i in payload.items],
            allow_over_receipt=payload.allow_over_receipt,
            notes=payload.notes,
        )
    except FileExistsError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return {"id": str(grn.id), "grn_number": grn.grn_number, "purchase_order_id": str(grn.purchase_order_id)}


@router.get("/procurement/dashboard")
def procurement_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_procurement_dashboard(db, tenant_id=current_user.tenant_id)


@router.get("/inventory/movements")
def list_inventory_movements(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict]:
    outlets = {o.id: o for o in db.query(Outlet).filter(Outlet.tenant_id == current_user.tenant_id).all()}
    products = {p.id: p for p in db.query(Product).filter(Product.tenant_id == current_user.tenant_id).all()}
    rows = (
        db.query(InventoryMovement)
        .filter(InventoryMovement.tenant_id == current_user.tenant_id)
        .order_by(InventoryMovement.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": str(m.id),
            "outlet_code": outlets[m.outlet_id].outlet_code if m.outlet_id in outlets else "—",
            "sku": products[m.product_id].sku if m.product_id in products else "—",
            "movement_type": m.movement_type,
            "quantity_delta": float(m.quantity_delta),
            "previous_stock_qty": float(m.previous_stock_qty),
            "new_stock_qty": float(m.new_stock_qty),
            "reference_id": m.reference_id,
            "created_at": m.created_at.isoformat(),
        }
        for m in rows
    ]
