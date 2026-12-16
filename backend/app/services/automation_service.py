import uuid
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.models.automation import AutomationRule, AutomationRunLog
from app.models.intelligence import ReplenishmentRecommendation
from app.services.audit import record_audit_event
from app.services.intelligence_engine import (
    detect_inventory_risks,
    generate_replenishment_recommendations,
)
from app.services.procurement_service import create_draft_po_from_recommendation


def run_autonomous_operations(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
) -> Dict[str, Any]:
    rules = (
        db.query(AutomationRule)
        .filter(AutomationRule.tenant_id == tenant_id, AutomationRule.is_enabled.is_(True))
        .all()
    )
    risks = detect_inventory_risks(db, tenant_id=tenant_id, user_id=user_id)
    recs = generate_replenishment_recommendations(
        db, tenant_id=tenant_id, user_id=user_id
    )

    auto_draft_enabled = any(r.auto_create_draft_po or r.rule_type == "auto_draft_po" for r in rules)
    draft_pos_created = 0
    draft_po_numbers: List[str] = []

    if auto_draft_enabled and recs:
        pending_recs = (
            db.query(ReplenishmentRecommendation)
            .filter(
                ReplenishmentRecommendation.tenant_id == tenant_id,
                ReplenishmentRecommendation.status == "pending",
            )
            .all()
        )
        for rec in pending_recs[:10]:
            try:
                # Only draft PO; never auto-approve, auto-send, or mutate stock
                rec.status = "approved"
                db.flush()
                po = create_draft_po_from_recommendation(
                    db,
                    tenant_id=tenant_id,
                    user_id=user_id,
                    recommendation_id=rec.id,
                )
                draft_pos_created += 1
                draft_po_numbers.append(po.po_number)
            except ValueError:
                rec.status = "pending"
                db.flush()
                continue

    summary = (
        f"Evaluated {len(rules)} active rule(s): detected {len(risks)} risk(s), "
        f"generated {len(recs)} replenishment recommendation(s), "
        f"created {draft_pos_created} draft PO(s) awaiting human approval."
    )
    run_log = AutomationRunLog(
        tenant_id=tenant_id,
        rule_id=rules[0].id if rules else None,
        triggered_by_user_id=user_id,
        alerts_created=len(risks),
        draft_pos_created=draft_pos_created,
        summary=summary,
        details_json={"draft_po_numbers": draft_po_numbers, "recommendations_count": len(recs)},
    )
    db.add(run_log)
    record_audit_event(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="automation.executed",
        entity_type="automation_run",
        entity_id=str(tenant_id),
        metadata={"alerts": len(risks), "recommendations": len(recs), "draft_pos": draft_pos_created},
    )
    db.commit()
    db.refresh(run_log)
    return {
        "run_id": str(run_log.id),
        "alerts_created": len(risks),
        "recommendations_generated": len(recs),
        "draft_pos_created": draft_pos_created,
        "draft_po_numbers": draft_po_numbers,
        "summary": summary,
        "created_at": run_log.created_at.isoformat(),
    }
