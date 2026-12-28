"""Streaming row-level validator with bounded-memory duplicate detection.

Only validates fields whose columns matched the reference template reliably.
Missing mandatory columns are reported once at schema level rather than generating
artificial cell errors on every row.
"""

from __future__ import annotations

import re
import sqlite3
import tempfile
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

from app.models.validation_models import (
    FindingCategory,
    Severity,
    ValidationFinding,
    ValidationRule,
)
from app.utils.excel_utils import (
    is_empty_row,
    is_empty_value,
    is_valid_currency_code,
    mask_sample_value,
    parse_decimal,
    parse_valid_date,
    safe_display_value,
)


CrossColumnRuleFn = Callable[
    [dict[str, Any], int, str], list[tuple[str, str, str, Severity, str]]
]


class BoundedDuplicateTracker:
    """Tracks seen string keys in RAM up to a threshold, then spills to temp SQLite."""

    def __init__(self, field_name: str, memory_threshold: int = 100_000) -> None:
        self.field_name = field_name
        self.memory_threshold = memory_threshold
        self._seen_mem: set[str] = set()
        self._db_path: Optional[Path] = None
        self._conn: Optional[sqlite3.Connection] = None
        self.backend: str = "memory"

    def _spill_to_sqlite(self) -> None:
        tmp = tempfile.NamedTemporaryFile(
            prefix=f"otcfin_dup_{self.field_name}_",
            suffix=".db",
            delete=False,
        )
        tmp.close()
        self._db_path = Path(tmp.name)
        self._conn = sqlite3.connect(str(self._db_path))
        self._conn.execute("PRAGMA synchronous=OFF;")
        self._conn.execute("PRAGMA journal_mode=MEMORY;")
        self._conn.execute("CREATE TABLE seen (val TEXT PRIMARY KEY)")
        self._conn.executemany(
            "INSERT OR IGNORE INTO seen (val) VALUES (?)",
            ((v,) for v in self._seen_mem),
        )
        self._conn.commit()
        self._seen_mem.clear()
        self.backend = "sqlite_disk_spill"

    def check_and_add(self, raw_key: str) -> bool:
        """Return True if key was already seen (duplicate), else record and return False."""
        if self._conn is None:
            if raw_key in self._seen_mem:
                return True
            if len(self._seen_mem) >= self.memory_threshold:
                self._spill_to_sqlite()
                # Re-check after spilling
                return self.check_and_add(raw_key)
            self._seen_mem.add(raw_key)
            return False

        cur = self._conn.execute("INSERT OR IGNORE INTO seen (val) VALUES (?)", (raw_key,))
        if cur.rowcount == 0:
            return True
        return False

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            finally:
                self._conn = None
        if self._db_path is not None:
            try:
                self._db_path.unlink(missing_ok=True)
            finally:
                self._db_path = None


@dataclass
class CompiledFieldRules:
    """Precompiled rules for a single matched column for fast row-loop execution."""

    field_name: str
    col_index: int
    mandatory_rule: Optional[ValidationRule] = None
    data_type_rules: list[tuple[ValidationRule, str]] = field(default_factory=list)
    pattern_rules: list[tuple[ValidationRule, re.Pattern[str], str]] = field(default_factory=list)
    numeric_rules: list[ValidationRule] = field(default_factory=list)
    greater_than_rules: list[tuple[ValidationRule, Decimal]] = field(default_factory=list)
    date_rules: list[ValidationRule] = field(default_factory=list)
    unique_rule: Optional[ValidationRule] = None


@dataclass
class RowValidationAccumulator:
    """Aggregate counts + bounded sample findings produced by streaming rows."""

    rows_processed: int = 0
    empty_rows_skipped: int = 0
    invalid_rows: int = 0
    total_cell_errors: int = 0
    duplicate_records: int = 0
    warning_count: int = 0
    errors_by_column: dict[str, int] = field(default_factory=dict)
    errors_by_rule: dict[str, int] = field(default_factory=dict)
    sample_findings: list[ValidationFinding] = field(default_factory=list)
    total_row_findings: int = 0
    findings_truncated: bool = False
    masked_samples_by_additional_col: dict[str, list[str]] = field(default_factory=dict)
    duplicate_backend: str = "memory"

    def record_finding(
        self,
        *,
        finding_id: str,
        rule_id: str,
        worksheet: str,
        row_number: int,
        column: str,
        expected_condition: str,
        actual_value: Optional[str],
        category: FindingCategory,
        severity: Severity,
        explanation: str,
        max_samples: int,
    ) -> None:
        self.total_row_findings += 1
        self.errors_by_column[column] = self.errors_by_column.get(column, 0) + 1
        self.errors_by_rule[rule_id] = self.errors_by_rule.get(rule_id, 0) + 1

        if severity == Severity.WARNING:
            self.warning_count += 1
        elif severity == Severity.ERROR:
            if category == FindingCategory.DUPLICATE:
                self.duplicate_records += 1
            self.total_cell_errors += 1

        if len(self.sample_findings) < max_samples:
            self.sample_findings.append(
                ValidationFinding(
                    finding_id=finding_id,
                    rule_id=rule_id,
                    worksheet=worksheet,
                    row_number=row_number,
                    column=column,
                    expected_condition=expected_condition,
                    actual_value=actual_value,
                    category=category,
                    severity=severity,
                    explanation=explanation,
                )
            )
        else:
            self.findings_truncated = True


def compile_field_rules(
    rules: list[ValidationRule],
    matched_column_indices: dict[str, int],
) -> list[CompiledFieldRules]:
    """Compile ValidationRule objects only for columns reliably matched in upload."""
    grouped: dict[str, CompiledFieldRules] = {}

    for rule in rules:
        if rule.field_name not in matched_column_indices:
            continue
        col_idx = matched_column_indices[rule.field_name]
        compiled = grouped.setdefault(
            rule.field_name,
            CompiledFieldRules(field_name=rule.field_name, col_index=col_idx),
        )
        rtype = rule.rule_type.lower().strip()
        rval = (rule.rule_value or "").strip()

        if rtype == "mandatory" and rval.lower() in {"", "true", "yes", "1"}:
            compiled.mandatory_rule = rule
        elif rtype == "data_type":
            compiled.data_type_rules.append((rule, rval.lower()))
        elif rtype in {"pattern", "regex"} and rval:
            compiled.pattern_rules.append((rule, re.compile(rval), rval))
        elif rtype == "numeric":
            compiled.numeric_rules.append(rule)
        elif rtype == "greater_than":
            threshold = parse_decimal(rval)
            if threshold is not None:
                compiled.greater_than_rules.append((rule, threshold))
        elif rtype == "date":
            compiled.date_rules.append(rule)
        elif rtype == "unique" and rval.lower() in {"", "true", "yes", "1"}:
            compiled.unique_rule = rule

    return list(grouped.values())


def _is_valid_string_type(value: Any) -> bool:
    return isinstance(value, str)


def validate_rows_stream(
    *,
    worksheet_name: str,
    rows_iter: Iterable[tuple[Any, ...]],
    first_row_number: int,
    rules: list[ValidationRule],
    matched_column_indices: dict[str, int],
    additional_column_indices: dict[str, int],
    max_sample_findings: int = 200,
    max_masked_samples: int = 5,
    duplicate_memory_threshold: int = 100_000,
    cross_column_rules: Optional[list[CrossColumnRuleFn]] = None,
    progress_callback: Optional[Callable[[int], None]] = None,
    progress_interval: int = 10_000,
) -> RowValidationAccumulator:
    """Stream through worksheet rows and validate all active rules in bounded memory."""
    acc = RowValidationAccumulator()
    compiled_list = compile_field_rules(rules, matched_column_indices)
    cross_rules = cross_column_rules or []

    # Prepare duplicate trackers for unique fields
    dup_trackers: dict[str, BoundedDuplicateTracker] = {
        c.field_name: BoundedDuplicateTracker(c.field_name, duplicate_memory_threshold)
        for c in compiled_list
        if c.unique_rule is not None
    }

    # Initialize masked sample collectors for unmatched extra columns
    for extra_col in additional_column_indices:
        acc.masked_samples_by_additional_col[extra_col] = []

    finding_seq = 0

    def next_finding_id() -> str:
        nonlocal finding_seq
        finding_seq += 1
        return f"ROW-{finding_seq:06d}"

    try:
        for offset, row in enumerate(rows_iter):
            row_num = first_row_number + offset
            if not row or is_empty_row(row):
                acc.empty_rows_skipped += 1
                continue

            acc.rows_processed += 1
            row_has_error = False
            row_len = len(row)

            # Collect a few masked format samples for unmatched columns (no PII retained)
            if additional_column_indices:
                for extra_col, idx in additional_column_indices.items():
                    samples = acc.masked_samples_by_additional_col[extra_col]
                    if len(samples) < max_masked_samples and idx < row_len:
                        val = row[idx]
                        if not is_empty_value(val):
                            masked = mask_sample_value(val)
                            if masked not in samples:
                                samples.append(masked)

            # Execute per-column compiled rules
            for compiled in compiled_list:
                value = row[compiled.col_index] if compiled.col_index < row_len else None
                empty = is_empty_value(value)

                if empty:
                    if compiled.mandatory_rule is not None:
                        rule = compiled.mandatory_rule
                        if rule.severity == Severity.ERROR:
                            row_has_error = True
                        acc.record_finding(
                            finding_id=next_finding_id(),
                            rule_id=rule.rule_id,
                            worksheet=worksheet_name,
                            row_number=row_num,
                            column=compiled.field_name,
                            expected_condition="Mandatory value (non-empty)",
                            actual_value="<empty>",
                            category=FindingCategory.CELL_ERROR,
                            severity=rule.severity,
                            explanation=rule.error_message,
                            max_samples=max_sample_findings,
                        )
                    continue

                # Non-empty value checks
                for rule, expected_type in compiled.data_type_rules:
                    if expected_type == "string" and not _is_valid_string_type(value):
                        if rule.severity == Severity.ERROR:
                            row_has_error = True
                        acc.record_finding(
                            finding_id=next_finding_id(),
                            rule_id=rule.rule_id,
                            worksheet=worksheet_name,
                            row_number=row_num,
                            column=compiled.field_name,
                            expected_condition="Text string value",
                            actual_value=safe_display_value(value),
                            category=FindingCategory.CELL_ERROR,
                            severity=rule.severity,
                            explanation=rule.error_message,
                            max_samples=max_sample_findings,
                        )

                for rule, pattern, raw_pattern in compiled.pattern_rules:
                    text = str(value).strip()
                    is_currency_rule = raw_pattern == r"^[A-Z]{3}$"
                    matched = (
                        is_valid_currency_code(text)
                        if is_currency_rule
                        else bool(pattern.match(text))
                    )
                    if not matched:
                        if rule.severity == Severity.ERROR:
                            row_has_error = True
                        acc.record_finding(
                            finding_id=next_finding_id(),
                            rule_id=rule.rule_id,
                            worksheet=worksheet_name,
                            row_number=row_num,
                            column=compiled.field_name,
                            expected_condition=f"Must match pattern {raw_pattern}",
                            actual_value=safe_display_value(value),
                            category=FindingCategory.CELL_ERROR,
                            severity=rule.severity,
                            explanation=rule.error_message,
                            max_samples=max_sample_findings,
                        )

                if compiled.date_rules:
                    parsed_date = parse_valid_date(value)
                    if parsed_date is None:
                        for rule in compiled.date_rules:
                            if rule.severity == Severity.ERROR:
                                row_has_error = True
                            acc.record_finding(
                                finding_id=next_finding_id(),
                                rule_id=rule.rule_id,
                                worksheet=worksheet_name,
                                row_number=row_num,
                                column=compiled.field_name,
                                expected_condition="Valid calendar date",
                                actual_value=safe_display_value(value),
                                category=FindingCategory.CELL_ERROR,
                                severity=rule.severity,
                                explanation=rule.error_message,
                                max_samples=max_sample_findings,
                            )

                parsed_dec: Optional[Decimal] = None
                if compiled.numeric_rules or compiled.greater_than_rules:
                    parsed_dec = parse_decimal(value)
                    if parsed_dec is None:
                        for rule in compiled.numeric_rules:
                            if rule.severity == Severity.ERROR:
                                row_has_error = True
                            acc.record_finding(
                                finding_id=next_finding_id(),
                                rule_id=rule.rule_id,
                                worksheet=worksheet_name,
                                row_number=row_num,
                                column=compiled.field_name,
                                expected_condition="Valid numeric/decimal value",
                                actual_value=safe_display_value(value),
                                category=FindingCategory.CELL_ERROR,
                                severity=rule.severity,
                                explanation=rule.error_message,
                                max_samples=max_sample_findings,
                            )
                    else:
                        for rule, threshold in compiled.greater_than_rules:
                            if not (parsed_dec > threshold):
                                if rule.severity == Severity.ERROR:
                                    row_has_error = True
                                acc.record_finding(
                                    finding_id=next_finding_id(),
                                    rule_id=rule.rule_id,
                                    worksheet=worksheet_name,
                                    row_number=row_num,
                                    column=compiled.field_name,
                                    expected_condition=f"Greater than {threshold}",
                                    actual_value=safe_display_value(value),
                                    category=FindingCategory.CELL_ERROR,
                                    severity=rule.severity,
                                    explanation=rule.error_message,
                                    max_samples=max_sample_findings,
                                )

                if compiled.unique_rule is not None:
                    tracker = dup_trackers[compiled.field_name]
                    key = str(value).strip()
                    if tracker.check_and_add(key):
                        rule = compiled.unique_rule
                        if rule.severity == Severity.ERROR:
                            row_has_error = True
                        acc.record_finding(
                            finding_id=next_finding_id(),
                            rule_id=rule.rule_id,
                            worksheet=worksheet_name,
                            row_number=row_num,
                            column=compiled.field_name,
                            expected_condition="Unique value across workbook",
                            actual_value=safe_display_value(value),
                            category=FindingCategory.DUPLICATE,
                            severity=rule.severity,
                            explanation=rule.error_message,
                            max_samples=max_sample_findings,
                        )

            # Optional extensible cross-column deterministic rules
            if cross_rules:
                row_map = {
                    col: (row[idx] if idx < row_len else None)
                    for col, idx in matched_column_indices.items()
                }
                for fn in cross_rules:
                    for col, expected, explanation, sev, rule_id in fn(
                        row_map, row_num, worksheet_name
                    ):
                        if sev == Severity.ERROR:
                            row_has_error = True
                        acc.record_finding(
                            finding_id=next_finding_id(),
                            rule_id=rule_id,
                            worksheet=worksheet_name,
                            row_number=row_num,
                            column=col,
                            expected_condition=expected,
                            actual_value=safe_display_value(row_map.get(col)),
                            category=FindingCategory.CROSS_COLUMN,
                            severity=sev,
                            explanation=explanation,
                            max_samples=max_sample_findings,
                        )

            if row_has_error:
                acc.invalid_rows += 1

            if progress_callback and acc.rows_processed % progress_interval == 0:
                progress_callback(acc.rows_processed)

        # Record whether any duplicate tracker spilled to SQLite
        if any(t.backend != "memory" for t in dup_trackers.values()):
            acc.duplicate_backend = "sqlite_disk_spill"
    finally:
        for tracker in dup_trackers.values():
            tracker.close()

    return acc
