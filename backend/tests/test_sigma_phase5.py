from datetime import datetime, timedelta, timezone
from unittest.mock import patch


def _signup(client, email: str, business: str, code: str = "STR-01"):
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


def test_phase5_ai_copilot_bi_automation_and_isolation(client):
    # Health endpoint includes DB & AI status + X-Request-ID
    h = client.get("/health")
    assert h.status_code == 200
    assert h.headers.get("X-Request-ID")
    assert h.json()["database"] == "ok"
    assert "ai" in h.json()

    headers_a, _ = _signup(client, "p5_a@example.com", "Phase5 Mart A", "P5-01")
    headers_b, _ = _signup(client, "p5_b@example.com", "Phase5 Mart B", "P5-B1")

    # Seed Product, Sales (10 days), Inventory (low stock), Supplier
    pm_csv = (
        "sku,product_name,unit_of_measure,selling_price,cost_price\n"
        "P5-MILK,Fresh Milk 1L,l,60,45\n"
        "P5-DEAD,Dead Stock Jar,pcs,150,100\n"
    ).encode("utf-8")
    up_pm = client.post(
        "/api/v1/imports",
        headers=headers_a,
        data={"import_type": "product_master"},
        files={"file": ("pm.csv", pm_csv, "text/csv")},
    ).json()
    client.post(f"/api/v1/imports/{up_pm['id']}/validate", headers=headers_a, json={"column_mapping": up_pm["suggested_mapping"]})
    client.post(f"/api/v1/imports/{up_pm['id']}/confirm", headers=headers_a)

    base = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    lines = ["transaction_id,transaction_timestamp,sku_or_barcode,quantity,unit_price,outlet_code"]
    for i in range(10):
        lines.append(f"P5TX-{i},{(base + timedelta(days=i)).isoformat()},P5-MILK,10,60,P5-01")
    up_s = client.post(
        "/api/v1/imports",
        headers=headers_a,
        data={"import_type": "historical_sales"},
        files={"file": ("sales.csv", "\n".join(lines).encode("utf-8"), "text/csv")},
    ).json()
    client.post(f"/api/v1/imports/{up_s['id']}/validate", headers=headers_a, json={"column_mapping": up_s["suggested_mapping"]})
    client.post(f"/api/v1/imports/{up_s['id']}/confirm", headers=headers_a)

    inv_csv = (
        "sku,outlet_code,quantity_on_hand,snapshot_timestamp\n"
        "P5-MILK,P5-01,3,2026-12-11T10:00:00Z\n"
        "P5-DEAD,P5-01,20,2026-12-11T10:00:00Z\n"
    ).encode("utf-8")
    up_i = client.post(
        "/api/v1/imports",
        headers=headers_a,
        data={"import_type": "current_inventory"},
        files={"file": ("inv.csv", inv_csv, "text/csv")},
    ).json()
    client.post(f"/api/v1/imports/{up_i['id']}/validate", headers=headers_a, json={"column_mapping": up_i["suggested_mapping"]})
    client.post(f"/api/v1/imports/{up_i['id']}/confirm", headers=headers_a)

    prod_id = client.get("/api/v1/products?search=P5-MILK", headers=headers_a).json()["items"][0]["id"]
    sup = client.post("/api/v1/suppliers", headers=headers_a, json={"supplier_name": "P5 Dairy", "supplier_code": "SUP-P5"}).json()
    client.post(
        f"/api/v1/suppliers/{sup['id']}/products",
        headers=headers_a,
        json={"product_id": prod_id, "unit_cost": 45, "lead_time_days": 3, "moq": 5, "is_preferred": True},
    )

    # 1. Business Intelligence Summary (deterministic fallback when AI_ENABLED=False)
    bi = client.get("/api/v1/bi/summary", headers=headers_a)
    assert bi.status_code == 200
    bi_data = bi.json()
    assert bi_data["ai_mode"] == "deterministic_fallback"
    assert bi_data["dead_stock_count"] == 1
    assert bi_data["excess_inventory_exposure"] > 0

    # 2. AI Copilot Deterministic Fallback
    cp = client.post(
        "/api/v1/ai/copilot/query",
        headers=headers_a,
        json={"question": "Which products are at risk of stockout?"},
    )
    assert cp.status_code == 200
    assert cp.json()["ai_mode"] == "deterministic_fallback"
    assert "P5-MILK" in cp.json()["explanation"]

    # 3. AI Copilot with Mocked Ollama Provider
    with patch("app.services.copilot_service.generate_ai_explanation") as mock_ai:
        from app.services.ai_provider import AIResponse
        mock_ai.return_value = AIResponse(
            text="P5-MILK is critically low at 3 units.",
            ai_mode="ollama",
            model="llama3.2",
            provider="ollama",
            available=True,
        )
        cp_ollama = client.post(
            "/api/v1/ai/copilot/query",
            headers=headers_a,
            json={"question": "What should I reorder today?"},
        )
        assert cp_ollama.status_code == 200
        assert cp_ollama.json()["ai_mode"] == "ollama"
        assert cp_ollama.json()["model"] == "llama3.2"

    # 4. Autonomous Operations: create rule + run -> creates draft PO (not approved/sent!) + audit log
    rule = client.post(
        "/api/v1/automation/rules",
        headers=headers_a,
        json={"rule_name": "Auto Draft Low Stock", "rule_type": "auto_draft_po", "auto_create_draft_po": True},
    )
    assert rule.status_code == 201

    run = client.post("/api/v1/automation/run", headers=headers_a)
    assert run.status_code == 200
    assert run.json()["draft_pos_created"] == 1

    pos = client.get("/api/v1/purchase-orders", headers=headers_a).json()
    assert len(pos) == 1
    assert pos[0]["status"] == "draft"  # never auto-approved or auto-sent!

    logs = client.get("/api/v1/automation/logs", headers=headers_a).json()
    assert len(logs) == 1

    # 5. Tenant B isolation across BI, Copilot, and Automation
    assert client.get("/api/v1/bi/summary", headers=headers_b).json()["dead_stock_count"] == 0
    assert client.get("/api/v1/automation/rules", headers=headers_b).json() == []
    assert client.get("/api/v1/automation/logs", headers=headers_b).json() == []
