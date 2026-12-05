# Database design

The database is `data/arm_nih_data.duckdb`. Its design separates source lineage, logical worksheets, lossless cells and analytical observations. The 429 fields differ substantially between workbooks, so a single wide fact table would discard meaning; the analytical layer uses a long format instead.

## Metadata and provenance

| table | purpose |
|---|---|
| `meta_language` | Armenian, English and Russian language codes |
| `meta_workbook` | Canonical Tableau repository slug, workbook title, publication timestamp and size |
| `meta_source` | The 15 NIH-linked pages, trilingual titles, URLs and page checksums |
| `meta_snapshot` | Collection timestamp and config/bootstrap paths and checksums |
| `meta_state` | Initial, navigation or filter-value state, parent state, dashboard title and `selection_json` |
| `state_filter` | One row per selected filter value in a `filter_value` state |
| `meta_worksheet` | Logical worksheet within a canonical workbook |
| `meta_worksheet_snapshot` | Worksheet in one state, with columns, row counts, filters, JSON path and SHA-256 |

`source_id + state_id` identifies a state. `worksheet_index` identifies a worksheet within that state. In `raw_tableau_cell`, `row_num` and `col_num` are zero-based positions in the normalized JSON snapshot.

## Dimensions

`dim_field` maps a workbook and `field_key` to its raw Tableau caption and trilingual label. A `field_key` retains duplicate-field disambiguation, including Tableau's internal field name when necessary. `full_field_name` preserves that identifier separately from the human caption.

`dim_region` contains Armenia, Yerevan and the 10 provinces, with English/Russian names and ISO 3166-2:AM codes. Exact source spelling variants such as `Երևան`/`Երեւան` are mapped to the same `region_id`; raw labels are not changed.

## Lossless and analytical layers

`raw_tableau_cell` stores every cell in every normalized worksheet JSON: source/state/worksheet coordinates, `field_id`, `representation` (`value` or `alias`), text, number, boolean and null flag. The raw Tableau bootstrap and command responses remain under `data/raw/tableau/`.

`observation` combines a `value` and its formatted `alias` into one long-format record per source row and `field_key`:

- `value_number`, `value_text`, `value_bool` retain the effective value;
- `alias_text` retains the formatted display value;
- `text_raw` is the source text selected for display;
- `label_hy` is the Armenian-containing label used for translation;
- `period_year` and `region_id` provide conservative analytical context.

A numeric Tableau value remains numeric. A string is converted to `value_number` only if the entire string matches an optional sign, digits with optional comma grouping, and an optional decimal part. Percent-formatted strings, age ranges, dates with separators and other mixed strings are not converted. No scaling or unit conversion is applied.

A year is recognized only in an explicit year field or filter. A single unambiguous year in a row is propagated to its other fields. A single recognized region is propagated the same way; if several regions occur in one row, no row-level region is inferred. Filter combinations remain available even when a row has no region label.

## Analytical views

| view | use |
|---|---|
| `v_observation` | Complete analytical layer with source/workbook/dashboard/worksheet/field labels, English/Russian translations, year, region, filter JSON and source URLs |
| `v_default_observation` | Only `initial` and `navigation` states; appropriate for reproducing published default dashboards |
| `v_filter_observation` | Only additional `filter_value` states; use `filter_json` or `v_state_filter` to distinguish combinations |
| `v_state_filter` | Filter values with translated column and value labels |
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

`translation` is the persistent Armenian–English–Russian memory. `manual_override` is curated terminology, `source_alias_en` is an official Tableau alias, `model_translation` is an offline machine translation retained in `model_translations.csv`, and `google_en`/`google_ru` would indicate a completed Google endpoint translation. `reviewed=false` is retained for machine translations.

`qc_missing_translation` is empty in the final build. `qc_summary` checks source/workbook cardinality, exact raw-cell counts, filter targets, year domain, translation coverage and observation counts. The full object/column reference is in [the data dictionary](../data_dictionary.md).
