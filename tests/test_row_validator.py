"""Tests for streaming row-level validation, bounds, and duplicate detection."""

from __future__ import annotations

from datetime import date

from app.services.row_validator import BoundedDuplicateTracker, validate_rows_stream


def _matched_all():
    return {
        "Customer_ID": 0,
        "Customer_Name": 1,
        "Invoice_Number": 2,
        "Invoice_Date": 3,
        "Invoice_Amount": 4,
        "Currency": 5,
    }


def test_valid_rows_produce_zero_errors(reference_template):
    rows = [
        ("CUST-1001", "Alpha Ltd", "INV-1", date(2026, 1, 1), 100.50, "EUR"),
        ("CUST-1002", "Beta AG", "INV-2", "2026-01-02", "250.00", "USD"),
        (None, None, None, None, None, None),  # empty row skipped
    ]
    acc = validate_rows_stream(
        worksheet_name="Reference_Data",
        rows_iter=rows,
        first_row_number=2,
        rules=reference_template.rules,
        matched_column_indices=_matched_all(),
        additional_column_indices={},
    )
    assert acc.rows_processed == 2
    assert acc.empty_rows_skipped == 1
    assert acc.invalid_rows == 0
    assert acc.total_cell_errors == 0


def test_invalid_values_detected(reference_template):
    rows = [
        ("BAD-1", "", "INV-1", "invalid-date", -50, "euro"),
        ("CUST-1001", "Alpha", "INV-1", date(2026, 1, 5), "abc", "EU"),
        ("CUST-1002", "Beta", None, date(2026, 1, 6), 0, "GBP"),
    ]
    acc = validate_rows_stream(
        worksheet_name="Reference_Data",
        rows_iter=rows,
        first_row_number=2,
        rules=reference_template.rules,
        matched_column_indices=_matched_all(),
        additional_column_indices={},
    )
    assert acc.rows_processed == 3
    assert acc.invalid_rows == 3
    assert acc.duplicate_records == 1
    assert acc.errors_by_column["Customer_ID"] == 1
    assert acc.errors_by_column["Customer_Name"] == 1
    assert acc.errors_by_column["Invoice_Date"] == 1
    assert acc.errors_by_column["Invoice_Amount"] == 3
    assert acc.errors_by_column["Currency"] == 2
    assert acc.errors_by_column["Invoice_Number"] == 2  # 1 dup + 1 mandatory empty


def test_bounded_sample_preserves_exact_counts(reference_template):
    rows = [("BAD", "", f"INV-{i}", "bad", -1, "xx") for i in range(40)]
    acc = validate_rows_stream(
        worksheet_name="Reference_Data",
        rows_iter=rows,
        first_row_number=2,
        rules=reference_template.rules,
        matched_column_indices=_matched_all(),
        additional_column_indices={},
        max_sample_findings=10,
    )
    assert acc.invalid_rows == 40
    assert acc.total_row_findings == 40 * 5  # Invoice_Number is valid & unique; 5 other fields fail
    assert len(acc.sample_findings) == 10
    assert acc.findings_truncated is True


def test_duplicate_tracker_spills_to_sqlite_cleanly():
    tracker = BoundedDuplicateTracker("Invoice_Number", memory_threshold=5)
    try:
        for i in range(10):
            assert tracker.check_and_add(f"INV-{i}") is False
        assert tracker.backend == "sqlite_disk_spill"
        assert tracker.check_and_add("INV-2") is True
        assert tracker.check_and_add("INV-9") is True
        assert tracker.check_and_add("INV-999") is False
    finally:
        tracker.close()
