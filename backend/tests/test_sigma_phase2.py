from datetime import datetime, timedelta, timezone
import pytest

from app.core.config import Settings
from app.core.security import hash_password
from app.models.tenant import User


def _signup(client, email: str, business: str, code: str = "OUT-01"):
    resp = client.post(
        "/api/v1/auth/signup",
        json={
            "business_name": business,
            "business_type": "supermarket",
            "owner_name": "Owner",
            "email": email,
            "password": "StrongPassword123!",
            "initial_outlet_name": f"{business} Main",
            "initial_outlet_code": code,
            "initial_outlet_city": "Mumbai",
        },
    )
    assert resp.status_code == 201, resp.text
    d = resp.json()
    return {"Authorization": f"Bearer {d['access_token']}"}, d


def test_security_hardening_signout_and_prod_secret():
    prod_cfg = Settings(APP_ENV="production", SECRET_KEY="dev-secret-key-change-before-production-sigma-2026", DATABASE_URL="postgresql+psycopg://u:p@localhost/db")
    with pytest.raises(ValueError):
        prod_cfg.validate_production_safety()

    safe_cfg = Settings(APP_ENV="production", SECRET_KEY="A" * 40, DATABASE_URL="postgresql+psycopg://u:p@localhost/db")
    safe_cfg.validate_production_safety()


def test_signout_revokes_token_and_rbac_enforced(client, db_session):
    headers, data = _signup(client, "sec@example.com", "SecureMart", "SEC-01")
    # Signout revokes existing JWT
    assert client.post("/api/v1/auth/signout", headers=headers).status_code == 200
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401

    # Create store_manager and verify RBAC blocks outlet creation
    sm = User(
        tenant_id=data["tenant"]["id"] if isinstance(data["tenant"]["id"], str) else data["tenant"]["id"],
        name="Store Mgr",
        email="sm@example.com",
        password_hash=hash_password("StrongPass123!"),
        role="store_manager",
        is_active=True,
    )
    # Re-fetch via UUID
    import uuid
    sm.tenant_id = uuid.UUID(data["tenant"]["id"])
    db_session.add(sm)
    db_session.commit()

    sm_login = client.post(
        "/api/v1/auth/signin",
        json={"email": "sm@example.com", "password": "StrongPass123!"},
    )
    assert sm_login.status_code == 200
    sm_headers = {"Authorization": f"Bearer {sm_login.json()['access_token']}"}
    denied = client.post(
        "/api/v1/outlets",
        headers=sm_headers,
        json={"outlet_name": "Unauthorized", "outlet_code": "UN-01"},
    )
    assert denied.status_code == 403


def test_phase2_full_intelligence_pipeline_and_isolation(client):
    headers_a, _ = _signup(client, "intel_a@example.com", "Sigma Mart A", "STR-01")
    headers_b, _ = _signup(client, "intel_b@example.com", "Sigma Mart B", "STR-B1")

    # 1. Import Product Master (3 SKUs: fast, slow/overstock, sparse history)
    pm_csv = (
        "sku,product_name,unit_of_measure,selling_price,cost_price\n"
        "SKU-FAST,Amul Milk 1L,l,65,55\n"
        "SKU-SLOW,Gourmet Olive Oil,bottle,850,700\n"
        "SKU-SPARSE,New Snack Pack,pcs,20,15\n"
    ).encode("utf-8")
    up_pm = client.post(
        "/api/v1/imports",
        headers=headers_a,
        data={"import_type": "product_master"},
        files={"file": ("pm.csv", pm_csv, "text/csv")},
    )
    pm_id = up_pm.json()["id"]
    client.post(f"/api/v1/imports/{pm_id}/validate", headers=headers_a, json={"column_mapping": up_pm.json()["suggested_mapping"]})
    client.post(f"/api/v1/imports/{pm_id}/confirm", headers=headers_a)

    # 2. Import Historical Sales: 10 days for SKU-FAST, 2 days for SKU-SPARSE, plus 1 unmatched SKU 'LEGACY-MILK-1L'
    base_day = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    lines = ["transaction_id,transaction_timestamp,sku_or_barcode,quantity,unit_price,outlet_code"]
    for i in range(10):
        d_str = (base_day + timedelta(days=i)).isoformat()
        lines.append(f"TX-F-{i},{d_str},SKU-FAST,10,65,STR-01")
    lines.append(f"TX-SP-1,{base_day.isoformat()},SKU-SPARSE,2,20,STR-01")
    lines.append(f"TX-UNM-1,{base_day.isoformat()},LEGACY-MILK-1L,5,65,STR-01")
    sales_csv = "\n".join(lines).encode("utf-8")

    up_s = client.post(
        "/api/v1/imports",
        headers=headers_a,
        data={"import_type": "historical_sales"},
        files={"file": ("sales.csv", sales_csv, "text/csv")},
    )
    s_id = up_s.json()["id"]
    val_s = client.post(
        f"/api/v1/imports/{s_id}/validate",
        headers=headers_a,
        json={"column_mapping": up_s.json()["suggested_mapping"]},
    ).json()
    assert val_s["valid_rows"] == 11
    assert val_s["failed_rows"] == 1  # LEGACY-MILK-1L
    client.post(f"/api/v1/imports/{s_id}/confirm", headers=headers_a)

    # Verify SKU Mapping review queue captured LEGACY-MILK-1L and approve it -> SKU-FAST
    mappings = client.get("/api/v1/sku-mappings", headers=headers_a).json()
    assert len(mappings) == 1
    assert mappings[0]["source_sku"] == "LEGACY-MILK-1L"
    assert mappings[0]["status"] == "pending_review"

    prods = client.get("/api/v1/products?search=SKU-FAST", headers=headers_a).json()["items"]
    fast_id = prods[0]["id"]
    app_res = client.post(
        f"/api/v1/sku-mappings/{mappings[0]['id']}/approve",
        headers=headers_a,
        json={"product_id": fast_id},
    )
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "approved"

    # 3. Import Inventory: SKU-FAST has 5 units (stockout risk!), SKU-SLOW has 100 units (non-moving)
    inv_csv = (
        "sku,outlet_code,quantity_on_hand,snapshot_timestamp\n"
        "SKU-FAST,STR-01,5,2026-12-11T10:00:00Z\n"
        "SKU-SLOW,STR-01,100,2026-12-11T10:00:00Z\n"
    ).encode("utf-8")
    up_i = client.post(
        "/api/v1/imports",
        headers=headers_a,
        data={"import_type": "current_inventory"},
        files={"file": ("inv.csv", inv_csv, "text/csv")},
    )
    i_id = up_i.json()["id"]
    client.post(f"/api/v1/imports/{i_id}/validate", headers=headers_a, json={"column_mapping": up_i.json()["suggested_mapping"]})
    client.post(f"/api/v1/imports/{i_id}/confirm", headers=headers_a)

    # 4. Analytics Engine
    analytics = client.get("/api/v1/analytics/overview", headers=headers_a).json()
    assert len(analytics["daily_sales"]) >= 10
    assert len(analytics["outlet_summary"]) == 1

    # 5. Demand Forecasting (Moving Average + Exponential Smoothing; sparse SKU flagged insufficient_history)
    fc_ma = client.post(
        "/api/v1/forecasts/generate",
        headers=headers_a,
        json={"method": "moving_average", "horizon_days": 14, "lookback_days": 30},
    ).json()
    by_sku = {f["sku"]: f for f in fc_ma}
    assert by_sku["SKU-FAST"]["data_status"] == "sufficient"
    assert by_sku["SKU-FAST"]["forecast_total_qty"] > 0
    assert by_sku["SKU-SPARSE"]["data_status"] == "insufficient_history"
    assert by_sku["SKU-SPARSE"]["forecast_total_qty"] is None

    fc_es = client.post(
        "/api/v1/forecasts/generate",
        headers=headers_a,
        json={"method": "exponential_smoothing", "horizon_days": 7, "lookback_days": 30},
    ).json()
    assert any(f["method"] == "exponential_smoothing" and f["horizon_days"] == 7 for f in fc_es)

    # 6. Inventory Risk Detection
    risks = client.post("/api/v1/risks/detect", headers=headers_a).json()
    risk_pairs = {(r["sku"], r["risk_type"]) for r in risks}
    assert ("SKU-FAST", "stockout") in risk_pairs
    assert ("SKU-SLOW", "slow_moving") in risk_pairs
    assert ("SKU-SPARSE", "insufficient_data") in risk_pairs

    # 7. Replenishment Recommendations + Human Decision
    recs = client.post(
        "/api/v1/replenishment/generate",
        headers=headers_a,
        json={"safety_stock_days": 5, "lead_time_days": 3, "moq": 5, "horizon_days": 14},
    ).json()
    assert len(recs) >= 1
    fast_rec = next(r for r in recs if r["sku"] == "SKU-FAST")
    assert fast_rec["suggested_reorder_qty"] > 0
    assert fast_rec["suggested_reorder_qty"] % 5 == 0  # MOQ multiple

    dec = client.post(
        f"/api/v1/replenishment/{fast_rec['id']}/decision?decision=approved",
        headers=headers_a,
    )
    assert dec.status_code == 200
    assert dec.json()["status"] == "approved"

    # 8. Intelligence Dashboard + Tenant Isolation
    dash_a = client.get("/api/v1/intelligence/dashboard", headers=headers_a).json()
    assert dash_a["total_skus_analysed"] == 2
    assert dash_a["stockout_risks_count"] >= 1

    dash_b = client.get("/api/v1/intelligence/dashboard", headers=headers_b).json()
    assert dash_b["total_skus_analysed"] == 0
    assert dash_b["stockout_risks_count"] == 0

