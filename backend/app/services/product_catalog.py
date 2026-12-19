import re
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.models.catalog import CatalogProduct, CatalogProductImage, Product

UA = "SIGMA-Retail-Inventory/1.0 (contact: support@sigmaretail.local)"
OFF_BASES = [
    "https://world.openfoodfacts.org/api/v3/product",
    "https://world.openbeautyfacts.org/api/v3/product",
    "https://world.openproductsfacts.org/api/v3/product",
]
CACHE_MISS_HOURS = 24 * 7


def normalize_barcode(value: str | None) -> str | None:
    if not value:
        return None
    raw = re.sub(r"[\s\-]", "", str(value).strip())
    if not raw:
        return None
    if raw.isdigit():
        return raw
    return raw.upper()


def _digits_only(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def barcode_variants(value: str | None) -> list[str]:
    n = normalize_barcode(value)
    if not n:
        return []
    variants = {n}
    d = _digits_only(n)
    if d:
        variants.add(d)
        if len(d) == 12:  # UPC-A -> EAN-13
            variants.add("0" + d)
        if len(d) == 13 and d.startswith("0"):
            variants.add(d[1:])
        if len(d) == 8:
            variants.add(d.zfill(13))
    return [v for v in variants if v]


def _is_valid_gtin(digits: str) -> bool:
    if not digits.isdigit() or len(digits) not in (8, 12, 13, 14):
        return False
    nums = [int(c) for c in digits]
    check = nums[-1]
    body = nums[:-1][::-1]
    total = 0
    for i, n in enumerate(body):
        total += n * (3 if i % 2 == 0 else 1)
    calc = (10 - (total % 10)) % 10
    return calc == check


def barcode_quality(value: str | None) -> dict[str, Any]:
    n = normalize_barcode(value)
    d = _digits_only(n or "")
    valid = _is_valid_gtin(d) if d else False
    kind = "unknown"
    if len(d) == 13:
        kind = "ean13"
    elif len(d) == 8:
        kind = "ean8"
    elif len(d) == 12:
        kind = "upca"
    elif len(d) == 14:
        kind = "gtin14"
    elif n and not d:
        kind = "internal"
    return {"normalized": n, "digits": d, "valid_gtin": valid, "kind": kind}


def _extract_off_product(payload: dict[str, Any]) -> dict[str, Any] | None:
    product = payload.get("product") or {}
    if not product:
        return None
    name = (product.get("product_name") or product.get("product_name_en") or "").strip()
    if not name:
        name = (product.get("generic_name") or "").strip()
    if not name:
        return None
    image_url = (product.get("image_front_url") or product.get("image_url") or "").strip() or None
    brand = (product.get("brands") or "").split(",")[0].strip() or None
    categories = (product.get("categories") or "")
    category = categories.split(",")[0].strip() if categories else None
    quantity = (product.get("quantity") or "").strip() or None
    return {
        "product_name": name[:255],
        "brand": brand[:120] if brand else None,
        "category": category[:120] if category else None,
        "pack_size": quantity[:64] if quantity else None,
        "unit": (product.get("product_quantity_unit") or "pcs")[:32],
        "description": (product.get("generic_name") or None),
        "image_url": image_url,
        "image_source": "openfoodfacts",
        "source_product_id": str(product.get("code") or product.get("_id") or "") or None,
        "source_product_url": (product.get("url") or (f"https://world.openfoodfacts.org/product/{product.get('code')}" if product.get("code") else None)),
        "license": "ODbL + CC BY-SA (images may be CC BY-SA; see Open Food Facts)",
        "attribution": "Data/images: Open Food Facts contributors (openfoodfacts.org)",
        "raw": {"code": product.get("code"), "brands": product.get("brands"), "quantity": product.get("quantity")},
    }


def lookup_open_food_facts(barcode: str, timeout: float = 4.0) -> dict[str, Any] | None:
    code = _digits_only(normalize_barcode(barcode) or "")
    if not code:
        return None
    for base in OFF_BASES:
        url = f"{base}/{code}.json"
        try:
            resp = httpx.get(
                url,
                headers={"User-Agent": UA, "Accept": "application/json"},
                params={"fields": "code,product_name,product_name_en,generic_name,brands,categories,quantity,product_quantity_unit,image_front_url,image_url,url"},
                timeout=timeout,
                follow_redirects=True,
            )
            if resp.status_code != 200:
                continue
            data = resp.json()
            if isinstance(data, dict) and data.get("status") == 0 and not data.get("product"):
                continue
            extracted = _extract_off_product(data)
            if extracted:
                # mark source based on base
                if "openbeautyfacts" in base:
                    extracted["image_source"] = "openbeautyfacts"
                    extracted["source"] = "openbeautyfacts"
                    extracted["attribution"] = "Data/images: Open Beauty Facts contributors (openbeautyfacts.org)"
                elif "openproductsfacts" in base:
                    extracted["image_source"] = "openproductsfacts"
                    extracted["source"] = "openproductsfacts"
                    extracted["attribution"] = "Data/images: Open Products Facts contributors (openproductsfacts.org)"
                return extracted
        except Exception:
            continue
    return None


def get_or_fetch_catalog_product(db: Session, *, barcode: str) -> CatalogProduct | None:
    norm = normalize_barcode(barcode)
    variants = barcode_variants(barcode)
    if not norm:
        return None
    now = datetime.now(timezone.utc)
    existing = db.query(CatalogProduct).filter(CatalogProduct.normalized_barcode.in_(variants)).order_by(CatalogProduct.updated_at.desc()).first()
    if existing:
        if existing.product_name or (existing.last_lookup_at and existing.last_lookup_at > now - timedelta(hours=CACHE_MISS_HOURS)):
            return existing
    off = lookup_open_food_facts(norm)
    if off:
        cp = existing if existing else CatalogProduct(barcode=norm, normalized_barcode=norm)
        cp.barcode = norm
        cp.normalized_barcode = norm
        cp.product_name = off["product_name"]
        cp.brand = off.get("brand")
        cp.category = off.get("category")
        cp.pack_size = off.get("pack_size")
        cp.unit = off.get("unit") or "pcs"
        cp.description = off.get("description")
        cp.source = off.get("source") or "openfoodfacts"
        cp.source_product_id = off.get("source_product_id")
        cp.source_product_url = off.get("source_product_url")
        cp.verification_status = "verified"
        cp.last_lookup_at = now
        cp.lookup_payload = off.get("raw")
        db.add(cp)
        db.flush()
        if off.get("image_url"):
            img = db.query(CatalogProductImage).filter(CatalogProductImage.catalog_product_id == cp.id, CatalogProductImage.image_url == off["image_url"]).first()
            if not img:
                for old_img in db.query(CatalogProductImage).filter(CatalogProductImage.catalog_product_id == cp.id, CatalogProductImage.is_primary == True).all():
                    old_img.is_primary = False
                db.add(CatalogProductImage(
                    catalog_product_id=cp.id,
                    image_url=off["image_url"],
                    image_type="front",
                    is_primary=True,
                    source_name=off.get("image_source") or "openfoodfacts",
                    source_url=off.get("source_product_url"),
                    license=off.get("license"),
                    attribution=off.get("attribution"),
                    verification_status="approved",
                ))
        db.flush()
        return cp

    if existing:
        existing.last_lookup_at = now
        if not existing.source:
            existing.source = "lookup_miss"
        db.add(existing)
        db.flush()
        return existing
    cp = CatalogProduct(
        barcode=norm,
        normalized_barcode=norm,
        product_name=None,
        brand=None,
        category=None,
        pack_size=None,
        unit="pcs",
        description=None,
        source="lookup_miss",
        verification_status="unknown",
        last_lookup_at=now,
    )
    db.add(cp)
    db.flush()
    return cp


def sync_product_from_catalog(product: Product, catalog: CatalogProduct | None) -> bool:
    if not catalog or not catalog.product_name:
        return False
    changed = False
    for attr, val in [("brand", catalog.brand), ("category", catalog.category), ("pack_size", catalog.pack_size)]:
        if getattr(product, attr, None) in (None, "") and val:
            setattr(product, attr, val)
            changed = True
    if (not getattr(product, "image_url", None)) and catalog.primary_image_url:
        product.image_url = catalog.primary_image_url
        product.image_source = catalog.primary_image_source or catalog.source
        product.image_attribution = catalog.primary_image_attribution
        changed = True
    if not product.catalog_product_id:
        product.catalog_product_id = catalog.id
        changed = True
    return changed
