"""Generates a professional correction-request email draft.

Never sends emails automatically. Never invents recipient names, deadlines, or
business commitments. Works deterministically when AI is disabled.
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.models.validation_models import (
    EmailDraft,
    OverallStatus,
    ValidationReport,
)


def generate_correction_email(
    report: ValidationReport,
    *,
    prefer_ai_highlights: bool = True,
) -> EmailDraft:
    """Create a concise, professional subject & body from a ValidationReport."""
    filename = report.workbook.filename
    template_name = report.template.name
    template_version = report.template.version
    summary = report.summary
    comp = report.column_comparison
    now = datetime.now(timezone.utc)

    if report.overall_status == OverallStatus.PASS:
        subject = f"Validation Complete — {filename} (No Issues Found)"
        body = (
            f"Hello,\n\n"
            f"We have completed the initial data-quality review of your submitted workbook "
            f"'{filename}' against the {template_name} (v{template_version}).\n\n"
            f"Summary:\n"
            f"- Rows processed: {report.workbook.rows_processed:,}\n"
            f"- Exact matching columns: {summary.exact_matching_columns}\n"
            f"- Missing columns: 0\n"
            f"- Additional columns: 0\n"
            f"- Invalid rows: 0\n\n"
            f"No corrections are required at this stage.\n\n"
            f"Kind regards,\n"
            f"OTCFin Operations Team"
        )
        return EmailDraft(
            subject=subject,
            body=body,
            generated_by="deterministic_template",
            generated_at=now,
        )

    subject = f"Action Required: Data Quality Review Findings — {filename}"

    sections: list[str] = [
        "Hello,",
        "",
        (
            f"We have reviewed your submitted Excel workbook '{filename}' against the "
            f"{template_name} (version {template_version}). Our initial automated checks "
            f"identified discrepancies that require correction before processing can proceed."
        ),
        "",
        "Review Summary:",
        f"- Rows processed: {report.workbook.rows_processed:,}",
        f"- Exact matching columns: {summary.exact_matching_columns}",
        f"- Missing columns: {summary.missing_columns}",
        f"- Additional columns: {summary.additional_columns}",
        f"- Invalid rows: {summary.invalid_rows:,}",
        f"- Total cell-level errors: {summary.total_cell_errors:,}",
        f"- Duplicate records: {summary.duplicate_records:,}",
    ]

    if report.workbook.missing_worksheets:
        sections.append("")
        sections.append("Missing Worksheets:")
        for ws in report.workbook.missing_worksheets:
            sections.append(f"- {ws}")

    if comp.missing_columns:
        sections.append("")
        sections.append("Missing Required Columns:")
        for col in comp.missing_columns:
            sections.append(f"- {col} (please add this column using the exact expected header)")

    if comp.additional_columns:
        sections.append("")
        sections.append("Additional / Unexpected Columns:")
        for col in comp.additional_columns:
            sections.append(
                f"- {col} (not defined in the reference template; please confirm whether to remove or rename)"
            )

    if comp.duplicate_headers:
        sections.append("")
        sections.append("Duplicate Column Headers:")
        for col in comp.duplicate_headers:
            sections.append(f"- {col} (each column header must appear only once)")

    if report.ai_suggestions:
        sections.append("")
        sections.append("Possible Column Mapping Observations (Pending Confirmation):")
        for sug in report.ai_suggestions:
            sections.append(
                f"- '{sug.uploaded_column}' may correspond to '{sug.suggested_reference_column}' "
                f"({sug.confidence} confidence). Please confirm the intended mapping and resubmit "
                "using the expected header name."
            )

    if report.row_findings:
        sections.append("")
        sections.append("Invalid Data and Affected Rows:")
        # Show up to 10 concrete representative row findings
        shown = [f for f in report.row_findings if f.row_number is not None][:10]
        for finding in shown:
            actual = finding.actual_value if finding.actual_value is not None else "<empty>"
            sections.append(
                f"- Row {finding.row_number}, Column '{finding.column}': {finding.explanation} "
                f"(found: {actual})"
            )
        remaining = max(0, summary.total_cell_errors - len(shown))
        if remaining > 0:
            sections.append(
                f"- Note: {remaining:,} additional cell-level finding(s) are recorded in the full validation report."
            )

    if summary.errors_by_column:
        sections.append("")
        sections.append("Error Counts by Column:")
        for col, cnt in summary.errors_by_column.items():
            sections.append(f"- {col}: {cnt:,} finding(s)")

    ai_used = False
    if prefer_ai_highlights and report.ai_analysis.executed and report.ai_analysis.email_highlights:
        ai_used = True
        sections.append("")
        sections.append("Additional Review Notes:")
        for highlight in report.ai_analysis.email_highlights[:5]:
            sections.append(f"- {highlight}")

    sections.extend(
        [
            "",
            "Requested Next Steps:",
            "1. Please review the structural and row-level items listed above.",
            "2. Update the workbook so all required worksheets, column headers, and values conform to the reference template.",
            "3. Resubmit the corrected .xlsx workbook for re-validation.",
            "",
            "Please let us know if you need any clarification regarding the expected template format.",
            "",
            "Kind regards,",
            "OTCFin Operations Team",
        ]
    )

    return EmailDraft(
        subject=subject,
        body="\n".join(sections),
        generated_by="ai_assisted" if ai_used else "deterministic_template",
        generated_at=now,
    )
