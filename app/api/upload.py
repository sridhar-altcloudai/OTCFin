"""Excel upload endpoint with strict validation and background job dispatch."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Request, UploadFile, status

from app.models.job_models import JobStatus, ProcessingStage, UploadResponse
from app.services.validation_engine import process_job_in_background
from app.utils.file_validation import (
    FileValidationError,
    sanitize_display_filename,
    validate_extension,
    validate_xlsx_archive,
)


router = APIRouter(prefix="/api/v1", tags=["upload"])


@router.post("/upload", response_model=UploadResponse, status_code=status.HTTP_202_ACCEPTED)
def upload_workbook(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    template_id: str | None = Form(default=None),
) -> UploadResponse:
    """Accept an .xlsx client workbook, validate against chosen template, and queue analysis."""
    settings = request.app.state.settings
    storage = request.app.state.storage
    db = request.app.state.db
    registry = getattr(request.app.state, "template_registry", {})
    default_template = request.app.state.template

    if template_id and template_id.strip():
        template = registry.get(template_id.strip())
        if template is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown template_id '{template_id}'. Available: {sorted(registry.keys())}",
            )
    else:
        template = default_template

    if template is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Reference template is not configured or failed to load.",
        )

    raw_filename = file.filename or ""
    try:
        validate_extension(raw_filename)
    except FileValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    display_filename = sanitize_display_filename(raw_filename)
    job_id = storage.generate_job_id()

    try:
        saved_path, file_size = storage.save_upload_stream(
            job_id=job_id,
            stream=file.file,
            max_bytes=settings.max_upload_size_bytes,
        )
        validate_xlsx_archive(
            saved_path,
            max_uncompressed_ratio=settings.max_uncompressed_ratio,
            max_uncompressed_bytes=settings.max_uncompressed_bytes,
        )
    except FileValidationError as exc:
        storage.delete_upload(job_id)
        code = (
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
            if "maximum allowed upload size" in str(exc).lower()
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    finally:
        file.file.close()

    job = db.create_job(
        job_id=job_id,
        filename=display_filename,
        storage_path=str(saved_path),
        file_size_bytes=file_size,
        template_id=template.template_id,
        status=JobStatus.QUEUED,
        stage=ProcessingStage.FILE_UPLOADED,
    )

    background_tasks.add_task(
        process_job_in_background,
        job_id=job_id,
        file_path=saved_path,
        original_filename=display_filename,
        file_size_bytes=file_size,
        template=template,
        settings=settings,
        db=db,
        storage=storage,
    )

    return UploadResponse(
        job_id=job.job_id,
        filename=job.filename,
        template_id=job.template_id,
        status=job.status,
        stage=job.stage,
        file_size_bytes=job.file_size_bytes,
        created_at=job.created_at,
    )
