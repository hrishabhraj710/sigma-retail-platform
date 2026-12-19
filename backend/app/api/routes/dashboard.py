import uuid
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.catalog import Product
from app.models.ingestion import ImportJob
from app.models.operations import (
    AuditEvent,
    InventorySnapshot,
    SalesTransaction,
    SalesTransactionItem,
)
from app.models.tenant import Outlet, User
from app.schemas.ingestion import DashboardOverviewOut, ImportJobOut
from app.services.audit import record_audit_event
from app.models.procurement import InventoryMovement
from pydantic import BaseModel, Field
from datetime import datetime, timezone

router = APIRouter(tags=["Dashboard & Operational Data"])


class StockAdjustRequest(BaseModel):
    product_id: uuid.UUID
    outlet_id: uuid.UUID
    quantity_delta: Decimal
    movement_type: str = Field(default="manual_adjustment")
    note: Optional[str] = None



@router.get("/dashboard/overview", response_model=DashboardOverviewOut)
def get_dashboard_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardOverviewOut:
    tid = current_user.tenant_id

    outlets_count = db.query(func.count(Outlet.id)).filter(Outlet.tenant_id == tid).scalar() or 0
    active_outlets_count = (
        db.query(func.count(Outlet.id))
        .filter(Outlet.tenant_id == tid, Outlet.status == "active")
        .scalar()
        or 0
    )
    active_skus_count = (
        db.query(func.count(Product.id))
        .filter(Product.tenant_id == tid, Product.status == "active")
        .scalar()
        or 0
    )
    sales_tx_count = (
        db.query(func.count(SalesTransaction.id))
        .filter(SalesTransaction.tenant_id == tid)
        .scalar()
        or 0
    )
    sales_total_revenue = (
        db.query(func.coalesce(func.sum(SalesTransaction.total_amount), Decimal("0.00")))
        .filter(SalesTransaction.tenant_id == tid)
        .scalar()
        or Decimal("0.00")
    )
    inv_count = (
        db.query(func.count(InventorySnapshot.id))
        .filter(InventorySnapshot.tenant_id == tid)
        .scalar()
        or 0
    )
    latest_inv_ts = (
        db.query(func.max(InventorySnapshot.snapshot_timestamp))
        .filter(InventorySnapshot.tenant_id == tid)
        .scalar()
    )

    latest_import = (
        db.query(ImportJob)
        .filter(ImportJob.tenant_id == tid)
        .order_by(ImportJob.created_at.desc())
        .first()
    )

    totals = (
        db.query(
            func.count(ImportJob.id),
            func.coalesce(func.sum(ImportJob.total_rows), 0),
            func.coalesce(func.sum(ImportJob.successful_rows), 0),
            func.coalesce(func.sum(ImportJob.failed_rows), 0),
            func.coalesce(func.sum(ImportJob.duplicate_rows), 0),
            func.coalesce(func.sum(ImportJob.warning_rows), 0),
        )
        .filter(ImportJob.tenant_id == tid, ImportJob.status == "completed")
        .first()
    )
    completed_jobs, total_rows, ok_rows, err_rows, dup_rows, warn_rows = totals or (0, 0, 0, 0, 0, 0)
    pass_rate = round((ok_rows / total_rows) * 100, 1) if total_rows else None

    events = (
        db.query(AuditEvent)
        .filter(AuditEvent.tenant_id == tid)
        .order_by(AuditEvent.created_at.desc())
        .limit(12)
        .all()
    )

    return DashboardOverviewOut(
        outlets_count=outlets_count,
        active_outlets_count=active_outlets_count,
        active_skus_count=active_skus_count,
        sales_transactions_count=sales_tx_count,
        sales_total_revenue=Decimal(str(sales_total_revenue)),
        inventory_snapshots_count=inv_count,
        latest_inventory_snapshot_at=latest_inv_ts,
        latest_import=ImportJobOut.model_validate(latest_import) if latest_import else None,
        data_quality={
            "completed_imports": int(completed_jobs or 0),
            "total_rows_processed": int(total_rows or 0),
            "successful_rows": int(ok_rows or 0),
            "failed_rows": int(err_rows or 0),
            "duplicate_rows": int(dup_rows or 0),
            "warning_rows": int(warn_rows or 0),
            "pass_rate_percent": pass_rate,
        },
        recent_activity=[
            {
                "id": str(e.id),
                "action": e.action,
                "entity_type": e.entity_type,
                "entity_id": e.entity_id,
                "metadata": e.metadata_json or {},
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
    )


@router.get("/inventory", response_model=dict)
def list_inventory_snapshots(
    outlet_id: Optional[uuid.UUID] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    q = (
        db.query(InventorySnapshot, Product.sku, Product.product_name, Product.unit_of_measure, Outlet.outlet_code, Outlet.outlet_name)
        .join(Product, Product.id == InventorySnapshot.product_id)
        .join(Outlet, Outlet.id == InventorySnapshot.outlet_id)
        .filter(InventorySnapshot.tenant_id == current_user.tenant_id)
    )
    if outlet_id:
        q = q.filter(InventorySnapshot.outlet_id == outlet_id)

    total = q.count()
    rows = (
        q.order_by(InventorySnapshot.snapshot_timestamp.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "items": [
            {
                "id": str(r.InventorySnapshot.id),
                "outlet_id": str(r.InventorySnapshot.outlet_id),
                "outlet_code": r.outlet_code,
                "outlet_name": r.outlet_name,
                "product_id": str(r.InventorySnapshot.product_id),
                "sku": r.sku,
                "product_name": r.product_name,
                "unit_of_measure": r.unit_of_measure,
                "quantity_on_hand": str(r.InventorySnapshot.quantity_on_hand),
                "snapshot_timestamp": r.InventorySnapshot.snapshot_timestamp.isoformat(),
                "source_system": r.InventorySnapshot.source_system,
            }
            for r in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/sales", response_model=dict)
def list_sales_transactions(
    outlet_id: Optional[uuid.UUID] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    q = (
        db.query(SalesTransaction, Outlet.outlet_code, Outlet.outlet_name)
        .join(Outlet, Outlet.id == SalesTransaction.outlet_id)
        .filter(SalesTransaction.tenant_id == current_user.tenant_id)
    )
    if outlet_id:
        q = q.filter(SalesTransaction.outlet_id == outlet_id)

    total = q.count()
    rows = (
        q.order_by(SalesTransaction.transaction_timestamp.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    tx_ids = [r.SalesTransaction.id for r in rows]
    item_counts = {}
    if tx_ids:
        counts = (
            db.query(SalesTransactionItem.transaction_id, func.count(SalesTransactionItem.id))
            .filter(
                SalesTransactionItem.tenant_id == current_user.tenant_id,
                SalesTransactionItem.transaction_id.in_(tx_ids),
            )
            .group_by(SalesTransactionItem.transaction_id)
            .all()
        )
        item_counts = {tid: c for tid, c in counts}

    return {
        "items": [
            {
                "id": str(r.SalesTransaction.id),
                "outlet_id": str(r.SalesTransaction.outlet_id),
                "outlet_code": r.outlet_code,
                "outlet_name": r.outlet_name,
                "source_system": r.SalesTransaction.source_system,
                "source_transaction_id": r.SalesTransaction.source_transaction_id,
                "transaction_timestamp": r.SalesTransaction.transaction_timestamp.isoformat(),
                "total_amount": str(r.SalesTransaction.total_amount),
                "status": r.SalesTransaction.status,
                "item_count": item_counts.get(r.SalesTransaction.id, 0),
            }
            for r in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/inventory/summary", response_model=dict)
def inventory_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Latest quantity per product across outlets (for inventory tiles)."""
    tid = current_user.tenant_id
    # latest snapshot per product/outlet
    sub = (
        db.query(
            InventorySnapshot.product_id,
            InventorySnapshot.outlet_id,
            func.max(InventorySnapshot.snapshot_timestamp).label("max_ts"),
        )
        .filter(InventorySnapshot.tenant_id == tid)
        .group_by(InventorySnapshot.product_id, InventorySnapshot.outlet_id)
        .subquery()
    )
    rows = (
        db.query(InventorySnapshot, Product, Outlet)
        .join(sub, (InventorySnapshot.product_id == sub.c.product_id) & (InventorySnapshot.outlet_id == sub.c.outlet_id) & (InventorySnapshot.snapshot_timestamp == sub.c.max_ts))
        .join(Product, Product.id == InventorySnapshot.product_id)
        .join(Outlet, Outlet.id == InventorySnapshot.outlet_id)
        .filter(InventorySnapshot.tenant_id == tid)
        .all()
    )
    by_product = {}
    for snap, prod, outlet in rows:
        pid = str(prod.id)
        entry = by_product.setdefault(pid, {
            "product_id": pid,
            "sku": prod.sku,
            "barcode": prod.barcode,
            "product_name": prod.product_name,
            "category": prod.category,
            "brand": prod.brand,
            "unit_of_measure": prod.unit_of_measure,
            "selling_price": str(prod.selling_price),
            "status": prod.status,
            "total_quantity": 0.0,
            "outlets": [],
        })
        qty = float(snap.quantity_on_hand)
        entry["total_quantity"] += qty
        entry["outlets"].append({"outlet_id": str(outlet.id), "outlet_name": outlet.outlet_name, "outlet_code": outlet.outlet_code, "quantity": qty, "snapshot_timestamp": snap.snapshot_timestamp.isoformat()})
    # include products with no inventory
    products = db.query(Product).filter(Product.tenant_id == tid, Product.status == "active").all()
    for prod in products:
        pid = str(prod.id)
        if pid not in by_product:
            by_product[pid] = {
                "product_id": pid, "sku": prod.sku, "barcode": prod.barcode, "product_name": prod.product_name,
                "category": prod.category, "brand": prod.brand, "unit_of_measure": prod.unit_of_measure,
                "selling_price": str(prod.selling_price), "status": prod.status, "total_quantity": 0.0, "outlets": [],
            }
    items = list(by_product.values())
    # simple status
    for it in items:
        q = it["total_quantity"]
        it["stock_status"] = "out_of_stock" if q <= 0 else ("running_low" if q <= 10 else "enough")
    total_products = len(items)
    out_of_stock = sum(1 for i in items if i["stock_status"] == "out_of_stock")
    running_low = sum(1 for i in items if i["stock_status"] == "running_low")
    enough = sum(1 for i in items if i["stock_status"] == "enough")
    return {"items": items, "totals": {"total_products": total_products, "out_of_stock": out_of_stock, "running_low": running_low, "enough_stock": enough}}


@router.post("/inventory/adjust", response_model=dict)
def adjust_inventory(
    payload: StockAdjustRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if payload.quantity_delta == 0:
        raise HTTPException(status_code=400, detail="Quantity change cannot be zero.")

    product = (
        db.query(Product)
        .filter(Product.id == payload.product_id, Product.tenant_id == current_user.tenant_id)
        .first()
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")
    outlet = (
        db.query(Outlet)
        .filter(Outlet.id == payload.outlet_id, Outlet.tenant_id == current_user.tenant_id)
        .first()
    )
    if not outlet:
        raise HTTPException(status_code=404, detail="Outlet not found.")

    latest = (
        db.query(InventorySnapshot)
        .filter(
            InventorySnapshot.tenant_id == current_user.tenant_id,
            InventorySnapshot.outlet_id == outlet.id,
            InventorySnapshot.product_id == product.id,
        )
        .order_by(InventorySnapshot.snapshot_timestamp.desc())
        .first()
    )
    prev_qty = Decimal(latest.quantity_on_hand) if latest else Decimal("0.0000")
    new_qty = prev_qty + Decimal(payload.quantity_delta)
    if new_qty < 0:
        raise HTTPException(status_code=400, detail="Not enough stock for this change.")

    now = datetime.now(timezone.utc)
    snap = InventorySnapshot(
        tenant_id=current_user.tenant_id,
        outlet_id=outlet.id,
        product_id=product.id,
        quantity_on_hand=new_qty,
        snapshot_timestamp=now,
        source_system="manual_adjustment",
    )
    db.add(snap)
    mov = InventoryMovement(
        tenant_id=current_user.tenant_id,
        outlet_id=outlet.id,
        product_id=product.id,
        movement_type=payload.movement_type,
        quantity_delta=Decimal(payload.quantity_delta),
        previous_stock_qty=prev_qty,
        new_stock_qty=new_qty,
        reference_type="manual",
        reference_id=str(product.id),
        created_by_user_id=current_user.id,
    )
    db.add(mov)
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        action="inventory.adjusted",
        entity_type="product",
        entity_id=str(product.id),
        metadata={
            "outlet_id": str(outlet.id),
            "quantity_delta": str(payload.quantity_delta),
            "previous_stock_qty": str(prev_qty),
            "new_stock_qty": str(new_qty),
            "movement_type": payload.movement_type,
            "note": payload.note,
        },
    )
    db.commit()
    return {
        "ok": True,
        "product_id": str(product.id),
        "outlet_id": str(outlet.id),
        "previous_stock_qty": str(prev_qty),
        "new_stock_qty": str(new_qty),
    }
