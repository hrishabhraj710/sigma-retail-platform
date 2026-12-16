from datetime import datetime, timedelta, timezone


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


def test_phase3_complete_procurement_journey_and_isolation(client):
    headers_a, _ = _signup(client, "proc_a@example.com", "ProcMart A", "STR-01")
    headers_b, _ = _signup(client, "proc_b@example.com", "ProcMart B", "STR-B1")

    # 1. Seed Product Master, Sales (10 days), and Inventory (5 units -> low stock)
    pm_csv = "sku,product_name,unit_of_measure,selling_price,cost_price\nSKU-100,Basmati Rice 5kg,bag,520,400\n".encode("utf-8")
    up_pm = client.post(
        "/api/v1/imports",
        headers=headers_a,
        data={"import_type": "product_master"},
        files={"file": ("pm.csv", pm_csv, "text/csv")},
    )
    pm_id = up_pm.json()["id"]
    client.post(f"/api/v1/imports/{pm_id}/validate", headers=headers_a, json={"column_mapping": up_pm.json()["suggested_mapping"]})
    client.post(f"/api/v1/imports/{pm_id}/confirm", headers=headers_a)

    base_day = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    lines = ["transaction_id,transaction_timestamp,sku_or_barcode,quantity,unit_price,outlet_code"]
    for i in range(10):
        lines.append(f"TX-{i},{(base_day + timedelta(days=i)).isoformat()},SKU-100,4,520,STR-01")
    up_s = client.post(
        "/api/v1/imports",
        headers=headers_a,
        data={"import_type": "historical_sales"},
        files={"file": ("sales.csv", "\n".join(lines).encode("utf-8"), "text/csv")},
    )
    s_id = up_s.json()["id"]
    client.post(f"/api/v1/imports/{s_id}/validate", headers=headers_a, json={"column_mapping": up_s.json()["suggested_mapping"]})
    client.post(f"/api/v1/imports/{s_id}/confirm", headers=headers_a)

    inv_csv = "sku,outlet_code,quantity_on_hand,snapshot_timestamp\nSKU-100,STR-01,5,2026-12-11T10:00:00Z\n".encode("utf-8")
    up_i = client.post(
        "/api/v1/imports",
        headers=headers_a,
        data={"import_type": "current_inventory"},
        files={"file": ("inv.csv", inv_csv, "text/csv")},
    )
    i_id = up_i.json()["id"]
    client.post(f"/api/v1/imports/{i_id}/validate", headers=headers_a, json={"column_mapping": up_i.json()["suggested_mapping"]})
    client.post(f"/api/v1/imports/{i_id}/confirm", headers=headers_a)

    prod = client.get("/api/v1/products?search=SKU-100", headers=headers_a).json()["items"][0]
    prod_id = prod["id"]

    # 2. Create two Suppliers and map SKU-100 to both (multiple suppliers per product)
    sup1 = client.post(
        "/api/v1/suppliers",
        headers=headers_a,
        json={"supplier_name": "Agro Foods Ltd", "supplier_code": "SUP-AGRO", "payment_terms": "Net 30", "default_lead_time_days": 3},
    ).json()
    sup2 = client.post(
        "/api/v1/suppliers",
        headers=headers_a,
        json={"supplier_name": "Metro Wholesale", "supplier_code": "SUP-METRO", "default_lead_time_days": 5},
    ).json()
    assert client.post(
        f"/api/v1/suppliers/{sup1['id']}/products",
        headers=headers_a,
        json={"product_id": prod_id, "unit_cost": 390, "lead_time_days": 3, "moq": 5, "is_preferred": True},
    ).status_code == 201
    assert client.post(
        f"/api/v1/suppliers/{sup2['id']}/products",
        headers=headers_a,
        json={"product_id": prod_id, "unit_cost": 405, "lead_time_days": 5, "moq": 10, "is_preferred": False},
    ).status_code == 201

    # 3. Replenishment recommendation -> Approve -> Draft PO
    recs = client.post(
        "/api/v1/replenishment/generate",
        headers=headers_a,
        json={"safety_stock_days": 5, "lead_time_days": 3, "moq": 5, "horizon_days": 14},
    ).json()
    rec_id = recs[0]["id"]
    ordered_qty = recs[0]["suggested_reorder_qty"]
    assert client.post(f"/api/v1/replenishment/{rec_id}/decision?decision=approved", headers=headers_a).status_code == 200

    po = client.post(
        f"/api/v1/purchase-orders/from-recommendation/{rec_id}",
        headers=headers_a,
        json={"tax_rate_percent": 5},
    )
    assert po.status_code == 201, po.text
    po_id = po.json()["id"]
    assert po.json()["status"] == "draft"

    # Inventory must NOT change before GRN
    inv_before = client.get("/api/v1/inventory", headers=headers_a).json()["items"]
    assert len(inv_before) == 1
    assert float(inv_before[0]["quantity_on_hand"]) == 5.0

    # 4. Submit -> Approve -> Mark Sent
    assert client.post(f"/api/v1/purchase-orders/{po_id}/submit", headers=headers_a).json()["status"] == "pending_approval"
    assert client.post(f"/api/v1/purchase-orders/{po_id}/approve", headers=headers_a).json()["status"] == "approved"
    assert client.post(f"/api/v1/purchase-orders/{po_id}/mark-sent", headers=headers_a).json()["status"] == "sent"

    po_detail = client.get("/api/v1/purchase-orders", headers=headers_a).json()[0]
    po_item_id = po_detail["items"][0]["id"]

    # 5. Partial Goods Receipt (10 accepted, 1 damaged)
    grn1 = client.post(
        "/api/v1/grns",
        headers=headers_a,
        json={
            "purchase_order_id": po_id,
            "idempotency_key": "grn-part-1",
            "items": [{"po_item_id": po_item_id, "accepted_qty": 10, "damaged_qty": 1, "missing_qty": 0, "rejected_qty": 0}],
        },
    )
    assert grn1.status_code == 201, grn1.text

    # Duplicate GRN idempotency key rejected
    dup_grn = client.post(
        "/api/v1/grns",
        headers=headers_a,
        json={
            "purchase_order_id": po_id,
            "idempotency_key": "grn-part-1",
            "items": [{"po_item_id": po_item_id, "accepted_qty": 10}],
        },
    )
    assert dup_grn.status_code == 409

    # Over-receipt without override rejected
    over_grn = client.post(
        "/api/v1/grns",
        headers=headers_a,
        json={
            "purchase_order_id": po_id,
            "idempotency_key": "grn-over-1",
            "items": [{"po_item_id": po_item_id, "accepted_qty": ordered_qty}],
        },
    )
    assert over_grn.status_code == 400

    # PO is partially_received; receive remaining quantity -> completed
    remaining = ordered_qty - 10
    grn2 = client.post(
        "/api/v1/grns",
        headers=headers_a,
        json={
            "purchase_order_id": po_id,
            "idempotency_key": "grn-part-2",
            "items": [{"po_item_id": po_item_id, "accepted_qty": remaining}],
        },
    )
    assert grn2.status_code == 201

    po_after = client.get("/api/v1/purchase-orders", headers=headers_a).json()[0]
    assert po_after["status"] == "completed"

    # 6. Inventory Snapshot & Movement Ledger & Updated Analytics
    movements = client.get("/api/v1/inventory/movements", headers=headers_a).json()
    assert len(movements) == 2
    assert movements[0]["new_stock_qty"] == 5.0 + ordered_qty

    # Previous snapshots preserved (1 initial + 2 GRN receipts = 3)
    snaps = client.get("/api/v1/inventory", headers=headers_a).json()["items"]
    assert len(snaps) == 3

    analytics = client.get("/api/v1/analytics/overview", headers=headers_a).json()
    assert analytics["sku_performance"][0]["current_stock"] == 5.0 + ordered_qty

    proc_dash = client.get("/api/v1/procurement/dashboard", headers=headers_a).json()
    assert proc_dash["completed_purchases"] == 1
    assert proc_dash["outstanding_quantities"] == 0.0

    # 7. Tenant B cannot see Tenant A's suppliers, POs, or movements
    assert client.get("/api/v1/suppliers", headers=headers_b).json() == []
    assert client.get("/api/v1/purchase-orders", headers=headers_b).json() == []
    assert client.get("/api/v1/inventory/movements", headers=headers_b).json() == []
