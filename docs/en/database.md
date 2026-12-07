# Database design

The database is `data/arm_nih_data.duckdb`. Its design separates source lineage, logical worksheets, lossless cells and analytical observations. The 451 fields differ substantially between workbooks, so a single wide fact table would discard meaning; the analytical layer uses a long format instead.

## Metadata and provenance

| table | purpose |
|---|---|
| `meta_language` | Armenian, English and Russian language codes |
| `meta_workbook` | Canonical Tableau repository slug, workbook title, publication timestamp and size |
| `meta_source` | The NIH-linked pages, trilingual titles, the year that the title states, URLs and page checksums |
| `meta_snapshot` | Collection timestamp, config/bootstrap/command-log paths and checksums, state, worksheet, cell and command counts, and the number convention of text-formatted values |
| `meta_state` | Initial, navigation, filter-value or parameter-value state, parent state, dashboard title, `selection_json`, the texts of the dashboard as published with their English and Russian translations, and the year of the period that they state |
| `state_filter` | One row per selected filter value of a `filter_value` state or per parameter value of a `parameter_value` state, as published and with its translation key |
| `meta_control` | One row per quick filter of a worksheet and per parameter of a dashboard in its default state: size of the domain, default selection, whether it was expanded into states and how many values were collected |
| `meta_worksheet` | Logical worksheet within a canonical workbook |
| `meta_worksheet_snapshot` | Worksheet in one state, with its title as published and translated, the year that the title states and the year that the year parameter gives, columns, row, pane and cell counts, filters, parameter context, JSON path, SHA-256 and the first state that holds the same table |

`source_id + state_id` identifies a state. `worksheet_index` identifies a worksheet within the dashboard of that state: it is the position of the worksheet among the dashboard's worksheets ordered by name and stays the same in every state of the dashboard. In `raw_tableau_cell`, `row_num` and `col_num` are zero-based positions in the worksheet JSON snapshot.

A worksheet snapshot is a mark table. Tableau renders a worksheet as one or more panes, each with its own marks and its own subset of the columns; a row is one mark, `pane_index` names its pane, and a column that the pane does not have is not a cell. Values are aligned only inside a mark, never across panes. A filter or parameter state holds every worksheet that the selection re-rendered with different data, and `meta_worksheet_snapshot.parameters_json` records the parameter values that a worksheet depends on.

## Dimensions

`dim_field` identifies a field of a workbook by its raw Tableau caption and `full_field_name`, with the declared role (dimension or measure), data type and trilingual label. Fields that share a caption but differ in data source or aggregation — a sum and its percent-of-total, for example — stay separate. `observation.field_key` is the caption, extended with the full field name when two fields of one worksheet share a caption.

`dim_region` contains Armenia, Yerevan and the 10 provinces, with English/Russian names and ISO 3166-2:AM codes. Exact source spelling variants such as `Երևան`/`Երեւան` are mapped to the same `region_id`; raw labels are not changed.

## Lossless and analytical layers

`raw_tableau_cell` stores every cell of every worksheet JSON: source/state/worksheet coordinates, `pane_index`, `field_id`, `representation` (`value` or `alias`), text, number, boolean and null flag. The raw Tableau bootstrap and the ordered command responses remain under `data/raw/tableau/`; `make replay` reproduces the worksheet JSON from them.

`observation` combines a `value` and its formatted `alias` into one long-format record per mark (`row_num`) and `field_key`:

- `value_number`, `value_text`, `value_bool` retain the effective value;
- `alias_text` retains the formatted display value;
- `text_raw` is the source text selected for display;
- `label_hy` is the Armenian-containing label used for translation;
- `period_year` and `region_id` provide conservative analytical context; `period_year_basis` names the statement that gives the year.

A numeric Tableau value remains numeric. A number published only as formatted text is parsed strictly and by the convention of its source: workbooks differ, so the convention is detected from the strings of the source that can be read in one way only and is recorded in `meta_snapshot.number_format`. `dot` reads `27,754` as 27754 and `4.94` as 4.94; `comma` reads `1 560` as 1560 and `28,82` as 28.82; in a `mixed` source only plain integers are parsed. Percent-formatted strings, age ranges, dates with separators and other mixed strings are not converted. No scaling or unit conversion is applied.

A year is taken from the most specific statement that the source publishes, in this order: a year field of the mark or a field named by a year (a single unambiguous year in a row is propagated to its other fields), the year selected by a quick filter, the single year in the title of the worksheet in that state, the year selected by the year parameter of the dashboard for a worksheet that the parameter changes, the year of a period stated in a text of the dashboard, the single year in the title of the page. `period_year_basis` records which one was used: `mark`, `filter`, `worksheet_title`, `parameter`, `dashboard_text` or `source_title`. A title with a range or several years gives no year. A single recognized region is propagated like a year of the mark; if several regions occur in one row, no row-level region is inferred. Filter combinations remain available even when a row has no region label. A year selected through a dashboard parameter dates only the worksheets that the parameter changes. A worksheet that repeats the values of another worksheet of the dashboard one or two years late shows an earlier year and is dated accordingly; `meta_worksheet_snapshot.parameter_year` holds the result, and [data quality](data_quality.md) describes the rule.

## Analytical views

| view | use |
|---|---|
| `v_observation` | Complete analytical layer with source/workbook/dashboard/worksheet/field labels, the worksheet title and its translations, the first state with the same table, English/Russian translations, pane, year and its basis, region, filter JSON, parameter JSON and source URLs |
| `v_default_observation` | Only `initial` and `navigation` states; appropriate for reproducing published default dashboards |
| `v_filter_observation` | Only additional `filter_value` states: combinations of partially selected filters and single values of filters published with all values selected; use `filter_json` or `v_state_filter` to tell them apart |
| `v_parameter_observation` | Only additional `parameter_value` states; `parameter_json` gives the selected value |
| `v_state_filter` | Filter and parameter values with translated column and value labels |
| `v_source_inventory` | Counts and year ranges for each source page |
| `v_workbook_inventory` | Counts for each canonical workbook |

Example:

```sql
SELECT period_year, region_en, field_label_en, label_en, value_number, alias_text
FROM v_observation
WHERE source_id = 'blog-page_21'
  AND period_year = 2025
  AND value_number IS NOT NULL
LIMIT 50;
```

## Translations and quality

`translation` is the persistent Armenian–English–Russian memory. `manual_override` is a terminology correction from `overrides.csv`, `source_alias_en` is an official Tableau alias, `model_translation` is an offline machine translation retained in `model_translations.csv`, and `google_en`/`google_ru` would indicate a completed Google endpoint translation. `reviewed` is read from the translation files and is `true` only for an entry that a person has checked; no entry has been checked yet.

`qc_missing_translation` is empty in the final build, and so is `qc_collection_issue`, which lists the findings of the semantic checks of the stored collection. `qc_summary` checks source coverage, exact raw-cell counts, pane alignment, worksheet composition, applied selections, the effect and coverage of filter and parameter values, skipped combinations, year domain, the evidence of the years, repeated tables, translation coverage and observation counts. `qc_title_year_conflict` lists the worksheet snapshots whose title states another year than their marks or filter, and `qc_parameter_year_conflict` those whose year parameter gives another year than the one they state; both are empty in the final build. The full object/column reference is in [the data dictionary](../data_dictionary.md).
