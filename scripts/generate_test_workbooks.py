"""Generate test Excel workbooks programmatically for QA and performance testing.

Usage:
    python scripts/generate_test_workbooks.py
    python scripts/generate_test_workbooks.py --large-rows 100000
    python scripts/generate_test_workbooks.py --large-rows 1000000 --only-large
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path

import openpyxl


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "templates" / "test_workbooks"
SHEET_NAME = "Reference_Data"
BASE_HEADERS = [
    "Customer_ID",
    "Customer_Name",
    "Invoice_Number",
    "Invoice_Date",
    "Invoice_Amount",
    "Currency",
]


def _base_rows() -> list[list]:
    return [
        ["CUST-2001", "Atlas Institutional Funds", "INV-2026-1001", date(2026, 4, 1), 12500.00, "EUR"],
        ["CUST-2002", "Crestview Capital Group", "INV-2026-1002", date(2026, 4, 3), 8400.50, "USD"],
        ["CUST-2003", "Harbourline Asset Partners", "INV-2026-1003", date(2026, 4, 5), 19200.00, "GBP"],
        ["CUST-2004", "Geneva Fiduciary AG", "INV-2026-1004", date(2026, 4, 7), 15300.25, "CHF"],
        ["CUST-2005", "Meridian Core Investors", "INV-2026-1005", date(2026, 4, 9), 4750.00, "EUR"],
    ]


def _write_standard(path: Path, headers: list[str], rows: list[list]) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = SHEET_NAME
    ws.append(headers)
    for row in rows:
        ws.append(row)
    wb.save(path)
    wb.close()
    return path


def generate_valid_invoice(out_dir: Path) -> Path:
    return _write_standard(out_dir / "valid_invoice.xlsx", BASE_HEADERS, _base_rows())


def generate_missing_columns(out_dir: Path) -> Path:
    headers = BASE_HEADERS[:-1]  # missing Currency
    rows = [r[:-1] for r in _base_rows()]
    return _write_standard(out_dir / "missing_columns.xlsx", headers, rows)


def generate_additional_columns(out_dir: Path) -> Path:
    headers = BASE_HEADERS + ["Region"]
    regions = ["EMEA", "NA", "UK", "CH", "EMEA"]
    rows = [r + [reg] for r, reg in zip(_base_rows(), regions)]
    return _write_standard(out_dir / "additional_columns.xlsx", headers, rows)


def generate_invalid_data(out_dir: Path) -> Path:
    rows = [
        ["CUST-2001", "Atlas Institutional Funds", "INV-2026-2001", "not-a-date", 12500.00, "EUR"],
        ["BADID-99", "Crestview Capital Group", "INV-2026-2002", date(2026, 4, 3), -450.00, "USD"],
        ["CUST-2003", None, "INV-2026-2003", date(2026, 4, 5), "abc", "EURO"],
        ["CUST-2004", "Geneva Fiduciary AG", "INV-2026-2004", date(2026, 4, 7), 0, "gbp"],
        [None, "Meridian Core Investors", None, date(2026, 4, 9), 4750.00, None],
    ]
    return _write_standard(out_dir / "invalid_data.xlsx", BASE_HEADERS, rows)


def generate_semantic_mismatch(out_dir: Path) -> Path:
    headers = [
        "Client_Ref",
        "Customer_Name",
        "Invoice_Number",
        "Invoice_Date",
        "Total",
        "Currency",
    ]
    return _write_standard(out_dir / "semantic_mismatch.xlsx", headers, _base_rows())


def generate_duplicate_records(out_dir: Path) -> Path:
    rows = _base_rows()
    rows[2][2] = "INV-2026-1001"  # duplicate of row 2
    rows[4][2] = "INV-2026-1002"  # duplicate of row 3
    return _write_standard(out_dir / "duplicate_records.xlsx", BASE_HEADERS, rows)


def generate_large_dataset(out_dir: Path, row_count: int = 10_000, error_every: int = 500) -> Path:
    """Generate a large workbook in write_only mode for bounded memory."""
    path = out_dir / "large_dataset.xlsx"
    wb = openpyxl.Workbook(write_only=True)
    ws = wb.create_sheet(title=SHEET_NAME)
    ws.append(BASE_HEADERS)

    currencies = ("EUR", "USD", "GBP", "CHF")
    start_date = date(2026, 1, 1)

    for i in range(1, row_count + 1):
        cust_id = f"CUST-{1000 + (i % 9000):04d}"
        cust_name = f"Client Entity {i % 250}"
        inv_num = f"INV-2026-{i:07d}"
        inv_date = start_date + timedelta(days=i % 365)
        inv_amt = round(100.0 + (i % 5000) * 1.25, 2)
        curr = currencies[i % 4]

        # Inject deterministic errors periodically so validation is exercised
        if error_every > 0 and i % error_every == 0:
            inv_amt = -10.0

        ws.append([cust_id, cust_name, inv_num, inv_date, inv_amt, curr])

    wb.save(path)
    wb.close()
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate OTCFin test Excel workbooks.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--large-rows", type=int, default=10_000)
    parser.add_argument("--only-large", action="store_true")
    args = parser.parse_args()

    out_dir: Path = args.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    generated: list[Path] = []
    if not args.only_large:
        generated.extend(
            [
                generate_valid_invoice(out_dir),
                generate_missing_columns(out_dir),
                generate_additional_columns(out_dir),
                generate_invalid_data(out_dir),
                generate_semantic_mismatch(out_dir),
                generate_duplicate_records(out_dir),
            ]
        )
    generated.append(generate_large_dataset(out_dir, row_count=args.large_rows))

    for p in generated:
        size_kb = p.stat().st_size / 1024
        print(f"Generated {p} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
