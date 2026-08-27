"""Recomputes EXT QTY and EXT COST from parsed fields and flags mismatches
against what's printed on the purchase order. Uses Decimal throughout — never
float — since this is money and exact quantities, not approximations.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .parser import LineItem


@dataclass(frozen=True)
class ValidationResult:
    sku: str
    expected_ext_qty: int
    parsed_ext_qty: int
    expected_ext_cost: Decimal
    parsed_ext_cost: Decimal

    @property
    def ext_qty_matches(self) -> bool:
        return self.expected_ext_qty == self.parsed_ext_qty

    @property
    def ext_cost_matches(self) -> bool:
        return self.expected_ext_cost == self.parsed_ext_cost

    @property
    def has_mismatch(self) -> bool:
        return not (self.ext_qty_matches and self.ext_cost_matches)


def validate_line_item(item: LineItem) -> ValidationResult:
    expected_ext_qty = item.cartons * item.case_pack
    # Match the printed EXT COST's own precision (3 decimal places) rather than
    # leaving Decimal's full unrounded product, so "matches" means the same
    # thing a human comparing the two printed numbers would mean.
    expected_ext_cost = (item.cost * expected_ext_qty).quantize(Decimal("0.001"))

    return ValidationResult(
        sku=item.sku,
        expected_ext_qty=expected_ext_qty,
        parsed_ext_qty=item.ext_qty,
        expected_ext_cost=expected_ext_cost,
        parsed_ext_cost=item.ext_cost,
    )


def validate_all(items: list[LineItem]) -> list[ValidationResult]:
    return [validate_line_item(item) for item in items]
