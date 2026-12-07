# Data quality and interpretation

Run `make qc` after every build. The final snapshot passes all checks:

| check | result |
|---|---|
| NIH-linked pages / canonical workbooks | 15 / 11 |
| Initial / navigation / filter-value / parameter-value states | 15 / 16 / 887 / 60 |
| Worksheet snapshots / worksheet rows (marks) | 6,331 / 65,036 |
| Raw cells / expected from pane dimensions | 444,032 / 444,032 |
| Normalized observations / numeric values | 265,493 / 121,234 |
| Filter or parameter states without a worksheet | 0 |
| Filter or parameter states with zero marks | 0 |
| Marks whose cells or observations disagree on the pane | 0 |
| Filter combinations not accepted by the server | 0 |
| States with a worksheet outside their dashboard or without one of its worksheets | 0 |
| Stored worksheets that report another filter or parameter value than their state | 0 |
| Filter or parameter states with a worksheet identical to the default state | 0 |
| Published filter combinations and parameter values with neither a state nor a recorded reason | 0 |
| Partially selected quick filters / parameters expanded by value | 18 / 12 |
| Quick filters published with all values selected, expanded one value at a time / their values | 40 / 681 |
| Quick filters kept with all values selected (exclude mode, not expanded) | 1 |
| States / worksheet snapshots reproduced offline from raw responses (`make replay`) | 978 / 6,331 |
| Derived years outside 2000–2100 | 0 |
| Armenian strings missing English or Russian | 0 / 0 |

## Completeness controls

- The catalogue lists every distinct Blogger page that the NIH section links; their number is not fixed. A new page is collected, and a page that disappears stops `make catalog` until the removal is accepted with `--accept-removed`, so a broken NIH page cannot silently shrink the dataset. Canonical workbook slugs are resolved from Tableau configuration, including a shared link.
- All visible dashboard tabs are visited, and every dashboard state contains exactly the worksheets that the workbook declares for that dashboard. All 887 filter states and 60 parameter states contain every worksheet that the selection changed; the selection reported by the server is verified for each state, and the default state is verified again after every loop.
- The build repeats these verifications on the stored collection, independently of the collector (`checks.py`). The worksheets of every state are compared with the worksheets that the workbook declares for its dashboard; the filter and parameter values that every stored worksheet reports are compared with the selection of its state; every additional state must differ from its default state; and every published filter combination, every value of a filter published with all values selected and every parameter value must have a state, a recorded skip or a recorded command. Findings are listed in `qc_collection_issue`, and an error-level finding fails the build. `meta_control` lists every quick filter and parameter with the size of its domain and its expansion.
- Every worksheet JSON file is checked for existence, SHA-256, row, pane and cell counts and row width during the build.
- Config, bootstrap, the command log, every command response and every worksheet snapshot are checksummed. `make replay` decodes the raw responses again and must reproduce all states and worksheet snapshots exactly. DuckDB is built in a temporary file and replaces the working database only after the error-level checks pass.
- Every raw cell expected from the pane dimensions — marks × columns of each pane — is present. No normalization step changes the raw JSON snapshot. Numbers keep the full precision published by Tableau, and Tableau's null marker is stored as `NULL`.

## Interpretation cautions

- `v_default_observation`, `v_filter_observation` and `v_parameter_observation` answer different questions. Combining them without `state_id` or `filter_json` can intentionally repeat a measure under different selections.
- A row is one mark of one Tableau pane. Join fields on `row_num`; never align different panes by position. Panes of one worksheet can repeat the same marks (dual axes, labels, layers) or split them by another dimension, so filter by `pane_index` or by field before summing.
- Do not sum value and alias columns. They are alternative representations of the same field, not independent measures.
- Do not assume that `SUM(...)` in a Tableau caption is safe to aggregate again across regions, years, treatment types or dashboard states. Published values may already be totals, rates, percentages, moving averages or differences.
- `alias_text` may contain thousands separators, symbols or formatting. `value_number` is preferred for computation where available; `alias_text` explains the published display. A number that the source publishes only as formatted text is parsed by the convention detected for its workbook (`meta_snapshot.number_format`): `27,754` and `4.94` in a decimal-point workbook, `1 560` in the decimal-comma Oncology workbook. Percent-formatted text is never parsed.
- Year and region propagation is deliberately conservative. `NULL` means that the source row/filter did not provide unambiguous context, not that the observation is invalid.
- The year selector of the new Oncology/CVD workbooks is a dashboard parameter. Its value is in `parameter_json` and `state_filter`, not in `period_year`: worksheets with a `-1` or `-2` suffix show the preceding years relative to the selected one.
- Empty initial navigation pages in the new Oncology/CVD workbooks are expected. Their analytical navigation states are non-empty.
- A quick filter that is published with all values selected is expanded one value at a time, with every other filter and parameter in its default state. Combinations of such filters are not collected: they would multiply to tens of thousands of states. Partially selected filters of one worksheet are collected in combination. Filter states use the default parameter value and parameter states use the default filter selection. `meta_control.expansion` tells the two kinds apart: `expanded_from_all` and `expanded`.
- One quick filter is published in exclude mode with nothing excluded: the disease name of worksheet `marz` in the CVD workbook (`blog-page_991`, 15 values). Selecting a value of such a filter removes that value instead of isolating it, so the filter is kept in its default state and `meta_control` lists it with `expansion = 'all_selected'`. The ICD-10 code filter of the same worksheet is expanded.
- Two filters on the same classification — the ICD-10 code and the name of the disease in the Oncology workbook, for example — can produce states with identical data. Select the states of one filter through `v_state_filter` before adding values up.
- Translation coverage is complete, but machine translation is not human clinical review. Inspect `translation.method` and `reviewed`, and use `overrides.csv` for terminology corrections.
- The source contains public aggregate health statistics, not individual patient records. Small-cell or suppression conventions, where present, remain those of the publisher.

## Known source conventions

Annual series generally run 2010–2025; the new Oncology/CVD analyses run 2020–2025. Regional resources, obstetrics, maps and child nutrition include cross-sectional or non-calendar dimensions. The repository does not invent a year for these records.

Tableau workbooks may be republished. `meta_workbook.last_published_at`, collection timestamps and SHA-256 manifests identify the exact snapshot used here.
