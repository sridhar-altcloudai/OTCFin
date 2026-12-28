"""Tests for streaming OpenPyXL inspection and header extraction."""

from __future__ import annotations

from pathlib import Path

import openpyxl

from app.services.excel_reader import extract_headers_from_row, inspect_workbook_file


def test_extract_headers_detects_duplicates_and_empty():
    info = extract_headers_from_row(
        "Reference_Data",
        ("Customer_ID", None, "Currency", "currency", "Invoice_Amount", None),
    )
    assert info.column_count == 5  # trailing None trimmed
    assert info.empty_header_positions == [2]
    assert info.duplicate_headers == ["currency"]


def test_inspect_valid_workbook(test_workbooks: dict[str, Path]):
    inspection = inspect_workbook_file(test_workbooks["valid"], "Reference_Data")
    assert inspection.target_worksheet == "Reference_Data"
    assert inspection.sheet_names == ["Reference_Data"]
    assert inspection.empty_worksheets == []
    assert inspection.header_info is not None
    assert inspection.header_info.normalized_headers == [
        "Customer_ID",
        "Customer_Name",
        "Invoice_Number",
        "Invoice_Date",
        "Invoice_Amount",
        "Currency",
    ]


def test_inspect_empty_worksheet(tmp_path: Path):
    path = tmp_path / "empty.xlsx"
    wb = openpyxl.Workbook()
    wb.active.title = "Reference_Data"
    wb.save(path)
    wb.close()

    inspection = inspect_workbook_file(path, "Reference_Data")
    assert "Reference_Data" in inspection.empty_worksheets
    assert inspection.header_info is not None
    assert inspection.header_info.is_empty_sheet is True
