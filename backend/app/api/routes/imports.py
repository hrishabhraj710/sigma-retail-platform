import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.ingestion.parsers.file_parser import FileParseError
from app.ingestion.processors.import_processor import (
    confirm_import_job,
    create_import_job_from_upload,
    generate_error_report_csv,
    get_import_preview,
    validate_import_job,
)
from app.models.ingestion import ImportError, ImportJob
from app.models.tenant import User
from app.schemas.ingestion import (
    ImportConfirmResponse,
    ImportErrorOut,
    ImportJobOut,
    ImportPreviewResponse,
    ImportType,
    ImportUploadResponse,
    ImportValidateRequest,
    ImportValidationSummary,
    PaginatedImportJobs,
)

router = APIRouter(prefix="/imports", tags=["Retail Data Ingestion"])


def _get_tenant_job(db: Session, tenant_id: uuid.UUID, job_id: uuid.UUID) -> ImportJob:
    job = (
        db.query(ImportJob)
        .filter(ImportJob.id == job_id, ImportJob.tenant_id == tenant_id)
        .first()
    )
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import job not found.")
    return job


@router.get("", response_model=PaginatedImportJobs)
def list_imports(
    import_type: Optional[ImportType] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedImportJobs:
    q = db.query(ImportJob).filter(ImportJob.tenant_id == current_user.tenant_id)
    if import_type:
        q = q.filter(ImportJob.import_type == import_type)
    if status_filter:
        q = q.filter(ImportJob.status == status_filter)
    total = q.count()
    items = (
        q.order_by(ImportJob.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return PaginatedImportJobs(
        items=[ImportJobOut.model_validate(i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=ImportUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_import_file(
    import_type: ImportType = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(
        require_roles("owner", "admin", "operations_manager", "procurement_manager", "store_manager")
    ),
    db: Session = Depends(get_db),
) -> ImportUploadResponse:
    data = await file.read()
    try:
        job = create_import_job_from_upload(
            db,
            tenant_id=current_user.tenant_id,
            user_id=current_user.id,
            import_type=import_type,
            filename=file.filename or "upload.csv",
            content_type=file.content_type,
            data=data,
        )
    except FileParseError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return ImportUploadResponse(
        id=job.id,
        file_name=job.file_name,
        file_type=job.file_type,
        file_size_bytes=job.file_size_bytes,
        import_type=job.import_type,
        status=job.status,
        total_rows=job.total_rows,
        detected_headers=job.detected_headers or [],
        suggested_mapping=job.column_mapping or {},
        created_at=job.created_at,
    )


@router.get("/{job_id}", response_model=ImportJobOut)
def get_import_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ImportJobOut:
    job = _get_tenant_job(db, current_user.tenant_id, job_id)
    return ImportJobOut.model_validate(job)


@router.get("/{job_id}/preview", response_model=ImportPreviewResponse)
def preview_import(
    job_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ImportPreviewResponse:
    job = _get_tenant_job(db, current_user.tenant_id, job_id)
    data = get_import_preview(db, tenant_id=current_user.tenant_id, job=job, limit=limit)
    return ImportPreviewResponse(**data)


@router.post("/{job_id}/validate", response_model=ImportValidationSummary)
def validate_import(
    job_id: uuid.UUID,
    payload: ImportValidateRequest,
    current_user: User = Depends(
        require_roles("owner", "admin", "operations_manager", "procurement_manager", "store_manager")
    ),
    db: Session = Depends(get_db),
) -> ImportValidationSummary:
    job = _get_tenant_job(db, current_user.tenant_id, job_id)
    if job.status == "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Completed import job cannot be re-validated.",
        )
    summary = validate_import_job(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        job=job,
        column_mapping=payload.column_mapping,
    )
    return ImportValidationSummary(
        id=summary["id"],
        status=summary["status"],
        total_rows=summary["total_rows"],
        valid_rows=summary["valid_rows"],
        warning_rows=summary["warning_rows"],
        failed_rows=summary["failed_rows"],
        duplicate_rows=summary["duplicate_rows"],
        ready_to_import_rows=summary["ready_to_import_rows"],
        errors=[ImportErrorOut.model_validate(e) for e in summary["errors"]],
        sample_rows=summary["sample_rows"],
    )


@router.post("/{job_id}/confirm", response_model=ImportConfirmResponse)
def confirm_import(
    job_id: uuid.UUID,
    current_user: User = Depends(
        require_roles("owner", "admin", "operations_manager", "procurement_manager", "store_manager")
    ),
    db: Session = Depends(get_db),
) -> ImportConfirmResponse:
    job = _get_tenant_job(db, current_user.tenant_id, job_id)
    try:
        completed = confirm_import_job(
            db,
            tenant_id=current_user.tenant_id,
            user_id=current_user.id,
            job=job,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return ImportConfirmResponse(
        id=completed.id,
        status=completed.status,
        import_type=completed.import_type,
        total_rows=completed.total_rows,
        successful_rows=completed.successful_rows,
        failed_rows=completed.failed_rows,
        duplicate_rows=completed.duplicate_rows,
        warning_rows=completed.warning_rows,
        processing_duration_ms=completed.processing_duration_ms or 0,
        completed_at=completed.completed_at,
    )


@router.get("/{job_id}/errors")
def get_import_errors(
    job_id: uuid.UUID,
    format: str = Query(default="json"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_tenant_job(db, current_user.tenant_id, job_id)
    if format.lower() == "csv":
        csv_content = generate_error_report_csv(
            db, tenant_id=current_user.tenant_id, job_id=job_id
        )
        return Response(
            content=csv_content,
            media_type="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="sigma-import-errors-{job_id}.csv"'
            },
        )
    errors = (
        db.query(ImportError)
        .filter(ImportError.tenant_id == current_user.tenant_id, ImportError.import_job_id == job_id)
        .order_by(ImportError.row_number.asc())
        .all()
    )
    return [ImportErrorOut.model_validate(e) for e in errors]
