"""Tests for deterministic schema and column comparison."""

from __future__ import annotations

from pathlib import Path

import openpyxl

from app.services.excel_reader import inspect_workbook_file
from app.services.schema_comparator import compare_workbook_schema


def test_exact_match_schema(reference_template, test_workbooks):
    inspection = inspect_workbook_file(test_workbooks["valid"], "Reference_Data")
    result = compare_workbook_schema(reference_template, inspection)
    assert result.comparison.missing_columns == []
    assert result.comparison.additional_columns == []
    assert len(result.comparison.exact_matches) == 6
    assert result.findings == []


def test_missing_columns_detected(reference_template, test_workbooks):
    inspection = inspect_workbook_file(test_workbooks["missing_columns"], "Reference_Data")
    result = compare_workbook_schema(reference_template, inspection)
    assert result.comparison.missing_columns == ["Currency"]
    assert result.comparison.additional_columns == []
    assert any(f.rule_id == "SCHEMA-COL-MISSING" and f.column == "Currency" for f in result.findings)


def test_additional_columns_detected(reference_template, test_workbooks):
    inspection = inspect_workbook_file(test_workbooks["additional_columns"], "Reference_Data")
    result = compare_workbook_schema(reference_template, inspection)
    assert result.comparison.missing_columns == []
    assert result.comparison.additional_columns == ["Region"]
    assert any(f.rule_id == "SCHEMA-COL-EXTRA" and f.column == "Region" for f in result.findings)


def test_semantic_mismatch_not_auto_accepted(reference_template, test_workbooks):
    inspection = inspect_workbook_file(test_workbooks["semantic_mismatch"], "Reference_Data")
    result = compare_workbook_schema(reference_template, inspection)
    assert set(result.comparison.missing_columns) == {"Customer_ID", "Invoice_Amount"}
    assert set(result.comparison.additional_columns) == {"Client_Ref", "Total"}
    assert "Customer_ID" not in result.matched_column_indices
    assert "Invoice_Amount" not in result.matched_column_indices


def test_duplicate_headers_flagged(reference_template, tmp_path: Path):
    path = tmp_path / "dup_headers.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Reference_Data"
    ws.append([
        "Customer_ID", "Customer_Name", "Invoice_Number",
        "Invoice_Date", "Invoice_Amount", "Currency", "Currency",
    ])
    wb.save(path)
    wb.close()

    inspection = inspect_workbook_file(path, "Reference_Data")
    result = compare_workbook_schema(reference_template, inspection)
    assert "Currency" in result.comparison.duplicate_headers
    assert any(f.rule_id == "SCHEMA-COL-DUPLICATE" for f in result.findings)


def test_missing_worksheet_and_column_order(reference_template, tmp_path: Path):
    path = tmp_path / "wrong_sheet.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "WrongSheet"
    ws.append(["Currency", "Customer_ID"])
    wb.save(path)
    wb.close()

    strict_template = reference_template.model_copy(update={"column_order_matters": True})
    inspection = inspect_workbook_file(path, "Reference_Data")
    result = compare_workbook_schema(strict_template, inspection)
    assert result.missing_worksheets == ["Reference_Data"]
    assert result.unexpected_worksheets == ["WrongSheet"]
