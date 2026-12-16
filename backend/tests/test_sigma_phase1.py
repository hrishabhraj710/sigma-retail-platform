import io
import openpyxl


def _signup_and_headers(client, email: str, business: str, code: str = "OUT-01"):
    resp = client.post(
        "/api/v1/auth/signup",
        json={
            "business_name": business,
            "business_type": "supermarket",
            "owner_name": "Test Owner",
            "email": email,
            "password": "StrongPassword123!",
            "initial_outlet_name": f"{business} Main",
            "initial_outlet_code": code,
            "initial_outlet_city": "Mumbai",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data


def test_auth_lifecycle_and_protected_routes(client):
    # Unauthenticated access rejected
    assert client.get("/api/v1/dashboard/overview").status_code == 401

    headers, signup_data = _signup_and_headers(client, "owner1@example.com", "FreshMart Test")
    assert signup_data["user"]["role"] == "owner"

    # Signin works
    signin = client.post(
        "/api/v1/auth/signin",
        json={"email": "owner1@example.com", "password": "StrongPassword123!"},
    )
    assert signin.status_code == 200
    assert signin.json()["access_token"]

    # Wrong password fails
    bad = client.post(
        "/api/v1/auth/signin",
        json={"email": "owner1@example.com", "password": "WrongPassword!"},
    )
    assert bad.status_code == 401

    # /me & signout work
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["tenant"]["business_name"] == "FreshMart Test"

    out = client.post("/api/v1/auth/signout", headers=headers)
    assert out.status_code == 200


def test_e2e_ingestion_idempotency_and_tenant_isolation(client):
    # 1. Create Tenant A + 2 outlets
    headers_a, _ = _signup_and_headers(client, "retailer_a@example.com", "Alpha Supermart", "STR-01")
    out2 = client.post(
        "/api/v1/outlets",
        headers=headers_a,
        json={"outlet_name": "Alpha Bandra", "outlet_code": "STR-02", "city": "Mumbai"},
    )
    assert out2.status_code == 201
    out2_id = out2.json()["id"]

    # Create Tenant B for isolation tests
    headers_b, _ = _signup_and_headers(client, "retailer_b@example.com", "Beta Mart", "BETA-01")

    # Reject unsupported file extension & binary spoof
    bad_ext = client.post(
        "/api/v1/imports",
        headers=headers_a,
        data={"import_type": "product_master"},
        files={"file": ("evil.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    bad_xlsx = client.post(
        "/api/v1/imports",
        headers=headers_a,
        data={"import_type": "product_master"},
        files={"file": ("fake.xlsx", b"not-a-zip", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert bad_xlsx.status_code == 400

    # 2. Upload Product Master CSV with custom column names + 1 invalid row + 1 warning row
    pm_csv = (
        "Item Code,Item Name,EAN,Cat,UOM,MRP,Cost\n"
        "SKU-001,Amul Butter 500g,8901262010016,Dairy,pcs,275.00,240.00\n"
        "SKU-002,Tata Salt 1kg,8904043901015,Staples,kg,28.00,30.00\n"
        "SKU-BAD,Bad Unit Item,123456,Snacks,weirdunit,-10.00,5.00\n"
    ).encode("utf-8")

    up_pm = client.post(
        "/api/v1/imports",
        headers=headers_a,
        data={"import_type": "product_master"},
        files={"file": ("products.csv", pm_csv, "text/csv")},
    )
    assert up_pm.status_code == 201, up_pm.text
    pm_job_id = up_pm.json()["id"]

    # Preview
    prev = client.get(f"/api/v1/imports/{pm_job_id}/preview", headers=headers_a)
    assert prev.status_code == 200
    assert prev.json()["total_rows"] == 3

    # Tenant B cannot access Tenant A's import preview
    assert client.get(f"/api/v1/imports/{pm_job_id}/preview", headers=headers_b).status_code == 404

    # Validate with explicit column mapping
    val_pm = client.post(
        f"/api/v1/imports/{pm_job_id}/validate",
        headers=headers_a,
        json={
            "column_mapping": {
                "sku": "Item Code",
                "product_name": "Item Name",
                "barcode": "EAN",
                "category": "Cat",
                "unit_of_measure": "UOM",
                "selling_price": "MRP",
                "cost_price": "Cost",
            }
        },
    )
    assert val_pm.status_code == 200, val_pm.text
    vdata = val_pm.json()
    assert vdata["valid_rows"] == 1
    assert vdata["warning_rows"] == 1  # SKU-002 cost > selling
    assert vdata["failed_rows"] == 1   # SKU-BAD invalid uom + negative price

    # Confirm Product Master
    conf_pm = client.post(f"/api/v1/imports/{pm_job_id}/confirm", headers=headers_a)
    assert conf_pm.status_code == 200, conf_pm.text
    assert conf_pm.json()["successful_rows"] == 2
    assert conf_pm.json()["failed_rows"] == 1

    # Download CSV error report
    err_csv = client.get(f"/api/v1/imports/{pm_job_id}/errors?format=csv", headers=headers_a)
    assert err_csv.status_code == 200
    assert "UNRECOGNISED_UOM" in err_csv.text

    # 3. Upload Historical Sales XLSX across both outlets
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Bill No", "Date", "SKU", "Qty", "Rate", "Discount", "Store"])
    ws.append(["INV-1001", "2026-12-01 10:15:00", "SKU-001", 2, 275.00, 0, "STR-01"])
    ws.append(["INV-1002", "2026-12-01 11:30:00", "SKU-002", 5, 28.00, 5.00, "STR-02"])
    ws.append(["INV-1003", "2026-12-01 12:00:00", "UNKNOWN-SKU", 1, 10.00, 0, "STR-01"])
    xlsx_buf = io.BytesIO()
    wb.save(xlsx_buf)
    xlsx_bytes = xlsx_buf.getvalue()

    up_sales = client.post(
        "/api/v1/imports",
        headers=headers_a,
        data={"import_type": "historical_sales"},
        files={
            "file": (
                "sales.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert up_sales.status_code == 201, up_sales.text
    sales_job_id = up_sales.json()["id"]

    val_sales = client.post(
        f"/api/v1/imports/{sales_job_id}/validate",
        headers=headers_a,
        json={
            "column_mapping": {
                "transaction_id": "Bill No",
                "transaction_timestamp": "Date",
                "sku_or_barcode": "SKU",
                "quantity": "Qty",
                "unit_price": "Rate",
                "discount": "Discount",
                "outlet_code": "Store",
            }
        },
    )
    assert val_sales.status_code == 200
    assert val_sales.json()["valid_rows"] == 2
    assert val_sales.json()["failed_rows"] == 1  # UNKNOWN-SKU

    conf_sales = client.post(f"/api/v1/imports/{sales_job_id}/confirm", headers=headers_a)
    assert conf_sales.status_code == 200
    assert conf_sales.json()["successful_rows"] == 2

    # 4. Upload Current Inventory CSV
    inv_csv = (
        "sku,outlet_code,quantity_on_hand,snapshot_timestamp\n"
        "SKU-001,STR-01,45,2026-12-01T18:00:00Z\n"
        "SKU-002,STR-02,120,2026-12-01T18:00:00Z\n"
    ).encode("utf-8")
    up_inv = client.post(
        "/api/v1/imports",
        headers=headers_a,
        data={"import_type": "current_inventory"},
        files={"file": ("inventory.csv", inv_csv, "text/csv")},
    )
    assert up_inv.status_code == 201
    inv_job_id = up_inv.json()["id"]
    val_inv = client.post(
        f"/api/v1/imports/{inv_job_id}/validate",
        headers=headers_a,
        json={"column_mapping": up_inv.json()["suggested_mapping"]},
    )
    assert val_inv.status_code == 200
    assert val_inv.json()["valid_rows"] == 2
    conf_inv = client.post(f"/api/v1/imports/{inv_job_id}/confirm", headers=headers_a)
    assert conf_inv.status_code == 200
    assert conf_inv.json()["successful_rows"] == 2

    # 5. Re-upload exact same Sales XLSX -> Idempotent duplicate detection!
    up_sales_dup = client.post(
        "/api/v1/imports",
        headers=headers_a,
        data={"import_type": "historical_sales"},
        files={
            "file": (
                "sales.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    dup_job_id = up_sales_dup.json()["id"]
    val_dup = client.post(
        f"/api/v1/imports/{dup_job_id}/validate",
        headers=headers_a,
        json={
            "column_mapping": {
                "transaction_id": "Bill No",
                "transaction_timestamp": "Date",
                "sku_or_barcode": "SKU",
                "quantity": "Qty",
                "unit_price": "Rate",
                "discount": "Discount",
                "outlet_code": "Store",
            }
        },
    )
    assert val_dup.status_code == 200
    assert val_dup.json()["duplicate_rows"] == 2
    assert val_dup.json()["ready_to_import_rows"] == 0

    conf_dup = client.post(f"/api/v1/imports/{dup_job_id}/confirm", headers=headers_a)
    assert conf_dup.status_code == 200
    assert conf_dup.json()["successful_rows"] == 0

    # 6. Verify Dashboard metrics for Tenant A vs Tenant B
    dash_a = client.get("/api/v1/dashboard/overview", headers=headers_a).json()
    assert dash_a["outlets_count"] == 2
    assert dash_a["active_skus_count"] == 2
    assert dash_a["sales_transactions_count"] == 2
    assert dash_a["inventory_snapshots_count"] == 2

    dash_b = client.get("/api/v1/dashboard/overview", headers=headers_b).json()
    assert dash_b["outlets_count"] == 1
    assert dash_b["active_skus_count"] == 0
    assert dash_b["sales_transactions_count"] == 0
    assert dash_b["inventory_snapshots_count"] == 0

    # Tenant B cannot deactivate Tenant A's outlet
    assert (
        client.patch(
            f"/api/v1/outlets/{out2_id}",
            headers=headers_b,
            json={"status": "inactive"},
        ).status_code
        == 404
    )
