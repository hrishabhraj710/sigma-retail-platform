import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.catalog import Product
from app.models.intelligence import (
    DemandForecast,
    InventoryRisk,
    ReplenishmentRecommendation,
)
from app.models.tenant import Outlet, User
from app.services.analytics_engine import compute_retail_analytics
from app.services.audit import record_audit_event
from app.services.forecasting_engine import generate_forecasts
from app.services.intelligence_engine import (
    detect_inventory_risks,
    generate_replenishment_recommendations,
    get_intelligence_dashboard,
)

router = APIRouter(tags=["Retail Intelligence Engine"])


class ForecastRequest(BaseModel):
    method: str = Field(default="moving_average")
    horizon_days: int = Field(default=14)
    lookback_days: int = Field(default=30, ge=7, le=180)
    outlet_id: Optional[uuid.UUID] = None


class ReplenishmentRequest(BaseModel):
    safety_stock_days: int = Field(default=5, ge=0, le=60)
    lead_time_days: int = Field(default=3, ge=0, le=60)
    moq: float = Field(default=1.0, ge=1.0)
    horizon_days: int = Field(default=14, ge=1, le=90)
    outlet_id: Optional[uuid.UUID] = None


@router.get("/analytics/overview")
def get_analytics(
    outlet_id: Optional[uuid.UUID] = Query(default=None),
    lookback_days: int = Query(default=30, ge=7, le=180),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return compute_retail_analytics(
        db,
        tenant_id=current_user.tenant_id,
        outlet_id=outlet_id,
        lookback_days=lookback_days,
    )


@router.post("/forecasts/generate")
def run_forecasts(
    payload: ForecastRequest,
    current_user: User = Depends(
        require_roles("owner", "admin", "operations_manager", "procurement_manager")
    ),
    db: Session = Depends(get_db),
) -> List[dict]:
    try:
        return generate_forecasts(
            db,
            tenant_id=current_user.tenant_id,
            user_id=current_user.id,
            method=payload.method,
            horizon_days=payload.horizon_days,
            lookback_days=payload.lookback_days,
            outlet_id=payload.outlet_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/forecasts")
def list_forecasts(
    outlet_id: Optional[uuid.UUID] = Query(default=None),
    method: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict]:
    outlets = {o.id: o for o in db.query(Outlet).filter(Outlet.tenant_id == current_user.tenant_id).all()}
    products = {p.id: p for p in db.query(Product).filter(Product.tenant_id == current_user.tenant_id).all()}
    q = db.query(DemandForecast).filter(DemandForecast.tenant_id == current_user.tenant_id)
    if outlet_id:
        q = q.filter(DemandForecast.outlet_id == outlet_id)
    if method:
        q = q.filter(DemandForecast.method == method)
    rows = q.order_by(DemandForecast.generated_at.desc()).all()
    return [
        {
            "id": str(fc.id),
            "outlet_id": str(fc.outlet_id),
            "outlet_code": outlets[fc.outlet_id].outlet_code if fc.outlet_id in outlets else "—",
            "outlet_name": outlets[fc.outlet_id].outlet_name if fc.outlet_id in outlets else "—",
            "product_id": str(fc.product_id),
            "sku": products[fc.product_id].sku if fc.product_id in products else "—",
            "product_name": products[fc.product_id].product_name if fc.product_id in products else "—",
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
        for fc in rows
    ]


@router.post("/risks/detect")
def run_risk_detection(
    outlet_id: Optional[uuid.UUID] = Query(default=None),
    current_user: User = Depends(
        require_roles("owner", "admin", "operations_manager", "procurement_manager")
    ),
    db: Session = Depends(get_db),
) -> List[dict]:
    return detect_inventory_risks(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        outlet_id=outlet_id,
    )


@router.get("/risks")
def list_risks(
    risk_type: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict]:
    outlets = {o.id: o for o in db.query(Outlet).filter(Outlet.tenant_id == current_user.tenant_id).all()}
    products = {p.id: p for p in db.query(Product).filter(Product.tenant_id == current_user.tenant_id).all()}
    q = db.query(InventoryRisk).filter(InventoryRisk.tenant_id == current_user.tenant_id)
    if risk_type:
        q = q.filter(InventoryRisk.risk_type == risk_type)
    if severity:
        q = q.filter(InventoryRisk.severity == severity)
    rows = q.order_by(InventoryRisk.detected_at.desc()).all()
    return [
        {
            "id": str(r.id),
            "outlet_id": str(r.outlet_id),
            "outlet_code": outlets[r.outlet_id].outlet_code if r.outlet_id in outlets else "—",
            "outlet_name": outlets[r.outlet_id].outlet_name if r.outlet_id in outlets else "—",
            "product_id": str(r.product_id),
            "sku": products[r.product_id].sku if r.product_id in products else "—",
            "product_name": products[r.product_id].product_name if r.product_id in products else "—",
            "risk_type": r.risk_type,
            "severity": r.severity,
            "supporting_metrics": r.supporting_metrics,
            "reason": r.reason,
            "detected_at": r.detected_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/replenishment/generate")
def run_replenishment(
    payload: ReplenishmentRequest,
    current_user: User = Depends(
        require_roles("owner", "admin", "operations_manager", "procurement_manager")
    ),
    db: Session = Depends(get_db),
) -> List[dict]:
    return generate_replenishment_recommendations(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        safety_stock_days=payload.safety_stock_days,
        lead_time_days=payload.lead_time_days,
        moq=payload.moq,
        horizon_days=payload.horizon_days,
        outlet_id=payload.outlet_id,
    )


@router.get("/replenishment")
def list_replenishment(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict]:
    outlets = {o.id: o for o in db.query(Outlet).filter(Outlet.tenant_id == current_user.tenant_id).all()}
    products = {p.id: p for p in db.query(Product).filter(Product.tenant_id == current_user.tenant_id).all()}
    q = db.query(ReplenishmentRecommendation).filter(
        ReplenishmentRecommendation.tenant_id == current_user.tenant_id
    )
    if status_filter:
        q = q.filter(ReplenishmentRecommendation.status == status_filter)
    rows = q.order_by(ReplenishmentRecommendation.created_at.desc()).all()
    return [
        {
            "id": str(rec.id),
            "outlet_id": str(rec.outlet_id),
            "outlet_code": outlets[rec.outlet_id].outlet_code if rec.outlet_id in outlets else "—",
            "outlet_name": outlets[rec.outlet_id].outlet_name if rec.outlet_id in outlets else "—",
            "product_id": str(rec.product_id),
            "sku": products[rec.product_id].sku if rec.product_id in products else "—",
            "product_name": products[rec.product_id].product_name if rec.product_id in products else "—",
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
        for rec in rows
    ]


@router.post("/replenishment/{rec_id}/decision")
def decide_replenishment(
    rec_id: uuid.UUID,
    decision: str = Query(..., pattern="^(approved|dismissed)$"),
    current_user: User = Depends(
        require_roles("owner", "admin", "operations_manager", "procurement_manager")
    ),
    db: Session = Depends(get_db),
) -> dict:
    rec = (
        db.query(ReplenishmentRecommendation)
        .filter(
            ReplenishmentRecommendation.id == rec_id,
            ReplenishmentRecommendation.tenant_id == current_user.tenant_id,
        )
        .first()
    )
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recommendation not found.")
    rec.status = decision
    rec.reviewed_by_user_id = current_user.id
    rec.reviewed_at = datetime.now(timezone.utc)
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        action=f"replenishment.{decision}",
        entity_type="replenishment_recommendation",
        entity_id=str(rec.id),
    )
    db.commit()
    return {"id": str(rec.id), "status": rec.status}


@router.get("/intelligence/dashboard")
def intelligence_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_intelligence_dashboard(db, tenant_id=current_user.tenant_id)
