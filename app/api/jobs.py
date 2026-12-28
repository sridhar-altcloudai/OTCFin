"""Job tracking and validation report retrieval endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request, status

from app.models.job_models import JobListResponse, JobResponse, JobStatus
from app.models.validation_models import ValidationReport
from app.utils.file_validation import FileValidationError, validate_job_id


router = APIRouter(prefix="/api/v1", tags=["jobs"])


@router.get("/jobs", response_model=JobListResponse)
def list_jobs(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
) -> JobListResponse:
    """List recent validation jobs."""
    db = request.app.state.db
    jobs, total = db.list_jobs(limit=limit)
    return JobListResponse(jobs=jobs, total=total)


@router.get("/jobs/{job_id}", response_model=JobResponse)
def get_job_status(job_id: str, request: Request) -> JobResponse:
    """Return status, stage, progress, and timestamps for a validation job."""
    try:
        safe_id = validate_job_id(job_id)
    except FileValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    job = request.app.state.db.get_job(safe_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Validation job not found."
        )
    return job


@router.get("/jobs/{job_id}/result", response_model=ValidationReport)
def get_job_result(job_id: str, request: Request) -> ValidationReport:
    """Return consolidated ValidationReport JSON once job completes."""
    try:
        safe_id = validate_job_id(job_id)
    except FileValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    db = request.app.state.db
    storage = request.app.state.storage
    job = db.get_job(safe_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Validation job not found."
        )
    if job.status == JobStatus.FAILED:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=job.error_message or "Validation job failed.",
        )
    if job.status != JobStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Job is still {job.status.value}. Please retry shortly.",
        )

    payload = storage.load_report_json(safe_id)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Validation report file was not found.",
        )
    return ValidationReport.model_validate_json(payload)
