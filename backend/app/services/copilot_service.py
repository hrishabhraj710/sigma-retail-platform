import json
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.intelligence import InventoryRisk, ReplenishmentRecommendation
from app.models.procurement import PurchaseOrder
from app.services.advanced_analytics import compute_intelligent_analytics
from app.services.ai_provider import check_ai_health, generate_ai_explanation
from app.services.audit import record_audit_event
from app.services.intelligence_engine import get_intelligence_dashboard


def answer_copilot_question(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    question: str,
    history: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    q_lower = question.strip().lower()
    adv = compute_intelligent_analytics(db, tenant_id=tenant_id, lookback_days=30)
    intel = get_intelligence_dashboard(db, tenant_id=tenant_id)
    risks = db.query(InventoryRisk).filter(InventoryRisk.tenant_id == tenant_id).all()
    recs = (
        db.query(ReplenishmentRecommendation)
        .filter(ReplenishmentRecommendation.tenant_id == tenant_id)
        .order_by(ReplenishmentRecommendation.created_at.desc())
        .limit(20)
        .all()
    )
    pos = db.query(PurchaseOrder).filter(PurchaseOrder.tenant_id == tenant_id).all()

    items = adv["items"]
    calculated_data: Dict[str, Any] = {}
    fallback_lines: List[str] = []

    if "stockout" in q_lower or "run out" in q_lower:
        at_risk = sorted(
            [i for i in items if (i["stockout_probability_pct"] or 0) >= 25 or (i["days_of_inventory_remaining"] is not None and i["days_of_inventory_remaining"] < 5) or i["current_stock"] == 0],
            key=lambda x: (x["days_of_inventory_remaining"] if x["days_of_inventory_remaining"] is not None else 999),
        )[:10]
        calculated_data = {"stockout_candidates": at_risk}
        if at_risk:
            fallback_lines.append(f"Found {len(at_risk)} SKU-outlet pair(s) at stockout risk:")
            for r in at_risk[:5]:
                fallback_lines.append(
                    f"- {r['sku']} ({r['outlet_code']}): stock {r['current_stock']}, avg demand {r['avg_daily_demand']}/day, "
                    f"days remaining {r['days_of_inventory_remaining']}, stockout prob {r['stockout_probability_pct']}%, ROP {r['dynamic_reorder_point']}."
                )
        else:
            fallback_lines.append("No SKU-outlet pairs currently show immediate stockout risk.")

    elif "overstock" in q_lower or "excess" in q_lower or "capital" in q_lower or "dead" in q_lower:
        over = [i for i in items if i["is_overstock"] or i["is_dead_stock"]][:10]
        calculated_data = {
            "total_working_capital": adv["total_working_capital"],
            "excess_capital_locked": adv["excess_capital_locked"],
            "dead_stock_count": adv["dead_stock_count"],
            "overstocked_items": over,
        }
        fallback_lines.append(
            f"Total working capital in stock: {adv['total_working_capital']:.2f}. "
            f"Capital locked in excess/dead stock (>45 days supply or 0 sales): {adv['excess_capital_locked']:.2f} "
            f"({adv['dead_stock_count']} dead-stock item(s))."
        )
        for o in over[:5]:
            fallback_lines.append(
                f"- {o['sku']} ({o['outlet_code']}): stock {o['current_stock']}, value {o['working_capital_value']}, days remaining {o['days_of_inventory_remaining']}."
            )

    elif "reorder" in q_lower or "replenish" in q_lower or "requirement" in q_lower:
        pending = [r for r in recs if r.status == "pending"][:10]
        need_rop = [i for i in items if i["current_stock"] is not None and i["current_stock"] <= i["dynamic_reorder_point"]][:10]
        calculated_data = {
            "pending_recommendations_count": len(pending),
            "below_rop_items": need_rop,
        }
        fallback_lines.append(
            f"There are {len(pending)} pending replenishment recommendation(s) and {len(need_rop)} SKU-outlet pair(s) at or below their dynamic reorder point."
        )
        for n in need_rop[:5]:
            fallback_lines.append(
                f"- {n['sku']} ({n['outlet_code']}): stock {n['current_stock']} <= ROP {n['dynamic_reorder_point']} (safety stock {n['dynamic_safety_stock']})."
            )

    elif "supplier" in q_lower or "procurement" in q_lower:
        sup_perf = adv["supplier_performance"]
        open_exposure = sum(float(p.total_amount) for p in pos if p.status in ("draft", "pending_approval", "approved", "sent", "partially_received"))
        calculated_data = {
            "open_po_exposure": round(open_exposure, 2),
            "supplier_performance": sup_perf,
        }
        fallback_lines.append(f"Open procurement exposure across active POs: {open_exposure:.2f}.")
        for s in sup_perf[:5]:
            fallback_lines.append(
                f"- {s['supplier_name']}: {s['po_count']} PO(s), total spend {s['total_spend']}, fulfilment {s['fulfilment_rate_pct']}%."
            )

    elif "unusual" in q_lower or "anomaly" in q_lower or "spike" in q_lower or "drop" in q_lower:
        anomalies = [i for i in items if i["is_anomaly"]][:10]
        calculated_data = {"anomalies_detected": len(anomalies), "items": anomalies}
        if anomalies:
            fallback_lines.append(f"Detected {len(anomalies)} SKU-outlet pair(s) with unusual demand (|z-score| >= 2.0):")
            for a in anomalies[:5]:
                fallback_lines.append(
                    f"- {a['sku']} ({a['outlet_code']}): z-score {a['anomaly_z_score']}, avg {a['avg_daily_demand']}/day."
                )
        else:
            fallback_lines.append("No statistically significant demand anomalies (|z-score| >= 2.0) detected.")

    else:
        calculated_data = {
            "inventory_health_score": adv["inventory_health_score"],
            "total_skus_analysed": intel["total_skus_analysed"],
            "stockout_risks_count": intel["stockout_risks_count"],
            "overstock_risks_count": intel["overstock_risks_count"],
            "excess_capital_locked": adv["excess_capital_locked"],
            "total_risks": len(risks),
        }
        fallback_lines.append(
            f"Inventory Health Score is {adv['inventory_health_score']}%. "
            f"Analysed {intel['total_skus_analysed']} SKU(s) across {intel['total_outlets']} outlet(s): "
            f"{intel['stockout_risks_count']} stockout risk(s), {intel['overstock_risks_count']} overstock risk(s), "
            f"and {adv['excess_capital_locked']:.2f} locked in excess/dead inventory."
        )

    fallback_text = "\n".join(fallback_lines)
    ai_res = generate_ai_explanation(
        system_prompt=(
            "You are SIGMA Retail Operations Copilot. Explain the calculated metrics below clearly and concisely. "
            "Never invent numbers not present in the JSON context. Never claim to execute orders or change stock."
        ),
        user_prompt=f"Question: {question}\nRecent context: {json.dumps(history[-4:] if history else [])}\nCalculated Data: {json.dumps(calculated_data)[:3500]}",
        fallback_text=fallback_text,
    )

    record_audit_event(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="copilot.queried",
        entity_type="ai_copilot",
        entity_id=str(tenant_id),
        metadata={"ai_mode": ai_res.ai_mode, "question_preview": question[:120]},
    )
    db.commit()

    return {
        "question": question,
        "explanation": ai_res.text,
        "ai_mode": ai_res.ai_mode,
        "provider": ai_res.provider,
        "model": ai_res.model,
        "ai_available": ai_res.available,
        "calculated_data": calculated_data,
        "disclaimer": "Calculated metrics come directly from your workspace database. AI cannot approve or execute orders.",
    }


def get_business_intelligence_summary(db: Session, *, tenant_id: uuid.UUID) -> Dict[str, Any]:
    adv = compute_intelligent_analytics(db, tenant_id=tenant_id, lookback_days=30)
    intel = get_intelligence_dashboard(db, tenant_id=tenant_id)
    ai_health = check_ai_health()

    recs = (
        db.query(ReplenishmentRecommendation)
        .filter(
            ReplenishmentRecommendation.tenant_id == tenant_id,
            ReplenishmentRecommendation.status == "pending",
        )
        .order_by(ReplenishmentRecommendation.suggested_reorder_qty.desc())
        .limit(10)
        .all()
    )

    deterministic_summary = (
        f"Daily Business Summary ({adv['reference_date']}): Inventory Health Score is {adv['inventory_health_score']}%. "
        f"Tracking {adv['total_sku_outlet_pairs']} SKU-outlet pairs with {adv['total_working_capital']:.2f} total working capital "
        f"and {adv['excess_capital_locked']:.2f} locked in excess/dead stock. "
        f"Active risks: {intel['stockout_risks_count']} stockout, {intel['overstock_risks_count']} overstock, "
        f"{adv['anomalies_detected']} demand anomaly(ies), and {len(recs)} pending replenishment action(s)."
    )

    ai_res = generate_ai_explanation(
        system_prompt="Summarize this retail business intelligence snapshot in 3 concise executive sentences using only the provided numbers.",
        user_prompt=deterministic_summary,
        fallback_text=deterministic_summary,
    )

    return {
        "ai_health": ai_health,
        "ai_mode": ai_res.ai_mode,
        "daily_business_summary": ai_res.text,
        "ai_notice": None if ai_res.available else "AI explanations unavailable; showing deterministic analytical summary.",
        "inventory_health_score": adv["inventory_health_score"],
        "stockout_risks_count": intel["stockout_risks_count"],
        "overstock_risks_count": intel["overstock_risks_count"],
        "excess_inventory_exposure": adv["excess_capital_locked"],
        "total_working_capital": adv["total_working_capital"],
        "dead_stock_count": adv["dead_stock_count"],
        "anomalies_detected": adv["anomalies_detected"],
        "sufficient_forecasts_count": adv["sufficient_forecasts_count"],
        "demand_trends": intel["demand_trends"],
        "supplier_performance": adv["supplier_performance"],
        "replenishment_priorities_count": len(recs),
        "analytics_items": adv["items"][:50],
    }
