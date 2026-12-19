import csv
import io
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ingestion.mappers.field_mapper import CANONICAL_SCHEMAS, suggest_column_mapping
from app.ingestion.parsers.file_parser import FileParseError, parse_retail_file
from app.ingestion.validators.row_validator import validate_import_rows
from app.models.catalog import Product
from app.models.ingestion import DataSource, ImportError, ImportJob, ImportStagedRow
from app.models.operations import InventoryBatch, InventorySnapshot, SalesTransaction, SalesTransactionItem
from app.services.audit import record_audit_event
from app.services.product_catalog import get_or_fetch_catalog_product, normalize_barcode, sync_product_from_catalog
from app.services.sku_matching import upsert_unmatched_sku_mappings


def _get_or_create_data_source(
    db: Session, tenant_id: uuid.UUID, file_type: str
) -> DataSource:
    source_type = f"{file_type}_upload"
    ds = (
        db.query(DataSource)
        .filter(DataSource.tenant_id == tenant_id, DataSource.source_type == source_type)
        .first()
    )
    if ds:
        return ds
    ds = DataSource(
        tenant_id=tenant_id,
        source_name=f"Manual {file_type.upper()} Upload",
        source_type=source_type,
        status="active",
        configuration_metadata={"channel": "web_ui"},
    )
    db.add(ds)
    db.flush()
    return ds


def create_import_job_from_upload(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    import_type: str,
    filename: str,
    content_type: Optional[str],
    data: bytes,
) -> ImportJob:
    settings = get_settings()
    parsed = parse_retail_file(
        filename=filename,
        content_type=content_type,
        data=data,
        max_size_bytes=settings.MAX_UPLOAD_SIZE_BYTES,
        max_rows=settings.MAX_IMPORT_ROWS,
    )

    if len(parsed.rows) == 0:
        raise FileParseError("Uploaded file has headers but no data rows.")

    ds = _get_or_create_data_source(db, tenant_id, parsed.file_type)
    suggested = suggest_column_mapping(import_type, parsed.headers)

    job_id = uuid.uuid4()
    storage_file = settings.upload_dir_path / f"{tenant_id}_{job_id}.{parsed.file_type}"
    storage_file.write_bytes(data)

    job = ImportJob(
        id=job_id,
        tenant_id=tenant_id,
        data_source_id=ds.id,
        created_by_user_id=user_id,
        file_name=filename,
        file_type=parsed.file_type,
        file_size_bytes=parsed.file_size_bytes,
        file_sha256=parsed.file_sha256,
        storage_path=str(storage_file),
        import_type=import_type,
        status="uploaded",
        detected_headers=parsed.headers,
        column_mapping=suggested,
        total_rows=len(parsed.rows),
    )
    db.add(job)
    db.flush()

    staged = [
        ImportStagedRow(
            tenant_id=tenant_id,
            import_job_id=job.id,
            row_number=idx + 1,
            raw_data=row,
            validation_status="pending",
        )
        for idx, row in enumerate(parsed.rows)
    ]
    db.add_all(staged)
    record_audit_event(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="import.uploaded",
        entity_type="import_job",
        entity_id=str(job.id),
        metadata={
            "file_name": filename,
            "import_type": import_type,
            "total_rows": len(parsed.rows),
            "sha256": parsed.file_sha256,
        },
    )
    db.commit()
    db.refresh(job)
    return job


def get_import_preview(
    db: Session, *, tenant_id: uuid.UUID, job: ImportJob, limit: int = 50
) -> dict:
    rows = (
        db.query(ImportStagedRow)
        .filter(
            ImportStagedRow.tenant_id == tenant_id,
            ImportStagedRow.import_job_id == job.id,
        )
        .order_by(ImportStagedRow.row_number.asc())
        .limit(limit)
        .all()
    )
    return {
        "id": job.id,
        "file_name": job.file_name,
        "file_type": job.file_type,
        "import_type": job.import_type,
        "status": job.status,
        "total_rows": job.total_rows,
        "detected_headers": job.detected_headers or [],
        "column_mapping": job.column_mapping or {},
        "canonical_fields": CANONICAL_SCHEMAS.get(job.import_type, []),
        "preview_rows": [
            {"row_number": r.row_number, **r.raw_data} for r in rows
        ],
    }


def validate_import_job(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    job: ImportJob,
    column_mapping: Dict[str, Optional[str]],
) -> dict:
    staged_rows = (
        db.query(ImportStagedRow)
        .filter(
            ImportStagedRow.tenant_id == tenant_id,
            ImportStagedRow.import_job_id == job.id,
        )
        .order_by(ImportStagedRow.row_number.asc())
        .all()
    )

    # Clear previous errors for re-validation
    db.query(ImportError).filter(
        ImportError.tenant_id == tenant_id,
        ImportError.import_job_id == job.id,
    ).delete(synchronize_session=False)

    source_system = f"{job.file_type}_upload"
    validated, issues = validate_import_rows(
        db,
        tenant_id=tenant_id,
        import_type=job.import_type,
        mapping=column_mapping,
        staged_rows=[(r.row_number, r.raw_data) for r in staged_rows],
        source_system=source_system,
    )

    row_by_num = {r.row_number: r for r in staged_rows}
    valid_cnt = warn_cnt = err_cnt = dup_cnt = 0
    for vr in validated:
        sr = row_by_num[vr.row_number]
        sr.validation_status = vr.status
        sr.normalized_data = vr.normalized_data
        sr.idempotency_key = vr.idempotency_key
        if vr.status == "valid":
            valid_cnt += 1
        elif vr.status == "warning":
            warn_cnt += 1
        elif vr.status == "duplicate":
            dup_cnt += 1
        else:
            err_cnt += 1

    error_models = [
        ImportError(
            tenant_id=tenant_id,
            import_job_id=job.id,
            row_number=iss.row_number,
            field_name=iss.field_name,
            error_code=iss.error_code,
            severity=iss.severity,
            error_message=iss.error_message,
            raw_row_json=iss.raw_row,
        )
        for iss in issues
    ]
    if error_models:
        db.add_all(error_models)

    unmatched_skus = [
        str(iss.raw_row.get(column_mapping.get("sku_or_barcode") or "", "")).strip()
        for iss in issues
        if iss.error_code == "UNKNOWN_SKU"
    ]
    if unmatched_skus:
        upsert_unmatched_sku_mappings(
            db,
            tenant_id=tenant_id,
            import_job_id=job.id,
            source_system=source_system,
            unmatched_skus=unmatched_skus,
        )

    job.column_mapping = column_mapping
    job.valid_rows = valid_cnt
    job.warning_rows = warn_cnt
    job.failed_rows = err_cnt
    job.duplicate_rows = dup_cnt
    job.status = "validated"

    record_audit_event(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="import.validated",
        entity_type="import_job",
        entity_id=str(job.id),
        metadata={
            "valid": valid_cnt,
            "warning": warn_cnt,
            "error": err_cnt,
            "duplicate": dup_cnt,
        },
    )
    db.commit()
    db.refresh(job)

    persisted_errors = (
        db.query(ImportError)
        .filter(ImportError.tenant_id == tenant_id, ImportError.import_job_id == job.id)
        .order_by(ImportError.row_number.asc())
        .limit(200)
        .all()
    )
    return {
        "id": job.id,
        "status": job.status,
        "total_rows": job.total_rows,
        "valid_rows": valid_cnt,
        "warning_rows": warn_cnt,
        "failed_rows": err_cnt,
        "duplicate_rows": dup_cnt,
        "ready_to_import_rows": valid_cnt + warn_cnt,
        "errors": persisted_errors,
        "sample_rows": [
            {
                "row_number": r.row_number,
                "status": r.validation_status,
                "raw_data": r.raw_data,
                "normalized_data": r.normalized_data,
            }
            for r in staged_rows[:50]
        ],
    }


def confirm_import_job(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    job: ImportJob,
) -> ImportJob:
    if job.status == "completed":
        return job
    if job.status not in ("validated", "failed"):
        raise ValueError("Import job must be validated before confirmation.")

    # Atomic concurrency guard: claim the job for processing
    claimed = (
        db.query(ImportJob)
        .filter(
            ImportJob.id == job.id,
            ImportJob.tenant_id == tenant_id,
            ImportJob.status.in_(["validated", "failed"]),
        )
        .update({"status": "processing"}, synchronize_session=False)
    )
    if claimed == 0:
        db.refresh(job)
        if job.status == "completed":
            return job
        raise ValueError("Import job is already being processed or not ready.")
    db.flush()

    start_ms = time.perf_counter()
    source_system = f"{job.file_type}_upload"

    staged_rows = (
        db.query(ImportStagedRow)
        .filter(
            ImportStagedRow.tenant_id == tenant_id,
            ImportStagedRow.import_job_id == job.id,
            ImportStagedRow.validation_status.in_(["valid", "warning"]),
        )
        .order_by(ImportStagedRow.row_number.asc())
        .all()
    )

    inserted = 0
    skipped_dup = 0
    try:
        with db.begin_nested():
            if job.import_type == "product_master":
                for row in staged_rows:
                    d = row.normalized_data or {}
                    sku = d["sku"]
                    exists = (
                        db.query(Product.id)
                        .filter(Product.tenant_id == tenant_id, Product.sku == sku)
                        .first()
                    )
                    if exists:
                        skipped_dup += 1
                        continue
                    barcode = normalize_barcode(d.get("barcode"))
                    product = Product(
                        tenant_id=tenant_id,
                        outlet_id=uuid.UUID(d["outlet_id"]) if d.get("outlet_id") else None,
                        sku=sku,
                        barcode=barcode,
                        product_name=d["product_name"],
                        category=d.get("category"),
                        brand=d.get("brand"),
                        unit_of_measure=d["unit_of_measure"],
                        selling_price=Decimal(d["selling_price"]),
                        cost_price=Decimal(d["cost_price"]),
                        status="active",
                        source_system=source_system,
                        source_record_id=sku,
                        last_import_job_id=job.id,
                    )
                    if barcode:
                        try:
                            catalog = get_or_fetch_catalog_product(db, barcode=barcode)
                            sync_product_from_catalog(product, catalog)
                        except Exception:
                            pass
                    db.add(product)
                    inserted += 1

            elif job.import_type == "historical_sales":
                tx_cache: Dict[tuple[str, str], SalesTransaction] = {}
                for row in staged_rows:
                    d = row.normalized_data or {}
                    outlet_id = uuid.UUID(d["outlet_id"])
                    product_id = uuid.UUID(d["product_id"])
                    src_tx_id = d["source_transaction_id"]
                    tx_ts = datetime.fromisoformat(d["transaction_timestamp"])
                    line_total = Decimal(d["line_total"])

                    cache_key = (str(outlet_id), src_tx_id)
                    tx = tx_cache.get(cache_key)
                    if tx is None:
                        tx = (
                            db.query(SalesTransaction)
                            .filter(
                                SalesTransaction.tenant_id == tenant_id,
                                SalesTransaction.outlet_id == outlet_id,
                                SalesTransaction.source_system == source_system,
                                SalesTransaction.source_transaction_id == src_tx_id,
                            )
                            .first()
                        )
                        if tx is None:
                            tx = SalesTransaction(
                                tenant_id=tenant_id,
                                outlet_id=outlet_id,
                                source_system=source_system,
                                source_transaction_id=src_tx_id,
                                transaction_timestamp=tx_ts,
                                total_amount=Decimal("0.00"),
                                status="completed",
                                import_job_id=job.id,
                            )
                            db.add(tx)
                            db.flush()
                        tx_cache[cache_key] = tx

                    existing_item = (
                        db.query(SalesTransactionItem.id)
                        .filter(
                            SalesTransactionItem.tenant_id == tenant_id,
                            SalesTransactionItem.transaction_id == tx.id,
                            SalesTransactionItem.product_id == product_id,
                        )
                        .first()
                    )
                    if existing_item:
                        skipped_dup += 1
                        continue

                    item = SalesTransactionItem(
                        tenant_id=tenant_id,
                        transaction_id=tx.id,
                        product_id=product_id,
                        quantity=Decimal(d["quantity"]),
                        unit_price=Decimal(d["unit_price"]),
                        discount=Decimal(d["discount"]),
                        line_total=line_total,
                    )
                    db.add(item)
                    tx.total_amount = Decimal(tx.total_amount) + line_total
                    inserted += 1

            elif job.import_type == "current_inventory":
                for row in staged_rows:
                    d = row.normalized_data or {}
                    outlet_id = uuid.UUID(d["outlet_id"])
                    product_id = uuid.UUID(d["product_id"])
                    snap_ts = datetime.fromisoformat(d["snapshot_timestamp"])
                    exists = (
                        db.query(InventorySnapshot.id)
                        .filter(
                            InventorySnapshot.tenant_id == tenant_id,
                            InventorySnapshot.outlet_id == outlet_id,
                            InventorySnapshot.product_id == product_id,
                            InventorySnapshot.snapshot_timestamp == snap_ts,
                            InventorySnapshot.source_system == source_system,
                        )
                        .first()
                    )
                    if exists:
                        skipped_dup += 1
                        continue
                    snap = InventorySnapshot(
                        tenant_id=tenant_id,
                        outlet_id=outlet_id,
                        product_id=product_id,
                        quantity_on_hand=Decimal(d["quantity_on_hand"]),
                        snapshot_timestamp=snap_ts,
                        source_system=source_system,
                        import_job_id=job.id,
                    )
                    db.add(snap)
                    # Optional batch/expiry capture (when source provides them)
                    batch_code = (d.get("batch_code") or "").strip() or None
                    expiry_raw = d.get("expiry_date")
                    expiry_date = None
                    if expiry_raw:
                        try:
                            from datetime import date as _date
                            expiry_date = _date.fromisoformat(str(expiry_raw)[:10])
                        except Exception:
                            expiry_date = None
                    if batch_code or expiry_date:
                        db.add(InventoryBatch(
                            tenant_id=tenant_id,
                            outlet_id=outlet_id,
                            product_id=product_id,
                            batch_code=batch_code,
                            expiry_date=expiry_date,
                            quantity_on_hand=Decimal(d["quantity_on_hand"]),
                            received_at=snap_ts,
                            source_system=source_system,
                            is_active=True,
                        ))
                    inserted += 1

        duration_ms = int((time.perf_counter() - start_ms) * 1000)
        job.successful_rows = inserted
        job.duplicate_rows = job.duplicate_rows + skipped_dup
        job.status = "completed"
        job.processing_duration_ms = duration_ms
        job.completed_at = datetime.now(timezone.utc)

        record_audit_event(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            action="import.confirmed",
            entity_type="import_job",
            entity_id=str(job.id),
            metadata={
                "import_type": job.import_type,
                "successful_rows": inserted,
                "failed_rows": job.failed_rows,
                "duplicate_rows": job.duplicate_rows,
                "duration_ms": duration_ms,
            },
        )
        db.commit()
        db.refresh(job)
        return job
    except IntegrityError as exc:
        db.rollback()
        job.status = "failed"
        db.commit()
        raise ValueError(f"Database integrity error during import; transaction rolled back: {exc.orig}") from exc


def generate_error_report_csv(db: Session, *, tenant_id: uuid.UUID, job_id: uuid.UUID) -> str:
    errors = (
        db.query(ImportError)
        .filter(ImportError.tenant_id == tenant_id, ImportError.import_job_id == job_id)
        .order_by(ImportError.row_number.asc())
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["row_number", "severity", "field_name", "error_code", "error_message"])
    for e in errors:
        # Neutralize CSV formula injection on export
        msg = e.error_message
        if msg and msg[0] in ("=", "+", "-", "@"):
            msg = "'" + msg
        writer.writerow([e.row_number, e.severity, e.field_name or "", e.error_code, msg])
    return buf.getvalue()
