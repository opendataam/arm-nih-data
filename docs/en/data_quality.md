# Data quality and interpretation

Run `make qc` after every build. The final snapshot passes all checks:

| check | result |
|---|---|
| NIH-linked pages / canonical workbooks | 15 / 11 |
| Initial / navigation / filter-value / parameter-value states | 15 / 16 / 902 / 60 |
| Worksheet snapshots / worksheet rows (marks) | 6,376 / 65,636 |
| Raw cells / expected from pane dimensions | 448,023 / 448,023 |
| Normalized observations / numeric values | 267,911 / 122,769 |
| Filter or parameter states without a worksheet | 0 |
| Filter or parameter states with zero marks | 0 |
| Marks whose cells or observations disagree on the pane | 0 |
| Filter combinations not accepted by the server | 0 |
| States with a worksheet outside their dashboard or without one of its worksheets | 0 |
| Stored worksheets that report another filter or parameter value than their state | 0 |
| Filter or parameter states with a worksheet identical to the default state | 0 |
| Published filter combinations and parameter values with neither a state nor a recorded reason | 0 |
| Partially selected quick filters / parameters expanded by value | 18 / 12 |
| Quick filters that show all values, expanded one value at a time / their values | 41 / 696 |
| Quick filters kept with all values selected / controls that cannot be expanded | 0 / 0 |
| States / worksheet snapshots reproduced offline from raw responses (`make replay`) | 993 / 6,376 |
| Worksheet snapshots that hold the same table as an earlier state | 3,054 |
| Derived years outside 2000–2100 | 0 |
| Observations with a year / without a year | 247,969 / 19,942 |
| Year from a field of the mark / a year filter / the worksheet title / the year parameter / a dashboard text / the page title | 108,861 / 6,075 / 74,480 / 56,436 / 1,739 / 378 |
| Worksheet snapshots whose title states another year than their marks or filter | 0 |
| Worksheet snapshots whose year parameter gives another year than the one they state | 0 |
| Armenian strings missing English or Russian | 0 / 0 |

## Completeness controls

- The catalogue lists every distinct Blogger page that the NIH section links; their number is not fixed. A new page is collected, and a page that disappears stops `make catalog` until the removal is accepted with `--accept-removed`, so a broken NIH page cannot silently shrink the dataset. Canonical workbook slugs are resolved from Tableau configuration, including a shared link.
- All visible dashboard tabs are visited, and every dashboard state contains exactly the worksheets that the workbook declares for that dashboard. All 902 filter states and 60 parameter states contain every worksheet that the selection changed; the selection reported by the server is verified for each state, and the default state is verified again after every loop.
- The build repeats these verifications on the stored collection, independently of the collector (`checks.py`). The worksheets of every state are compared with the worksheets that the workbook declares for its dashboard; the filter and parameter values that every stored worksheet reports are compared with the selection of its state; every additional state must differ from its default state; and every published filter combination, every value of a filter published with all values selected and every parameter value must have a state, a recorded skip or a recorded command. Findings are listed in `qc_collection_issue`, and an error-level finding fails the build. `meta_control` lists every quick filter and parameter with the size of its domain and its expansion.
- Every worksheet JSON file is checked for existence, SHA-256, row, pane and cell counts and row width during the build.
- Config, bootstrap, the command log, every command response and every worksheet snapshot are checksummed. `make replay` decodes the raw responses again and must reproduce all states and worksheet snapshots exactly; after a decoder change `make redecode` writes them again from the same responses, without network access. DuckDB is built in a temporary file and replaces the working database only after the error-level checks pass.
- Every raw cell expected from the pane dimensions — marks × columns of each pane — is present. No normalization step changes the raw JSON snapshot. Numbers keep the full precision published by Tableau, and Tableau's null marker is stored as `NULL`.

## Interpretation cautions

- `v_default_observation`, `v_filter_observation` and `v_parameter_observation` answer different questions. Combining them without `state_id` or `filter_json` can intentionally repeat a measure under different selections.
- A row is one mark of one Tableau pane. Join fields on `row_num`; never align different panes by position. Panes of one worksheet can repeat the same marks (dual axes, labels, layers) or split them by another dimension, so filter by `pane_index` or by field before summing.
- Do not sum value and alias columns. They are alternative representations of the same field, not independent measures.
- Do not assume that `SUM(...)` in a Tableau caption is safe to aggregate again across regions, years, treatment types or dashboard states. Published values may already be totals, rates, percentages, moving averages or differences.
- `alias_text` may contain thousands separators, symbols or formatting. `value_number` is preferred for computation where available; `alias_text` explains the published display. A number that the source publishes only as formatted text is parsed by the convention detected for its workbook (`meta_snapshot.number_format`): `27,754` and `4.94` in a decimal-point workbook, `1 560` in the decimal-comma Oncology workbook. Percent-formatted text is never parsed.
- `period_year` comes from the most specific statement that the source publishes, and `period_year_basis` names it: a year field of the mark, whose label may carry the year mark as in «2023թ», or a column that is named by a year such as «2010թ» (`mark`), the year selected by a quick filter (`filter`), the single year in the title of the worksheet in that state (`worksheet_title`), the year selected by the year parameter of the dashboard, for a worksheet that the parameter changes (`parameter`), the year of a period stated in a text of the dashboard (`dashboard_text`) or the single year in the title of the page (`source_title`). A title with a range or with several years gives no year, and no other year of a dashboard text is used: a text can name the year of publication. `NULL` for a year or a region means that the source states no unambiguous context, not that the observation is invalid.
- A year from a title, a parameter or a text is a statement of the publisher about a whole worksheet, dashboard or page, not a property of a mark. Use `period_year_basis IN ('mark', 'filter')` to keep only the years that the data carry themselves. The child nutrition and blood test dashboards (`blog-page_28`, `0-2`) state the period 01/01/2025-01/09/2025, a part of a year; their observations carry 2025. Four worksheets of the maps page (`blog-page_19`) state no year and have none. The rows of the treatment table of the Oncology workbook (`types and cures`) that total several years have none either.
- The year selector of the new Oncology/CVD workbooks is a dashboard parameter. A worksheet that the parameter changes shows the selected year, and its observations get that year (`parameter`) in every state: the parameter states carry their own value, the default and filter states the default one (2025 in the CVD workbook, 2023 in the Oncology workbook). Some worksheets show an earlier year next to the selected one. They are recognized by their values, not by their names: a worksheet that shows for every selected year the values that another worksheet of the dashboard shows one or two years earlier is dated one or two years before the selected year. The delay has to hold for every selected year that can be compared and for two different sets of values at least. A worksheet whose name marks a relative year, such as `-1`, gets no year from the parameter unless its values confirm the delay: six difference tiles of the Oncology workbook (`female -1`, `male dif -2` and the like) stay without a year. A year that the parameter does not offer is not given either: the tiles of the year before 2020 are empty. A year that a worksheet states itself — in its marks or its title — comes first, and `qc_parameter_year_conflict` lists the snapshots in which it differs from the year of the parameter; there are none. The selected value itself stays in `parameter_json` and `state_filter`; `meta_worksheet_snapshot.parameter_year` holds the year that the parameter gives to a snapshot.
- Empty initial navigation pages in the new Oncology/CVD workbooks are expected. Their analytical navigation states are non-empty.
- A quick filter that is published with all values selected is expanded one value at a time, with every other filter and parameter in its default state. Combinations of such filters are not collected: they would multiply to tens of thousands of states. Partially selected filters of one worksheet are collected in combination. Filter states use the default parameter value and parameter states use the default filter selection. `meta_control.expansion` tells the two kinds apart: `expanded_from_all` and `expanded`.
- One quick filter is published in exclude mode with nothing excluded: the disease name of worksheet `marz` in the CVD workbook (`blog-page_991`, 15 values). Naming a value of such a filter removes that value, so each value is collected by excluding all the others; the stored worksheet lists the excluded values in `filters_json`. `meta_control` shows the filter as `expanded_from_all`, like the filters that publish all values selected. An exclude filter that already excludes a part of its values would not be expanded; none is published now.
- Two filters on the same classification — the ICD-10 code and the name of the disease in the Oncology workbook, for example — produce states with identical tables. `same_as_state_id` in `meta_worksheet_snapshot` and `v_observation` names the first state of the source that holds exactly the same table of the worksheet, and the condition `same_as_state_id IS NULL` keeps every distinct table once: 3,054 of the 6,376 worksheet snapshots repeat an earlier one, 3,019 of them in the Oncology workbook. The same table does not prove the same selection — two diseases without cases show the same empty table — so select the states of one filter through `v_state_filter` before adding values up.
- Translation coverage is complete, but machine translation is not human clinical review. Inspect `translation.method` and `reviewed`, and use `overrides.csv` for terminology corrections.
- Worksheet titles and dashboard texts keep the published text (`title_text`, `dashboard_texts_json`); their English and Russian versions are model translations. Two bilingual titles contradict themselves, and the translation takes the part that the marks support: the mental disorders title (`blog-page_75`) says 2010-2024 in Armenian and 2010-2025 in English, and the marks cover 2010–2025; the title of circulatory diseases by year (`blog-page`) says «բ․ա․» (absolute value) in Armenian and "r. v." in English, and the series that it names hold counts of cases.
- The source contains public aggregate health statistics, not individual patient records. Small-cell or suppression conventions, where present, remain those of the publisher.

## Known source conventions

Annual series generally run 2010–2025; the new Oncology/CVD analyses run 2020–2025. Regional resources, obstetrics, maps and child nutrition are cross-sections with non-calendar dimensions: their marks carry no year. Their year comes from a worksheet title, a dashboard text or the page title where the publisher states one; the repository does not invent a year where none is stated. Four maps of `blog-page_19` state no year, and the three-year averages of maternal mortality (`blog-page_12`) are labelled by a range such as 2003-2005; both stay without a year.

Tableau workbooks may be republished. `meta_workbook.last_published_at`, collection timestamps and SHA-256 manifests identify the exact snapshot used here.
