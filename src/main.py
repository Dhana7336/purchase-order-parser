"""Reads a vendor purchase order text file, validates it, and writes one row
per SKU into a spreadsheet matching input/output_template_blank.xlsx exactly.

Usage:
    python -m src.main [path/to/purchase_order.txt] [path/to/output.xlsx]
Defaults to input/purchase_order_sample.txt -> output/parsed_purchase_order.xlsx.
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import PatternFill

from .parser import LineItem, POHeader, ParsedPurchaseOrder, parse_purchase_order
from .validator import ValidationResult, validate_all

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = ROOT / "input" / "purchase_order_sample.txt"
TEMPLATE = ROOT / "input" / "output_template_blank.xlsx"
DEFAULT_OUTPUT = ROOT / "output" / "parsed_purchase_order.xlsx"

MISMATCH_FILL = PatternFill(start_color="FFF4CCCC", end_color="FFF4CCCC", fill_type="solid")


def build_row_values(
    header: POHeader,
    item: LineItem,
    filename: str,
    total_cost: Decimal,
) -> dict[str, object]:
    """Maps every template column to its value, by the template's own column
    text (not position) — so a header-order change in the template can't
    silently put a value in the wrong column."""
    return {
        "FILENAME": filename,
        "BUYER": header.buyer,
        "SHIP TERMS": header.ship_terms,
        "PO#": header.po_number,
        "REF MASTER PO#": header.ref_master_po,
        "SHIP DATE": header.ship_date,
        "VENDOR": header.vendor,
        "SHIP TO": header.ship_to,
        "BILL TO": header.bill_to,
        "Dept": item.department,
        "SKU": item.sku,
        "UPC": item.upc,
        "Vendor Part #": item.vendor_part_number,
        "Description": item.description,
        "Retail": item.retail,
        "Cost": item.cost,
        "EXT Cost": item.ext_cost,
        "CTNS": item.cartons,
        "CSPK": item.case_pack,
        "EXT QTY": item.ext_qty,
        "Cube": item.cube,
        "Kilograms": item.kilograms,
        "Total Cost": total_cost,
    }


def read_template_columns(template_path: Path) -> list[str]:
    wb = load_workbook(template_path)
    ws = wb.active
    return [cell.value for cell in next(ws.iter_rows(min_row=1, max_row=1))]


def build_workbook(parsed: ParsedPurchaseOrder, results: list[ValidationResult], filename: str) -> Workbook:
    columns = read_template_columns(TEMPLATE)

    # PO-level grand total: the sum of the *recomputed*, validated EXT COST
    # values, not a blind copy of whatever the source document prints — this
    # is the one number in the output that isn't literally one field off the
    # PO, so it earns a comment. See README > Assumptions.
    total_cost = sum((r.expected_ext_cost for r in results), Decimal("0"))

    wb = Workbook()
    ws = wb.active
    ws.title = "Purchase Order"
    ws.append(columns)

    for item, result in zip(parsed.line_items, results):
        row_values = build_row_values(parsed.header, item, filename, total_cost)
        missing = [c for c in columns if c not in row_values]
        if missing:
            raise ValueError(f"No value mapped for template column(s): {missing}")
        ws.append([row_values[c] for c in columns])

        if result.has_mismatch:
            row_idx = ws.max_row
            for col_name in ("EXT QTY", "EXT Cost"):
                col_idx = columns.index(col_name) + 1
                ws.cell(row=row_idx, column=col_idx).fill = MISMATCH_FILL

    return wb


def run(input_path: Path = DEFAULT_INPUT, output_path: Path = DEFAULT_OUTPUT) -> list[ValidationResult]:
    text = input_path.read_text()
    parsed = parse_purchase_order(text)
    results = validate_all(parsed.line_items)

    wb = build_workbook(parsed, results, filename=input_path.name)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)

    print(f"Parsed {len(parsed.line_items)} line item(s) from {input_path.name}")
    mismatches = [r for r in results if r.has_mismatch]
    if mismatches:
        print(f"{len(mismatches)} row(s) flagged (highlighted in the output):")
        for r in mismatches:
            print(
                f"  SKU {r.sku}: "
                f"EXT QTY parsed={r.parsed_ext_qty} expected={r.expected_ext_qty} "
                f"({'OK' if r.ext_qty_matches else 'MISMATCH'}); "
                f"EXT Cost parsed={r.parsed_ext_cost} expected={r.expected_ext_cost} "
                f"({'OK' if r.ext_cost_matches else 'MISMATCH'})"
            )
    else:
        print("All line items validated cleanly — no EXT QTY / EXT Cost mismatches.")
    print(f"Wrote {output_path}")
    return results


if __name__ == "__main__":
    args = sys.argv[1:]
    in_path = Path(args[0]) if len(args) > 0 else DEFAULT_INPUT
    out_path = Path(args[1]) if len(args) > 1 else DEFAULT_OUTPUT
    run(in_path, out_path)
