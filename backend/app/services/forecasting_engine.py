import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.catalog import Product
from app.models.intelligence import DemandForecast
from app.models.operations import SalesTransaction, SalesTransactionItem
from app.models.tenant import Outlet
from app.services.audit import record_audit_event

MIN_HISTORY_DAYS = 7


def _exponential_smoothing(series: List[float], alpha: float = 0.3) -> float:
    if not series:
        return 0.0
    level = series[0]
    for val in series[1:]:
        level = alpha * val + (1.0 - alpha) * level
    return level


def generate_forecasts(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    method: str = "moving_average",
    horizon_days: int = 14,
    lookback_days: int = 30,
    outlet_id: Optional[uuid.UUID] = None,
) -> List[Dict[str, Any]]:
    if method not in ("moving_average", "exponential_smoothing"):
        raise ValueError("Method must be 'moving_average' or 'exponential_smoothing'.")
    if horizon_days not in (7, 14, 30):
        raise ValueError("Horizon must be 7, 14, or 30 days.")

    outlets = {o.id: o for o in db.query(Outlet).filter(Outlet.tenant_id == tenant_id).all()}
    products = {p.id: p for p in db.query(Product).filter(Product.tenant_id == tenant_id).all()}

    q = (
        db.query(
            SalesTransaction.outlet_id,
            SalesTransaction.transaction_timestamp,
            SalesTransactionItem.product_id,
            SalesTransactionItem.quantity,
        )
        .join(SalesTransactionItem, SalesTransactionItem.transaction_id == SalesTransaction.id)
        .filter(SalesTransaction.tenant_id == tenant_id)
    )
    if outlet_id:
        q = q.filter(SalesTransaction.outlet_id == outlet_id)
    rows = q.all()

    if not rows:
        return []

    max_date = max(r[1].date() for r in rows)
    start_date = max_date - timedelta(days=lookback_days - 1)

    daily_by_pair: Dict[tuple[uuid.UUID, uuid.UUID], Dict[str, float]] = defaultdict(
        lambda: defaultdict(float)
    )
    for oid, ts, pid, qty in rows:
        d = ts.date()
        if d >= start_date:
            daily_by_pair[(oid, pid)][d.isoformat()] += float(qty)

    # Replace previous forecasts for this scope/method/horizon so dashboard stays current
    del_q = db.query(DemandForecast).filter(
        DemandForecast.tenant_id == tenant_id,
        DemandForecast.method == method,
        DemandForecast.horizon_days == horizon_days,
    )
    if outlet_id:
        del_q = del_q.filter(DemandForecast.outlet_id == outlet_id)
    del_q.delete(synchronize_session=False)

    results: List[Dict[str, Any]] = []
    for (oid, pid), day_map in sorted(daily_by_pair.items(), key=lambda x: (str(x[0][0]), str(x[0][1]))):
        outlet = outlets.get(oid)
        prod = products.get(pid)
        if not outlet or not prod:
            continue

        # Build continuous daily series over active span up to max_date
        first_sale_date = min(datetime.fromisoformat(k).date() for k in day_map.keys())
        span_days = (max_date - first_sale_date).days + 1
        active_days = len(day_map)

        series_dates = [
            (first_sale_date + timedelta(days=i)).isoformat()
            for i in range(span_days)
        ]
        series_values = [round(day_map.get(d, 0.0), 3) for d in series_dates]
        historical_daily = [
            {"date": d, "qty": v} for d, v in zip(series_dates, series_values)
        ]

        if active_days < MIN_HISTORY_DAYS:
            fc = DemandForecast(
                tenant_id=tenant_id,
                outlet_id=oid,
                product_id=pid,
                method=method,
                horizon_days=horizon_days,
                lookback_days=lookback_days,
                history_days_available=span_days,
                data_status="insufficient_history",
                avg_daily_demand=None,
                forecast_total_qty=None,
                historical_daily_json=historical_daily,
                daily_forecast_json=[],
                methodology_note=(
                    f"Insufficient history: only {span_days} day(s) of span ({active_days} active sale days). "
                    f"Minimum {MIN_HISTORY_DAYS} days required; forecast not fabricated."
                ),
            )
            db.add(fc)
            db.flush()
            results.append(_serialize_forecast(fc, outlet, prod))
            continue

        if method == "moving_average":
            window = series_values[-min(len(series_values), 14):]
            avg_daily = sum(window) / len(window)
            note = f"14-day Moving Average across {len(window)} observed days ({active_days} active sale days)."
        else:
            avg_daily = _exponential_smoothing(series_values, alpha=0.3)
            note = f"Simple Exponential Smoothing (alpha=0.30) across {len(series_values)} days."

        avg_daily = round(max(avg_daily, 0.0), 4)
        total_fc = round(avg_daily * horizon_days, 2)
        daily_fc = [
            {
                "date": (max_date + timedelta(days=i + 1)).isoformat(),
                "forecast_qty": round(avg_daily, 2),
            }
            for i in range(horizon_days)
        ]

        fc = DemandForecast(
            tenant_id=tenant_id,
            outlet_id=oid,
            product_id=pid,
            method=method,
            horizon_days=horizon_days,
            lookback_days=lookback_days,
            history_days_available=span_days,
            data_status="sufficient",
            avg_daily_demand=Decimal(str(avg_daily)),
            forecast_total_qty=Decimal(str(total_fc)),
            historical_daily_json=historical_daily,
            daily_forecast_json=daily_fc,
            methodology_note=note,
        )
        db.add(fc)
        db.flush()
        results.append(_serialize_forecast(fc, outlet, prod))

    record_audit_event(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="forecast.generated",
        entity_type="demand_forecast",
        entity_id=str(outlet_id or tenant_id),
        metadata={"method": method, "horizon_days": horizon_days, "count": len(results)},
    )
    db.commit()
    return results


def _serialize_forecast(fc: DemandForecast, outlet: Outlet, prod: Product) -> Dict[str, Any]:
    return {
        "id": str(fc.id),
        "outlet_id": str(fc.outlet_id),
        "outlet_code": outlet.outlet_code,
        "outlet_name": outlet.outlet_name,
        "product_id": str(fc.product_id),
        "sku": prod.sku,
        "product_name": prod.product_name,
        "method": fc.method,
        "horizon_days": fc.horizon_days,
        "history_days_available": fc.history_days_available,
        "data_status": fc.data_status,
        "avg_daily_demand": float(fc.avg_daily_demand) if fc.avg_daily_demand is not None else None,
        "forecast_total_qty": float(fc.forecast_total_qty) if fc.forecast_total_qty is not None else None,
        "historical_daily": fc.historical_daily_json or [],
        "daily_forecast": fc.daily_forecast_json or [],
        "methodology_note": fc.methodology_note,
        "generated_at": fc.generated_at.isoformat(),
    }
