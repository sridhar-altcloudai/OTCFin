"""Loads and parses the centrally configured reference Excel workbook."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import openpyxl

from app.models.validation_models import ReferenceTemplate, Severity, ValidationRule
from app.utils.excel_utils import is_empty_value, normalize_header_whitespace


class ReferenceTemplateError(RuntimeError):
    """Raised when the reference workbook is missing or malformed."""


def _parse_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in {"true", "yes", "1", "y"}:
        return True
    if text in {"false", "no", "0", "n"}:
        return False
    return default


def _parse_csv_list(value: Any) -> list[str]:
    if value is None:
        return []
    return [item.strip() for item in str(value).split(",") if item.strip()]


def _parse_severity(value: Any) -> Severity:
    text = str(value or "error").strip().lower()
    if text == "warning":
        return Severity.WARNING
    if text == "info":
        return Severity.INFO
    return Severity.ERROR


def load_reference_template(template_path: Path) -> ReferenceTemplate:
    """Read Reference_Data, Validation_Rules, and Template_Metadata in one pass."""
    if not template_path.exists():
        raise ReferenceTemplateError(
            f"Reference template workbook not found at: {template_path}. "
            "Run scripts/generate_reference_template.py to generate it."
        )

    wb = openpyxl.load_workbook(filename=template_path, read_only=True, data_only=True)
    try:
        sheet_names = list(wb.sheetnames)
        required_sheets = {"Reference_Data", "Validation_Rules", "Template_Metadata"}
        missing = required_sheets - set(sheet_names)
        if missing:
            raise ReferenceTemplateError(
                f"Reference template is missing required worksheets: {sorted(missing)}"
            )

        # 1. Parse Template_Metadata (key-value pairs)
        metadata: dict[str, Any] = {}
        meta_ws = wb["Template_Metadata"]
        for row_idx, row in enumerate(meta_ws.iter_rows(values_only=True), start=1):
            if row_idx == 1:
                continue  # header row
            if not row or is_empty_value(row[0]):
                continue
            key = normalize_header_whitespace(row[0]).lower()
            val = row[1] if len(row) > 1 else None
            metadata[key] = val

        primary_worksheet = normalize_header_whitespace(
            metadata.get("primary_worksheet") or "Reference_Data"
        )
        expected_worksheets = _parse_csv_list(metadata.get("expected_worksheets")) or [
            primary_worksheet
        ]
        reference_worksheets = _parse_csv_list(metadata.get("reference_worksheets")) or list(
            sheet_names
        )

        # 2. Parse Reference_Data headers & sample count
        ref_ws = wb["Reference_Data"]
        ref_columns: list[str] = []
        sample_count = 0
        for row_idx, row in enumerate(ref_ws.iter_rows(values_only=True), start=1):
            if row_idx == 1:
                ref_columns = [
                    normalize_header_whitespace(c) for c in row if not is_empty_value(c)
                ]
            elif any(not is_empty_value(c) for c in row):
                sample_count += 1

        meta_columns = _parse_csv_list(metadata.get("expected_columns"))
        expected_columns = meta_columns if meta_columns else ref_columns
        if not expected_columns:
            raise ReferenceTemplateError("Reference template defines no expected columns.")

        # 3. Parse Validation_Rules
        rules: list[ValidationRule] = []
        column_descriptions: dict[str, str] = {}
        rules_ws = wb["Validation_Rules"]
        header_map: dict[str, int] = {}
        for row_idx, row in enumerate(rules_ws.iter_rows(values_only=True), start=1):
            if row_idx == 1:
                header_map = {
                    normalize_header_whitespace(c).lower(): idx
                    for idx, c in enumerate(row)
                    if not is_empty_value(c)
                }
                continue

            if not row or all(is_empty_value(c) for c in row):
                continue

            def get_col(name: str, default_idx: int | None = None) -> Any:
                idx = header_map.get(name, default_idx)
                if idx is None or idx >= len(row):
                    return None
                return row[idx]

            field_name = normalize_header_whitespace(get_col("field_name"))
            rule_type = normalize_header_whitespace(get_col("rule_type")).lower()
            if not field_name or not rule_type:
                continue

            rule_id = normalize_header_whitespace(get_col("rule_id")) or f"RULE-{len(rules) + 1:03d}"
            raw_rule_value = get_col("rule_value")
            rule_value = None if is_empty_value(raw_rule_value) else str(raw_rule_value).strip()
            severity = _parse_severity(get_col("severity"))
            error_message = (
                normalize_header_whitespace(get_col("error_message"))
                or f"{field_name} failed rule '{rule_type}'."
            )
            description = (
                None
                if is_empty_value(get_col("rule_description"))
                else normalize_header_whitespace(get_col("rule_description"))
            )

            rules.append(
                ValidationRule(
                    rule_id=rule_id,
                    field_name=field_name,
                    rule_type=rule_type,
                    rule_value=rule_value,
                    severity=severity,
                    error_message=error_message,
                    description=description,
                )
            )
            if description and field_name not in column_descriptions:
                column_descriptions[field_name] = description

        return ReferenceTemplate(
            name=normalize_header_whitespace(
                metadata.get("template_name") or "OTCFin Invoice Reference"
            ),
            version=normalize_header_whitespace(metadata.get("template_version") or "1.0"),
            description=normalize_header_whitespace(
                metadata.get("description")
                or "Sample OTCFin customer invoice reference workbook."
            ),
            primary_worksheet=primary_worksheet,
            expected_worksheets=expected_worksheets,
            reference_worksheets=reference_worksheets,
            expected_columns=expected_columns,
            column_order_matters=_parse_bool(metadata.get("column_order_matters"), False),
            allow_additional_columns=_parse_bool(metadata.get("allow_additional_columns"), False),
            rules=rules,
            column_descriptions=column_descriptions,
            sample_record_count=sample_count,
            file_path=str(template_path),
        )
    finally:
        wb.close()
