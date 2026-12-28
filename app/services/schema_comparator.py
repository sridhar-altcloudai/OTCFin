"""Deterministic workbook structure and header comparison service."""

from __future__ import annotations

from dataclasses import dataclass

from app.models.validation_models import (
    ColumnComparison,
    ColumnOrderMismatch,
    FindingCategory,
    ReferenceTemplate,
    Severity,
    ValidationFinding,
)
from app.services.excel_reader import WorkbookInspection, WorksheetHeaderInfo
from app.utils.excel_utils import header_comparison_key


@dataclass
class SchemaComparisonResult:
    """Structured output of workbook- and header-level validation."""

    comparison: ColumnComparison
    matched_column_indices: dict[str, int]  # reference col name -> 0-based col index
    additional_column_indices: dict[str, int]  # uploaded col name -> 0-based col index
    missing_worksheets: list[str]
    unexpected_worksheets: list[str]
    findings: list[ValidationFinding]


def compare_workbook_schema(
    template: ReferenceTemplate,
    inspection: WorkbookInspection,
) -> SchemaComparisonResult:
    """Compare workbook worksheets and primary sheet headers against the reference."""
    findings: list[ValidationFinding] = []
    finding_seq = 0

    def next_id() -> str:
        nonlocal finding_seq
        finding_seq += 1
        return f"STRUCT-{finding_seq:04d}"

    expected_ws_set = {w.strip().lower(): w for w in template.expected_worksheets}
    found_ws_set = {w.strip().lower(): w for w in inspection.sheet_names}

    missing_worksheets = [
        orig for key, orig in expected_ws_set.items() if key not in found_ws_set
    ]
    unexpected_worksheets = [
        orig for key, orig in found_ws_set.items() if key not in expected_ws_set
    ]

    for ws_name in missing_worksheets:
        findings.append(
            ValidationFinding(
                finding_id=next_id(),
                rule_id="STRUCT-WS-MISSING",
                worksheet=ws_name,
                expected_condition=f"Required worksheet '{ws_name}' must exist.",
                actual_value=", ".join(inspection.sheet_names) or "<no worksheets>",
                category=FindingCategory.STRUCTURAL,
                severity=Severity.ERROR,
                explanation=(
                    f"Required worksheet '{ws_name}' is missing from the uploaded workbook."
                ),
            )
        )

    for ws_name in unexpected_worksheets:
        findings.append(
            ValidationFinding(
                finding_id=next_id(),
                rule_id="STRUCT-WS-EXTRA",
                worksheet=ws_name,
                expected_condition=f"Expected worksheets: {', '.join(template.expected_worksheets)}.",
                actual_value=ws_name,
                category=FindingCategory.WARNING,
                severity=Severity.WARNING,
                explanation=(
                    f"Unexpected worksheet '{ws_name}' was found in the uploaded workbook."
                ),
            )
        )

    for ws_name in inspection.empty_worksheets:
        if ws_name.strip().lower() in expected_ws_set:
            findings.append(
                ValidationFinding(
                    finding_id=next_id(),
                    rule_id="STRUCT-WS-EMPTY",
                    worksheet=ws_name,
                    expected_condition=f"Worksheet '{ws_name}' must contain header and data rows.",
                    actual_value="<empty worksheet>",
                    category=FindingCategory.STRUCTURAL,
                    severity=Severity.ERROR,
                    explanation=f"Required worksheet '{ws_name}' is empty.",
                )
            )
        else:
            findings.append(
                ValidationFinding(
                    finding_id=next_id(),
                    rule_id="STRUCT-WS-EMPTY",
                    worksheet=ws_name,
                    expected_condition="Worksheet should contain data if included.",
                    actual_value="<empty worksheet>",
                    category=FindingCategory.WARNING,
                    severity=Severity.WARNING,
                    explanation=f"Additional worksheet '{ws_name}' is empty.",
                )
            )

    header_info: WorksheetHeaderInfo | None = inspection.header_info
    worksheet_label = inspection.target_worksheet or template.primary_worksheet

    if header_info is None or header_info.is_empty_sheet:
        comparison = ColumnComparison(
            worksheet=worksheet_label,
            missing_columns=list(template.expected_columns),
        )
        return SchemaComparisonResult(
            comparison=comparison,
            matched_column_indices={},
            additional_column_indices={},
            missing_worksheets=missing_worksheets,
            unexpected_worksheets=unexpected_worksheets,
            findings=findings,
        )

    # Compare headers deterministically
    expected_by_exact = {col: idx for idx, col in enumerate(template.expected_columns)}
    expected_by_key = {
        header_comparison_key(col): col for col in template.expected_columns
    }

    exact_matches: list[str] = []
    normalized_matches: dict[str, str] = {}
    matched_column_indices: dict[str, int] = {}
    additional_columns: list[str] = []
    additional_column_indices: dict[str, int] = {}
    actual_positions_for_matched: dict[str, int] = {}
    seen_uploaded_keys: set[str] = set()

    for idx, norm_header in enumerate(header_info.normalized_headers):
        if not norm_header:
            continue
        key = header_comparison_key(norm_header)
        if key in seen_uploaded_keys:
            # Already flagged via duplicate_headers; keep first occurrence as source index
            continue
        seen_uploaded_keys.add(key)

        raw_header = header_info.raw_headers[idx]
        if norm_header in expected_by_exact:
            exact_matches.append(norm_header)
            matched_column_indices[norm_header] = idx
            actual_positions_for_matched[norm_header] = idx + 1
            if raw_header != norm_header:
                normalized_matches[raw_header] = norm_header
        elif key in expected_by_key:
            # Only harmless whitespace/case difference; treat as normalized match with warning
            ref_col = expected_by_key[key]
            exact_matches.append(ref_col)
            matched_column_indices[ref_col] = idx
            actual_positions_for_matched[ref_col] = idx + 1
            normalized_matches[raw_header] = ref_col
            findings.append(
                ValidationFinding(
                    finding_id=next_id(),
                    rule_id="SCHEMA-COL-CASE",
                    worksheet=worksheet_label,
                    row_number=header_info.header_row_index,
                    column=raw_header,
                    expected_condition=f"Exact header '{ref_col}'",
                    actual_value=raw_header,
                    category=FindingCategory.WARNING,
                    severity=Severity.WARNING,
                    explanation=(
                        f"Header '{raw_header}' matched reference column '{ref_col}' after "
                        "case/whitespace normalization. Consider matching exact casing."
                    ),
                )
            )
        else:
            additional_columns.append(norm_header)
            additional_column_indices[norm_header] = idx

    missing_columns = [
        col for col in template.expected_columns if col not in matched_column_indices
    ]

    for col in missing_columns:
        findings.append(
            ValidationFinding(
                finding_id=next_id(),
                rule_id="SCHEMA-COL-MISSING",
                worksheet=worksheet_label,
                row_number=header_info.header_row_index,
                column=col,
                expected_condition=f"Column '{col}' must be present.",
                actual_value="<missing>",
                category=FindingCategory.SCHEMA,
                severity=Severity.ERROR,
                explanation=(
                    f"Required column '{col}' is missing from worksheet '{worksheet_label}'. "
                    "Row-level validation for this field was skipped."
                ),
            )
        )

    for col in additional_columns:
        sev = Severity.WARNING if template.allow_additional_columns else Severity.ERROR
        cat = FindingCategory.WARNING if template.allow_additional_columns else FindingCategory.SCHEMA
        findings.append(
            ValidationFinding(
                finding_id=next_id(),
                rule_id="SCHEMA-COL-EXTRA",
                worksheet=worksheet_label,
                row_number=header_info.header_row_index,
                column=col,
                expected_condition="Only reference template columns are expected.",
                actual_value=col,
                category=cat,
                severity=sev,
                explanation=(
                    f"Unexpected additional column '{col}' found in worksheet '{worksheet_label}'."
                ),
            )
        )

    for dup in header_info.duplicate_headers:
        findings.append(
            ValidationFinding(
                finding_id=next_id(),
                rule_id="SCHEMA-COL-DUPLICATE",
                worksheet=worksheet_label,
                row_number=header_info.header_row_index,
                column=dup,
                expected_condition="Column headers must be unique.",
                actual_value=dup,
                category=FindingCategory.SCHEMA,
                severity=Severity.ERROR,
                explanation=(
                    f"Duplicate column header '{dup}' detected in worksheet '{worksheet_label}'. "
                    "Only the first occurrence is validated."
                ),
            )
        )

    for pos in header_info.empty_header_positions:
        findings.append(
            ValidationFinding(
                finding_id=next_id(),
                rule_id="SCHEMA-COL-EMPTY",
                worksheet=worksheet_label,
                row_number=header_info.header_row_index,
                column=f"Column #{pos}",
                expected_condition="Header cells must not be blank.",
                actual_value="<empty>",
                category=FindingCategory.SCHEMA,
                severity=Severity.WARNING,
                explanation=f"Empty header cell detected at column position {pos}.",
            )
        )

    order_mismatches: list[ColumnOrderMismatch] = []
    if template.column_order_matters:
        for expected_idx, ref_col in enumerate(template.expected_columns, start=1):
            actual_pos = actual_positions_for_matched.get(ref_col)
            if actual_pos is not None and actual_pos != expected_idx:
                order_mismatches.append(
                    ColumnOrderMismatch(
                        column_name=ref_col,
                        expected_position=expected_idx,
                        actual_position=actual_pos,
                    )
                )
                findings.append(
                    ValidationFinding(
                        finding_id=next_id(),
                        rule_id="SCHEMA-COL-ORDER",
                        worksheet=worksheet_label,
                        row_number=header_info.header_row_index,
                        column=ref_col,
                        expected_condition=f"Column '{ref_col}' expected at position {expected_idx}.",
                        actual_value=f"Position {actual_pos}",
                        category=FindingCategory.SCHEMA,
                        severity=Severity.WARNING,
                        explanation=(
                            f"Column '{ref_col}' appeared at position {actual_pos} instead of "
                            f"expected position {expected_idx}."
                        ),
                    )
                )

    comparison = ColumnComparison(
        worksheet=worksheet_label,
        exact_matches=exact_matches,
        normalized_matches=normalized_matches,
        missing_columns=missing_columns,
        additional_columns=additional_columns,
        duplicate_headers=list(header_info.duplicate_headers),
        empty_header_positions=list(header_info.empty_header_positions),
        order_mismatches=order_mismatches,
    )

    return SchemaComparisonResult(
        comparison=comparison,
        matched_column_indices=matched_column_indices,
        additional_column_indices=additional_column_indices,
        missing_worksheets=missing_worksheets,
        unexpected_worksheets=unexpected_worksheets,
        findings=findings,
    )
