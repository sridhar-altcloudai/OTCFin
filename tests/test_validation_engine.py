"""End-to-end validation engine tests including 10k streaming workbook."""

from __future__ import annotations

from pathlib import Path

from app.models.validation_models import OverallStatus
from app.services.validation_engine import run_validation_pipeline


def test_valid_workbook_passes(reference_template, test_workbooks, isolated_settings):
    report = run_validation_pipeline(
        job_id="00000000-0000-0000-0000-000000000001",
        file_path=test_workbooks["valid"],
        original_filename="valid_invoice.xlsx",
        file_size_bytes=test_workbooks["valid"].stat().st_size,
        template=reference_template,
        settings=isolated_settings,
    )
    assert report.overall_status == OverallStatus.PASS
    assert report.workbook.rows_processed == 5
    assert report.summary.invalid_rows == 0
    assert report.summary.missing_columns == 0
    assert report.summary.additional_columns == 0
    assert report.ai_analysis.enabled is False
    assert report.email_draft is not None


def test_missing_column_skips_artificial_row_errors(reference_template, test_workbooks, isolated_settings):
    report = run_validation_pipeline(
        job_id="00000000-0000-0000-0000-000000000002",
        file_path=test_workbooks["missing_columns"],
        original_filename="missing_columns.xlsx",
        file_size_bytes=test_workbooks["missing_columns"].stat().st_size,
        template=reference_template,
        settings=isolated_settings,
    )
    assert report.overall_status == OverallStatus.NEEDS_REVIEW
    assert report.column_comparison.missing_columns == ["Currency"]
    assert report.summary.total_cell_errors == 0  # no phantom row errors for missing col


def test_invalid_data_workbook(reference_template, test_workbooks, isolated_settings):
    report = run_validation_pipeline(
        job_id="00000000-0000-0000-0000-000000000003",
        file_path=test_workbooks["invalid_data"],
        original_filename="invalid_data.xlsx",
        file_size_bytes=test_workbooks["invalid_data"].stat().st_size,
        template=reference_template,
        settings=isolated_settings,
    )
    assert report.overall_status == OverallStatus.NEEDS_REVIEW
    assert report.summary.invalid_rows == 5
    assert report.summary.total_cell_errors >= 10


def test_duplicate_records_workbook(reference_template, test_workbooks, isolated_settings):
    report = run_validation_pipeline(
        job_id="00000000-0000-0000-0000-000000000004",
        file_path=test_workbooks["duplicate_records"],
        original_filename="duplicate_records.xlsx",
        file_size_bytes=test_workbooks["duplicate_records"].stat().st_size,
        template=reference_template,
        settings=isolated_settings,
    )
    assert report.overall_status == OverallStatus.NEEDS_REVIEW
    assert report.summary.duplicate_records == 2
    assert report.summary.invalid_rows == 2


def test_large_10k_streaming_with_sqlite_spill(reference_template, test_workbooks, isolated_settings):
    report = run_validation_pipeline(
        job_id="00000000-0000-0000-0000-000000000005",
        file_path=test_workbooks["large_10k"],
        original_filename="large_dataset.xlsx",
        file_size_bytes=test_workbooks["large_10k"].stat().st_size,
        template=reference_template,
        settings=isolated_settings,
        track_memory=True,
    )
    assert report.workbook.rows_processed == 10_000
    assert report.summary.invalid_rows == 20  # every 500th row negative
    assert report.summary.total_cell_errors == 20
    assert report.metrics is not None
    assert report.metrics.duplicate_backend == "sqlite_disk_spill"
    assert report.metrics.peak_memory_mb is not None
