"""Consolidates structural, row-level, AI, and email outputs into a ValidationReport."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from app.models.validation_models import (
    AIAnalysisResult,
    EmailDraft,
    OverallStatus,
    ProcessingMetrics,
    ReferenceTemplate,
    Severity,
    TemplateSummary,
    ValidationReport,
    ValidationSummary,
    WorkbookSummary,
)
from app.services.excel_reader import WorkbookInspection
from app.services.row_validator import RowValidationAccumulator
from app.services.schema_comparator import SchemaComparisonResult


def determine_overall_status(
    *,
    structural_errors: int,
    missing_columns: int,
    additional_columns: int,
    invalid_rows: int,
    total_cell_errors: int,
    warning_count: int,
    allow_additional_columns: bool,
) -> OverallStatus:
    """Compute overall validation outcome strictly from deterministic Python counts."""
    has_blocking_issue = (
        structural_errors > 0
        or missing_columns > 0
        or invalid_rows > 0
        or total_cell_errors > 0
        or (additional_columns > 0 and not allow_additional_columns)
    )
    if has_blocking_issue:
        return OverallStatus.NEEDS_REVIEW
    if warning_count > 0 or (additional_columns > 0 and allow_additional_columns):
        return OverallStatus.PASS_WITH_WARNINGS
    return OverallStatus.PASS


def build_validation_report(
    *,
    job_id: str,
    filename: str,
    file_size_bytes: int,
    template: ReferenceTemplate,
    inspection: WorkbookInspection,
    schema_result: SchemaComparisonResult,
    row_acc: RowValidationAccumulator,
    ai_result: AIAnalysisResult,
    email_draft: Optional[EmailDraft] = None,
    metrics: Optional[ProcessingMetrics] = None,
    extra_notes: Optional[list[str]] = None,
) -> ValidationReport:
    """Assemble the final Pydantic ValidationReport contract with exact counts."""
    structural_errors = sum(
        1 for f in schema_result.findings if f.severity == Severity.ERROR
    )
    structural_warnings = sum(
        1 for f in schema_result.findings if f.severity == Severity.WARNING
    )
    total_warnings = structural_warnings + row_acc.warning_count
    total_findings = len(schema_result.findings) + row_acc.total_row_findings
    sampled_findings = len(schema_result.findings) + len(row_acc.sample_findings)

    summary = ValidationSummary(
        exact_matching_columns=len(schema_result.comparison.exact_matches),
        missing_columns=len(schema_result.comparison.missing_columns),
        additional_columns=len(schema_result.comparison.additional_columns),
        duplicate_headers=len(schema_result.comparison.duplicate_headers),
        invalid_rows=row_acc.invalid_rows,
        total_cell_errors=row_acc.total_cell_errors,
        duplicate_records=row_acc.duplicate_records,
        structural_errors=structural_errors,
        warning_count=total_warnings,
        total_findings=total_findings,
        sampled_findings_count=sampled_findings,
        findings_truncated=row_acc.findings_truncated,
        errors_by_column=dict(sorted(row_acc.errors_by_column.items())),
        errors_by_rule=dict(sorted(row_acc.errors_by_rule.items())),
    )

    overall_status = determine_overall_status(
        structural_errors=structural_errors,
        missing_columns=summary.missing_columns,
        additional_columns=summary.additional_columns,
        invalid_rows=summary.invalid_rows,
        total_cell_errors=summary.total_cell_errors,
        warning_count=summary.warning_count,
        allow_additional_columns=template.allow_additional_columns,
    )

    workbook_summary = WorkbookSummary(
        filename=filename,
        file_size_bytes=file_size_bytes,
        worksheets_found=list(inspection.sheet_names),
        unexpected_worksheets=list(schema_result.unexpected_worksheets),
        missing_worksheets=list(schema_result.missing_worksheets),
        empty_worksheets=list(inspection.empty_worksheets),
        sheets_processed=1 if inspection.target_worksheet and not (inspection.header_info and inspection.header_info.is_empty_sheet) else 0,
        rows_processed=row_acc.rows_processed,
        empty_rows_skipped=row_acc.empty_rows_skipped,
    )

    template_summary = TemplateSummary(
        template_id=template.template_id,
        name=template.name,
        version=template.version,
        primary_worksheet=template.primary_worksheet,
        expected_columns=list(template.expected_columns),
    )

    return ValidationReport(
        job_id=job_id,
        status="completed",
        generated_at=datetime.now(timezone.utc),
        template=template_summary,
        workbook=workbook_summary,
        summary=summary,
        column_comparison=schema_result.comparison,
        structural_findings=schema_result.findings,
        row_findings=row_acc.sample_findings,
        ai_analysis=ai_result,
        ai_suggestions=list(ai_result.suggestions),
        email_draft=email_draft,
        overall_status=overall_status,
        metrics=metrics,
        extra_notes=extra_notes or [],
    )
