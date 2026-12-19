
from datetime import date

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


def test_manual_stock_adjust_creates_batch_and_summary(client):
    headers, _ = _signup(client, "owner-batch@example.com", "BatchMart", "BCH-01")
    outlets = client.get('/api/v1/outlets', headers=headers)
    assert outlets.status_code == 200
    outlet_id = outlets.json()[0]['id']

    p = client.post("/api/v1/products", headers=headers, json={
        "sku": "SKU-B1", "barcode": "8901111000011", "product_name": "Test Rice 5kg",
        "category": "Grocery", "brand": "Test", "unit_of_measure": "bag",
        "selling_price": "500.00", "cost_price": "420.00", "outlet_id": outlet_id, "status": "active"
    })
    assert p.status_code == 201, p.text
    product_id = p.json()["id"]

    adj = client.post("/api/v1/inventory/adjust", headers=headers, json={
        "product_id": product_id, "outlet_id": outlet_id, "quantity_delta": 10,
        "movement_type": "stock_added", "note": "initial", "batch_code": "B-001", "expiry_date": "2099-01-01"
    })
    assert adj.status_code == 200, adj.text
    assert float(adj.json()["new_stock_qty"]) == 10.0

    summary = client.get("/api/v1/inventory/summary", headers=headers)
    assert summary.status_code == 200
    item = [i for i in summary.json()["items"] if i["product_id"] == product_id][0]
    assert item["total_quantity"] == 10.0
    assert item["earliest_expiry"] == "2099-01-01"

    batches = client.get(f"/api/v1/inventory/batches?product_id={product_id}", headers=headers)
    assert batches.status_code == 200
    assert batches.json()["total"] == 1
    assert batches.json()["items"][0]["batch_code"] == "B-001"
