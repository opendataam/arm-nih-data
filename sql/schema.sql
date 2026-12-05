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
    fetched_at TIMESTAMPTZ NOT NULL
);
COMMENT ON TABLE meta_source IS 'The 15 Blogger pages linked from the NIH Health Analytics Center section, with trilingual titles and source checksums.';

CREATE TABLE meta_snapshot (
    source_id VARCHAR PRIMARY KEY,
    fetched_at TIMESTAMPTZ NOT NULL,
    config_path VARCHAR NOT NULL,
    config_sha256 VARCHAR NOT NULL,
    bootstrap_path VARCHAR NOT NULL,
    bootstrap_sha256 VARCHAR NOT NULL,
    response_headers_json VARCHAR,
    state_count INTEGER NOT NULL,
    worksheet_count INTEGER NOT NULL,
    row_count INTEGER NOT NULL
);
COMMENT ON TABLE meta_snapshot IS 'Collection metadata and checksums for the raw Tableau bootstrap snapshot of each source.';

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
    PRIMARY KEY (source_id, state_id)
);
COMMENT ON TABLE meta_state IS 'Initial, navigated and individual filter-value states. selection_json records the exact filter combination; no state is silently treated as another.';
COMMENT ON COLUMN meta_state.extraction_method IS 'initial | navigation | filter_value.';

CREATE TABLE state_filter (
    source_id VARCHAR NOT NULL,
    state_id VARCHAR NOT NULL,
    filter_seq INTEGER NOT NULL,
    column_hy VARCHAR,
    global_field_name VARCHAR,
    value_hy VARCHAR,
    PRIMARY KEY (source_id, state_id, filter_seq)
);
COMMENT ON TABLE state_filter IS 'One selected value per filter for a filter_value state. The raw value is preserved before translation.';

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
    columns_json VARCHAR NOT NULL,
    local_path VARCHAR NOT NULL,
    sha256 VARCHAR NOT NULL,
    filters_json VARCHAR,
    PRIMARY KEY (source_id, state_id, worksheet_index)
);
COMMENT ON TABLE meta_worksheet_snapshot IS 'A worksheet in one dashboard state, with its normalized JSON snapshot, schema, checksum and filter definitions.';

CREATE TABLE dim_field (
    field_id VARCHAR PRIMARY KEY,
    workbook_id VARCHAR NOT NULL,
    field_key VARCHAR NOT NULL,
    field_caption VARCHAR NOT NULL,
    full_field_name VARCHAR,
    label_hy VARCHAR,
    label_en VARCHAR,
    label_ru VARCHAR,
    UNIQUE (workbook_id, field_key)
);
COMMENT ON TABLE dim_field IS 'Tableau value/alias field pairs. field_key retains duplicate-field disambiguation; captions are translated without discarding the raw identifier.';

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
    field_id VARCHAR NOT NULL,
    representation VARCHAR NOT NULL,
    value_text VARCHAR,
    value_number DOUBLE,
    value_bool BOOLEAN,
    is_null BOOLEAN NOT NULL,
    PRIMARY KEY (source_id, state_id, worksheet_index, row_num, col_num)
);
COMMENT ON TABLE raw_tableau_cell IS 'Lossless typed dump of every normalized Tableau worksheet cell. row_num and col_num are zero-based; raw JSON and source checksums remain available.';

CREATE TABLE observation (
    source_id VARCHAR NOT NULL,
    state_id VARCHAR NOT NULL,
    worksheet_index INTEGER NOT NULL,
    row_num INTEGER NOT NULL,
    field_key VARCHAR NOT NULL,
    field_id VARCHAR NOT NULL,
    period_year INTEGER,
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
COMMENT ON COLUMN observation.period_year IS 'Year detected in a year field or inherited from the filter state; NULL when no explicit year is published.';
COMMENT ON COLUMN observation.region_id IS 'Canonical region for exact recognized region labels; NULL for every other value.';
COMMENT ON COLUMN observation.label_hy IS 'Armenian-containing source label selected from value/alias for translation; NULL for numeric or non-Armenian values.';
COMMENT ON COLUMN observation.value_number IS 'Numeric Tableau value or a strictly parsed numeric string with optional comma grouping. Percent-formatted strings and ranges are not parsed; no scaling is applied.';

CREATE TABLE translation (
    text_id VARCHAR PRIMARY KEY,
    hy VARCHAR NOT NULL UNIQUE,
    en VARCHAR,
    ru VARCHAR,
    method VARCHAR,
    reviewed BOOLEAN NOT NULL DEFAULT FALSE
);
COMMENT ON TABLE translation IS 'Persistent Armenian-English-Russian translation memory. Machine translations are marked and are not represented as human-reviewed.';

CREATE TABLE qc_missing_translation (
    hy VARCHAR PRIMARY KEY,
    missing_en BOOLEAN NOT NULL,
    missing_ru BOOLEAN NOT NULL
);
COMMENT ON TABLE qc_missing_translation IS 'Armenian strings still lacking an English or Russian translation in the current build.';
