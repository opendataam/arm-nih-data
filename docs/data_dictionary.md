# Data dictionary

Generated from DuckDB catalog comments by `make docs`; do not edit manually. Localized schema overviews are in [Armenian](hy/database.md) and [Russian](ru/database.md).

## Metadata and provenance

### `meta_control` (table, 71 rows)

Quick filters and parameters of every collected dashboard as published in its default state, and how far each one was expanded into additional states.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR | Default state of the dashboard that shows the control: initial or navigation_NNN. |
| `control_seq` | INTEGER |  |
| `control` | VARCHAR | filter \| parameter. |
| `worksheet_name` | VARCHAR | Worksheet that lists the quick filter; a filter applied to several worksheets has one row per worksheet. NULL for a parameter, which belongs to the dashboard. |
| `column_name` | VARCHAR | Caption of the filter field or parameter exactly as published. |
| `global_field_name` | VARCHAR |  |
| `domain_count` | INTEGER | Values that the control offers. |
| `selected_count` | INTEGER | Values selected in the default state. |
| `default_value` | VARCHAR | The selected value when exactly one value is selected in the default state; NULL otherwise. |
| `expansion` | VARCHAR | expanded: a parameter, or a filter that publishes a part of its values selected; every value was requested, filters of one worksheet in combination, and has its own state unless it changes nothing \| expanded_from_all: a filter that publishes all values selected, or an exclude filter that excludes none; every value was requested alone, with every other control in its default state, for an exclude filter by excluding every other value \| all_selected: all values are selected and nothing was expanded, because the filter offers one value or is a multi-column filter \| not_expandable: an exclude filter that excludes a part of its values, a multi-column filter, a filter without a published domain, or a parameter that is not a list. |
| `collected_value_count` | INTEGER | Values of an expanded or expanded_from_all control that are the single default selection or select an additional state; NULL for other controls. It is lower than domain_count when a value changes no worksheet or the server did not accept it. |
| `affected_worksheet_count` | INTEGER | Worksheets that Tableau declares as targets of the filter, or worksheets that changed with at least one value of the parameter. |

### `meta_language` (table, 3 rows)

Languages of the consolidated database.

| column | type | description |
|---|---|---|
| `lang` | VARCHAR |  |
| `name_en` | VARCHAR |  |
| `name_native` | VARCHAR |  |

### `meta_snapshot` (table, 15 rows)

Collection metadata and checksums for the raw Tableau responses of each source: the bootstrap response and the ordered log of command responses.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `fetched_at` | TIMESTAMP WITH TIME ZONE |  |
| `config_path` | VARCHAR |  |
| `config_sha256` | VARCHAR |  |
| `bootstrap_path` | VARCHAR |  |
| `bootstrap_sha256` | VARCHAR |  |
| `commands_path` | VARCHAR | Ordered log of the navigation, filter, parameter and restore commands; every response is stored next to it and checksummed. |
| `commands_sha256` | VARCHAR |  |
| `response_headers_json` | VARCHAR |  |
| `state_count` | INTEGER |  |
| `worksheet_count` | INTEGER |  |
| `row_count` | INTEGER |  |
| `cell_count` | INTEGER |  |
| `command_count` | INTEGER |  |
| `skipped_combination_count` | INTEGER | Filter combinations that the server did not accept as requested; they are listed in discovery.json and have no state. |
| `number_format` | VARCHAR | Convention of the numbers that the source publishes only as formatted text, detected from all of its worksheets: dot (decimal point, comma grouping) \| comma (decimal comma, space grouping) \| mixed (both occur, so only plain integers are parsed). |

### `meta_source` (table, 15 rows)

The Blogger pages linked from the NIH Health Analytics Center section, with trilingual titles and source checksums.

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
| `title_year` | INTEGER | Year that the page title states, when it states exactly one; NULL otherwise. |

### `meta_state` (table, 993 rows)

Initial, navigated, filter-value and parameter-value states. selection_json records the exact filter combination or parameter value; no state is silently treated as another.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `workbook_id` | VARCHAR |  |
| `parent_state_id` | VARCHAR |  |
| `extraction_method` | VARCHAR | initial \| navigation \| filter_value \| parameter_value. |
| `dashboard_hy` | VARCHAR |  |
| `dashboard_en` | VARCHAR |  |
| `dashboard_ru` | VARCHAR |  |
| `target_worksheet_name` | VARCHAR | Worksheet whose quick filter was changed. The state keeps every worksheet that the change re-rendered with different data; NULL for other states. |
| `selection_json` | VARCHAR |  |
| `worksheet_count` | INTEGER |  |
| `row_count` | INTEGER |  |
| `state_year` | INTEGER | Year selected by a quick filter of a filter_value state; NULL otherwise. |
| `dashboard_texts_json` | VARCHAR | Texts of the text zones of the dashboard in this state, exactly as published, in reading order: notes, legends and the stated period. A JSON array; dashboard_texts_en_json and dashboard_texts_ru_json hold the translations. |
| `dashboard_texts_en_json` | VARCHAR | English translations of dashboard_texts_json, element by element; a text without Armenian letters is repeated as published, and an element is null when the translation is missing. |
| `dashboard_texts_ru_json` | VARCHAR | Russian translations of dashboard_texts_json, element by element; a text without Armenian letters is repeated as published, and an element is null when the translation is missing. |
| `text_year` | INTEGER | Year of the date ranges that the dashboard texts state, for example 01/01/2025-01/09/2025, when all of them lie within one year; NULL otherwise. No other year of a text is used: a text can name the year of publication. |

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

### `meta_worksheet_snapshot` (table, 6,376 rows)

A worksheet in one dashboard state, with its normalized JSON snapshot, schema, checksum, filter definitions and parameter context.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `worksheet_index` | INTEGER | Position of the worksheet among the worksheets of its dashboard, ordered by name; the same in every state of that dashboard. |
| `worksheet_id` | VARCHAR |  |
| `row_count` | INTEGER | Marks of the worksheet, summed over its panes. |
| `column_count` | INTEGER |  |
| `pane_count` | INTEGER | Tableau panes of the worksheet. Each pane has its own marks and its own subset of the columns. |
| `cell_count` | INTEGER | Cells that exist in the source: for every pane, its marks times its columns. |
| `columns_json` | VARCHAR |  |
| `local_path` | VARCHAR |  |
| `sha256` | VARCHAR |  |
| `filters_json` | VARCHAR |  |
| `parameters_json` | VARCHAR | Dashboard parameters that this worksheet depends on, with the value in effect for this snapshot; empty when no collected parameter changes the worksheet. |
| `title_text` | VARCHAR | Title of the worksheet in this state as published, without surrounding whitespace; NULL when the worksheet shows no title. A title can change with a filter or parameter, so it belongs to the state. |
| `title_en` | VARCHAR | English translation of title_text; a title without Armenian letters is repeated as published. NULL without a title or without a translation. |
| `title_ru` | VARCHAR | Russian translation of title_text; a title without Armenian letters is repeated as published. NULL without a title or without a translation. |
| `title_year` | INTEGER | Year that the title states, when it states exactly one; NULL for a title without a year, with a range or with several years. |
| `parameter_year` | INTEGER | Year that the year parameter of the dashboard gives to this snapshot; NULL when the workbook has no parameter that selects a year or the parameter does not change the worksheet. It is the selected year, or an earlier one for a worksheet that repeats the values of another worksheet of the dashboard with a delay: a worksheet that shows for every selected year what the other one shows one year earlier is dated one year before the selected year. NULL also for a worksheet whose name marks a relative year, such as -1, when its values confirm no delay, and for a year that the parameter does not offer. |
| `same_as_state_id` | VARCHAR | First state of the source, in the order of collection, whose snapshot of this worksheet holds exactly the same table (same SHA-256); NULL when no earlier state does. Two selections can show the same table: a code and the name of the same disease, for example. The same table does not prove the same selection: two selections without data show the same empty table. |

## Dimensions

### `dim_field` (table, 451 rows)

Tableau fields of a workbook, identified by caption and full field name. Fields that share a caption but differ in data source or aggregation stay separate; captions are translated without discarding the raw identifier.

| column | type | description |
|---|---|---|
| `field_id` | VARCHAR |  |
| `workbook_id` | VARCHAR |  |
| `field_caption` | VARCHAR |  |
| `full_field_name` | VARCHAR |  |
| `field_role` | VARCHAR | dimension \| measure, as declared by Tableau. |
| `data_type` | VARCHAR | Tableau data type of the field values: integer \| real \| cstring \| boolean \| date \| datetime. |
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

### `raw_tableau_cell` (table, 448,023 rows)

Lossless typed dump of every Tableau worksheet cell. A row is one mark of one pane; columns that a pane does not have are not cells. row_num and col_num are zero-based positions in the worksheet JSON snapshot.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `worksheet_index` | INTEGER |  |
| `row_num` | INTEGER |  |
| `col_num` | INTEGER |  |
| `pane_index` | INTEGER | Zero-based Tableau pane of the mark. |
| `field_id` | VARCHAR |  |
| `representation` | VARCHAR |  |
| `value_text` | VARCHAR |  |
| `value_number` | DOUBLE |  |
| `value_bool` | BOOLEAN |  |
| `is_null` | BOOLEAN | TRUE when Tableau published the null marker for this cell. |

## Normalized observations

### `observation` (table, 267,911 rows)

Long-format field observations with Tableau value and formatted alias combined. Values and aggregations are not rescaled or recalculated.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `worksheet_index` | INTEGER |  |
| `row_num` | INTEGER | Zero-based mark of the worksheet snapshot. Fields with the same row_num belong to the same mark, so they can be joined safely. |
| `pane_index` | INTEGER | Zero-based Tableau pane of the mark. Different panes of a worksheet hold different measures or layers and are never aligned by position. |
| `field_key` | VARCHAR | Field caption, extended with the full field name when two fields of the worksheet share a caption. |
| `field_id` | VARCHAR |  |
| `period_year` | INTEGER | Year of the observation from the most specific statement that the source publishes, see period_year_basis; NULL when none exists. The year of a dashboard parameter is used only for the worksheets that the parameter changes, see meta_worksheet_snapshot.parameter_year: a worksheet can show years relative to it. |
| `period_year_basis` | VARCHAR | Where period_year comes from, in order of precedence: mark (a year field of the mark, or a field of the mark that is named by a year) \| filter (the year selected by the quick filter of the state) \| worksheet_title (the single year in the title of the worksheet in this state, meta_worksheet_snapshot.title_year) \| parameter (the year selected by the year parameter of the dashboard, for a worksheet that the parameter changes, meta_worksheet_snapshot.parameter_year) \| dashboard_text (the year of the period stated in a text of the dashboard, meta_state.text_year) \| source_title (the single year in the title of the page, meta_source.title_year). NULL when period_year is NULL. |
| `region_id` | VARCHAR | Canonical region for exact recognized region labels; NULL for every other value. |
| `value_kind` | VARCHAR |  |
| `value_text` | VARCHAR |  |
| `value_number` | DOUBLE | Numeric Tableau value, or a number published only as formatted text and parsed strictly by the convention of its source, see meta_snapshot.number_format. Percent-formatted strings and ranges are not parsed; no scaling is applied. |
| `value_bool` | BOOLEAN |  |
| `alias_text` | VARCHAR |  |
| `text_raw` | VARCHAR |  |
| `label_hy` | VARCHAR | Armenian-containing source label selected from value/alias for translation; NULL for numeric or non-Armenian values. |

## Filter states

### `state_filter` (table, 1,115 rows)

One selected value per quick filter of a filter_value state, or the parameter value of a parameter_value state.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `filter_seq` | INTEGER |  |
| `control` | VARCHAR | filter \| parameter. |
| `column_name` | VARCHAR | Caption of the filter field or parameter exactly as published. |
| `column_hy` | VARCHAR | column_name with normalized whitespace when it contains Armenian text, the key of its translation; NULL otherwise. |
| `global_field_name` | VARCHAR |  |
| `value` | VARCHAR | Selected value exactly as published. |
| `value_hy` | VARCHAR | value with normalized whitespace when it contains Armenian text, the key of its translation; NULL otherwise. |

## Translations

### `translation` (table, 888 rows)

Persistent Armenian-English-Russian translation memory. Machine translations are marked and are not represented as human-reviewed.

| column | type | description |
|---|---|---|
| `text_id` | VARCHAR |  |
| `hy` | VARCHAR |  |
| `en` | VARCHAR |  |
| `ru` | VARCHAR |  |
| `method` | VARCHAR | manual_override: entry of overrides.csv \| source_alias_en: English alias published by Tableau \| model_translation: offline model translation \| google_en, google_ru: endpoint translation; methods are joined with +. |
| `reviewed` | BOOLEAN | TRUE only when the translation file marks the entry as checked by a person. |

## Data quality

### `qc_collection_issue` (table, 0 rows)

Findings of the semantic checks of the stored collection, one row per finding; empty when every state holds the worksheets, selections and values that its dashboard publishes.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `issue_seq` | INTEGER |  |
| `check_name` | VARCHAR | worksheet_composition: a state holds a worksheet outside its dashboard or misses one \| selection_applied: a stored worksheet reports another filter or parameter value than its state \| state_effect: an additional state does not differ from the default state \| value_coverage: a published filter combination or parameter value has neither a state nor a recorded reason. |
| `severity` | VARCHAR | ERROR fails the build \| WARN is reported by qc_summary. |
| `state_id` | VARCHAR |  |
| `worksheet_name` | VARCHAR |  |
| `details` | VARCHAR |  |

### `qc_missing_translation` (table, 0 rows)

Armenian strings still lacking an English or Russian translation in the current build.

| column | type | description |
|---|---|---|
| `hy` | VARCHAR |  |
| `missing_en` | BOOLEAN |  |
| `missing_ru` | BOOLEAN |  |

### `qc_parameter_year_conflict` (view, 0 rows)

Worksheet snapshots whose marks, year filter or title state one single year while the year parameter gives another; the stated year is kept. A worksheet whose marks carry several years is not compared.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `worksheet_index` | INTEGER |  |
| `parameter_year` | INTEGER |  |
| `stated_year` | INTEGER |  |
| `stated_basis` | VARCHAR |  |

### `qc_summary` (view, 19 rows)

Source coverage, lossless-cell, pane-alignment, worksheet-composition, selection, value-coverage, translation and observation checks.

| column | type | description |
|---|---|---|
| `check_name` | VARCHAR |  |
| `status` | VARCHAR |  |
| `details` | VARCHAR |  |

### `qc_title_year_conflict` (view, 0 rows)

Worksheet snapshots whose title states one year while their marks or the year filter of their state give another; the year of the mark or filter is kept.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `worksheet_index` | INTEGER |  |
| `title_text` | VARCHAR |  |
| `title_year` | INTEGER |  |
| `first_year` | INTEGER |  |
| `last_year` | INTEGER |  |

## Views

### `v_default_observation` (view, 27,984 rows)

Only the initially published and directly navigated dashboard states, excluding additional filter-value and parameter-value expansions.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `extraction_method` | VARCHAR |  |
| `filter_json` | VARCHAR |  |
| `parameter_json` | VARCHAR |  |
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
| `worksheet_title` | VARCHAR |  |
| `worksheet_title_en` | VARCHAR |  |
| `worksheet_title_ru` | VARCHAR |  |
| `same_as_state_id` | VARCHAR |  |
| `row_num` | INTEGER |  |
| `pane_index` | INTEGER |  |
| `field_key` | VARCHAR |  |
| `field_caption` | VARCHAR |  |
| `field_role` | VARCHAR |  |
| `field_label_hy` | VARCHAR |  |
| `field_label_en` | VARCHAR |  |
| `field_label_ru` | VARCHAR |  |
| `period_year` | INTEGER |  |
| `period_year_basis` | VARCHAR |  |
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

### `v_filter_observation` (view, 190,632 rows)

Additional observations collected for every published filter value and their within-worksheet combinations, for every worksheet that the filter changes.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `extraction_method` | VARCHAR |  |
| `filter_json` | VARCHAR |  |
| `parameter_json` | VARCHAR |  |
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
| `worksheet_title` | VARCHAR |  |
| `worksheet_title_en` | VARCHAR |  |
| `worksheet_title_ru` | VARCHAR |  |
| `same_as_state_id` | VARCHAR |  |
| `row_num` | INTEGER |  |
| `pane_index` | INTEGER |  |
| `field_key` | VARCHAR |  |
| `field_caption` | VARCHAR |  |
| `field_role` | VARCHAR |  |
| `field_label_hy` | VARCHAR |  |
| `field_label_en` | VARCHAR |  |
| `field_label_ru` | VARCHAR |  |
| `period_year` | INTEGER |  |
| `period_year_basis` | VARCHAR |  |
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

### `v_observation` (view, 267,911 rows)

All collected field observations with trilingual labels, year, region, exact filter or parameter state and source lineage.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `extraction_method` | VARCHAR |  |
| `filter_json` | VARCHAR | Selection that defines the state: quick-filter values of a filter_value state or the parameter value of a parameter_value state. |
| `parameter_json` | VARCHAR | Dashboard parameters that the worksheet depends on and their value in this snapshot, including the published default. |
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
| `worksheet_title` | VARCHAR | Title of the worksheet in this state as published; it often names the indicator, the unit and the year. worksheet_title_en and worksheet_title_ru are its translations. |
| `worksheet_title_en` | VARCHAR |  |
| `worksheet_title_ru` | VARCHAR |  |
| `same_as_state_id` | VARCHAR | First state of the source that holds exactly the same table of this worksheet; NULL when no earlier state does. The condition same_as_state_id IS NULL keeps every distinct table once, see meta_worksheet_snapshot.same_as_state_id. |
| `row_num` | INTEGER |  |
| `pane_index` | INTEGER |  |
| `field_key` | VARCHAR |  |
| `field_caption` | VARCHAR |  |
| `field_role` | VARCHAR |  |
| `field_label_hy` | VARCHAR |  |
| `field_label_en` | VARCHAR |  |
| `field_label_ru` | VARCHAR |  |
| `period_year` | INTEGER |  |
| `period_year_basis` | VARCHAR | mark \| filter \| worksheet_title \| parameter \| dashboard_text \| source_title: where period_year comes from, see observation.period_year_basis. |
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

### `v_parameter_observation` (view, 49,295 rows)

Additional observations collected for every other value of a dashboard list parameter, for every worksheet that the parameter changes.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `extraction_method` | VARCHAR |  |
| `filter_json` | VARCHAR |  |
| `parameter_json` | VARCHAR |  |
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
| `worksheet_title` | VARCHAR |  |
| `worksheet_title_en` | VARCHAR |  |
| `worksheet_title_ru` | VARCHAR |  |
| `same_as_state_id` | VARCHAR |  |
| `row_num` | INTEGER |  |
| `pane_index` | INTEGER |  |
| `field_key` | VARCHAR |  |
| `field_caption` | VARCHAR |  |
| `field_role` | VARCHAR |  |
| `field_label_hy` | VARCHAR |  |
| `field_label_en` | VARCHAR |  |
| `field_label_ru` | VARCHAR |  |
| `period_year` | INTEGER |  |
| `period_year_basis` | VARCHAR |  |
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

Coverage and collection counts for each NIH-linked dashboard page.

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

### `v_state_filter` (view, 1,115 rows)

Filter combinations and parameter values with English and Russian labels where translations are available; values without Armenian text are shown as published.

| column | type | description |
|---|---|---|
| `source_id` | VARCHAR |  |
| `state_id` | VARCHAR |  |
| `filter_seq` | INTEGER |  |
| `control` | VARCHAR |  |
| `column_name` | VARCHAR |  |
| `column_hy` | VARCHAR |  |
| `column_en` | VARCHAR |  |
| `column_ru` | VARCHAR |  |
| `global_field_name` | VARCHAR |  |
| `value` | VARCHAR |  |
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

