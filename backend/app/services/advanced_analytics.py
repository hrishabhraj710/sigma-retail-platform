import math
import statistics
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.catalog import Product
from app.models.intelligence import DemandForecast
from app.models.operations import InventorySnapshot, SalesTransaction, SalesTransactionItem
from app.models.procurement import PurchaseOrder, Supplier, SupplierProduct
from app.models.tenant import Outlet


def _normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def compute_intelligent_analytics(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    outlet_id: Optional[uuid.UUID] = None,
    lookback_days: int = 30,
) -> Dict[str, Any]:
    outlets = {o.id: o for o in db.query(Outlet).filter(Outlet.tenant_id == tenant_id).all()}
    products = {p.id: p for p in db.query(Product).filter(Product.tenant_id == tenant_id).all()}

    # Preferred supplier lead time per product
    sp_rows = db.query(SupplierProduct).filter(SupplierProduct.tenant_id == tenant_id).all()
    lead_time_by_prod: Dict[uuid.UUID, int] = {}
    for sp in sorted(sp_rows, key=lambda x: (not x.is_preferred, x.lead_time_days)):
        lead_time_by_prod.setdefault(sp.product_id, sp.lead_time_days)

    q = (
        db.query(
            SalesTransaction.outlet_id,
            SalesTransaction.transaction_timestamp,
            SalesTransactionItem.product_id,
            SalesTransactionItem.quantity,
            SalesTransactionItem.line_total,
        )
        .join(SalesTransactionItem, SalesTransactionItem.transaction_id == SalesTransaction.id)
        .filter(SalesTransaction.tenant_id == tenant_id)
    )
    if outlet_id:
        q = q.filter(SalesTransaction.outlet_id == outlet_id)
    sales_rows = q.all()

    if sales_rows:
        max_ts = max(r[1] for r in sales_rows)
        ref_date = (max_ts if max_ts.tzinfo else max_ts.replace(tzinfo=timezone.utc)).date()
    else:
        ref_date = datetime.now(timezone.utc).date()

    window_start = ref_date - timedelta(days=lookback_days - 1)
    daily_by_pair: Dict[tuple[uuid.UUID, uuid.UUID], Dict[str, float]] = defaultdict(
        lambda: defaultdict(float)
    )
    rev_by_pair: Dict[tuple[uuid.UUID, uuid.UUID], float] = defaultdict(float)
    units_by_pair: Dict[tuple[uuid.UUID, uuid.UUID], float] = defaultdict(float)

    for oid, ts, pid, qty, line_total in sales_rows:
        d = ts.date()
        if d >= window_start:
            daily_by_pair[(oid, pid)][d.isoformat()] += float(qty)
            rev_by_pair[(oid, pid)] += float(line_total)
            units_by_pair[(oid, pid)] += float(qty)

    # Latest inventory snapshot per (outlet_id, product_id)
    inv_q = db.query(InventorySnapshot).filter(InventorySnapshot.tenant_id == tenant_id)
    if outlet_id:
        inv_q = inv_q.filter(InventorySnapshot.outlet_id == outlet_id)
    snapshots = inv_q.order_by(InventorySnapshot.snapshot_timestamp.asc()).all()
    latest_stock: Dict[tuple[uuid.UUID, uuid.UUID], float] = {}
    for s in snapshots:
        latest_stock[(s.outlet_id, s.product_id)] = float(s.quantity_on_hand)

    all_pairs = sorted(set(daily_by_pair.keys()) | set(latest_stock.keys()), key=lambda k: (str(k[0]), str(k[1])))

    # ABC classification by total revenue share across pairs
    total_revenue = sum(rev_by_pair.values())
    sorted_by_rev = sorted(all_pairs, key=lambda k: rev_by_pair.get(k, 0.0), reverse=True)
    abc_map: Dict[tuple[uuid.UUID, uuid.UUID], str] = {}
    cum_rev = 0.0
    for k in sorted_by_rev:
        r = rev_by_pair.get(k, 0.0)
        if total_revenue <= 0 or r == 0:
            abc_map[k] = "C"
        else:
            share_before = cum_rev / total_revenue
            cum_rev += r
            abc_map[k] = "A" if share_before < 0.80 else ("B" if share_before < 0.95 else "C")

    items: List[Dict[str, Any]] = []
    total_working_capital = 0.0
    excess_capital_locked = 0.0
    dead_stock_count = 0
    anomalies_count = 0
    healthy_count = 0

    for oid, pid in all_pairs:
        outlet = outlets.get(oid)
        prod = products.get(pid)
        if not outlet or not prod:
            continue

        day_map = daily_by_pair.get((oid, pid), {})
        series = [day_map.get((window_start + timedelta(days=i)).isoformat(), 0.0) for i in range(lookback_days)]
        total_units = sum(series)
        avg_daily = total_units / lookback_days if lookback_days > 0 else 0.0
        std_dev = statistics.stdev(series) if len(series) >= 2 and total_units > 0 else 0.0
        cv = (std_dev / avg_daily) if avg_daily > 0 else None

        if cv is None:
            xyz = "Z"
        elif cv < 0.5:
            xyz = "X"
        elif cv < 1.0:
            xyz = "Y"
        else:
            xyz = "Z"

        lead_time = lead_time_by_prod.get(pid, 3)
        # Dynamic safety stock (z = 1.65 for 95% service level)
        safety_stock = round(1.65 * std_dev * math.sqrt(max(lead_time, 1)), 2)
        rop = round(avg_daily * lead_time + safety_stock, 2)

        stock = latest_stock.get((oid, pid))
        days_remaining = round(stock / avg_daily, 1) if (stock is not None and avg_daily > 0) else None

        # Stockout probability during lead time
        stockout_prob: Optional[float] = None
        if stock is not None and avg_daily > 0:
            lt_mean = avg_daily * lead_time
            lt_std = std_dev * math.sqrt(max(lead_time, 1))
            if lt_std > 0:
                z_score = (stock - lt_mean) / lt_std
                stockout_prob = round((1.0 - _normal_cdf(z_score)) * 100.0, 1)
            else:
                stockout_prob = 100.0 if stock < lt_mean else 0.0

        cost_price = float(prod.cost_price) if prod.cost_price else float(prod.selling_price) * 0.75
        stock_value = round((stock or 0.0) * cost_price, 2)
        total_working_capital += stock_value

        # Excess capital (> 45 days of supply)
        is_overstock = days_remaining is not None and days_remaining > 45
        is_dead_stock = stock is not None and stock > 0 and total_units == 0
        if is_overstock and stock is not None:
            target_45 = avg_daily * 45.0
            excess_units = max(0.0, stock - target_45)
            excess_capital_locked += round(excess_units * cost_price, 2)
        if is_dead_stock:
            dead_stock_count += 1
            excess_capital_locked += stock_value

        # Anomaly detection (latest 3 days avg z-score > 2.0)
        recent_3 = sum(series[-3:]) / 3.0 if len(series) >= 3 else 0.0
        anomaly_z = round((recent_3 - avg_daily) / std_dev, 2) if std_dev > 0 else 0.0
        is_anomaly = abs(anomaly_z) >= 2.0 and total_units >= 5
        if is_anomaly:
            anomalies_count += 1

        # Inventory turnover (annualized)
        cogs_period = total_units * cost_price
        annualized_turnover = round((cogs_period * (365.0 / lookback_days)) / stock_value, 2) if stock_value > 0 and cogs_period > 0 else None

        if stock is not None and not is_overstock and not is_dead_stock and (days_remaining is None or days_remaining >= 5):
            healthy_count += 1

        items.append(
            {
                "outlet_id": str(oid),
                "outlet_code": outlet.outlet_code,
                "outlet_name": outlet.outlet_name,
                "product_id": str(pid),
                "sku": prod.sku,
                "product_name": prod.product_name,
                "abc_class": abc_map.get((oid, pid), "C"),
                "xyz_class": xyz,
                "units_sold_period": round(total_units, 2),
                "revenue_period": round(rev_by_pair.get((oid, pid), 0.0), 2),
                "avg_daily_demand": round(avg_daily, 3),
                "demand_std_dev": round(std_dev, 3),
                "demand_cv": round(cv, 2) if cv is not None else None,
                "lead_time_days": lead_time,
                "dynamic_safety_stock": safety_stock,
                "dynamic_reorder_point": rop,
                "current_stock": stock,
                "days_of_inventory_remaining": days_remaining,
                "stockout_probability_pct": stockout_prob,
                "working_capital_value": stock_value,
                "annualized_turnover": annualized_turnover,
                "is_overstock": is_overstock,
                "is_dead_stock": is_dead_stock,
                "is_anomaly": is_anomaly,
                "anomaly_z_score": anomaly_z,
            }
        )

    # Supplier performance analytics
    suppliers = {s.id: s for s in db.query(Supplier).filter(Supplier.tenant_id == tenant_id).all()}
    pos = db.query(PurchaseOrder).filter(PurchaseOrder.tenant_id == tenant_id).all()
    sup_stats: Dict[uuid.UUID, Dict[str, Any]] = defaultdict(
        lambda: {"po_count": 0, "total_spend": 0.0, "ordered_qty": 0.0, "received_qty": 0.0}
    )
    for po in pos:
        if po.status == "cancelled":
            continue
        st = sup_stats[po.supplier_id]
        st["po_count"] += 1
        st["total_spend"] += float(po.total_amount)
        for it in po.items:
            st["ordered_qty"] += float(it.ordered_qty)
            st["received_qty"] += float(it.received_qty)

    supplier_performance = [
        {
            "supplier_id": str(sid),
            "supplier_name": suppliers[sid].supplier_name if sid in suppliers else "—",
            "default_lead_time_days": suppliers[sid].default_lead_time_days if sid in suppliers else 3,
            "po_count": st["po_count"],
            "total_spend": round(st["total_spend"], 2),
            "fulfilment_rate_pct": round((st["received_qty"] / st["ordered_qty"]) * 100.0, 1)
            if st["ordered_qty"] > 0
            else None,
        }
        for sid, st in sup_stats.items()
    ]

    # Forecast accuracy summary from stored DemandForecast records
    forecasts = (
        db.query(DemandForecast)
        .filter(DemandForecast.tenant_id == tenant_id, DemandForecast.data_status == "sufficient")
        .all()
    )
    sufficient_forecasts = len(forecasts)
    health_score = round((healthy_count / len(items)) * 100.0, 1) if items else 100.0

    return {
        "reference_date": ref_date.isoformat(),
        "lookback_days": lookback_days,
        "inventory_health_score": health_score,
        "total_sku_outlet_pairs": len(items),
        "total_working_capital": round(total_working_capital, 2),
        "excess_capital_locked": round(excess_capital_locked, 2),
        "dead_stock_count": dead_stock_count,
        "anomalies_detected": anomalies_count,
        "sufficient_forecasts_count": sufficient_forecasts,
        "supplier_performance": supplier_performance,
        "items": items,
    }
