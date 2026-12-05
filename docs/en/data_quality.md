# Data quality and interpretation

Run `make qc` after every build. The final snapshot passes all checks:

| check | result |
|---|---|
| NIH-linked pages / canonical workbooks | 15 / 11 |
| Initial / navigation / filter-value states | 15 / 16 / 206 |
| Worksheet snapshots / worksheet rows | 389 / 8,224 |
| Raw cells / expected from snapshot dimensions | 68,292 / 68,292 |
| Normalized observations / numeric values | 41,751 / 20,501 |
| Filter states missing their target worksheet | 0 |
| Filter states with zero observations | 1 (`Bnakan ach`, absolute value; raw response retained) |
| Derived years outside 2000–2100 | 0 |
| Armenian strings missing English or Russian | 0 / 0 |

## Completeness controls

- The catalogue requires exactly 15 distinct NIH-linked Blogger pages. Canonical workbook slugs are resolved from Tableau configuration, including a shared link.
- All visible dashboard tabs are visited. All 206 additional filter states contain their target worksheet.
- Every worksheet JSON file is checked for existence, SHA-256, row count and row width during the build.
- Config/bootstrap files and worksheet snapshots are checksummed. DuckDB is built in a temporary file and replaces the working database only after the error-level checks pass.
- Every raw cell expected from `row_count × column_count` is present. No normalization step changes the raw JSON snapshot.

## Interpretation cautions

- `v_default_observation` and `v_filter_observation` answer different questions. Combining them without `state_id` or `filter_json` can intentionally repeat a measure under different filter selections.
- Do not sum value and alias columns. They are alternative representations of the same field, not independent measures.
- Do not assume that `SUM(...)` in a Tableau caption is safe to aggregate again across regions, years, treatment types or dashboard states. Published values may already be totals, rates, percentages, moving averages or differences.
- `alias_text` may contain thousands separators, symbols or formatting. `value_number` is preferred for computation where available; `alias_text` explains the published display.
- Year and region propagation is deliberately conservative. `NULL` means that the source row/filter did not provide unambiguous context, not that the observation is invalid.
- Empty initial navigation pages in the new Oncology/CVD workbooks are expected. Their analytical navigation states are non-empty. One additional filter state, `blog-page_12/filter_initial_01_000`, returns zero rows for the absolute-value selection of `Bnakan ach`; absolute counts are present on the companion `Bnakan ach (2)` worksheet. The zero-row command response is preserved rather than treated as a fabricated observation.
- Translation coverage is complete, but machine translation is not human clinical review. Inspect `translation.method` and `reviewed`, and use `overrides.csv` for terminology corrections.
- The source contains public aggregate health statistics, not individual patient records. Small-cell or suppression conventions, where present, remain those of the publisher.

## Known source conventions

Annual series generally run 2010–2025; the new Oncology/CVD analyses run 2020–2025. Regional resources, obstetrics, maps and child nutrition include cross-sectional or non-calendar dimensions. The repository does not invent a year for these records.

Tableau workbooks may be republished. `meta_workbook.last_published_at`, collection timestamps and SHA-256 manifests identify the exact snapshot used here.
