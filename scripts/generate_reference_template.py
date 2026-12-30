"""Generate sample OTCFin reference Excel workbooks.

Creates 3 realistic templates under templates/reference/:
  1. otcfin_reference_template.xlsx (template_id: invoice)
  2. priips_kid_reference.xlsx      (template_id: priips_kid)
  3. sfdr_holdings_reference.xlsx   (template_id: sfdr_holdings)

Usage:
    python scripts/generate_reference_template.py
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


PROJECT_ROOT = Path(__file__).resolve().parent.parent
REFERENCE_DIR = PROJECT_ROOT / "templates" / "reference"
DEFAULT_OUTPUT = REFERENCE_DIR / "otcfin_reference_template.xlsx"

HEADER_FILL = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
SECTION_FILL = PatternFill(start_color="E8EEF5", end_color="E8EEF5", fill_type="solid")
BOLD_FONT = Font(bold=True, size=10)


INVOICE_RECORDS = [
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

INVOICE_RULES = [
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

PRIIPS_RECORDS = [
    ("LU0123456789", "Class A EUR", date(2026, 3, 31), 124.55, "EUR", 3),
    ("LU0123456790", "Class I USD", date(2026, 3, 31), 108.90, "USD", 4),
    ("IE00B4L5Y983", "Class R GBP", date(2026, 3, 31), 96.42, "GBP", 5),
    ("IE00B3RBWM25", "Class A CHF", date(2026, 3, 31), 152.10, "CHF", 4),
    ("DE0005933931", "Class D EUR", date(2026, 3, 31), 215.30, "EUR", 6),
    ("FR0010315770", "Class I EUR", date(2026, 3, 31), 312.75, "EUR", 5),
]

PRIIPS_RULES = [
    ("P-001", "Fund_ISIN", "mandatory", "true", "error", "Fund_ISIN is mandatory and cannot be empty.", "12-character ISO 6166 fund ISIN."),
    ("P-002", "Fund_ISIN", "pattern", r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$", "error", "Fund_ISIN must be a valid 12-character ISIN format.", "ISIN code format."),
    ("P-003", "Fund_ISIN", "unique", "true", "error", "Fund_ISIN must be unique per submission.", "No duplicate ISINs allowed."),
    ("P-004", "Share_Class", "mandatory", "true", "error", "Share_Class is mandatory.", "Share class label."),
    ("P-005", "Valuation_Date", "mandatory", "true", "error", "Valuation_Date is mandatory.", "NAV valuation date."),
    ("P-006", "Valuation_Date", "date", "valid", "error", "Valuation_Date must be a valid calendar date.", "Date validation."),
    ("P-007", "NAV", "mandatory", "true", "error", "NAV is mandatory.", "Net asset value per share."),
    ("P-008", "NAV", "numeric", "decimal", "error", "NAV must be numeric.", "Decimal NAV."),
    ("P-009", "NAV", "greater_than", "0", "error", "NAV must be greater than zero.", "Positive NAV required."),
    ("P-010", "Currency", "mandatory", "true", "error", "Currency is mandatory.", "Share class ISO currency."),
    ("P-011", "Currency", "regex", r"^[A-Z]{3}$", "error", "Currency must be a 3-letter uppercase ISO code.", "ISO 4217 currency code."),
    ("P-012", "SRI_Score", "mandatory", "true", "error", "SRI_Score is mandatory.", "Summary Risk Indicator (1-7)."),
    ("P-013", "SRI_Score", "pattern", r"^[1-7](\.0)?$", "error", "SRI_Score must be an integer between 1 and 7.", "PRIIPs risk scale 1-7."),
]

SFDR_RECORDS = [
    ("PF-1001", "Nordic Wind Energy AB", "5493001KJTIIGC8Y1R12", 18.50, 84.2, date(2026, 3, 31)),
    ("PF-1002", "Alpine Hydro Power AG", "529900HNOAA1KXQJUQ27", 14.25, 79.8, date(2026, 3, 31)),
    ("PF-1003", "EuroGrid Renewables NV", "724500V3W9X6H2M1K455", 22.10, 88.5, date(2026, 3, 31)),
    ("PF-1004", "GreenRail Infrastructure SA", "9695006R9P4L2N8W3Q11", 12.75, 76.4, date(2026, 3, 31)),
    ("PF-1005", "Solaris CleanTech GmbH", "39120001K8A2B7C4D566", 16.40, 81.9, date(2026, 3, 31)),
    ("PF-1006", "Iberia BioMass Holdings SL", "95980020140005123499", 16.00, 72.1, date(2026, 3, 31)),
]

SFDR_RULES = [
    ("S-001", "Portfolio_ID", "mandatory", "true", "error", "Portfolio_ID is mandatory.", "Portfolio identifier."),
    ("S-002", "Portfolio_ID", "pattern", r"^PF-\d{4,6}$", "error", "Portfolio_ID must follow pattern PF-####.", "Configured portfolio ID pattern."),
    ("S-003", "Issuer_Name", "mandatory", "true", "error", "Issuer_Name is mandatory.", "Legal name of issuer."),
    ("S-004", "LEI_Code", "mandatory", "true", "error", "LEI_Code is mandatory.", "20-character Legal Entity Identifier."),
    ("S-005", "LEI_Code", "pattern", r"^[A-Z0-9]{20}$", "error", "LEI_Code must be exactly 20 alphanumeric uppercase characters.", "ISO 17442 LEI format."),
    ("S-006", "LEI_Code", "unique", "true", "error", "LEI_Code must be unique per portfolio holding.", "No duplicate LEI entries."),
    ("S-007", "Holding_Weight", "mandatory", "true", "error", "Holding_Weight is mandatory.", "Portfolio weight percentage."),
    ("S-008", "Holding_Weight", "numeric", "decimal", "error", "Holding_Weight must be numeric.", "Decimal weight."),
    ("S-009", "Holding_Weight", "greater_than", "0", "error", "Holding_Weight must be greater than zero.", "Positive holding weight."),
    ("S-010", "ESG_Score", "mandatory", "true", "error", "ESG_Score is mandatory.", "ESG composite score."),
    ("S-011", "ESG_Score", "numeric", "decimal", "error", "ESG_Score must be numeric.", "Decimal ESG score."),
    ("S-012", "Reporting_Date", "mandatory", "true", "error", "Reporting_Date is mandatory.", "SFDR reporting period date."),
    ("S-013", "Reporting_Date", "date", "valid", "error", "Reporting_Date must be a valid calendar date.", "Date validation."),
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


def _write_template_workbook(
    *,
    output_path: Path,
    template_id: str,
    template_name: str,
    version: str,
    description: str,
    headers: list[str],
    records: list[tuple[Any, ...]],
    rules: list[tuple[Any, ...]],
    date_cols: tuple[int, ...] = (),
    num_cols: tuple[int, ...] = (),
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()

    ws_data = wb.active
    ws_data.title = "Reference_Data"
    ws_data.append(headers)
    _style_header(ws_data, len(headers))
    for record in records:
        ws_data.append(list(record))
    for row_idx in range(2, len(records) + 2):
        for col_idx in date_cols:
            ws_data.cell(row=row_idx, column=col_idx).number_format = "yyyy-mm-dd"
        for col_idx in num_cols:
            ws_data.cell(row=row_idx, column=col_idx).number_format = "#,##0.00"
    _autosize(ws_data)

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
    for rule in rules:
        ws_rules.append(list(rule))
    _autosize(ws_rules)

    ws_meta = wb.create_sheet(title="Template_Metadata")
    ws_meta.append(["Key", "Value", "Description"])
    _style_header(ws_meta, 3)

    metadata_rows = [
        ("template_id", template_id, "Unique identifier for API selection."),
        ("template_name", template_name, "Display name of the reference template."),
        ("template_version", version, "Semantic version of the template specification."),
        ("description", description, "Illustrative reference dataset description."),
        ("primary_worksheet", "Reference_Data", "Primary worksheet validated in uploaded client workbooks."),
        ("expected_worksheets", "Reference_Data", "Required worksheet names expected in client submissions."),
        ("reference_worksheets", "Reference_Data, Validation_Rules, Template_Metadata", "All worksheets in this reference workbook."),
        ("expected_columns", ", ".join(headers), "Expected column headers on the primary worksheet."),
        ("column_order_matters", "false", "If true, columns appearing out of order are flagged."),
        ("allow_additional_columns", "false", "If false, unexpected extra columns are flagged for review."),
    ]
    for row_idx, (key, value, desc) in enumerate(metadata_rows, start=2):
        ws_meta.append([key, value, desc])
        key_cell = ws_meta.cell(row=row_idx, column=1)
        key_cell.font = BOLD_FONT
        key_cell.fill = SECTION_FILL
    _autosize(ws_meta, max_width=70)

    wb.save(output_path)
    wb.close()
    return output_path


def generate_reference_template(output_path: Path = DEFAULT_OUTPUT) -> Path:
    """Create the default OTCFin Invoice reference workbook."""
    return _write_template_workbook(
        output_path=output_path,
        template_id="invoice",
        template_name="OTCFin Invoice Reference",
        version="1.0",
        description="Customer invoice submissions with IDs, dates, monetary totals, and ISO currency codes.",
        headers=["Customer_ID", "Customer_Name", "Invoice_Number", "Invoice_Date", "Invoice_Amount", "Currency"],
        records=INVOICE_RECORDS,
        rules=INVOICE_RULES,
        date_cols=(4,),
        num_cols=(5,),
    )


def generate_all_reference_templates(reference_dir: Path = REFERENCE_DIR) -> list[Path]:
    """Generate all 3 sample OTCFin reference workbooks."""
    return [
        generate_reference_template(reference_dir / "otcfin_reference_template.xlsx"),
        _write_template_workbook(
            output_path=reference_dir / "priips_kid_reference.xlsx",
            template_id="priips_kid",
            template_name="PRIIPs KID Fund Data Reference",
            version="1.0",
            description="Fund share-class valuation data with ISIN codes, NAV figures, currencies, and SRI risk scores.",
            headers=["Fund_ISIN", "Share_Class", "Valuation_Date", "NAV", "Currency", "SRI_Score"],
            records=PRIIPS_RECORDS,
            rules=PRIIPS_RULES,
            date_cols=(3,),
            num_cols=(4,),
        ),
        _write_template_workbook(
            output_path=reference_dir / "sfdr_holdings_reference.xlsx",
            template_id="sfdr_holdings",
            template_name="SFDR ESG Holdings Reference",
            version="1.0",
            description="Portfolio holdings disclosure data with LEI identifiers, weights, ESG scores, and reporting dates.",
            headers=["Portfolio_ID", "Issuer_Name", "LEI_Code", "Holding_Weight", "ESG_Score", "Reporting_Date"],
            records=SFDR_RECORDS,
            rules=SFDR_RULES,
            date_cols=(6,),
            num_cols=(4, 5),
        ),
    ]


if __name__ == "__main__":
    for p in generate_all_reference_templates():
        print(f"Generated reference template: {p}")
