"""Tests for reference workbook loading."""

from __future__ import annotations

from pathlib import Path

import openpyxl
import pytest

from app.services.reference_loader import ReferenceTemplateError, load_reference_template


def test_load_generated_reference_template(reference_template):
    assert reference_template.name == "OTCFin Invoice Reference"
    assert reference_template.version == "1.0"
    assert reference_template.primary_worksheet == "Reference_Data"
    assert reference_template.expected_columns == [
        "Customer_ID",
        "Customer_Name",
        "Invoice_Number",
        "Invoice_Date",
        "Invoice_Amount",
        "Currency",
    ]
    assert reference_template.sample_record_count == 12
    assert len(reference_template.rules) >= 14
    rule_fields = {r.field_name for r in reference_template.rules}
    assert rule_fields == set(reference_template.expected_columns)


def test_missing_reference_template_raises(tmp_path: Path):
    with pytest.raises(ReferenceTemplateError):
        load_reference_template(tmp_path / "does_not_exist.xlsx")


def test_malformed_reference_template_raises(tmp_path: Path):
    bad = tmp_path / "bad_ref.xlsx"
    wb = openpyxl.Workbook()
    wb.active.title = "OnlyOneSheet"
    wb.save(bad)
    wb.close()
    with pytest.raises(ReferenceTemplateError):
        load_reference_template(bad)
