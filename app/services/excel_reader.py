"""High-speed Rust-backed Excel inspection and streaming row iteration via python-calamine.

Replaces OpenPyXL read_only XML parsing with CalamineWorkbook (~10-20x faster on large
workbooks) while preserving bounded streaming iteration via `ws.iter_rows()`.
Note: like OpenPyXL `data_only=True`, formula cells without cached Excel values
evaluate as empty.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator, Optional, Sequence

from python_calamine import CalamineWorkbook

from app.utils.excel_utils import is_empty_value, normalize_header_whitespace


class WorkbookReadError(RuntimeError):
    """Raised when an Excel workbook cannot be opened or parsed safely."""


@dataclass
class WorksheetHeaderInfo:
    """Extracted header metadata for a single worksheet."""

    worksheet_name: str
    header_row_index: int
    raw_headers: list[str] = field(default_factory=list)
    normalized_headers: list[str] = field(default_factory=list)
    empty_header_positions: list[int] = field(default_factory=list)
    duplicate_headers: list[str] = field(default_factory=list)
    column_count: int = 0
    is_empty_sheet: bool = False


@dataclass
class WorkbookInspection:
    """Lightweight metadata snapshot produced without loading full rows."""

    sheet_names: list[str]
    target_worksheet: Optional[str]
    empty_worksheets: list[str] = field(default_factory=list)
    header_info: Optional[WorksheetHeaderInfo] = None


def open_readonly_workbook(file_path: Path) -> CalamineWorkbook:
    """Open an .xlsx workbook strictly in read-only mode using python-calamine."""
    try:
        return CalamineWorkbook.from_path(str(file_path))
    except Exception as exc:
        raise WorkbookReadError(f"Unable to open workbook '{file_path.name}': {exc}") from exc


def extract_headers_from_row(
    worksheet_name: str, header_row: Sequence[Any], header_row_index: int = 1
) -> WorksheetHeaderInfo:
    """Inspect a header row sequence and detect duplicates and empty positions."""
    last_non_empty = -1
    for idx, cell in enumerate(header_row):
        if not is_empty_value(cell):
            last_non_empty = idx

    if last_non_empty == -1:
        return WorksheetHeaderInfo(
            worksheet_name=worksheet_name,
            header_row_index=header_row_index,
            is_empty_sheet=True,
        )

    raw_headers: list[str] = []
    normalized_headers: list[str] = []
    empty_positions: list[int] = []
    seen: dict[str, int] = {}
    duplicates: list[str] = []

    for idx in range(last_non_empty + 1):
        val = header_row[idx]
        if is_empty_value(val):
            raw_headers.append("")
            normalized_headers.append("")
            empty_positions.append(idx + 1)  # 1-indexed Excel column position
        else:
            raw_text = str(val).replace("\u00a0", " ").strip()
            norm_text = normalize_header_whitespace(val)
            raw_headers.append(raw_text)
            normalized_headers.append(norm_text)
            key = norm_text.lower()
            seen[key] = seen.get(key, 0) + 1
            if seen[key] == 2:
                duplicates.append(norm_text)

    return WorksheetHeaderInfo(
        worksheet_name=worksheet_name,
        header_row_index=header_row_index,
        raw_headers=raw_headers,
        normalized_headers=normalized_headers,
        empty_header_positions=empty_positions,
        duplicate_headers=duplicates,
        column_count=len(normalized_headers),
        is_empty_sheet=False,
    )


def choose_target_worksheet(
    sheet_names: list[str], preferred_worksheet: str
) -> Optional[str]:
    """Select the exact expected worksheet if present (case-insensitive fallback only if exact missing)."""
    if not sheet_names:
        return None
    if preferred_worksheet in sheet_names:
        return preferred_worksheet
    for name in sheet_names:
        if name.strip().lower() == preferred_worksheet.strip().lower():
            return name
    return None


def inspect_open_workbook(
    wb: CalamineWorkbook, preferred_worksheet: str
) -> tuple[WorkbookInspection, Optional[Iterator[Sequence[Any]]], int]:
    """Inspect workbook sheets and extract the header row of the target worksheet.

    Returns (inspection, remaining_row_iterator, first_data_row_number) so the caller
    can continue streaming rows in the **same** single pass without reopening the file.
    """
    sheet_names = list(wb.sheet_names)
    target = choose_target_worksheet(sheet_names, preferred_worksheet)
    empty_sheets: list[str] = []

    target_header_info: Optional[WorksheetHeaderInfo] = None
    data_iter: Optional[Iterator[Sequence[Any]]] = None
    first_data_row_number = 2

    for name in sheet_names:
        ws = wb.get_sheet_by_name(name, load_merged_cells=False)
        if name == target:
            row_iter = ws.iter_rows()
            header_row: Optional[Sequence[Any]] = None
            header_idx = 0
            for idx, row in enumerate(row_iter, start=1):
                if any(not is_empty_value(c) for c in row):
                    header_row = row
                    header_idx = idx
                    break
            if header_row is None:
                empty_sheets.append(name)
                target_header_info = WorksheetHeaderInfo(
                    worksheet_name=name,
                    header_row_index=1,
                    is_empty_sheet=True,
                )
            else:
                target_header_info = extract_headers_from_row(name, header_row, header_idx)
                data_iter = row_iter
                first_data_row_number = header_idx + 1
        else:
            if ws.height == 0:
                empty_sheets.append(name)
            else:
                peek_iter = ws.iter_rows()
                has_content = False
                for _, row in zip(range(5), peek_iter):
                    if any(not is_empty_value(c) for c in row):
                        has_content = True
                        break
                if not has_content:
                    empty_sheets.append(name)

    return (
        WorkbookInspection(
            sheet_names=sheet_names,
            target_worksheet=target,
            empty_worksheets=empty_sheets,
            header_info=target_header_info,
        ),
        data_iter,
        first_data_row_number,
    )


def inspect_workbook_file(file_path: Path, preferred_worksheet: str) -> WorkbookInspection:
    """Convenience helper that opens, inspects, and always closes the workbook."""
    wb = open_readonly_workbook(file_path)
    try:
        inspection, _, _ = inspect_open_workbook(wb, preferred_worksheet)
        return inspection
    finally:
        wb.close()
