import uuid
from types import SimpleNamespace

import pytest

from app.models.catalog import CatalogProduct, CatalogProductImage, ProductImage
from app.models.tenant import User
from app.services import image_storage

PNG_BYTES = b"\x89PNG\r\n\x1a\nsigma-moderation-test"
PNG_URL = "data:image/png;base64," + __import__("base64").b64encode(PNG_BYTES).decode()
BARCODE = "8901058851298"


def _signup(client, email, business):
    r = client.post(
        "/api/v1/auth/signup",
        json={
            "business_name": business,
            "business_type": "minimart",
            "owner_name": "Owner",
            "email": email,
            "password": "StrongPassword123!",
            "initial_outlet_name": "Main",
            "initial_outlet_code": "M-01",
            "initial_outlet_city": "Mumbai",
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["tenant"]["id"], body["user"]["id"]


def _signin(client, email):
    r = client.post(
        "/api/v1/auth/signin",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _create_user_from(db, source_user_id, email, role):
    source = db.query(User).filter(User.id == source_user_id).first()
    assert source is not None
    user = User(
        tenant_id=source.tenant_id,
        name=f"Test {role}",
        email=email,
        password_hash=source.password_hash,
        role=role,
        is_active=True,
        token_version=1,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _create_product(client, headers, sku, barcode=BARCODE):
    r = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "sku": sku,
            "barcode": barcode,
            "product_name": "Moderation product",
            "unit_of_measure": "pcs",
            "selling_price": 10,
            "cost_price": 5,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _add_catalog_product(db):
    existing = db.query(CatalogProduct).filter(CatalogProduct.normalized_barcode == BARCODE).first()
    if existing:
        return existing
    cp = CatalogProduct(
        barcode=BARCODE,
        normalized_barcode=BARCODE,
        product_name="Catalog moderation product",
        unit="pcs",
        verification_status="verified",
        source="manual_test",
    )
    db.add(cp)
    db.commit()
    db.refresh(cp)
    return cp


@pytest.fixture
def mocked_storage(monkeypatch):
    from app.api.routes import product_images as routes
    from app.services import product_catalog

    monkeypatch.setattr(routes, "storage_enabled", lambda: True)
    monkeypatch.setattr(routes, "upload_image", lambda *a, **k: None)
    monkeypatch.setattr(routes, "download_image", lambda *a, **k: (PNG_BYTES, "image/png"))
    monkeypatch.setattr(routes, "parse_image_data_url", lambda v: (PNG_BYTES, "image/png"))
    monkeypatch.setattr(product_catalog, "lookup_open_food_facts", lambda *a, **k: None)


def test_storage_path_validation_and_config_gate(monkeypatch):
    retail = f"{uuid.uuid4()}/{uuid.uuid4()}/{uuid.uuid4()}.png"
    shared = f"shared/{uuid.uuid4()}/{uuid.uuid4()}.jpg"
    assert image_storage._validate_storage_path(retail) == retail
    assert image_storage._validate_storage_path(shared) == shared
    for bad in ["../secrets.png", f"{uuid.uuid4()}/{uuid.uuid4()}/{uuid.uuid4()}.exe", "/etc/passwd"]:
        with pytest.raises(RuntimeError):
            image_storage._validate_storage_path(bad)

    disabled = SimpleNamespace(SUPABASE_URL="", SUPABASE_SERVICE_ROLE_KEY="", SUPABASE_RETAIL_BUCKET="r", SUPABASE_SHARED_BUCKET="s")
    monkeypatch.setattr(image_storage, "get_settings", lambda: disabled)
    assert image_storage.storage_enabled() is False
    with pytest.raises(RuntimeError):
        image_storage.upload_image(retail, PNG_BYTES, "image/png")

    enabled = SimpleNamespace(SUPABASE_URL="https://example.supabase.co", SUPABASE_SERVICE_ROLE_KEY="x", SUPABASE_RETAIL_BUCKET="r", SUPABASE_SHARED_BUCKET="s")
    monkeypatch.setattr(image_storage, "get_settings", lambda: enabled)
    assert image_storage.storage_enabled() is True


def test_upload_without_storage_configuration_returns_503(client, monkeypatch):
    from app.api.routes import product_images as routes

    monkeypatch.setattr(routes, "storage_enabled", lambda: False)
    headers, _, _ = _signup(client, "nostorage@example.com", "No Storage")
    pid = _create_product(client, headers, "NO-STORAGE-1", barcode=None)
    r = client.post(f"/api/v1/products/{pid}/images", headers=headers, json={"image_url": PNG_URL})
    assert r.status_code == 503


def test_consent_pending_admin_approval_and_cross_tenant_use(client, db_session, mocked_storage):
    _add_catalog_product(db_session)
    owner_a, tenant_a, user_a = _signup(client, "moderation.owner@example.com", "Moderation A")
    owner_b, tenant_b, _ = _signup(client, "moderation.other@example.com", "Moderation B")
    admin_email = "moderation.admin@example.com"
    _create_user_from(db_session, user_a, admin_email, "admin")
    admin_headers = _signin(client, admin_email)
    pid = _create_product(client, owner_a, "MOD-APPROVE-1")

    up = client.post(f"/api/v1/products/{pid}/images", headers=owner_a, json={"image_url": PNG_URL, "share_consent": False})
    assert up.status_code == 201, up.text
    image_id = up.json()["id"]
    assert up.json()["review_status"] == "private"

    consent = client.patch(f"/api/v1/products/images/{image_id}/share", headers=owner_a, json={"share_consent": True})
    assert consent.status_code == 200
    assert consent.json()["review_status"] == "pending"

    pending_a = client.get("/api/v1/catalog/images/pending", headers=owner_a).json()
    assert any(row["id"] == str(image_id) for row in pending_a)
    pending_b = client.get("/api/v1/catalog/images/pending", headers=owner_b).json()
    assert not any(row["id"] == str(image_id) for row in pending_b)
    pending_admin = client.get("/api/v1/catalog/images/pending", headers=admin_headers).json()
    assert any(row["id"] == str(image_id) for row in pending_admin)

    approve = client.patch(f"/api/v1/products/images/{image_id}/review", headers=admin_headers, json={"approve": True})
    assert approve.status_code == 200, approve.text
    assert approve.json()["review_status"] == "approved"
    catalog_image = db_session.query(CatalogProductImage).filter(CatalogProductImage.source_name == "retailer_shared").one()
    assert str(catalog_image.uploaded_by_tenant_id) == tenant_a
    assert catalog_image.storage_path.startswith("shared/")

    private_file = client.get(f"/api/v1/products/images/{image_id}/file", headers=owner_b)
    assert private_file.status_code == 404
    shared_file = client.get(f"/api/v1/catalog/images/{catalog_image.id}/file", headers=owner_b)
    assert shared_file.status_code == 200
    assert shared_file.content == PNG_BYTES
    assert client.get(f"/api/v1/catalog/images/{catalog_image.id}/file").status_code == 401

    duplicate = client.patch(f"/api/v1/products/images/{image_id}/review", headers=admin_headers, json={"approve": True})
    assert duplicate.status_code == 409
    assert tenant_b is not None


def test_rejection_consent_guard_and_owner_cross_tenant_guard(client, db_session, mocked_storage):
    _add_catalog_product(db_session)
    owner_a, _, user_a = _signup(client, "moderation.reject.owner@example.com", "Reject A")
    owner_b, _, user_b = _signup(client, "moderation.reject.other@example.com", "Reject B")
    staff_email = "moderation.reject.staff@example.com"
    admin_email = "moderation.reject.admin@example.com"
    _create_user_from(db_session, user_a, staff_email, "staff")
    _create_user_from(db_session, user_a, admin_email, "admin")
    staff_headers = _signin(client, staff_email)
    admin_headers = _signin(client, admin_email)

    pid_a = _create_product(client, owner_a, "MOD-REJECT-1")
    pid_b = _create_product(client, owner_b, "MOD-REJECT-2", barcode=None)
    up_a = client.post(f"/api/v1/products/{pid_a}/images", headers=owner_a, json={"image_url": PNG_URL, "share_consent": True})
    up_b = client.post(f"/api/v1/products/{pid_b}/images", headers=owner_b, json={"image_url": PNG_URL, "share_consent": True})
    assert up_a.status_code == 201 and up_b.status_code == 201
    image_a = up_a.json()["id"]
    image_b = up_b.json()["id"]

    assert client.patch(f"/api/v1/products/images/{image_a}/share", headers=staff_headers, json={"share_consent": False}).status_code == 403
    assert client.patch(f"/api/v1/products/images/{image_a}/review", headers=staff_headers, json={"approve": False}).status_code == 403
    assert client.patch(f"/api/v1/products/images/{image_b}/review", headers=owner_a, json={"approve": False}).status_code == 404

    rejected = client.patch(f"/api/v1/products/images/{image_a}/review", headers=admin_headers, json={"approve": False})
    assert rejected.status_code == 200
    assert rejected.json()["review_status"] == "rejected"
    assert db_session.query(CatalogProductImage).filter(CatalogProductImage.source_name == "retailer_shared").count() == 0
    pending = client.get("/api/v1/catalog/images/pending", headers=admin_headers).json()
    assert not any(row["id"] == str(image_a) for row in pending)

    reconsent = client.patch(f"/api/v1/products/images/{image_a}/share", headers=owner_a, json={"share_consent": True})
    assert reconsent.status_code == 200
    assert reconsent.json()["review_status"] == "pending"
    assert client.patch(f"/api/v1/products/images/{image_a}/share", headers=owner_a, json={"share_consent": False}).json()["review_status"] == "private"
    assert db_session.query(ProductImage).filter(ProductImage.id == image_a).one().review_status == "private"
