"""Validation rules, findings, AI suggestion, and consolidated report models."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class Severity(str, Enum):
    """Severity level for validation findings."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class FindingCategory(str, Enum):
    """Distinguishes structural, cell, warning, duplicate, and AI items."""

    STRUCTURAL = "structural"
    SCHEMA = "schema"
    CELL_ERROR = "cell_error"
    DUPLICATE = "duplicate"
    CROSS_COLUMN = "cross_column"
    WARNING = "warning"
    AI_SUGGESTION = "ai_suggestion"


class OverallStatus(str, Enum):
    """High-level validation outcome for a workbook."""

    PASS = "pass"
    PASS_WITH_WARNINGS = "pass_with_warnings"
    NEEDS_REVIEW = "needs_review"
    FAILED = "failed"


class ValidationRule(BaseModel):
    """Structured rule loaded from the reference workbook's Validation_Rules sheet."""

    rule_id: str
    field_name: str
    rule_type: str
    rule_value: Optional[str] = None
    severity: Severity = Severity.ERROR
    error_message: str
    description: Optional[str] = None


class ReferenceTemplate(BaseModel):
    """Loaded representation of the configured reference Excel workbook."""

    template_id: str = "invoice"
    name: str
    version: str
    description: str
    primary_worksheet: str
    expected_worksheets: list[str]
    reference_worksheets: list[str] = Field(default_factory=list)
    expected_columns: list[str]
    column_order_matters: bool = False
    allow_additional_columns: bool = False
    rules: list[ValidationRule] = Field(default_factory=list)
    column_descriptions: dict[str, str] = Field(default_factory=dict)
    sample_record_count: int = 0
    file_path: str = ""


class ColumnOrderMismatch(BaseModel):
    """Records a column appearing at a different position than expected."""

    column_name: str
    expected_position: int
    actual_position: int


class ColumnComparison(BaseModel):
    """Deterministic header comparison output for a worksheet."""

    worksheet: str
    exact_matches: list[str] = Field(default_factory=list)
    normalized_matches: dict[str, str] = Field(
        default_factory=dict,
        description="Maps uploaded raw header -> matched reference header when only whitespace/case differed.",
    )
    missing_columns: list[str] = Field(default_factory=list)
    additional_columns: list[str] = Field(default_factory=list)
    duplicate_headers: list[str] = Field(default_factory=list)
    empty_header_positions: list[int] = Field(default_factory=list)
    order_mismatches: list[ColumnOrderMismatch] = Field(default_factory=list)


class ValidationFinding(BaseModel):
    """A single deterministic validation finding."""

    finding_id: str
    rule_id: Optional[str] = None
    worksheet: str
    row_number: Optional[int] = None
    column: Optional[str] = None
    expected_condition: str
    actual_value: Optional[str] = None
    category: FindingCategory
    severity: Severity
    explanation: str


class AIMappingSuggestion(BaseModel):
    """A semantic column mapping proposal — never auto-applied."""

    uploaded_column: str
    suggested_reference_column: str
    confidence: str = Field(description="high | medium | low")
    reasoning: str
    validation_note: str = (
        "Suggestion only. Row-level validation for the target field is pending mapping confirmation."
    )


class AIAnalysisPayload(BaseModel):
    """Structured JSON contract expected from an LLM provider."""

    mapping_suggestions: list[AIMappingSuggestion] = Field(default_factory=list)
    discrepancy_summary: str = ""
    additional_column_notes: list[str] = Field(default_factory=list)
    email_highlights: list[str] = Field(default_factory=list)
    risk_assessment: Optional[str] = None


class AIAnalysisResult(BaseModel):
    """Wrapper capturing AI status alongside structured suggestions."""

    enabled: bool = False
    executed: bool = False
    provider: Optional[str] = None
    model: Optional[str] = None
    status_message: str = "AI analysis disabled; deterministic Python validation completed."
    suggestions: list[AIMappingSuggestion] = Field(default_factory=list)
    discrepancy_summary: str = ""
    additional_column_notes: list[str] = Field(default_factory=list)
    email_highlights: list[str] = Field(default_factory=list)


class EmailDraft(BaseModel):
    """Generated correction-request email draft (never automatically sent)."""

    subject: str
    body: str
    generated_by: str = Field(
        default="deterministic_template",
        description="deterministic_template or ai_assisted",
    )
    generated_at: datetime
    notes: str = "Review carefully before sending. No emails are sent automatically."


class TemplateSummary(BaseModel):
    """Compact template info embedded in validation report."""

    template_id: str = "invoice"
    name: str
    version: str
    primary_worksheet: str
    expected_columns: list[str]


class WorkbookSummary(BaseModel):
    """Metadata about the uploaded workbook processed."""

    filename: str
    file_size_bytes: int
    worksheets_found: list[str] = Field(default_factory=list)
    unexpected_worksheets: list[str] = Field(default_factory=list)
    missing_worksheets: list[str] = Field(default_factory=list)
    empty_worksheets: list[str] = Field(default_factory=list)
    sheets_processed: int = 0
    rows_processed: int = 0
    empty_rows_skipped: int = 0
    formula_note: str = (
        "Workbook values are read with OpenPyXL data_only=True; formula cells without cached Excel values appear empty."
    )


class ValidationSummary(BaseModel):
    """Aggregated counts preserved accurately even when sample findings are capped."""

    exact_matching_columns: int = 0
    missing_columns: int = 0
    additional_columns: int = 0
    duplicate_headers: int = 0
    invalid_rows: int = 0
    total_cell_errors: int = 0
    duplicate_records: int = 0
    structural_errors: int = 0
    warning_count: int = 0
    total_findings: int = 0
    sampled_findings_count: int = 0
    findings_truncated: bool = False
    errors_by_column: dict[str, int] = Field(default_factory=dict)
    errors_by_rule: dict[str, int] = Field(default_factory=dict)


class ProcessingMetrics(BaseModel):
    """Runtime measurements for transparency and performance testing."""

    processing_time_seconds: float
    rows_per_second: float = 0.0
    peak_memory_mb: Optional[float] = None
    duplicate_backend: str = "memory"


class ValidationReport(BaseModel):
    """Consolidated report returned by GET /api/v1/jobs/{job_id}/result."""

    job_id: str
    status: str = "completed"
    generated_at: datetime
    template: TemplateSummary
    workbook: WorkbookSummary
    summary: ValidationSummary
    column_comparison: ColumnComparison
    structural_findings: list[ValidationFinding] = Field(default_factory=list)
    row_findings: list[ValidationFinding] = Field(default_factory=list)
    ai_analysis: AIAnalysisResult = Field(default_factory=AIAnalysisResult)
    ai_suggestions: list[AIMappingSuggestion] = Field(default_factory=list)
    email_draft: Optional[EmailDraft] = None
    overall_status: OverallStatus
    metrics: Optional[ProcessingMetrics] = None
    extra_notes: list[str] = Field(default_factory=list)
