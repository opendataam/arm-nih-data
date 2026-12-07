CREATE TABLE meta_language (
    lang VARCHAR PRIMARY KEY,
    name_en VARCHAR NOT NULL,
    name_native VARCHAR NOT NULL
);
COMMENT ON TABLE meta_language IS 'Languages of the consolidated database.';

CREATE TABLE meta_workbook (
    workbook_id VARCHAR PRIMARY KEY,
    tableau_name VARCHAR,
    last_published_at VARCHAR,
    content_version INTEGER,
    twbx_size_bytes BIGINT
);
COMMENT ON TABLE meta_workbook IS 'Canonical Tableau Public workbooks. workbook_id is the repository slug, including the slug resolved from shared links.';

CREATE TABLE meta_source (
    source_id VARCHAR PRIMARY KEY,
    workbook_id VARCHAR NOT NULL,
    blog_page_id VARCHAR,
    title_hy VARCHAR,
    title_en VARCHAR,
    title_ru VARCHAR,
    nih_link_title VARCHAR,
    blog_url VARCHAR NOT NULL,
    canonical_url VARCHAR,
    tableau_url VARCHAR NOT NULL,
    blog_updated VARCHAR,
    local_page_path VARCHAR NOT NULL,
    page_sha256 VARCHAR NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL,
    title_year INTEGER
);
COMMENT ON TABLE meta_source IS 'The Blogger pages linked from the NIH Health Analytics Center section, with trilingual titles and source checksums.';
COMMENT ON COLUMN meta_source.title_year IS 'Year that the page title states, when it states exactly one; NULL otherwise.';

CREATE TABLE meta_snapshot (
    source_id VARCHAR PRIMARY KEY,
    fetched_at TIMESTAMPTZ NOT NULL,
    config_path VARCHAR NOT NULL,
    config_sha256 VARCHAR NOT NULL,
    bootstrap_path VARCHAR NOT NULL,
    bootstrap_sha256 VARCHAR NOT NULL,
    commands_path VARCHAR NOT NULL,
    commands_sha256 VARCHAR NOT NULL,
    response_headers_json VARCHAR,
    state_count INTEGER NOT NULL,
    worksheet_count INTEGER NOT NULL,
    row_count INTEGER NOT NULL,
    cell_count INTEGER NOT NULL,
    command_count INTEGER NOT NULL,
    skipped_combination_count INTEGER NOT NULL,
    number_format VARCHAR NOT NULL
);
COMMENT ON TABLE meta_snapshot IS 'Collection metadata and checksums for the raw Tableau responses of each source: the bootstrap response and the ordered log of command responses.';
COMMENT ON COLUMN meta_snapshot.commands_path IS 'Ordered log of the navigation, filter, parameter and restore commands; every response is stored next to it and checksummed.';
COMMENT ON COLUMN meta_snapshot.skipped_combination_count IS 'Filter combinations that the server did not accept as requested; they are listed in discovery.json and have no state.';
COMMENT ON COLUMN meta_snapshot.number_format IS 'Convention of the numbers that the source publishes only as formatted text, detected from all of its worksheets: dot (decimal point, comma grouping) | comma (decimal comma, space grouping) | mixed (both occur, so only plain integers are parsed).';

CREATE TABLE meta_state (
    source_id VARCHAR NOT NULL,
    state_id VARCHAR NOT NULL,
    workbook_id VARCHAR NOT NULL,
    parent_state_id VARCHAR,
    extraction_method VARCHAR NOT NULL,
    dashboard_hy VARCHAR,
    dashboard_en VARCHAR,
    dashboard_ru VARCHAR,
    target_worksheet_name VARCHAR,
    selection_json VARCHAR,
    worksheet_count INTEGER NOT NULL,
    row_count INTEGER NOT NULL,
    state_year INTEGER,
    dashboard_texts_json VARCHAR NOT NULL,
    dashboard_texts_en_json VARCHAR NOT NULL,
    dashboard_texts_ru_json VARCHAR NOT NULL,
    text_year INTEGER,
    PRIMARY KEY (source_id, state_id)
);
COMMENT ON TABLE meta_state IS 'Initial, navigated, filter-value and parameter-value states. selection_json records the exact filter combination or parameter value; no state is silently treated as another.';
COMMENT ON COLUMN meta_state.extraction_method IS 'initial | navigation | filter_value | parameter_value.';
COMMENT ON COLUMN meta_state.state_year IS 'Year selected by a quick filter of a filter_value state; NULL otherwise.';
COMMENT ON COLUMN meta_state.dashboard_texts_json IS 'Texts of the text zones of the dashboard in this state, exactly as published, in reading order: notes, legends and the stated period. A JSON array; dashboard_texts_en_json and dashboard_texts_ru_json hold the translations.';
COMMENT ON COLUMN meta_state.dashboard_texts_en_json IS 'English translations of dashboard_texts_json, element by element; a text without Armenian letters is repeated as published, and an element is null when the translation is missing.';
COMMENT ON COLUMN meta_state.dashboard_texts_ru_json IS 'Russian translations of dashboard_texts_json, element by element; a text without Armenian letters is repeated as published, and an element is null when the translation is missing.';
COMMENT ON COLUMN meta_state.text_year IS 'Year of the date ranges that the dashboard texts state, for example 01/01/2025-01/09/2025, when all of them lie within one year; NULL otherwise. No other year of a text is used: a text can name the year of publication.';
COMMENT ON COLUMN meta_state.target_worksheet_name IS 'Worksheet whose quick filter was changed. The state keeps every worksheet that the change re-rendered with different data; NULL for other states.';

CREATE TABLE state_filter (
    source_id VARCHAR NOT NULL,
    state_id VARCHAR NOT NULL,
    filter_seq INTEGER NOT NULL,
    control VARCHAR NOT NULL,
    column_name VARCHAR,
    column_hy VARCHAR,
    global_field_name VARCHAR,
    value VARCHAR,
    value_hy VARCHAR,
    PRIMARY KEY (source_id, state_id, filter_seq)
);
COMMENT ON TABLE state_filter IS 'One selected value per quick filter of a filter_value state, or the parameter value of a parameter_value state.';
COMMENT ON COLUMN state_filter.control IS 'filter | parameter.';
COMMENT ON COLUMN state_filter.column_name IS 'Caption of the filter field or parameter exactly as published.';
COMMENT ON COLUMN state_filter.value IS 'Selected value exactly as published.';
COMMENT ON COLUMN state_filter.column_hy IS 'column_name with normalized whitespace when it contains Armenian text, the key of its translation; NULL otherwise.';
COMMENT ON COLUMN state_filter.value_hy IS 'value with normalized whitespace when it contains Armenian text, the key of its translation; NULL otherwise.';

CREATE TABLE meta_control (
    source_id VARCHAR NOT NULL,
    state_id VARCHAR NOT NULL,
    control_seq INTEGER NOT NULL,
    control VARCHAR NOT NULL,
    worksheet_name VARCHAR,
    column_name VARCHAR,
    global_field_name VARCHAR NOT NULL,
    domain_count INTEGER NOT NULL,
    selected_count INTEGER NOT NULL,
    default_value VARCHAR,
    expansion VARCHAR NOT NULL,
    collected_value_count INTEGER,
    affected_worksheet_count INTEGER NOT NULL,
    PRIMARY KEY (source_id, state_id, control_seq)
);
COMMENT ON TABLE meta_control IS 'Quick filters and parameters of every collected dashboard as published in its default state, and how far each one was expanded into additional states.';
COMMENT ON COLUMN meta_control.state_id IS 'Default state of the dashboard that shows the control: initial or navigation_NNN.';
COMMENT ON COLUMN meta_control.control IS 'filter | parameter.';
COMMENT ON COLUMN meta_control.worksheet_name IS 'Worksheet that lists the quick filter; a filter applied to several worksheets has one row per worksheet. NULL for a parameter, which belongs to the dashboard.';
COMMENT ON COLUMN meta_control.column_name IS 'Caption of the filter field or parameter exactly as published.';
COMMENT ON COLUMN meta_control.domain_count IS 'Values that the control offers.';
COMMENT ON COLUMN meta_control.selected_count IS 'Values selected in the default state.';
COMMENT ON COLUMN meta_control.default_value IS 'The selected value when exactly one value is selected in the default state; NULL otherwise.';
COMMENT ON COLUMN meta_control.expansion IS 'expanded: a parameter, or a filter that publishes a part of its values selected; every value was requested, filters of one worksheet in combination, and has its own state unless it changes nothing | expanded_from_all: a filter that publishes all values selected, or an exclude filter that excludes none; every value was requested alone, with every other control in its default state, for an exclude filter by excluding every other value | all_selected: all values are selected and nothing was expanded, because the filter offers one value or is a multi-column filter | not_expandable: an exclude filter that excludes a part of its values, a multi-column filter, a filter without a published domain, or a parameter that is not a list.';
COMMENT ON COLUMN meta_control.collected_value_count IS 'Values of an expanded or expanded_from_all control that are the single default selection or select an additional state; NULL for other controls. It is lower than domain_count when a value changes no worksheet or the server did not accept it.';
COMMENT ON COLUMN meta_control.affected_worksheet_count IS 'Worksheets that Tableau declares as targets of the filter, or worksheets that changed with at least one value of the parameter.';

CREATE TABLE meta_worksheet (
    worksheet_id VARCHAR PRIMARY KEY,
    workbook_id VARCHAR NOT NULL,
    worksheet_name VARCHAR NOT NULL,
    name_hy VARCHAR,
    name_en VARCHAR,
    name_ru VARCHAR
);
COMMENT ON TABLE meta_worksheet IS 'Logical worksheets within a canonical Tableau workbook.';

CREATE TABLE meta_worksheet_snapshot (
    source_id VARCHAR NOT NULL,
    state_id VARCHAR NOT NULL,
    worksheet_index INTEGER NOT NULL,
    worksheet_id VARCHAR NOT NULL,
    row_count INTEGER NOT NULL,
    column_count INTEGER NOT NULL,
    pane_count INTEGER NOT NULL,
    cell_count INTEGER NOT NULL,
    columns_json VARCHAR NOT NULL,
    local_path VARCHAR NOT NULL,
    sha256 VARCHAR NOT NULL,
    filters_json VARCHAR,
    parameters_json VARCHAR,
    title_text VARCHAR,
    title_en VARCHAR,
    title_ru VARCHAR,
    title_year INTEGER,
    parameter_year INTEGER,
    same_as_state_id VARCHAR,
    PRIMARY KEY (source_id, state_id, worksheet_index)
);
COMMENT ON TABLE meta_worksheet_snapshot IS 'A worksheet in one dashboard state, with its normalized JSON snapshot, schema, checksum, filter definitions and parameter context.';
COMMENT ON COLUMN meta_worksheet_snapshot.worksheet_index IS 'Position of the worksheet among the worksheets of its dashboard, ordered by name; the same in every state of that dashboard.';
COMMENT ON COLUMN meta_worksheet_snapshot.row_count IS 'Marks of the worksheet, summed over its panes.';
COMMENT ON COLUMN meta_worksheet_snapshot.pane_count IS 'Tableau panes of the worksheet. Each pane has its own marks and its own subset of the columns.';
COMMENT ON COLUMN meta_worksheet_snapshot.cell_count IS 'Cells that exist in the source: for every pane, its marks times its columns.';
COMMENT ON COLUMN meta_worksheet_snapshot.title_text IS 'Title of the worksheet in this state as published, without surrounding whitespace; NULL when the worksheet shows no title. A title can change with a filter or parameter, so it belongs to the state.';
COMMENT ON COLUMN meta_worksheet_snapshot.title_en IS 'English translation of title_text; a title without Armenian letters is repeated as published. NULL without a title or without a translation.';
COMMENT ON COLUMN meta_worksheet_snapshot.title_ru IS 'Russian translation of title_text; a title without Armenian letters is repeated as published. NULL without a title or without a translation.';
COMMENT ON COLUMN meta_worksheet_snapshot.title_year IS 'Year that the title states, when it states exactly one; NULL for a title without a year, with a range or with several years.';
COMMENT ON COLUMN meta_worksheet_snapshot.parameter_year IS 'Year that the year parameter of the dashboard gives to this snapshot; NULL when the workbook has no parameter that selects a year or the parameter does not change the worksheet. It is the selected year, or an earlier one for a worksheet that repeats the values of another worksheet of the dashboard with a delay: a worksheet that shows for every selected year what the other one shows one year earlier is dated one year before the selected year. NULL also for a worksheet whose name marks a relative year, such as -1, when its values confirm no delay, and for a year that the parameter does not offer.';
COMMENT ON COLUMN meta_worksheet_snapshot.same_as_state_id IS 'First state of the source, in the order of collection, whose snapshot of this worksheet holds exactly the same table (same SHA-256); NULL when no earlier state does. Two selections can show the same table: a code and the name of the same disease, for example. The same table does not prove the same selection: two selections without data show the same empty table.';
COMMENT ON COLUMN meta_worksheet_snapshot.parameters_json IS 'Dashboard parameters that this worksheet depends on, with the value in effect for this snapshot; empty when no collected parameter changes the worksheet.';

CREATE TABLE dim_field (
    field_id VARCHAR PRIMARY KEY,
    workbook_id VARCHAR NOT NULL,
    field_caption VARCHAR NOT NULL,
    full_field_name VARCHAR,
    field_role VARCHAR,
    data_type VARCHAR,
    label_hy VARCHAR,
    label_en VARCHAR,
    label_ru VARCHAR,
    UNIQUE (workbook_id, field_caption, full_field_name)
);
COMMENT ON TABLE dim_field IS 'Tableau fields of a workbook, identified by caption and full field name. Fields that share a caption but differ in data source or aggregation stay separate; captions are translated without discarding the raw identifier.';
COMMENT ON COLUMN dim_field.field_role IS 'dimension | measure, as declared by Tableau.';
COMMENT ON COLUMN dim_field.data_type IS 'Tableau data type of the field values: integer | real | cstring | boolean | date | datetime.';

CREATE TABLE dim_region (
    region_id VARCHAR PRIMARY KEY,
    region_code VARCHAR,
    name_hy VARCHAR NOT NULL,
    name_en VARCHAR NOT NULL,
    name_ru VARCHAR NOT NULL
);
COMMENT ON TABLE dim_region IS 'Armenia and its 10 provinces plus Yerevan, with ISO 3166-2:AM codes where applicable.';

CREATE TABLE raw_tableau_cell (
    source_id VARCHAR NOT NULL,
    state_id VARCHAR NOT NULL,
    worksheet_index INTEGER NOT NULL,
    row_num INTEGER NOT NULL,
    col_num INTEGER NOT NULL,
    pane_index INTEGER NOT NULL,
    field_id VARCHAR NOT NULL,
    representation VARCHAR NOT NULL,
    value_text VARCHAR,
    value_number DOUBLE,
    value_bool BOOLEAN,
    is_null BOOLEAN NOT NULL,
    PRIMARY KEY (source_id, state_id, worksheet_index, row_num, col_num)
);
COMMENT ON TABLE raw_tableau_cell IS 'Lossless typed dump of every Tableau worksheet cell. A row is one mark of one pane; columns that a pane does not have are not cells. row_num and col_num are zero-based positions in the worksheet JSON snapshot.';
COMMENT ON COLUMN raw_tableau_cell.pane_index IS 'Zero-based Tableau pane of the mark.';
COMMENT ON COLUMN raw_tableau_cell.is_null IS 'TRUE when Tableau published the null marker for this cell.';

CREATE TABLE observation (
    source_id VARCHAR NOT NULL,
    state_id VARCHAR NOT NULL,
    worksheet_index INTEGER NOT NULL,
    row_num INTEGER NOT NULL,
    pane_index INTEGER NOT NULL,
    field_key VARCHAR NOT NULL,
    field_id VARCHAR NOT NULL,
    period_year INTEGER,
    period_year_basis VARCHAR,
    region_id VARCHAR,
    value_kind VARCHAR NOT NULL,
    value_text VARCHAR,
    value_number DOUBLE,
    value_bool BOOLEAN,
    alias_text VARCHAR,
    text_raw VARCHAR,
    label_hy VARCHAR,
    PRIMARY KEY (source_id, state_id, worksheet_index, row_num, field_key)
);
COMMENT ON TABLE observation IS 'Long-format field observations with Tableau value and formatted alias combined. Values and aggregations are not rescaled or recalculated.';
COMMENT ON COLUMN observation.row_num IS 'Zero-based mark of the worksheet snapshot. Fields with the same row_num belong to the same mark, so they can be joined safely.';
COMMENT ON COLUMN observation.pane_index IS 'Zero-based Tableau pane of the mark. Different panes of a worksheet hold different measures or layers and are never aligned by position.';
COMMENT ON COLUMN observation.field_key IS 'Field caption, extended with the full field name when two fields of the worksheet share a caption.';
COMMENT ON COLUMN observation.period_year IS 'Year of the observation from the most specific statement that the source publishes, see period_year_basis; NULL when none exists. The year of a dashboard parameter is used only for the worksheets that the parameter changes, see meta_worksheet_snapshot.parameter_year: a worksheet can show years relative to it.';
COMMENT ON COLUMN observation.period_year_basis IS 'Where period_year comes from, in order of precedence: mark (a year field of the mark, or a field of the mark that is named by a year) | filter (the year selected by the quick filter of the state) | worksheet_title (the single year in the title of the worksheet in this state, meta_worksheet_snapshot.title_year) | parameter (the year selected by the year parameter of the dashboard, for a worksheet that the parameter changes, meta_worksheet_snapshot.parameter_year) | dashboard_text (the year of the period stated in a text of the dashboard, meta_state.text_year) | source_title (the single year in the title of the page, meta_source.title_year). NULL when period_year is NULL.';
COMMENT ON COLUMN observation.region_id IS 'Canonical region for exact recognized region labels; NULL for every other value.';
COMMENT ON COLUMN observation.label_hy IS 'Armenian-containing source label selected from value/alias for translation; NULL for numeric or non-Armenian values.';
COMMENT ON COLUMN observation.value_number IS 'Numeric Tableau value, or a number published only as formatted text and parsed strictly by the convention of its source, see meta_snapshot.number_format. Percent-formatted strings and ranges are not parsed; no scaling is applied.';

CREATE TABLE translation (
    text_id VARCHAR PRIMARY KEY,
    hy VARCHAR NOT NULL UNIQUE,
    en VARCHAR,
    ru VARCHAR,
    method VARCHAR,
    reviewed BOOLEAN NOT NULL DEFAULT FALSE
);
COMMENT ON TABLE translation IS 'Persistent Armenian-English-Russian translation memory. Machine translations are marked and are not represented as human-reviewed.';
COMMENT ON COLUMN translation.method IS 'manual_override: entry of overrides.csv | source_alias_en: English alias published by Tableau | model_translation: offline model translation | google_en, google_ru: endpoint translation; methods are joined with +.';
COMMENT ON COLUMN translation.reviewed IS 'TRUE only when the translation file marks the entry as checked by a person.';

CREATE TABLE qc_missing_translation (
    hy VARCHAR PRIMARY KEY,
    missing_en BOOLEAN NOT NULL,
    missing_ru BOOLEAN NOT NULL
);
COMMENT ON TABLE qc_missing_translation IS 'Armenian strings still lacking an English or Russian translation in the current build.';

CREATE TABLE qc_collection_issue (
    source_id VARCHAR NOT NULL,
    issue_seq INTEGER NOT NULL,
    check_name VARCHAR NOT NULL,
    severity VARCHAR NOT NULL,
    state_id VARCHAR,
    worksheet_name VARCHAR,
    details VARCHAR NOT NULL,
    PRIMARY KEY (source_id, issue_seq)
);
COMMENT ON TABLE qc_collection_issue IS 'Findings of the semantic checks of the stored collection, one row per finding; empty when every state holds the worksheets, selections and values that its dashboard publishes.';
COMMENT ON COLUMN qc_collection_issue.check_name IS 'worksheet_composition: a state holds a worksheet outside its dashboard or misses one | selection_applied: a stored worksheet reports another filter or parameter value than its state | state_effect: an additional state does not differ from the default state | value_coverage: a published filter combination or parameter value has neither a state nor a recorded reason.';
COMMENT ON COLUMN qc_collection_issue.severity IS 'ERROR fails the build | WARN is reported by qc_summary.';
