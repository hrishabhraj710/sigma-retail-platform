import uuid
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, Query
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

router = APIRouter(tags=["Dashboard & Operational Data"])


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
