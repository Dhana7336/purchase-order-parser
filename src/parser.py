"""Parses a semi-structured vendor purchase order text file into structured data.

The source format is a fixed-width text report, but only the *text* columns
(department, SKU, vendor part #, description) are reliably fixed-width — the
numeric columns are right-aligned and their widths shift row to row (e.g.
"6718.400" vs "82913.600"), so slicing them by a fixed character range would
misalign. Verified against every row in input/purchase_order_sample.txt before
writing this: fixed-width slicing for the text prefix, whitespace-split for the
numeric tail, always yields exactly 8 tokens in a stable order.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

# Column boundaries for the text prefix of an item line, derived from where each
# *next* field's dashes begin in the ruler line under the item table header —
# not from the ruler's own dash-run width, which only underlines the header
# label and is narrower than the actual data (e.g. "SKU/UPC" is 7 chars but a
# real SKU like "71097188" is 8).
_DEPARTMENT = slice(0, 4)
_SKU = slice(4, 18)
_VENDOR_PART_NUMBER = slice(18, 32)
_DESCRIPTION = slice(32, 70)

# Item lines start with a department code; the following line (just an indented
# number) is that item's UPC. This is the only structural signal used to find
# item lines — robust to blank lines and header/footer text elsewhere in the
# file, which never start with a 3-digit department code.
_ITEM_LINE = re.compile(r"^(\d{3}) (.{1,})$")

_PO_NUMBER = re.compile(r"(?<!MASTER )PO#:\s*(\S+)")
_REF_MASTER_PO = re.compile(r"REF MASTER PO#:\s*(\S+)")
_BUYER = re.compile(r"BUYER:\s*(.+?)(?:\s{2,}|$)")
_SHIP_TERMS = re.compile(r"SHIP TERMS:\s*(.+?)(?:\s{2,}|$)")
_SHIP_DATE = re.compile(r"SHIP DATE:\s*(\S+)")

# Contact info, not part of a party's identity/address — excluded when joining
# a VENDOR/SHIP TO/BILL TO block into a single cell. See README > Assumptions.
_CONTACT_LINE = re.compile(r"^\s*(PHONE|FAX)\s*:", re.IGNORECASE)


@dataclass(frozen=True)
class POHeader:
    buyer: str
    ship_terms: str
    po_number: str
    ref_master_po: str
    ship_date: str
    vendor: str
    ship_to: str
    bill_to: str


@dataclass(frozen=True)
class LineItem:
    department: str
    sku: str
    upc: str
    vendor_part_number: str
    description: str
    retail: Decimal
    cost: Decimal
    ext_cost: Decimal
    cartons: int
    case_pack: int
    ext_qty: int
    cube: Decimal
    kilograms: Decimal


@dataclass(frozen=True)
class ParsedPurchaseOrder:
    header: POHeader
    line_items: list[LineItem]


def parse_purchase_order(text: str) -> ParsedPurchaseOrder:
    return ParsedPurchaseOrder(
        header=_parse_header(text),
        line_items=_parse_line_items(text.splitlines()),
    )


def _parse_header(text: str) -> POHeader:
    return POHeader(
        buyer=_require(_BUYER, text, "BUYER"),
        ship_terms=_require(_SHIP_TERMS, text, "SHIP TERMS"),
        po_number=_require(_PO_NUMBER, text, "PO#"),
        ref_master_po=_require(_REF_MASTER_PO, text, "REF MASTER PO#"),
        ship_date=_require(_SHIP_DATE, text, "SHIP DATE"),
        vendor=_parse_block(text, section_label="VENDOR"),
        ship_to=_parse_two_column_block(text, left_label="SHIP TO", right_label="BILL TO")[0],
        bill_to=_parse_two_column_block(text, left_label="SHIP TO", right_label="BILL TO")[1],
    )


def _require(pattern: re.Pattern[str], text: str, label: str) -> str:
    match = pattern.search(text)
    if not match:
        raise ValueError(f"Could not find header field {label!r} in the purchase order")
    return match.group(1).strip()


def _section_lines(lines: list[str], section_label: str) -> list[str]:
    """Lines of a "LABEL / ------ / ...block.../ (blank line)" section, e.g. VENDOR."""
    for i, line in enumerate(lines):
        if line.strip() == section_label:
            block: list[str] = []
            for l in lines[i + 2 :]:  # +2 skips the label line and its dashes ruler
                if l.strip() == "":
                    break
                block.append(l)
            return block
    raise ValueError(f"Could not find section {section_label!r} in the purchase order")


def _parse_block(text: str, section_label: str) -> str:
    lines = [l for l in _section_lines(text.splitlines(), section_label) if not _CONTACT_LINE.match(l)]
    return ", ".join(l.strip() for l in lines)


def _parse_two_column_block(text: str, left_label: str, right_label: str) -> tuple[str, str]:
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if left_label in line and right_label in line:
            split_at = line.index(right_label)
            # Same "collect until blank line" bound as _section_lines, but each
            # line is split into a left/right half at the column BILL TO starts.
            body: list[str] = []
            for l in lines[i + 2 :]:
                if l.strip() == "":
                    break
                body.append(l)
            left = ", ".join(
                l[:split_at].strip() for l in body if not _CONTACT_LINE.match(l[:split_at]) and l[:split_at].strip()
            )
            right = ", ".join(
                l[split_at:].strip() for l in body if not _CONTACT_LINE.match(l[split_at:]) and l[split_at:].strip()
            )
            return left, right
    raise ValueError(f"Could not find a {left_label!r}/{right_label!r} header row")


def _parse_line_items(lines: list[str]) -> list[LineItem]:
    items: list[LineItem] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if _ITEM_LINE.match(line) and len(line) >= _DESCRIPTION.stop:
            upc = lines[i + 1].strip() if i + 1 < len(lines) else ""
            items.append(_parse_item_line(line, upc))
            i += 2  # item line + its UPC line
        else:
            i += 1
    return items


def _parse_item_line(line: str, upc: str) -> LineItem:
    tail = line[_DESCRIPTION.stop :].split()
    if len(tail) != 8:
        raise ValueError(f"Expected 8 numeric fields after the description, got {len(tail)}: {line!r}")
    retail, cost, ext_cost, cartons, case_pack, ext_qty, cube, kilograms = tail

    return LineItem(
        department=line[_DEPARTMENT].strip(),
        sku=line[_SKU].strip(),
        upc=upc,
        vendor_part_number=line[_VENDOR_PART_NUMBER].strip(),
        description=line[_DESCRIPTION].strip(),
        retail=Decimal(retail),
        cost=Decimal(cost),
        ext_cost=Decimal(ext_cost),
        cartons=int(cartons),
        case_pack=int(case_pack),
        ext_qty=int(ext_qty),
        cube=Decimal(cube),
        kilograms=Decimal(kilograms),
    )
