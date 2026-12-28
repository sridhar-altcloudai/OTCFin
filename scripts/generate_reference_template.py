"""Generate the sample OTCFin reference Excel workbook.

Usage:
    python scripts/generate_reference_template.py
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = PROJECT_ROOT / "templates" / "reference" / "otcfin_reference_template.xlsx"

HEADER_FILL = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
SECTION_FILL = PatternFill(start_color="E8EEF5", end_color="E8EEF5", fill_type="solid")
BOLD_FONT = Font(bold=True, size=10)


SAMPLE_RECORDS = [
    ("CUST-1001", "Meridian Asset Management Ltd", "INV-2026-0001", date(2026, 1, 15), 14500.00, "EUR"),
    ("CUST-1002", "Northbridge Capital Partners", "INV-2026-0002", date(2026, 1, 18), 8250.50, "GBP"),
    ("CUST-1003", "Helvetia Wealth Advisors AG", "INV-2026-0003", date(2026, 1, 22), 23900.00, "CHF"),
    ("CUST-1004", "Solstice Fund Services LLC", "INV-2026-0004", date(2026, 2, 2), 6400.75, "USD"),
    ("CUST-1005", "Caledonia Investment Trust", "INV-2026-0005", date(2026, 2, 5), 11800.00, "GBP"),
    ("CUST-1006", "Rheinland Institutional Funds", "INV-2026-0006", date(2026, 2, 11), 19250.25, "EUR"),
    ("CUST-1007", "Aurelia Global Asset Group", "INV-2026-0007", date(2026, 2, 19), 5300.00, "USD"),
    ("CUST-1008", "Nordic Pension Holdings AB", "INV-2026-0008", date(2026, 3, 1), 31400.00, "SEK"),
    ("CUST-1009", "Belvedere Portfolio Solutions", "INV-2026-0009", date(2026, 3, 8), 9750.40, "EUR"),
    ("CUST-1010", "Pacific Horizon Capital Pte", "INV-2026-0010", date(2026, 3, 14), 16120.80, "SGD"),
    ("CUST-1011", "Vanguardia Financial Partners", "INV-2026-0011", date(2026, 3, 21), 7890.00, "EUR"),
    ("CUST-1012", "Alpenblick Custody & Reporting", "INV-2026-0012", date(2026, 3, 28), 27500.00, "CHF"),
]

VALIDATION_RULES = [
    ("R-001", "Customer_ID", "mandatory", "true", "error", "Customer_ID is mandatory and cannot be empty.", "Unique customer identifier."),
    ("R-002", "Customer_ID", "data_type", "string", "error", "Customer_ID must be a text string.", "Identifier stored as string."),
    ("R-003", "Customer_ID", "pattern", r"^CUST-\d{4,6}$", "error", "Customer_ID must follow pattern CUST-#### (4 to 6 digits).", "Configured customer ID pattern."),
    ("R-004", "Customer_Name", "mandatory", "true", "error", "Customer_Name is mandatory and cannot be empty.", "Full legal customer name."),
    ("R-005", "Customer_Name", "data_type", "string", "error", "Customer_Name must be a text string.", "Customer legal name text."),
    ("R-006", "Invoice_Number", "mandatory", "true", "error", "Invoice_Number is mandatory and cannot be empty.", "Unique invoice identifier."),
    ("R-007", "Invoice_Number", "unique", "true", "error", "Invoice_Number must be unique within the workbook.", "No duplicate invoice numbers allowed."),
    ("R-008", "Invoice_Date", "mandatory", "true", "error", "Invoice_Date is mandatory and cannot be empty.", "Invoice creation date."),
    ("R-009", "Invoice_Date", "date", "valid", "error", "Invoice_Date must be a valid date (e.g. Excel date or YYYY-MM-DD).", "Calendar date validation."),
    ("R-010", "Invoice_Amount", "mandatory", "true", "error", "Invoice_Amount is mandatory and cannot be empty.", "Invoice monetary total."),
    ("R-011", "Invoice_Amount", "numeric", "decimal", "error", "Invoice_Amount must be a valid numeric value.", "Decimal invoice total."),
    ("R-012", "Invoice_Amount", "greater_than", "0", "error", "Invoice_Amount must be greater than zero.", "Strictly positive monetary total."),
    ("R-013", "Currency", "mandatory", "true", "error", "Currency is mandatory and cannot be empty.", "Three-letter ISO currency code."),
    ("R-014", "Currency", "regex", r"^[A-Z]{3}$", "error", "Currency must be a three-letter uppercase currency code (e.g. EUR, USD, GBP).", "Three-letter currency code format."),
]

METADATA_ROWS = [
    ("template_name", "OTCFin Invoice Reference", "Display name of the reference template."),
    ("template_version", "1.0", "Semantic version of the template specification."),
    ("description", "Initial sample reference workbook for OTCFin client invoice data-quality triage.", "Illustrative sample dataset; sample records are not exhaustive allowed values."),
    ("primary_worksheet", "Reference_Data", "Primary worksheet validated in uploaded client workbooks."),
    ("expected_worksheets", "Reference_Data", "Required worksheet names expected in client submissions. Validation_Rules and Template_Metadata are reference-only metadata sheets."),
    ("reference_worksheets", "Reference_Data, Validation_Rules, Template_Metadata", "All worksheets contained in this reference workbook."),
    ("expected_columns", "Customer_ID, Customer_Name, Invoice_Number, Invoice_Date, Invoice_Amount, Currency", "Expected column headers on the primary worksheet."),
    ("column_order_matters", "false", "If true, columns appearing out of order are flagged."),
    ("allow_additional_columns", "false", "If false, unexpected extra columns are flagged for review."),
    ("notes", "Sample records in Reference_Data are illustrative only and must not be treated as an exhaustive list of allowed customer IDs or currencies.", "Governance note."),
]


def _style_header(ws, col_count: int) -> None:
    for col_idx in range(1, col_count + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"


def _autosize(ws, min_width: int = 14, max_width: int = 58) -> None:
    for col_idx, col_cells in enumerate(ws.columns, start=1):
        max_len = 0
        for cell in col_cells:
            val = "" if cell.value is None else str(cell.value)
            if len(val) > max_len:
                max_len = len(val)
        ws.column_dimensions[get_column_letter(col_idx)].width = min(
            max(max_len + 3, min_width), max_width
        )


def generate_reference_template(output_path: Path = DEFAULT_OUTPUT) -> Path:
    """Create the OTCFin reference Excel template with 3 structured worksheets."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()

    # Sheet 1: Reference_Data
    ws_data = wb.active
    ws_data.title = "Reference_Data"
    headers = [
        "Customer_ID",
        "Customer_Name",
        "Invoice_Number",
        "Invoice_Date",
        "Invoice_Amount",
        "Currency",
    ]
    ws_data.append(headers)
    _style_header(ws_data, len(headers))

    for record in SAMPLE_RECORDS:
        ws_data.append(list(record))

    for row_idx in range(2, len(SAMPLE_RECORDS) + 2):
        ws_data.cell(row=row_idx, column=4).number_format = "yyyy-mm-dd"
        ws_data.cell(row=row_idx, column=5).number_format = "#,##0.00"
    _autosize(ws_data)

    # Sheet 2: Validation_Rules
    ws_rules = wb.create_sheet(title="Validation_Rules")
    rule_headers = [
        "Rule_ID",
        "Field_Name",
        "Rule_Type",
        "Rule_Value",
        "Severity",
        "Error_Message",
        "Rule_Description",
    ]
    ws_rules.append(rule_headers)
    _style_header(ws_rules, len(rule_headers))

    for rule in VALIDATION_RULES:
        ws_rules.append(list(rule))
    _autosize(ws_rules)

    # Sheet 3: Template_Metadata
    ws_meta = wb.create_sheet(title="Template_Metadata")
    meta_headers = ["Key", "Value", "Description"]
    ws_meta.append(meta_headers)
    _style_header(ws_meta, len(meta_headers))

    for row_idx, (key, value, desc) in enumerate(METADATA_ROWS, start=2):
        ws_meta.append([key, value, desc])
        key_cell = ws_meta.cell(row=row_idx, column=1)
        key_cell.font = BOLD_FONT
        key_cell.fill = SECTION_FILL
    _autosize(ws_meta, max_width=70)

    wb.save(output_path)
    wb.close()
    return output_path


if __name__ == "__main__":
    path = generate_reference_template()
    print(f"Generated reference template: {path}")
