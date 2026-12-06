# Data quality and interpretation

Run `make qc` after every build. The final snapshot passes all checks:

| check | result |
|---|---|
| NIH-linked pages / canonical workbooks | 15 / 11 |
| Initial / navigation / filter-value / parameter-value states | 15 / 16 / 206 / 60 |
| Worksheet snapshots / worksheet rows (marks) | 832 / 24,958 |
| Raw cells / expected from pane dimensions | 167,414 / 167,414 |
| Normalized observations / numeric values | 103,966 / 45,726 |
| Filter or parameter states without a worksheet | 0 |
| Filter or parameter states with zero marks | 0 |
| Marks whose cells or observations disagree on the pane | 0 |
| Filter combinations not accepted by the server | 0 |
| States / worksheet snapshots reproduced offline from raw responses (`make replay`) | 297 / 832 |
| Derived years outside 2000–2100 | 0 |
| Armenian strings missing English or Russian | 0 / 0 |

## Completeness controls

- The catalogue requires exactly 15 distinct NIH-linked Blogger pages. Canonical workbook slugs are resolved from Tableau configuration, including a shared link.
- All visible dashboard tabs are visited, and every dashboard state contains exactly the worksheets that the workbook declares for that dashboard. All 206 filter states and 60 parameter states contain every worksheet that the selection changed; the selection reported by the server is verified for each state, and the default state is verified again after every loop.
- Every worksheet JSON file is checked for existence, SHA-256, row, pane and cell counts and row width during the build.
- Config, bootstrap, the command log, every command response and every worksheet snapshot are checksummed. `make replay` decodes the raw responses again and must reproduce all states and worksheet snapshots exactly. DuckDB is built in a temporary file and replaces the working database only after the error-level checks pass.
- Every raw cell expected from the pane dimensions — marks × columns of each pane — is present. No normalization step changes the raw JSON snapshot. Numbers keep the full precision published by Tableau, and Tableau's null marker is stored as `NULL`.

## Interpretation cautions

- `v_default_observation`, `v_filter_observation` and `v_parameter_observation` answer different questions. Combining them without `state_id` or `filter_json` can intentionally repeat a measure under different selections.
- A row is one mark of one Tableau pane. Join fields on `row_num`; never align different panes by position. Panes of one worksheet can repeat the same marks (dual axes, labels, layers) or split them by another dimension, so filter by `pane_index` or by field before summing.
- Do not sum value and alias columns. They are alternative representations of the same field, not independent measures.
- Do not assume that `SUM(...)` in a Tableau caption is safe to aggregate again across regions, years, treatment types or dashboard states. Published values may already be totals, rates, percentages, moving averages or differences.
- `alias_text` may contain thousands separators, symbols or formatting. `value_number` is preferred for computation where available; `alias_text` explains the published display.
- Year and region propagation is deliberately conservative. `NULL` means that the source row/filter did not provide unambiguous context, not that the observation is invalid.
- The year selector of the new Oncology/CVD workbooks is a dashboard parameter. Its value is in `parameter_json` and `state_filter`, not in `period_year`: worksheets with a `-1` or `-2` suffix show the preceding years relative to the selected one.
- Empty initial navigation pages in the new Oncology/CVD workbooks are expected. Their analytical navigation states are non-empty.
- Quick filters whose published selection is "all" are kept in that state and are not expanded value by value. Filter states use the default parameter value and parameter states use the default filter selection.
- Translation coverage is complete, but machine translation is not human clinical review. Inspect `translation.method` and `reviewed`, and use `overrides.csv` for terminology corrections.
- The source contains public aggregate health statistics, not individual patient records. Small-cell or suppression conventions, where present, remain those of the publisher.

## Known source conventions

Annual series generally run 2010–2025; the new Oncology/CVD analyses run 2020–2025. Regional resources, obstetrics, maps and child nutrition include cross-sectional or non-calendar dimensions. The repository does not invent a year for these records.

Tableau workbooks may be republished. `meta_workbook.last_published_at`, collection timestamps and SHA-256 manifests identify the exact snapshot used here.
