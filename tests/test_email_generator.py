"""Tests for deterministic and AI-assisted correction email generation."""

from __future__ import annotations

from app.services.email_generator import generate_correction_email
from app.services.validation_engine import run_validation_pipeline


def test_email_for_valid_workbook(reference_template, test_workbooks, isolated_settings):
    report = run_validation_pipeline(
        job_id="00000000-0000-0000-0000-000000000010",
        file_path=test_workbooks["valid"],
        original_filename="valid_invoice.xlsx",
        file_size_bytes=test_workbooks["valid"].stat().st_size,
        template=reference_template,
        settings=isolated_settings,
    )
    draft = generate_correction_email(report)
    assert "No Issues Found" in draft.subject
    assert "No corrections are required" in draft.body
    assert draft.generated_by == "deterministic_template"


def test_email_for_discrepant_workbook(reference_template, test_workbooks, isolated_settings):
    report = run_validation_pipeline(
        job_id="00000000-0000-0000-0000-000000000011",
        file_path=test_workbooks["invalid_data"],
        original_filename="invalid_data.xlsx",
        file_size_bytes=test_workbooks["invalid_data"].stat().st_size,
        template=reference_template,
        settings=isolated_settings,
    )
    draft = generate_correction_email(report)
    assert "Action Required" in draft.subject
    assert "invalid_data.xlsx" in draft.body
    assert "Invalid Data and Affected Rows:" in draft.body
    assert "Row 2" in draft.body
    assert "Resubmit" in draft.body
