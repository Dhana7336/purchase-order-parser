from decimal import Decimal
from pathlib import Path

import pytest

from src.parser import LineItem, parse_purchase_order
from src.validator import validate_line_item

SAMPLE_TEXT = (Path(__file__).resolve().parent.parent / "input" / "purchase_order_sample.txt").read_text()


@pytest.fixture(scope="module")
def parsed():
    return parse_purchase_order(SAMPLE_TEXT)


def test_po_number_is_parsed_correctly(parsed):
    # Also proves the "PO#:" / "REF MASTER PO#:" collision is handled — the
    # latter contains the former as a literal substring.
    assert parsed.header.po_number == "TX9K2QP"
    assert parsed.header.ref_master_po == "TX9H1LM"


def test_vendor_is_parsed_correctly(parsed):
    assert parsed.header.vendor == (
        "50201 HARBOR POINT TRADING LTD, C/O MERIDIAN SOURCING CO INC, "
        "410 COMMERCE AVE, EDISON NJ 08837"
    )


def test_all_line_items_are_extracted(parsed):
    assert len(parsed.line_items) == 12


def test_each_upc_maps_to_the_correct_sku(parsed):
    expected = {
        "71097188": "0091120032129",
        "71097195": "0091120032136",
        "71097201": "0091120032143",
        "71097218": "0091120032150",
        "71097225": "0091120032167",
        "71097232": "0091120032174",
        "71293238": "0091120032372",
        "71293245": "0091120032389",
        "71293252": "0091120032396",
        "71293269": "0091120032402",
        "71293276": "0091120032419",
        "71293283": "0091120032426",
    }
    actual = {item.sku: item.upc for item in parsed.line_items}
    assert actual == expected


def test_descriptions_with_spaces_and_slashes_parse_correctly(parsed):
    by_sku = {item.sku: item.description for item in parsed.line_items}
    assert by_sku["71097188"] == "NORDPEAK ASHER T CMFST GRY"
    # "F/Q" sits mid-description; whitespace-splitting the numeric tail must
    # not touch this field, and the fixed-width slice must not truncate it.
    assert by_sku["71293245"] == "NORDPEAK ASHER STRIPE F/Q DVT GRAY"


def test_ext_qty_calculation_is_correct(parsed):
    item = next(i for i in parsed.line_items if i.sku == "71097195")
    result = validate_line_item(item)
    assert result.expected_ext_qty == 673 * 2 == 1346
    assert result.ext_qty_matches


def test_ext_cost_calculation_is_correct(parsed):
    item = next(i for i in parsed.line_items if i.sku == "71097225")
    result = validate_line_item(item)
    assert result.expected_ext_cost == Decimal("124801.600")
    assert result.ext_cost_matches


def test_output_row_count_matches_number_of_skus(parsed):
    # One output row per SKU is the whole point of build_row_values in main.py;
    # this only checks the invariant it depends on, without re-testing openpyxl.
    skus = {item.sku for item in parsed.line_items}
    assert len(skus) == len(parsed.line_items) == 12


def _item(**overrides) -> LineItem:
    defaults = dict(
        department="210",
        sku="TEST-SKU",
        upc="0000000000000",
        vendor_part_number="00000",
        description="Test item",
        retail=Decimal("10.00"),
        cost=Decimal("5.000"),
        ext_cost=Decimal("50.000"),
        cartons=5,
        case_pack=2,
        ext_qty=10,
        cube=Decimal("0.01"),
        kilograms=Decimal("1.0"),
    )
    defaults.update(overrides)
    return LineItem(**defaults)


def test_validator_flags_a_real_ext_qty_mismatch():
    # cartons(5) * case_pack(2) = 10, but the PO prints 11 — must be flagged,
    # not silently accepted, since the sample data alone never has a mismatch
    # to exercise this path.
    result = validate_line_item(_item(ext_qty=11))
    assert not result.ext_qty_matches
    assert result.has_mismatch


def test_validator_flags_a_real_ext_cost_mismatch():
    # cost(5.000) * ext_qty(10) = 50.000, but the PO prints 55.00.
    result = validate_line_item(_item(ext_cost=Decimal("55.000")))
    assert not result.ext_cost_matches
    assert result.has_mismatch


def test_validator_passes_a_correct_line_item():
    result = validate_line_item(_item())
    assert not result.has_mismatch
