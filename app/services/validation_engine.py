"""End-to-end validation orchestrator executing a single streaming pass per workbook."""

from __future__ import annotations

import logging
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from app.config import Settings
from app.models.job_models import JobStatus, ProcessingStage
from app.models.validation_models import (
    ProcessingMetrics,
    ReferenceTemplate,
    ValidationReport,
)
from app.services.ai_analyzer import AIAnalyzerService, create_ai_provider
from app.services.email_generator import generate_correction_email
from app.services.excel_reader import inspect_open_workbook, open_readonly_workbook
from app.services.result_aggregator import build_validation_report
from app.services.row_validator import RowValidationAccumulator, validate_rows_stream
from app.services.schema_comparator import compare_workbook_schema
from app.storage.database import JobDatabase
from app.storage.file_storage import FileStorage


logger = logging.getLogger(__name__)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def run_validation_pipeline(
    *,
    job_id: str,
    file_path: Path,
    original_filename: str,
    file_size_bytes: int,
    template: ReferenceTemplate,
    settings: Settings,
    stage_callback: Optional[Callable[[ProcessingStage, int, int], None]] = None,
    ai_service: Optional[AIAnalyzerService] = None,
    track_memory: bool = False,
) -> ValidationReport:
    """Validate an uploaded workbook in a single read-only pass (via python-calamine).

    Does not modify the uploaded file. Never requires an LLM API key.
    """
    start_time = time.perf_counter()
    if track_memory:
        tracemalloc.start()

    def notify(stage: ProcessingStage, progress: int, rows: int = 0) -> None:
        if stage_callback:
            stage_callback(stage, progress, rows)

    notify(ProcessingStage.PROCESSING_STARTED, 15, 0)
    notify(ProcessingStage.WORKBOOK_INSPECTION, 25, 0)

    wb = open_readonly_workbook(file_path)
    try:
        # 1. Inspect sheets & header row without reopening workbook later
        inspection, rows_iter, first_row_number = inspect_open_workbook(
            wb, template.primary_worksheet
        )

        # 2. Deterministic schema comparison
        schema_result = compare_workbook_schema(template, inspection)

        notify(ProcessingStage.PYTHON_VALIDATION, 40, 0)

        # 3. Stream row-level validation (only for matched columns)
        if rows_iter is not None and schema_result.matched_column_indices:
            def on_progress(rows_done: int) -> None:
                # Smoothly creep progress between 40% and 80% during long streams
                pct = min(80, 40 + int((rows_done / max(rows_done + 10_000, 1)) * 40))
                notify(ProcessingStage.PYTHON_VALIDATION, pct, rows_done)

            row_acc = validate_rows_stream(
                worksheet_name=inspection.target_worksheet or template.primary_worksheet,
                rows_iter=rows_iter,
                first_row_number=first_row_number,
                rules=template.rules,
                matched_column_indices=schema_result.matched_column_indices,
                additional_column_indices=schema_result.additional_column_indices,
                max_sample_findings=settings.max_sample_findings,
                max_masked_samples=settings.max_masked_samples_per_column,
                duplicate_memory_threshold=settings.duplicate_memory_threshold,
                progress_callback=on_progress,
                progress_interval=settings.progress_log_interval,
            )
        else:
            row_acc = RowValidationAccumulator()
    finally:
        wb.close()

    # Build intermediate summary for optional AI analysis (no raw workbook sent!)
    prelim_report = build_validation_report(
        job_id=job_id,
        filename=original_filename,
        file_size_bytes=file_size_bytes,
        template=template,
        inspection=inspection,
        schema_result=schema_result,
        row_acc=row_acc,
        ai_result=_disabled_ai_stub(),
    )

    # 4. Optional AI semantic interpretation (never alters Python counts)
    notify(ProcessingStage.AI_ANALYSIS, 85, row_acc.rows_processed)
    active_ai = ai_service if ai_service is not None else AIAnalyzerService(create_ai_provider(settings))
    ai_result = active_ai.analyze_discrepancies(
        template=template,
        column_comparison=schema_result.comparison,
        summary=prelim_report.summary,
        masked_samples_by_additional_col=row_acc.masked_samples_by_additional_col,
    )

    elapsed = max(time.perf_counter() - start_time, 0.0001)
    peak_mb: Optional[float] = None
    if track_memory:
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        peak_mb = round(peak_bytes / (1024 * 1024), 2)

    metrics = ProcessingMetrics(
        processing_time_seconds=round(elapsed, 4),
        rows_per_second=round(row_acc.rows_processed / elapsed, 1),
        peak_memory_mb=peak_mb,
        duplicate_backend=row_acc.duplicate_backend,
    )

    # 5. Consolidate final report & draft correction email
    extra_notes: list[str] = []
    if schema_result.comparison.missing_columns and ai_result.suggestions:
        extra_notes.append(
            "One or more missing required fields have advisory AI column-mapping suggestions. "
            "Row-level validation for those fields remains pending mapping confirmation."
        )

    report = build_validation_report(
        job_id=job_id,
        filename=original_filename,
        file_size_bytes=file_size_bytes,
        template=template,
        inspection=inspection,
        schema_result=schema_result,
        row_acc=row_acc,
        ai_result=ai_result,
        metrics=metrics,
        extra_notes=extra_notes,
    )
    report.email_draft = generate_correction_email(report)

    notify(ProcessingStage.REPORT_GENERATED, 100, row_acc.rows_processed)
    return report


def _disabled_ai_stub():
    from app.models.validation_models import AIAnalysisResult

    return AIAnalysisResult(enabled=False, executed=False)


def process_job_in_background(
    *,
    job_id: str,
    file_path: Path,
    original_filename: str,
    file_size_bytes: int,
    template: ReferenceTemplate,
    settings: Settings,
    db: JobDatabase,
    storage: FileStorage,
) -> None:
    """Background worker target that executes validation and updates SQLite job state."""
    db.update_job(
        job_id,
        status=JobStatus.PROCESSING,
        stage=ProcessingStage.PROCESSING_STARTED,
        progress_percent=10,
        started_at=_utc_now_iso(),
    )

    def on_stage(stage: ProcessingStage, progress: int, rows: int) -> None:
        db.update_job(
            job_id,
            status=JobStatus.PROCESSING,
            stage=stage,
            progress_percent=progress,
            rows_processed=rows,
        )

    try:
        report = run_validation_pipeline(
            job_id=job_id,
            file_path=file_path,
            original_filename=original_filename,
            file_size_bytes=file_size_bytes,
            template=template,
            settings=settings,
            stage_callback=on_stage,
        )
        report_path = storage.save_report_json(job_id, report.model_dump_json(indent=2))
        db.update_job(
            job_id,
            status=JobStatus.COMPLETED,
            stage=ProcessingStage.REPORT_GENERATED,
            progress_percent=100,
            rows_processed=report.workbook.rows_processed,
            completed_at=_utc_now_iso(),
            report_path=str(report_path),
            processing_time_seconds=(
                report.metrics.processing_time_seconds if report.metrics else None
            ),
            overall_status=report.overall_status.value,
        )
        logger.info(
            "Job %s completed (%s) — %d rows in %.3fs",
            job_id,
            report.overall_status.value,
            report.workbook.rows_processed,
            report.metrics.processing_time_seconds if report.metrics else 0.0,
        )
    except Exception as exc:
        logger.exception("Job %s failed: %s", job_id, exc)
        db.update_job(
            job_id,
            status=JobStatus.FAILED,
            stage=ProcessingStage.FAILED,
            progress_percent=100,
            completed_at=_utc_now_iso(),
            error_message=str(exc)[:500],
        )
