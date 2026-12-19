from app.services.product_catalog import normalize_barcode, barcode_quality


def test_normalize_barcode_preserves_leading_zero():
    assert normalize_barcode(' 012345678905 ') == '012345678905'


def test_barcode_quality_ean13():
    q = barcode_quality('8901058851298')
    assert q['kind'] == 'ean13'
    assert q['normalized'] == '8901058851298'


def test_catalog_lookup_unknown_barcode_creates_miss(client, monkeypatch):
    # avoid real external calls
    from app.services import product_catalog
    monkeypatch.setattr(product_catalog, 'lookup_open_food_facts', lambda *a, **k: None)

    signup = client.post('/api/v1/auth/signup', json={
        'business_name': 'CatMart',
        'business_type': 'minimart',
        'owner_name': 'Owner',
        'email': 'cat@example.com',
        'password': 'StrongPassword123!',
        'initial_outlet_name': 'Main',
        'initial_outlet_code': 'C-01',
        'initial_outlet_city': 'Mumbai',
    })
    assert signup.status_code == 201
    token = signup.json()['access_token']
    headers = {'Authorization': f'Bearer {token}'}

    res = client.get('/api/v1/products/catalog/lookup?barcode=9990001112223', headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body['barcode'] == '9990001112223'
    assert body['product'] is None
    # no catalog name found
    assert body['catalog'] is None



def _signup(client, email, business="Store"):
    r = client.post("/api/v1/auth/signup", json={
        "business_name": business,
        "business_type": "minimart",
        "owner_name": "Owner",
        "email": email,
        "password": "StrongPassword123!",
        "initial_outlet_name": "Main",
        "initial_outlet_code": "M-01",
        "initial_outlet_city": "Mumbai",
    })
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_product_photo_upload_list_and_tenant_isolation(client, monkeypatch):
    from app.api.routes import product_images as photo_routes
    from app.services import product_catalog

    monkeypatch.setattr(photo_routes, "storage_enabled", lambda: True)
    monkeypatch.setattr(photo_routes, "upload_image", lambda *a, **k: None)
    monkeypatch.setattr(photo_routes, "download_image", lambda *a, **k: (b"\xff\xd8\xfftest", "image/jpeg"))
    monkeypatch.setattr(photo_routes, "parse_image_data_url", lambda v: (b"\xff\xd8\xfftest", "image/jpeg"))
    monkeypatch.setattr(product_catalog, "lookup_open_food_facts", lambda *a, **k: None)

    h1 = _signup(client, "photo1@example.com", "Photo One")
    h2 = _signup(client, "photo2@example.com", "Photo Two")
    p = client.post("/api/v1/products", headers=h1, json={
        "sku": "PHOTO-1",
        "barcode": "8901058851298",
        "product_name": "Test Product",
        "unit_of_measure": "pcs",
        "selling_price": 10,
        "cost_price": 5,
    })
    assert p.status_code == 201, p.text
    pid = p.json()["id"]
    # 1x1 JPEG data URL
    data_url = "data:image/jpeg;base64," + "__fake__"
    up = client.post(f"/api/v1/products/{pid}/images", headers=h1, json={"image_url": data_url, "share_consent": False})
    assert up.status_code == 201, up.text
    image_id = up.json()["id"]
    listed = client.get(f"/api/v1/products/{pid}/images", headers=h1)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["review_status"] == "private"
    other = client.get(f"/api/v1/products/{pid}/images", headers=h2)
    assert other.status_code == 404
    file_res = client.get(f"/api/v1/products/images/{image_id}/file", headers=h2)
    assert file_res.status_code == 404
