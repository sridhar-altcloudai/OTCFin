"""Email draft regeneration and validation utility endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from app.models.job_models import JobStatus
from app.models.validation_models import EmailDraft, ValidationReport
from app.services.ai_analyzer import AIAnalyzerService, create_ai_provider
from app.services.email_generator import generate_correction_email
from app.utils.file_validation import FileValidationError, validate_job_id


router = APIRouter(prefix="/api/v1", tags=["validation"])


@router.post("/jobs/{job_id}/ai-draft", response_model=ValidationReport)
def run_ai_and_draft_email(job_id: str, request: Request) -> ValidationReport:
    """Send ONLY discrepancies and metadata to configured AI, then draft email.

    Does not re-read the workbook and never modifies Python validation counts.
    """
    try:
        safe_id = validate_job_id(job_id)
    except FileValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    db = request.app.state.db
    storage = request.app.state.storage
    settings = request.app.state.settings
    template = request.app.state.template

    job = db.get_job(safe_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    if job.status != JobStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Validation report is not ready yet.",
        )

    raw_report = storage.load_report_json(safe_id)
    if raw_report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")

    report = ValidationReport.model_validate_json(raw_report)
    registry = getattr(request.app.state, "template_registry", {})
    active_template = registry.get(report.template.template_id, template)

    ai_service = AIAnalyzerService(create_ai_provider(settings))
    ai_result = ai_service.analyze_discrepancies(
        template=active_template,
        column_comparison=report.column_comparison,
        summary=report.summary,
        masked_samples_by_additional_col={},
    )
    report.ai_analysis = ai_result
    report.ai_suggestions = list(ai_result.suggestions)
    report.email_draft = generate_correction_email(report)
    storage.save_report_json(safe_id, report.model_dump_json(indent=2))
    return report


@router.post("/jobs/{job_id}/regenerate-email", response_model=EmailDraft)
def regenerate_email_draft(job_id: str, request: Request) -> EmailDraft:
    """Regenerate the correction email draft from the persisted validation report.

    Does not re-read the workbook and never sends emails.
    """
    try:
        safe_id = validate_job_id(job_id)
    except FileValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    db = request.app.state.db
    storage = request.app.state.storage
    settings = request.app.state.settings
    template = request.app.state.template

    job = db.get_job(safe_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    if job.status != JobStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Validation report is not ready yet.",
        )

    raw_report = storage.load_report_json(safe_id)
    if raw_report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")

    report = ValidationReport.model_validate_json(raw_report)
    registry = getattr(request.app.state, "template_registry", {})
    active_template = registry.get(report.template.template_id, template)

    # Refresh AI advisory notes only if AI is configured; otherwise regenerate deterministically
    if settings.ai_configured:
        ai_service = AIAnalyzerService(create_ai_provider(settings))
        ai_result = ai_service.analyze_discrepancies(
            template=active_template,
            column_comparison=report.column_comparison,
            summary=report.summary,
            masked_samples_by_additional_col={},
        )
        report.ai_analysis = ai_result
        report.ai_suggestions = list(ai_result.suggestions)

    email_draft = generate_correction_email(report)
    report.email_draft = email_draft
    storage.save_report_json(safe_id, report.model_dump_json(indent=2))
    return email_draft
