# Data dictionary

Generated from DuckDB catalog comments by `make docs`; do not edit manually. Localized schema overviews are in [Armenian](hy/database.md) and [Russian](ru/database.md).

## Metadata and provenance

### `meta_language` (table, 3 rows)

Languages of the consolidated database.

| column | type | description |
|---|---|---|
| `lang` | VARCHAR |  |
| `name_en` | VARCHAR |  |
| `name_native` | VARCHAR |  |

### `meta_snapshot` (table, 15 rows)

Collection metadata and checksums for the raw Tableau bootstrap snapshot of each source.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `fetched_at` | TIMESTAMP WITH TIME ZONE |  |
| `config_path` | VARCHAR |  |
| `config_sha256` | VARCHAR |  |
| `bootstrap_path` | VARCHAR |  |
| `bootstrap_sha256` | VARCHAR |  |
| `response_headers_json` | VARCHAR |  |
| `state_count` | INTEGER |  |
| `worksheet_count` | INTEGER |  |
| `row_count` | INTEGER |  |

### `meta_source` (table, 15 rows)

The 15 Blogger pages linked from the NIH Health Analytics Center section, with trilingual titles and source checksums.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `workbook_id` | VARCHAR |  |
| `blog_page_id` | VARCHAR |  |
| `title_hy` | VARCHAR |  |
| `title_en` | VARCHAR |  |
| `title_ru` | VARCHAR |  |
| `nih_link_title` | VARCHAR |  |
| `blog_url` | VARCHAR |  |
| `canonical_url` | VARCHAR |  |
| `tableau_url` | VARCHAR |  |
| `blog_updated` | VARCHAR |  |
| `local_page_path` | VARCHAR |  |
| `page_sha256` | VARCHAR |  |
| `fetched_at` | TIMESTAMP WITH TIME ZONE |  |

### `meta_state` (table, 237 rows)

Initial, navigated and individual filter-value states. selection_json records the exact filter combination; no state is silently treated as another.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `workbook_id` | VARCHAR |  |
| `parent_state_id` | VARCHAR |  |
| `extraction_method` | VARCHAR | initial \| navigation \| filter_value. |
| `dashboard_hy` | VARCHAR |  |
| `dashboard_en` | VARCHAR |  |
| `dashboard_ru` | VARCHAR |  |
| `target_worksheet_name` | VARCHAR |  |
| `selection_json` | VARCHAR |  |
| `worksheet_count` | INTEGER |  |
| `row_count` | INTEGER |  |
| `state_year` | INTEGER |  |

### `meta_workbook` (table, 11 rows)

Canonical Tableau Public workbooks. workbook_id is the repository slug, including the slug resolved from shared links.

| column | type | description |
|---|---|---|
| `workbook_id` | VARCHAR |  |
| `tableau_name` | VARCHAR |  |
| `last_published_at` | VARCHAR |  |
| `content_version` | INTEGER |  |
| `twbx_size_bytes` | BIGINT |  |

### `meta_worksheet` (table, 167 rows)

Logical worksheets within a canonical Tableau workbook.

| column | type | description |
|---|---|---|
| `worksheet_id` | VARCHAR |  |
| `workbook_id` | VARCHAR |  |
| `worksheet_name` | VARCHAR |  |
| `name_hy` | VARCHAR |  |
| `name_en` | VARCHAR |  |
| `name_ru` | VARCHAR |  |

### `meta_worksheet_snapshot` (table, 389 rows)

A worksheet in one dashboard state, with its normalized JSON snapshot, schema, checksum and filter definitions.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `worksheet_index` | INTEGER |  |
| `worksheet_id` | VARCHAR |  |
| `row_count` | INTEGER |  |
| `column_count` | INTEGER |  |
| `columns_json` | VARCHAR |  |
| `local_path` | VARCHAR |  |
| `sha256` | VARCHAR |  |
| `filters_json` | VARCHAR |  |

## Dimensions

### `dim_field` (table, 429 rows)

Tableau value/alias field pairs. field_key retains duplicate-field disambiguation; captions are translated without discarding the raw identifier.

| column | type | description |
|---|---|---|
| `field_id` | VARCHAR |  |
| `workbook_id` | VARCHAR |  |
| `field_key` | VARCHAR |  |
| `field_caption` | VARCHAR |  |
| `full_field_name` | VARCHAR |  |
| `label_hy` | VARCHAR |  |
| `label_en` | VARCHAR |  |
| `label_ru` | VARCHAR |  |

### `dim_region` (table, 12 rows)

Armenia and its 10 provinces plus Yerevan, with ISO 3166-2:AM codes where applicable.

| column | type | description |
|---|---|---|
| `region_id` | VARCHAR |  |
| `region_code` | VARCHAR |  |
| `name_hy` | VARCHAR |  |
| `name_en` | VARCHAR |  |
| `name_ru` | VARCHAR |  |

## Lossless source cells

### `raw_tableau_cell` (table, 68,292 rows)

Lossless typed dump of every normalized Tableau worksheet cell. row_num and col_num are zero-based; raw JSON and source checksums remain available.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `worksheet_index` | INTEGER |  |
| `row_num` | INTEGER |  |
| `col_num` | INTEGER |  |
| `field_id` | VARCHAR |  |
| `representation` | VARCHAR |  |
| `value_text` | VARCHAR |  |
| `value_number` | DOUBLE |  |
| `value_bool` | BOOLEAN |  |
| `is_null` | BOOLEAN |  |

## Normalized observations

### `observation` (table, 41,751 rows)

Long-format field observations with Tableau value and formatted alias combined. Values and aggregations are not rescaled or recalculated.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `worksheet_index` | INTEGER |  |
| `row_num` | INTEGER |  |
| `field_key` | VARCHAR |  |
| `field_id` | VARCHAR |  |
| `period_year` | INTEGER | Year detected in a year field or inherited from the filter state; NULL when no explicit year is published. |
| `region_id` | VARCHAR | Canonical region for exact recognized region labels; NULL for every other value. |
| `value_kind` | VARCHAR |  |
| `value_text` | VARCHAR |  |
| `value_number` | DOUBLE | Numeric Tableau value or a strictly parsed numeric string with optional comma grouping. Percent-formatted strings and ranges are not parsed; no scaling is applied. |
| `value_bool` | BOOLEAN |  |
| `alias_text` | VARCHAR |  |
| `text_raw` | VARCHAR |  |
| `label_hy` | VARCHAR | Armenian-containing source label selected from value/alias for translation; NULL for numeric or non-Armenian values. |

## Filter states

### `state_filter` (table, 359 rows)

One selected value per filter for a filter_value state. The raw value is preserved before translation.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `filter_seq` | INTEGER |  |
| `column_hy` | VARCHAR |  |
| `global_field_name` | VARCHAR |  |
| `value_hy` | VARCHAR |  |

## Translations

### `translation` (table, 615 rows)

Persistent Armenian-English-Russian translation memory. Machine translations are marked and are not represented as human-reviewed.

| column | type | description |
|---|---|---|
| `text_id` | VARCHAR |  |
| `hy` | VARCHAR |  |
| `en` | VARCHAR |  |
| `ru` | VARCHAR |  |
| `method` | VARCHAR |  |
| `reviewed` | BOOLEAN |  |

## Data quality

### `qc_missing_translation` (table, 0 rows)

Armenian strings still lacking an English or Russian translation in the current build.

| column | type | description |
|---|---|---|
| `hy` | VARCHAR |  |
| `missing_en` | BOOLEAN |  |
| `missing_ru` | BOOLEAN |  |

### `qc_summary` (view, 10 rows)

Source cardinality, lossless-cell, filter-target, translation and observation checks.

| column | type | description |
|---|---|---|
| `check_name` | VARCHAR |  |
| `status` | VARCHAR |  |
| `details` | VARCHAR |  |

## Views

### `v_default_observation` (view, 23,629 rows)

Only the initially published and directly navigated dashboard states, excluding additional filter-value expansions.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `extraction_method` | VARCHAR |  |
| `filter_json` | VARCHAR |  |
| `workbook_id` | VARCHAR |  |
| `workbook_name` | VARCHAR |  |
| `source_title_hy` | VARCHAR |  |
| `source_title_en` | VARCHAR |  |
| `source_title_ru` | VARCHAR |  |
| `dashboard_hy` | VARCHAR |  |
| `dashboard_en` | VARCHAR |  |
| `dashboard_ru` | VARCHAR |  |
| `worksheet_index` | INTEGER |  |
| `worksheet_id` | VARCHAR |  |
| `worksheet_name` | VARCHAR |  |
| `row_num` | INTEGER |  |
| `field_key` | VARCHAR |  |
| `field_caption` | VARCHAR |  |
| `field_label_hy` | VARCHAR |  |
| `field_label_en` | VARCHAR |  |
| `field_label_ru` | VARCHAR |  |
| `period_year` | INTEGER |  |
| `region_id` | VARCHAR |  |
| `region_hy` | VARCHAR |  |
| `region_en` | VARCHAR |  |
| `region_ru` | VARCHAR |  |
| `value_kind` | VARCHAR |  |
| `value_number` | DOUBLE |  |
| `value_text` | VARCHAR |  |
| `value_bool` | BOOLEAN |  |
| `alias_text` | VARCHAR |  |
| `text_raw` | VARCHAR |  |
| `label_hy` | VARCHAR |  |
| `label_en` | VARCHAR |  |
| `label_ru` | VARCHAR |  |
| `snapshot_file` | VARCHAR |  |
| `tableau_url` | VARCHAR |  |
| `blog_url` | VARCHAR |  |

### `v_filter_observation` (view, 18,122 rows)

Additional observations collected for every published filter value and their within-worksheet combinations.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `extraction_method` | VARCHAR |  |
| `filter_json` | VARCHAR |  |
| `workbook_id` | VARCHAR |  |
| `workbook_name` | VARCHAR |  |
| `source_title_hy` | VARCHAR |  |
| `source_title_en` | VARCHAR |  |
| `source_title_ru` | VARCHAR |  |
| `dashboard_hy` | VARCHAR |  |
| `dashboard_en` | VARCHAR |  |
| `dashboard_ru` | VARCHAR |  |
| `worksheet_index` | INTEGER |  |
| `worksheet_id` | VARCHAR |  |
| `worksheet_name` | VARCHAR |  |
| `row_num` | INTEGER |  |
| `field_key` | VARCHAR |  |
| `field_caption` | VARCHAR |  |
| `field_label_hy` | VARCHAR |  |
| `field_label_en` | VARCHAR |  |
| `field_label_ru` | VARCHAR |  |
| `period_year` | INTEGER |  |
| `region_id` | VARCHAR |  |
| `region_hy` | VARCHAR |  |
| `region_en` | VARCHAR |  |
| `region_ru` | VARCHAR |  |
| `value_kind` | VARCHAR |  |
| `value_number` | DOUBLE |  |
| `value_text` | VARCHAR |  |
| `value_bool` | BOOLEAN |  |
| `alias_text` | VARCHAR |  |
| `text_raw` | VARCHAR |  |
| `label_hy` | VARCHAR |  |
| `label_en` | VARCHAR |  |
| `label_ru` | VARCHAR |  |
| `snapshot_file` | VARCHAR |  |
| `tableau_url` | VARCHAR |  |
| `blog_url` | VARCHAR |  |

### `v_observation` (view, 41,751 rows)

All collected field observations with trilingual labels, year, region, exact filter state and source lineage.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `extraction_method` | VARCHAR |  |
| `filter_json` | VARCHAR |  |
| `workbook_id` | VARCHAR |  |
| `workbook_name` | VARCHAR |  |
| `source_title_hy` | VARCHAR |  |
| `source_title_en` | VARCHAR |  |
| `source_title_ru` | VARCHAR |  |
| `dashboard_hy` | VARCHAR |  |
| `dashboard_en` | VARCHAR |  |
| `dashboard_ru` | VARCHAR |  |
| `worksheet_index` | INTEGER |  |
| `worksheet_id` | VARCHAR |  |
| `worksheet_name` | VARCHAR |  |
| `row_num` | INTEGER |  |
| `field_key` | VARCHAR |  |
| `field_caption` | VARCHAR |  |
| `field_label_hy` | VARCHAR |  |
| `field_label_en` | VARCHAR |  |
| `field_label_ru` | VARCHAR |  |
| `period_year` | INTEGER |  |
| `region_id` | VARCHAR |  |
| `region_hy` | VARCHAR |  |
| `region_en` | VARCHAR |  |
| `region_ru` | VARCHAR |  |
| `value_kind` | VARCHAR |  |
| `value_number` | DOUBLE |  |
| `value_text` | VARCHAR |  |
| `value_bool` | BOOLEAN |  |
| `alias_text` | VARCHAR |  |
| `text_raw` | VARCHAR |  |
| `label_hy` | VARCHAR |  |
| `label_en` | VARCHAR |  |
| `label_ru` | VARCHAR |  |
| `snapshot_file` | VARCHAR |  |
| `tableau_url` | VARCHAR |  |
| `blog_url` | VARCHAR |  |

### `v_source_inventory` (view, 15 rows)

Coverage and collection counts for each of the 15 NIH-linked dashboard pages.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `workbook_id` | VARCHAR |  |
| `title_hy` | VARCHAR |  |
| `title_en` | VARCHAR |  |
| `title_ru` | VARCHAR |  |
| `tableau_url` | VARCHAR |  |
| `blog_url` | VARCHAR |  |
| `fetched_at` | TIMESTAMP WITH TIME ZONE |  |
| `state_count` | INTEGER |  |
| `worksheet_count` | INTEGER |  |
| `worksheet_rows` | INTEGER |  |
| `raw_cells` | BIGINT |  |
| `observations` | BIGINT |  |
| `numeric_observations` | BIGINT |  |
| `years` | BIGINT |  |
| `first_year` | INTEGER |  |
| `last_year` | INTEGER |  |

### `v_state_filter` (view, 359 rows)

Filter combinations with English and Russian labels where translations are available.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `filter_seq` | INTEGER |  |
| `column_hy` | VARCHAR |  |
| `column_en` | VARCHAR |  |
| `column_ru` | VARCHAR |  |
| `global_field_name` | VARCHAR |  |
| `value_hy` | VARCHAR |  |
| `value_en` | VARCHAR |  |
| `value_ru` | VARCHAR |  |

### `v_workbook_inventory` (view, 11 rows)

Logical workbook coverage after shared-link resolution and consolidation of pages sharing a workbook.

| column | type | description |
|---|---|---|
| `workbook_id` | VARCHAR |  |
| `tableau_name` | VARCHAR |  |
| `last_published_at` | VARCHAR |  |
| `source_pages` | BIGINT |  |
| `states` | BIGINT |  |
| `logical_worksheets` | BIGINT |  |
| `observations` | BIGINT |  |

