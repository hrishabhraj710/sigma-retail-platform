import math
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.catalog import Product
from app.models.intelligence import (
    DemandForecast,
    InventoryRisk,
    ReplenishmentRecommendation,
)
from app.models.operations import (
    AuditEvent,
    InventorySnapshot,
    SalesTransaction,
    SalesTransactionItem,
)
from app.models.tenant import Outlet
from app.services.analytics_engine import compute_retail_analytics
from app.services.audit import record_audit_event


def detect_inventory_risks(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    outlet_id: Optional[uuid.UUID] = None,
    lookback_days: int = 30,
) -> List[Dict[str, Any]]:
    analytics = compute_retail_analytics(
        db, tenant_id=tenant_id, outlet_id=outlet_id, lookback_days=lookback_days
    )
    outlets = {str(o.id): o for o in db.query(Outlet).filter(Outlet.tenant_id == tenant_id).all()}
    products = {str(p.id): p for p in db.query(Product).filter(Product.tenant_id == tenant_id).all()}

    # Sales spike/drop detection: compare last 3 days avg vs prior 14 days avg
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
    sales_rows = q.all()

    ref_date = datetime.fromisoformat(analytics["reference_date"]).date()
    recent_start = ref_date - timedelta(days=2)
    baseline_start = ref_date - timedelta(days=16)

    recent_qty: Dict[tuple[str, str], float] = defaultdict(float)
    baseline_qty: Dict[tuple[str, str], float] = defaultdict(float)
    active_days_by_pair: Dict[tuple[str, str], set] = defaultdict(set)

    for oid, ts, pid, qty in sales_rows:
        d = ts.date()
        key = (str(oid), str(pid))
        active_days_by_pair[key].add(d)
        if d >= recent_start:
            recent_qty[key] += float(qty)
        elif baseline_start <= d < recent_start:
            baseline_qty[key] += float(qty)

    # Clear existing risks for scope and re-detect
    del_q = db.query(InventoryRisk).filter(InventoryRisk.tenant_id == tenant_id)
    if outlet_id:
        del_q = del_q.filter(InventoryRisk.outlet_id == outlet_id)
    del_q.delete(synchronize_session=False)

    created_risks: List[Dict[str, Any]] = []

    def _add_risk(oid_s: str, pid_s: str, r_type: str, sev: str, metrics: dict, reason: str):
        r = InventoryRisk(
            tenant_id=tenant_id,
            outlet_id=uuid.UUID(oid_s),
            product_id=uuid.UUID(pid_s),
            risk_type=r_type,
            severity=sev,
            supporting_metrics=metrics,
            reason=reason,
        )
        db.add(r)
        db.flush()
        o = outlets[oid_s]
        p = products[pid_s]
        created_risks.append(
            {
                "id": str(r.id),
                "outlet_id": oid_s,
                "outlet_code": o.outlet_code,
                "outlet_name": o.outlet_name,
                "product_id": pid_s,
                "sku": p.sku,
                "product_name": p.product_name,
                "risk_type": r_type,
                "severity": sev,
                "supporting_metrics": metrics,
                "reason": reason,
                "detected_at": r.detected_at.isoformat(),
            }
        )

    for row in analytics["sku_performance"]:
        oid_s = row["outlet_id"]
        pid_s = row["product_id"]
        stock = row["current_stock"]
        avg_d = row["avg_daily_demand"]
        dos = row["days_of_inventory_remaining"]
        units = row["units_sold"]

        if stock is None:
            _add_risk(
                oid_s,
                pid_s,
                "insufficient_data",
                "low",
                {"units_sold": units, "avg_daily_demand": avg_d},
                "No inventory snapshot available for this SKU and outlet.",
            )
            continue

        if stock == 0:
            _add_risk(
                oid_s,
                pid_s,
                "stockout",
                "critical",
                {"current_stock": stock, "avg_daily_demand": avg_d, "days_remaining": 0},
                f"Zero stock on hand at {row['outlet_code']} (avg daily demand {avg_d}).",
            )
        elif dos is not None and dos < 5:
            sev = "critical" if dos < 2 else "high"
            _add_risk(
                oid_s,
                pid_s,
                "stockout",
                sev,
                {"current_stock": stock, "avg_daily_demand": avg_d, "days_remaining": dos},
                f"Only {dos} days of inventory remaining ({stock} units on hand vs {avg_d}/day).",
            )
        elif dos is not None and dos > 45:
            sev = "high" if dos > 60 else "medium"
            _add_risk(
                oid_s,
                pid_s,
                "overstock",
                sev,
                {"current_stock": stock, "avg_daily_demand": avg_d, "days_remaining": dos},
                f"Excess stock holding {dos} days of supply ({stock} units on hand).",
            )

        if stock > 0 and units == 0:
            _add_risk(
                oid_s,
                pid_s,
                "slow_moving",
                "medium",
                {"current_stock": stock, "units_sold_lookback": 0, "lookback_days": lookback_days},
                f"Non-moving inventory: {stock} units on hand with 0 sales in last {lookback_days} days.",
            )

        pair_key = (oid_s, pid_s)
        if len(active_days_by_pair.get(pair_key, set())) < 7 and units > 0:
            _add_risk(
                oid_s,
                pid_s,
                "insufficient_data",
                "low",
                {"active_sale_days": len(active_days_by_pair.get(pair_key, set())), "units_sold": units},
                "Fewer than 7 active sales days available for reliable demand baseline.",
            )

        base_avg = baseline_qty.get(pair_key, 0.0) / 14.0
        rec_avg = recent_qty.get(pair_key, 0.0) / 3.0
        if base_avg >= 1.0:
            if rec_avg > base_avg * 2.0:
                _add_risk(
                    oid_s,
                    pid_s,
                    "sales_spike",
                    "medium",
                    {"recent_3d_avg": round(rec_avg, 2), "prior_14d_avg": round(base_avg, 2)},
                    f"Demand spike detected: recent 3-day avg ({rec_avg:.2f}/day) is >2x prior 14-day avg ({base_avg:.2f}/day).",
                )
            elif rec_avg < base_avg * 0.4:
                _add_risk(
                    oid_s,
                    pid_s,
                    "sales_drop",
                    "medium",
                    {"recent_3d_avg": round(rec_avg, 2), "prior_14d_avg": round(base_avg, 2)},
                    f"Demand drop detected: recent 3-day avg ({rec_avg:.2f}/day) is <40% of prior 14-day avg ({base_avg:.2f}/day).",
                )

    record_audit_event(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="risks.detected",
        entity_type="inventory_risk",
        entity_id=str(outlet_id or tenant_id),
        metadata={"risk_count": len(created_risks)},
    )
    db.commit()
    return created_risks


def generate_replenishment_recommendations(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    safety_stock_days: int = 5,
    lead_time_days: int = 3,
    moq: float = 1.0,
    horizon_days: int = 14,
    outlet_id: Optional[uuid.UUID] = None,
) -> List[Dict[str, Any]]:
    analytics = compute_retail_analytics(db, tenant_id=tenant_id, outlet_id=outlet_id, lookback_days=30)
    outlets = {str(o.id): o for o in db.query(Outlet).filter(Outlet.tenant_id == tenant_id).all()}
    products = {str(p.id): p for p in db.query(Product).filter(Product.tenant_id == tenant_id).all()}

    # Use latest DemandForecast if available, otherwise fall back to observed avg_daily_demand
    fc_rows = (
        db.query(DemandForecast)
        .filter(
            DemandForecast.tenant_id == tenant_id,
            DemandForecast.data_status == "sufficient",
        )
        .order_by(DemandForecast.generated_at.desc())
        .all()
    )
    fc_by_pair: Dict[tuple[str, str], DemandForecast] = {}
    for fc in fc_rows:
        key = (str(fc.outlet_id), str(fc.product_id))
        if key not in fc_by_pair:
            fc_by_pair[key] = fc

    # Replace pending recommendations for scope
    del_q = db.query(ReplenishmentRecommendation).filter(
        ReplenishmentRecommendation.tenant_id == tenant_id,
        ReplenishmentRecommendation.status == "pending",
    )
    if outlet_id:
        del_q = del_q.filter(ReplenishmentRecommendation.outlet_id == outlet_id)
    del_q.delete(synchronize_session=False)

    recs: List[Dict[str, Any]] = []
    for row in analytics["sku_performance"]:
        oid_s = row["outlet_id"]
        pid_s = row["product_id"]
        current_stock = row["current_stock"]
        if current_stock is None:
            continue

        fc = fc_by_pair.get((oid_s, pid_s))
        daily_demand = float(fc.avg_daily_demand) if fc and fc.avg_daily_demand is not None else row["avg_daily_demand"]
        if daily_demand <= 0:
            continue

        forecast_demand = round(daily_demand * horizon_days, 2)
        safety_stock_qty = round(daily_demand * safety_stock_days, 2)
        lead_time_demand = round(daily_demand * lead_time_days, 2)
        target_stock = forecast_demand + lead_time_demand + safety_stock_qty
        raw_need = max(0.0, target_stock - current_stock)

        if raw_need <= 0:
            continue

        eff_moq = max(moq, 1.0)
        suggested_qty = math.ceil(raw_need / eff_moq) * eff_moq if eff_moq > 1 else math.ceil(raw_need)
        post_order_stock = current_stock + suggested_qty
        expected_coverage = round(post_order_stock / daily_demand, 1)

        source_label = f"forecast ({fc.method})" if fc else "observed 30-day average demand"
        explanation = (
            f"Using {source_label} of {daily_demand:.2f} units/day: "
            f"{horizon_days}d horizon demand ({forecast_demand:.1f}) + "
            f"{lead_time_days}d lead-time ({lead_time_demand:.1f}) + "
            f"{safety_stock_days}d safety stock ({safety_stock_qty:.1f}) = "
            f"target {target_stock:.1f} units. Less current stock ({current_stock:.1f}) = "
            f"net need {raw_need:.1f}, rounded to MOQ {eff_moq:g} → {suggested_qty:.0f} units."
        )

        rec = ReplenishmentRecommendation(
            tenant_id=tenant_id,
            outlet_id=uuid.UUID(oid_s),
            product_id=uuid.UUID(pid_s),
            forecast_demand_qty=Decimal(str(forecast_demand)),
            current_stock_qty=Decimal(str(round(current_stock, 2))),
            safety_stock_qty=Decimal(str(safety_stock_qty)),
            lead_time_days=lead_time_days,
            moq=Decimal(str(eff_moq)),
            suggested_reorder_qty=Decimal(str(suggested_qty)),
            expected_coverage_days=Decimal(str(expected_coverage)),
            explanation=explanation,
            status="pending",
        )
        db.add(rec)
        db.flush()
        recs.append(
            {
                "id": str(rec.id),
                "outlet_id": oid_s,
                "outlet_code": outlets[oid_s].outlet_code,
                "outlet_name": outlets[oid_s].outlet_name,
                "product_id": pid_s,
                "sku": products[pid_s].sku,
                "product_name": products[pid_s].product_name,
                "forecast_demand_qty": float(rec.forecast_demand_qty),
                "current_stock_qty": float(rec.current_stock_qty),
                "safety_stock_qty": float(rec.safety_stock_qty),
                "lead_time_days": rec.lead_time_days,
                "moq": float(rec.moq),
                "suggested_reorder_qty": float(rec.suggested_reorder_qty),
                "expected_coverage_days": float(rec.expected_coverage_days) if rec.expected_coverage_days else None,
                "explanation": rec.explanation,
                "status": rec.status,
                "created_at": rec.created_at.isoformat(),
            }
        )

    record_audit_event(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="replenishment.generated",
        entity_type="replenishment_recommendation",
        entity_id=str(outlet_id or tenant_id),
        metadata={"count": len(recs), "safety_stock_days": safety_stock_days, "lead_time_days": lead_time_days},
    )
    db.commit()
    return recs


def get_intelligence_dashboard(db: Session, *, tenant_id: uuid.UUID) -> Dict[str, Any]:
    outlets = {o.id: o for o in db.query(Outlet).filter(Outlet.tenant_id == tenant_id).all()}
    products = {p.id: p for p in db.query(Product).filter(Product.tenant_id == tenant_id).all()}

    skus_analysed = (
        db.query(func.count(func.distinct(SalesTransactionItem.product_id)))
        .filter(SalesTransactionItem.tenant_id == tenant_id)
        .scalar()
        or 0
    )
    total_outlets = len(outlets)

    risks = (
        db.query(InventoryRisk)
        .filter(InventoryRisk.tenant_id == tenant_id)
        .order_by(InventoryRisk.detected_at.desc())
        .all()
    )
    stockout_risks = sum(1 for r in risks if r.risk_type == "stockout")
    overstock_risks = sum(1 for r in risks if r.risk_type == "overstock")

    sev_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    highest_risks = sorted(risks, key=lambda r: sev_rank.get(r.severity, 9))[:10]

    pending_replen = (
        db.query(func.count(ReplenishmentRecommendation.id))
        .filter(
            ReplenishmentRecommendation.tenant_id == tenant_id,
            ReplenishmentRecommendation.status == "pending",
        )
        .scalar()
        or 0
    )

    analytics = compute_retail_analytics(db, tenant_id=tenant_id, lookback_days=30)

    recent_events = (
        db.query(AuditEvent)
        .filter(
            AuditEvent.tenant_id == tenant_id,
            AuditEvent.action.in_(
                [
                    "forecast.generated",
                    "risks.detected",
                    "replenishment.generated",
                    "replenishment.approved",
                    "sku_mapping.approved",
                ]
            ),
        )
        .order_by(AuditEvent.created_at.desc())
        .limit(10)
        .all()
    )

    return {
        "total_skus_analysed": int(skus_analysed),
        "total_outlets": total_outlets,
        "stockout_risks_count": stockout_risks,
        "overstock_risks_count": overstock_risks,
        "products_requiring_replenishment": int(pending_replen),
        "demand_trends": analytics["daily_sales"][-30:],
        "highest_risk_products": [
            {
                "id": str(r.id),
                "outlet_code": outlets[r.outlet_id].outlet_code if r.outlet_id in outlets else "—",
                "sku": products[r.product_id].sku if r.product_id in products else "—",
                "product_name": products[r.product_id].product_name if r.product_id in products else "—",
                "risk_type": r.risk_type,
                "severity": r.severity,
                "reason": r.reason,
                "supporting_metrics": r.supporting_metrics,
            }
            for r in highest_risks
        ],
        "recent_intelligence_updates": [
            {
                "id": str(e.id),
                "action": e.action,
                "metadata": e.metadata_json or {},
                "created_at": e.created_at.isoformat(),
            }
            for e in recent_events
        ],
    }
