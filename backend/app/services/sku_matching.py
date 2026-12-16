import difflib
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.catalog import Product
from app.models.intelligence import SkuMapping
from app.services.audit import record_audit_event


def _best_product_suggestion(
    source_sku: str, products: List[Product]
) -> tuple[Optional[uuid.UUID], float, str]:
    src = source_sku.strip().upper()
    if not src or not products:
        return None, 0.0, "No product master candidates available"

    best_prod: Optional[Product] = None
    best_score = 0.0
    for p in products:
        score_sku = difflib.SequenceMatcher(None, src, p.sku.strip().upper()).ratio()
        score_name = difflib.SequenceMatcher(None, src, p.product_name.strip().upper()).ratio()
        score = max(score_sku, score_name)
        if score > best_score:
            best_score = score
            best_prod = p

    if best_prod and best_score >= 0.50:
        return (
            best_prod.id,
            round(best_score, 2),
            f"Fuzzy similarity ({int(best_score * 100)}%) to SKU '{best_prod.sku}'",
        )
    return None, 0.0, "No close match in product master"


def upsert_unmatched_sku_mappings(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    import_job_id: uuid.UUID,
    source_system: str,
    unmatched_skus: List[str],
) -> int:
    if not unmatched_skus:
        return 0
    products = db.query(Product).filter(Product.tenant_id == tenant_id).all()
    created = 0
    for raw_sku in sorted(set(s.strip() for s in unmatched_skus if s and s.strip())):
        existing = (
            db.query(SkuMapping)
            .filter(
                SkuMapping.tenant_id == tenant_id,
                SkuMapping.source_sku == raw_sku,
            )
            .first()
        )
        if existing:
            continue
        suggested_id, conf, reason = _best_product_suggestion(raw_sku, products)
        mapping = SkuMapping(
            tenant_id=tenant_id,
            import_job_id=import_job_id,
            source_system=source_system,
            source_sku=raw_sku,
            suggested_product_id=suggested_id,
            confidence_score=conf,
            match_reason=reason,
            status="pending_review",
        )
        db.add(mapping)
        created += 1
    return created


def approve_sku_mapping(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    mapping: SkuMapping,
    product_id: uuid.UUID,
) -> SkuMapping:
    product = (
        db.query(Product)
        .filter(Product.id == product_id, Product.tenant_id == tenant_id)
        .first()
    )
    if not product:
        raise ValueError("Target product not found in this workspace.")

    mapping.approved_product_id = product.id
    mapping.status = "approved"
    mapping.reviewed_by_user_id = user_id
    mapping.reviewed_at = datetime.now(timezone.utc)

    record_audit_event(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="sku_mapping.approved",
        entity_type="sku_mapping",
        entity_id=str(mapping.id),
        metadata={"source_sku": mapping.source_sku, "approved_sku": product.sku},
    )
    db.commit()
    db.refresh(mapping)
    return mapping


def reject_sku_mapping(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    mapping: SkuMapping,
) -> SkuMapping:
    mapping.approved_product_id = None
    mapping.status = "rejected"
    mapping.reviewed_by_user_id = user_id
    mapping.reviewed_at = datetime.now(timezone.utc)

    record_audit_event(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="sku_mapping.rejected",
        entity_type="sku_mapping",
        entity_id=str(mapping.id),
        metadata={"source_sku": mapping.source_sku},
    )
    db.commit()
    db.refresh(mapping)
    return mapping
