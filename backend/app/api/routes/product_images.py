import uuid

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import get_settings
from app.core.database import get_db
from app.models.catalog import CatalogProductImage, Product, ProductImage
from app.models.tenant import User
from app.schemas.catalog import ProductImageOut
from app.services.audit import record_audit_event
from app.services.image_storage import download_image, parse_image_data_url, storage_enabled, upload_image
from app.services.product_catalog import get_or_fetch_catalog_product, normalize_barcode

router = APIRouter(tags=["Product Photos"])


def _file_url(image_id: uuid.UUID, *, catalog: bool = False) -> str:
    base = get_settings().PUBLIC_API_BASE_URL.rstrip("/")
    kind = "catalog" if catalog else "products"
    return f"{base}/api/v1/{kind}/images/{image_id}/file"


def _owned_image(db: Session, image_id: uuid.UUID, tenant_id: uuid.UUID) -> ProductImage:
    image = (
        db.query(ProductImage)
        .filter(ProductImage.id == image_id, ProductImage.tenant_id == tenant_id)
        .first()
    )
    if not image:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found.")
    return image


def _moderatable_image(db: Session, image_id: uuid.UUID, current_user: User) -> ProductImage:
    """Owners may moderate their own workspace; admins may moderate globally."""
    query = db.query(ProductImage).filter(ProductImage.id == image_id)
    if current_user.role != "admin":
        query = query.filter(ProductImage.tenant_id == current_user.tenant_id)
    image = query.first()
    if not image:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found.")
    return image


@router.post("/products/{product_id}/images", response_model=ProductImageOut, status_code=status.HTTP_201_CREATED)
def upload_product_image(
    product_id: uuid.UUID,
    payload: dict,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProductImageOut:
    product = (
        db.query(Product)
        .filter(Product.id == product_id, Product.tenant_id == current_user.tenant_id)
        .first()
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    if not storage_enabled():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Photo storage is not configured on this deployment.",
        )
    try:
        content, content_type = parse_image_data_url(str(payload.get("image_url") or ""))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    extension = "jpg" if content_type == "image/jpeg" else ("png" if content_type == "image/png" else "webp")
    image_id = uuid.uuid4()
    storage_path = f"{current_user.tenant_id}/{product_id}/{image_id}.{extension}"
    try:
        upload_image(storage_path, content, content_type)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    share_consent = bool(payload.get("share_consent"))
    for old in db.query(ProductImage).filter(ProductImage.product_id == product.id, ProductImage.is_primary.is_(True)).all():
        old.is_primary = False
    image = ProductImage(
        id=image_id,
        tenant_id=current_user.tenant_id,
        product_id=product.id,
        storage_path=storage_path,
        content_type=content_type,
        is_primary=True,
        share_consent=share_consent,
        review_status="pending" if share_consent else "private",
        uploaded_by_user_id=current_user.id,
    )
    db.add(image)
    product.image_url = _file_url(image.id)
    product.image_source = "retailer_upload"
    product.image_attribution = "Retailer photo"
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        action="product.photo_uploaded",
        entity_type="product",
        entity_id=str(product.id),
        metadata={"image_id": str(image.id), "share_consent": share_consent},
    )
    db.commit()
    db.refresh(image)
    return ProductImageOut.model_validate(image)


@router.get("/products/{product_id}/images", response_model=list[ProductImageOut])
def list_product_images(
    product_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ProductImageOut]:
    product = db.query(Product.id).filter(Product.id == product_id, Product.tenant_id == current_user.tenant_id).first()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    rows = db.query(ProductImage).filter(ProductImage.product_id == product_id).order_by(ProductImage.created_at.desc()).all()
    return [ProductImageOut.model_validate(r) for r in rows]


@router.patch("/products/images/{image_id}/share", response_model=ProductImageOut)
def update_share_consent(
    image_id: uuid.UUID,
    payload: dict,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProductImageOut:
    image = _owned_image(db, image_id, current_user.tenant_id)
    if current_user.id != image.uploaded_by_user_id and current_user.role not in ("owner", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the uploader or a workspace owner/admin can change photo consent.",
        )
    consent = bool(payload.get("share_consent"))
    image.share_consent = consent
    if consent and image.review_status in ("private", "rejected"):
        image.review_status = "pending"
    elif not consent:
        image.review_status = "private"
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        action="product.photo_share_updated",
        entity_type="product_image",
        entity_id=str(image.id),
        metadata={"share_consent": consent},
    )
    db.commit()
    db.refresh(image)
    return ProductImageOut.model_validate(image)


@router.patch("/products/images/{image_id}/review", response_model=ProductImageOut)
def review_shared_photo(
    image_id: uuid.UUID,
    payload: dict,
    current_user: User = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> ProductImageOut:
    image = _moderatable_image(db, image_id, current_user)
    if not image.share_consent:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Retailer has not consented to sharing this photo.")
    if image.review_status != "pending":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Photo is not awaiting review.")
    approve = bool(payload.get("approve"))
    if not approve:
        image.review_status = "rejected"
        record_audit_event(
            db,
            tenant_id=image.tenant_id,
            user_id=current_user.id,
            action="product.photo_rejected",
            entity_type="product_image",
            entity_id=str(image.id),
            metadata={"reviewer_role": current_user.role},
        )
        db.commit()
        db.refresh(image)
        return ProductImageOut.model_validate(image)

    if not storage_enabled():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Photo storage is not configured.")
    product = db.query(Product).filter(Product.id == image.product_id, Product.tenant_id == image.tenant_id).first()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    catalog = None
    if product.catalog_product_id:
        from app.models.catalog import CatalogProduct

        catalog = db.query(CatalogProduct).filter(CatalogProduct.id == product.catalog_product_id).first()
    if not catalog and normalize_barcode(product.barcode):
        try:
            catalog = get_or_fetch_catalog_product(db, barcode=normalize_barcode(product.barcode))
        except Exception:
            catalog = None
    if not catalog:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Product cannot be linked to the global catalogue yet.")

    content, content_type = download_image(image.storage_path)
    shared_path = f"shared/{catalog.id}/{image.id}.{image.storage_path.rsplit('.', 1)[-1]}"
    upload_image(shared_path, content, content_type, shared=True)
    catalog_image_id = uuid.uuid4()
    catalog_image = CatalogProductImage(
        id=catalog_image_id,
        catalog_product_id=catalog.id,
        image_url=_file_url(catalog_image_id, catalog=True),
        storage_path=shared_path,
        image_type="front",
        is_primary=False,
        source_name="retailer_shared",
        license="Submitted by retailer for shared catalogue use",
        attribution=f"Retailer photo contributed by {image.tenant_id}",
        uploaded_by_tenant_id=current_user.tenant_id,
        verification_status="approved",
    )
    db.add(catalog_image)
    image.review_status = "approved"
    record_audit_event(
        db,
        tenant_id=image.tenant_id,
        user_id=current_user.id,
        action="product.photo_shared",
        entity_type="product_image",
        entity_id=str(image.id),
        metadata={"catalog_product_id": str(catalog.id)},
    )
    db.commit()
    db.refresh(image)
    return ProductImageOut.model_validate(image)


@router.get("/products/images/{image_id}/file")
def product_image_file(
    image_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    image = _owned_image(db, image_id, current_user.tenant_id)
    try:
        content, content_type = download_image(image.storage_path)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    return Response(content=content, media_type=content_type, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/catalog/images/{image_id}/file")
def catalog_image_file(
    image_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    image = db.query(CatalogProductImage).filter(CatalogProductImage.id == image_id).first()
    if not image:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Catalogue image not found.")
    if not image.storage_path:
        return RedirectResponse(image.image_url)
    try:
        content, content_type = download_image(image.storage_path, shared=True)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    return Response(content=content, media_type=content_type, headers={"Cache-Control": "public, max-age=86400"})


@router.get("/catalog/images/pending", response_model=list[dict])
def list_pending_catalog_images(
    current_user: User = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> list[dict]:
    query = db.query(ProductImage).filter(
        ProductImage.share_consent.is_(True),
        ProductImage.review_status == "pending",
    )
    if current_user.role != "admin":
        query = query.filter(ProductImage.tenant_id == current_user.tenant_id)
    rows = query.all()
    return [
        {
            "id": str(r.id),
            "product_id": str(r.product_id),
            "tenant_id": str(r.tenant_id),
            "file_url": _file_url(r.id),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
