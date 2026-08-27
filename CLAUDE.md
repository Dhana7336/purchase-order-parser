# python-po-parser — Engineering Context

Parses `input/purchase_order_sample.txt` into `output/parsed_purchase_order.xlsx`,
matching `input/output_template_blank.xlsx`'s columns exactly. See `README.md` for
approach/assumptions. This file is implementation gotchas only.

## Parsing (`src/parser.py`)

- Item line text fields are fixed-width, but the boundaries come from where the
  **next** field's ruler dashes start — not the ruler's own dash-run width, which
  only underlines the header label and is narrower than real data (e.g. `SKU/UPC`
  is 7 chars, a real SKU is 8). Current boundaries: `DPT[0:4)` `SKU[4:18)`
  `VENDOR_PART[18:32)` `DESCRIPTION[32:70)`.
- Everything after `DESCRIPTION` (`RETAIL COST EXT_COST CTNS CSPK EXT_QTY CUBE
  KILOGRAMS`) is **whitespace-split, not fixed-width** — these are right-aligned
  and shift width row to row (`6718.400` vs `82913.600`), so fixed slicing
  misaligns them. Always exactly 8 tokens; verified against every row in the
  sample before relying on it.
- UPC is simply the line immediately after each item line — not part of the item
  line itself.
- `PO#:` regex needs `(?<!MASTER )` — `REF MASTER PO#:` contains `PO#:` as a
  literal substring and will false-match otherwise.
- `VENDOR`/`SHIP TO`/`BILL TO` are multi-line blocks in the source, one cell in
  the template — joined with `, `, `PHONE`/`FAX` lines excluded (assumption, see
  README).
- `SHIP TO`/`BILL TO` is a two-column layout; the split column is computed from
  where `BILL TO` starts in its own header line, not hardcoded — don't hardcode
  it, the sample happens to split at column 43 but that's incidental.

## Validation (`src/validator.py`)

- `Decimal` only, never `float`, for cost/qty math — money and exact counts.
- `EXT COST` is compared at 3 decimal places (`quantize(Decimal("0.001"))`) to
  match the PO's own printed precision, not left as an unrounded product.

## Output (`src/main.py`)

- Template column order/names are read from `input/output_template_blank.xlsx`
  at runtime, once — never hardcode the column list a second time; a
  `build_row_values` dict keyed by exact template header text is looked up per
  column, and a missing key raises immediately rather than writing a blank.
- Mismatches are flagged by **cell fill color** on `EXT QTY`/`EXT Cost`, not a
  new column — the template schema must stay exactly as given.
- `Total Cost` = sum of the *recomputed* (validated) `EXT Cost` values, repeated
  on every row like the header fields — not copied from the PO's own printed
  `TOTALS:` line (they happen to agree on the sample; recomputed is still the
  authoritative source, consistent with the validation step's own logic).
- `FILENAME` = the source `.txt` file's basename.

## Commands

```bash
pip install -r requirements.txt
python -m src.main                 # input/purchase_order_sample.txt -> output/parsed_purchase_order.xlsx
python -m src.main in.txt out.xlsx # optional explicit paths
pytest tests/ -v
```

## Don't add

Database, API/web layer, Docker, a generic multi-format document parser. This
handles the one supplied PO layout — not arbitrary vendor formats.
