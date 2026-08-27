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

## Generated output

`output/parsed_purchase_order.xlsx` is committed — 12 rows (one per SKU), 23
columns matching `input/output_template_blank.xlsx` exactly. The header text and
column order are read from the template at runtime, not hardcoded a second time,
so the output schema can't silently drift from the template.

## Requirements mapping

- **Header fields** (buyer, ship terms, PO#, ref master PO#, ship date, vendor,
  ship to, bill to) → [`src/parser.py`](src/parser.py) (`_parse_header`)
- **One row per SKU, matching `output_template_blank.xlsx` exactly** →
  [`src/main.py`](src/main.py) — columns read from the template at runtime
  (`read_template_columns`), one row appended per parsed line item, the header
  fields repeated on every row
- **Validation** — recompute `EXT QTY = CTNS × CSPK` and
  `EXT COST = COST × EXT QTY`, flag any row that disagrees with the PO →
  [`src/validator.py`](src/validator.py), with flagged cells highlighted by
  [`src/main.py`](src/main.py)
- **README** covering approach, assumptions, and what I'd change → this file

## Project structure

```
src/
  parser.py       vendor PO text  -> POHeader + list[LineItem]
  validator.py    recompute EXT QTY / EXT COST, flag mismatches
  main.py         CLI entry point: read template, build rows, write the .xlsx
tests/
  test_parser.py  parser + validator tests (pytest tests/ -v)
input/            the supplied purchase_order_sample.txt + output_template_blank.xlsx
output/           parsed_purchase_order.xlsx (committed)
```

## Parsing approach

The item table looks fixed-width, but only half of it actually is. I measured
the real column boundaries against the ruler (dashes) line under the table
header rather than guessing from eyeballing the text — the department, SKU,
vendor part #, and description fields are reliably fixed-width (needed since
description text itself contains spaces and `/`, e.g. `"NORDPEAK ASHER STRIPE
F/Q DVT GRAY"`, so a naive whitespace-split would fragment it). The remaining
numeric fields (`RETAIL`, `COST`, `EXT COST`, `CTNS`, `CSPK`, `EXT QTY`, `CUBE`,
`KILOGRAMS`) are right-aligned and their column widths shift row to row
(`6718.400` vs `82913.600`) — fixed-width slicing misaligns them, so those are
recovered with a plain whitespace-split on the remainder of the line instead.
That split yields exactly 8 tokens in a stable order on every row of the sample;
the parser checks the count on every row and raises if it is ever not 8, rather
than silently misreading a malformed line.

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
ran it against a deliberately corrupted copy with one `EXT COST` value changed
and confirmed both the console summary and the spreadsheet correctly flagged it.

Rather than inventing a new mismatch column, the affected `EXT QTY` / `EXT COST`
cells are highlighted in the generated spreadsheet, and the CLI prints a concise
diagnostic for each flagged SKU with its parsed and expected values. In a
production pipeline, I would represent validation failures explicitly in the
data model or a separate exceptions output rather than relying on presentation
formatting.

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

## What I'd improve with more time

- Cross-check the recomputed `Total Cost` against the PO's printed `TOTALS:` and
  `Total Invoice Value` as an additional document-level validation.

- Generalize column-boundary detection for additional vendor PO layouts instead
  of relying on the structure of this sample document.

- Support batch processing of multiple purchase-order files.

- Represent validation failures explicitly in a separate exceptions output or
  structured validation result rather than relying primarily on spreadsheet
  highlighting.

## AI-assisted development

Claude Code was used as a development assistant while implementing and reviewing
the parser. I verified the parsing behavior, validation calculations, generated
spreadsheet, and test results independently. The `CLAUDE.md` file used during
development is committed with the repository.
