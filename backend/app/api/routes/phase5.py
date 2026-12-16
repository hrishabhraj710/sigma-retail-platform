import uuid
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.automation import AutomationRule, AutomationRunLog
from app.models.tenant import User
from app.services.ai_provider import check_ai_health
from app.services.audit import record_audit_event
from app.services.automation_service import run_autonomous_operations
from app.services.copilot_service import (
    answer_copilot_question,
    get_business_intelligence_summary,
)

router = APIRouter(tags=["AI Copilot, BI & Autonomous Operations"])


class CopilotQueryRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    history: Optional[List[Dict[str, str]]] = None


class AutomationRuleCreate(BaseModel):
    rule_name: str = Field(min_length=2, max_length=160)
    rule_type: str = Field(pattern="^(below_reorder_point|stockout_risk|excess_inventory|auto_draft_po)$")
    threshold_days: Optional[int] = Field(default=None, ge=0, le=365)
    auto_create_draft_po: bool = False
    is_enabled: bool = True


class AutomationRuleToggle(BaseModel):
    is_enabled: bool


@router.get("/ai/health")
def ai_health(current_user: User = Depends(get_current_user)) -> dict:
    return check_ai_health()


@router.post("/ai/copilot/query")
def copilot_query(
    payload: CopilotQueryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return answer_copilot_question(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        question=payload.question,
        history=payload.history,
    )


@router.get("/bi/summary")
def bi_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_business_intelligence_summary(db, tenant_id=current_user.tenant_id)


@router.get("/automation/rules")
def list_automation_rules(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict]:
    rows = (
        db.query(AutomationRule)
        .filter(AutomationRule.tenant_id == current_user.tenant_id)
        .order_by(AutomationRule.created_at.desc())
        .all()
    )
    return [
        {
            "id": str(r.id),
            "rule_name": r.rule_name,
            "rule_type": r.rule_type,
            "threshold_days": r.threshold_days,
            "auto_create_draft_po": r.auto_create_draft_po,
            "is_enabled": r.is_enabled,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/automation/rules", status_code=status.HTTP_201_CREATED)
def create_automation_rule(
    payload: AutomationRuleCreate,
    current_user: User = Depends(require_roles("owner", "admin", "operations_manager")),
    db: Session = Depends(get_db),
) -> dict:
    rule = AutomationRule(
        tenant_id=current_user.tenant_id,
        rule_name=payload.rule_name.strip(),
        rule_type=payload.rule_type,
        threshold_days=payload.threshold_days,
        auto_create_draft_po=payload.auto_create_draft_po,
        is_enabled=payload.is_enabled,
    )
    db.add(rule)
    db.flush()
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        action="automation_rule.created",
        entity_type="automation_rule",
        entity_id=str(rule.id),
    )
    db.commit()
    db.refresh(rule)
    return {"id": str(rule.id), "rule_name": rule.rule_name, "is_enabled": rule.is_enabled}


@router.patch("/automation/rules/{rule_id}")
def toggle_automation_rule(
    rule_id: uuid.UUID,
    payload: AutomationRuleToggle,
    current_user: User = Depends(require_roles("owner", "admin", "operations_manager")),
    db: Session = Depends(get_db),
) -> dict:
    rule = (
        db.query(AutomationRule)
        .filter(AutomationRule.id == rule_id, AutomationRule.tenant_id == current_user.tenant_id)
        .first()
    )
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Automation rule not found.")
    rule.is_enabled = payload.is_enabled
    db.commit()
    return {"id": str(rule.id), "is_enabled": rule.is_enabled}


@router.post("/automation/run")
def trigger_automation(
    current_user: User = Depends(
        require_roles("owner", "admin", "operations_manager", "procurement_manager")
    ),
    db: Session = Depends(get_db),
) -> dict:
    return run_autonomous_operations(
        db, tenant_id=current_user.tenant_id, user_id=current_user.id
    )


@router.get("/automation/logs")
def list_automation_logs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict]:
    rows = (
        db.query(AutomationRunLog)
        .filter(AutomationRunLog.tenant_id == current_user.tenant_id)
        .order_by(AutomationRunLog.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": str(r.id),
            "alerts_created": r.alerts_created,
            "draft_pos_created": r.draft_pos_created,
            "summary": r.summary,
            "details": r.details_json or {},
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
