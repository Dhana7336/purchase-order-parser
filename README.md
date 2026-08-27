# python-po-parser

Parses a semi-structured vendor purchase order text file into a clean, structured
spreadsheet — one row per SKU, matching the required column template exactly,
with EXT QTY and EXT COST recomputed and checked against what's printed on the
PO. Built for the (optional) BHF Python take-home.

## Install & run

```bash
pip install -r requirements.txt
python -m src.main
```

Reads `input/purchase_order_sample.txt`, writes `output/parsed_purchase_order.xlsx`,
and prints a short summary (line items parsed, any flagged rows). To run against a
different file:

```bash
python -m src.main path/to/some_other_po.txt path/to/output.xlsx
```

Tests:

```bash
pytest tests/ -v
```

## Parsing approach

The item table looks fixed-width, but only half of it actually is. I measured
the real column boundaries against the ruler (dashes) line under the table
header rather than guessing from eyeballing the text — the department, SKU,
vendor part #, and description fields are reliably fixed-width (needed since
description text itself contains spaces and `/`, e.g. `"NORDPEAK ASHER STRIPE
F/Q DVT GRAY"`, so a naive whitespace-split would fragment it). The remaining
numeric fields (retail, cost, ext cost, cartons, case pack, ext qty, cube,
kilograms) are right-aligned and their column widths shift row to row
(`6718.400` vs `82913.600`) — fixed-width slicing misaligns them, so those are
recovered with a plain whitespace-split on the remainder of the line instead,
verified to always yield exactly 8 tokens in a stable order across every row in
the sample before relying on it.

Each item's UPC is the line immediately below it — matched positionally (next
line after an item line), not by any label, since that's literally how the
source document encodes the association.

Header fields (`BUYER`, `SHIP TERMS`, `PO#`, `REF MASTER PO#`, `SHIP DATE`) are
extracted by locating each label and reading up to the next run of 2+ spaces (or
end of line) — handles both single-token values (`PO#: TX9K2QP`) and multi-word
ones (`BUYER: 610 JORDAN MILLER`) with one approach. One real gotcha: `REF
MASTER PO#:` contains `PO#:` as a literal substring, so the plain `PO#:` pattern
uses a negative lookbehind (`(?<!MASTER )`) to avoid matching inside it.

`VENDOR`, `SHIP TO`, and `BILL TO` are each multi-line blocks in the source
(name/code + address lines) but a single cell in the output template — joined
with `, `. `SHIP TO`/`BILL TO` are additionally a two-column layout on the page;
the split column is computed from where the `BILL TO` label actually starts on
its own header line, not hardcoded to this sample's specific spacing.

## Validation approach

For every line item: `EXT QTY = CTNS × CSPK`, `EXT COST = COST × EXT QTY`, both
computed with `Decimal` (never `float`) so the check is exact, not
approximate. `EXT COST` is compared at 3 decimal places to match the PO's own
printed precision. On the supplied sample, every line item validates cleanly —
to confirm the mismatch path actually works (not just the all-clear path), I
ran it against a deliberately corrupted copy with one EXT Cost changed and
confirmed both the console summary and the spreadsheet correctly flagged it.

Rather than inventing a new "mismatch" column (the template's columns are
fixed), a flagged row's `EXT QTY`/`EXT Cost` cells get a highlighted fill color
in the output spreadsheet, and the console output lists every flagged SKU with
its parsed vs. expected values.

## Assumptions

- The template has two columns the assessment's field list doesn't mention:
  `FILENAME` and `Total Cost`. `FILENAME` is the source `.txt` file's name.
  `Total Cost` is the PO-level grand total — the sum of the *recomputed*,
  validated EXT COST across all line items, repeated on every row the same way
  the header fields are (rather than copied from the PO's own printed
  `TOTALS:` line; on this sample the two happen to agree exactly).
- `VENDOR`/`SHIP TO`/`BILL TO` exclude `PHONE`/`FAX` lines — treated as contact
  metadata, not part of the party's identity/address.
- Only one purchase order per input file. The sample has exactly one; nothing
  here scans for multiple POs concatenated in one document.
- Money/quantity fields are stored as `Decimal` in Python and compared as
  `Decimal`; written to the `.xlsx` cell as a plain number (Excel's format has
  no arbitrary-precision decimal type, so there's no way around this at the
  storage layer — the exactness that matters is in the *validation*
  arithmetic, not the cell's on-disk representation).

## Generated output

`output/parsed_purchase_order.xlsx` is committed — 12 rows (one per SKU), 23
columns matching `input/output_template_blank.xlsx` exactly, header text and
order read from the template at runtime rather than hardcoded a second time so
they can't silently drift apart.

## What I'd improve with more time

- Cross-check the recomputed `Total Cost` against the PO's own printed
  `TOTALS:`/`Total Invoice Value` line as an extra consistency assertion,
  instead of only trusting the recomputed sum.
- Support multiple purchase orders in one input (or a directory of files),
  rather than the current one-PO-per-run assumption.
- A visible "why" next to a flagged cell (a cell comment, or a dedicated legend
  row) for anyone opening the file without color vision — the highlight alone
  isn't accessible on its own.
- Generalize the fixed-width boundary detection beyond this one vendor's
  layout — right now the boundaries are measured against this specific
  document, not derived generically from an arbitrary ruler line at runtime.

## AI usage

Built with Claude Code assisting on implementation and testing. `CLAUDE.md` is
committed as-is — the actual context file used to guide it while working in
this repository.
