import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.catalog import Product
from app.models.operations import InventorySnapshot, SalesTransaction, SalesTransactionItem
from app.models.tenant import Outlet


def compute_retail_analytics(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    outlet_id: Optional[uuid.UUID] = None,
    lookback_days: int = 30,
) -> Dict[str, Any]:
    outlets = db.query(Outlet).filter(Outlet.tenant_id == tenant_id).all()
    outlet_map = {o.id: o for o in outlets}

    products = db.query(Product).filter(Product.tenant_id == tenant_id).all()
    product_map = {p.id: p for p in products}

    # Fetch all sales items for tenant (and optional outlet)
    q = (
        db.query(
            SalesTransaction.outlet_id,
            SalesTransaction.transaction_timestamp,
            SalesTransactionItem.product_id,
            SalesTransactionItem.quantity,
            SalesTransactionItem.line_total,
        )
        .join(
            SalesTransactionItem,
            SalesTransactionItem.transaction_id == SalesTransaction.id,
        )
        .filter(SalesTransaction.tenant_id == tenant_id)
    )
    if outlet_id:
        q = q.filter(SalesTransaction.outlet_id == outlet_id)
    sales_rows = q.all()

    # Determine reference "as_of" date from latest sales or now
    if sales_rows:
        max_ts = max(r[1] for r in sales_rows)
        if max_ts.tzinfo is None:
            max_ts = max_ts.replace(tzinfo=timezone.utc)
        ref_date = max_ts.date()
    else:
        ref_date = datetime.now(timezone.utc).date()

    window_start = ref_date - timedelta(days=lookback_days - 1)

    daily_sales: Dict[str, Dict[str, float]] = defaultdict(lambda: {"units": 0.0, "revenue": 0.0})
    weekly_sales: Dict[str, Dict[str, float]] = defaultdict(lambda: {"units": 0.0, "revenue": 0.0})
    outlet_totals: Dict[uuid.UUID, Dict[str, float]] = defaultdict(lambda: {"units": 0.0, "revenue": 0.0})
    sku_outlet_stats: Dict[tuple[uuid.UUID, uuid.UUID], Dict[str, Any]] = defaultdict(
        lambda: {"units": 0.0, "revenue": 0.0, "active_days": set(), "last_sale_date": None}
    )

    for oid, ts, pid, qty, line_total in sales_rows:
        d = ts.date()
        q_val = float(qty)
        r_val = float(line_total)
        day_key = d.isoformat()
        week_start = (d - timedelta(days=d.weekday())).isoformat()

        daily_sales[day_key]["units"] += q_val
        daily_sales[day_key]["revenue"] += r_val
        weekly_sales[week_start]["units"] += q_val
        weekly_sales[week_start]["revenue"] += r_val
        outlet_totals[oid]["units"] += q_val
        outlet_totals[oid]["revenue"] += r_val

        if d >= window_start:
            st = sku_outlet_stats[(oid, pid)]
            st["units"] += q_val
            st["revenue"] += r_val
            st["active_days"].add(day_key)
            if st["last_sale_date"] is None or d > st["last_sale_date"]:
                st["last_sale_date"] = d

    # Latest inventory snapshot per (outlet_id, product_id)
    inv_q = db.query(InventorySnapshot).filter(InventorySnapshot.tenant_id == tenant_id)
    if outlet_id:
        inv_q = inv_q.filter(InventorySnapshot.outlet_id == outlet_id)
    snapshots = inv_q.order_by(InventorySnapshot.snapshot_timestamp.asc()).all()

    latest_stock: Dict[tuple[uuid.UUID, uuid.UUID], InventorySnapshot] = {}
    for s in snapshots:
        latest_stock[(s.outlet_id, s.product_id)] = s

    all_pairs = set(sku_outlet_stats.keys()) | set(latest_stock.keys())
    sku_performance: List[Dict[str, Any]] = []
    for oid, pid in sorted(all_pairs, key=lambda k: (str(k[0]), str(k[1]))):
        outlet = outlet_map.get(oid)
        prod = product_map.get(pid)
        if not outlet or not prod:
            continue

        st = sku_outlet_stats.get((oid, pid))
        units_sold = round(st["units"], 2) if st else 0.0
        revenue = round(st["revenue"], 2) if st else 0.0
        avg_daily_demand = round(units_sold / lookback_days, 3) if units_sold > 0 else 0.0

        snap = latest_stock.get((oid, pid))
        current_stock = float(snap.quantity_on_hand) if snap else None

        days_remaining: Optional[float] = None
        if current_stock is not None and avg_daily_demand > 0:
            days_remaining = round(current_stock / avg_daily_demand, 1)

        if current_stock is not None and current_stock == 0:
            stock_indicator = "stockout"
        elif days_remaining is not None and days_remaining < 5:
            stock_indicator = "low_stock"
        elif days_remaining is not None and days_remaining > 45:
            stock_indicator = "overstock"
        elif current_stock is not None and current_stock > 0 and units_sold == 0:
            stock_indicator = "non_moving"
        elif avg_daily_demand > 0 and avg_daily_demand < 0.2 and (current_stock or 0) > 10:
            stock_indicator = "slow_moving"
        elif current_stock is None:
            stock_indicator = "no_stock_snapshot"
        else:
            stock_indicator = "healthy"

        sku_performance.append(
            {
                "outlet_id": str(oid),
                "outlet_code": outlet.outlet_code,
                "outlet_name": outlet.outlet_name,
                "product_id": str(pid),
                "sku": prod.sku,
                "product_name": prod.product_name,
                "unit_of_measure": prod.unit_of_measure,
                "units_sold": units_sold,
                "revenue": revenue,
                "avg_daily_demand": avg_daily_demand,
                "current_stock": current_stock,
                "days_of_inventory_remaining": days_remaining,
                "stock_indicator": stock_indicator,
                "last_sale_date": st["last_sale_date"].isoformat() if st and st["last_sale_date"] else None,
            }
        )

    return {
        "lookback_days": lookback_days,
        "reference_date": ref_date.isoformat(),
        "daily_sales": [
            {"date": k, "units": round(v["units"], 2), "revenue": round(v["revenue"], 2)}
            for k, v in sorted(daily_sales.items())
        ],
        "weekly_sales": [
            {"week_start": k, "units": round(v["units"], 2), "revenue": round(v["revenue"], 2)}
            for k, v in sorted(weekly_sales.items())
        ],
        "outlet_summary": [
            {
                "outlet_id": str(oid),
                "outlet_code": outlet_map[oid].outlet_code,
                "outlet_name": outlet_map[oid].outlet_name,
                "units_sold": round(v["units"], 2),
                "revenue": round(v["revenue"], 2),
            }
            for oid, v in outlet_totals.items()
            if oid in outlet_map
        ],
        "sku_performance": sku_performance,
    }
