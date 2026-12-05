CREATE VIEW v_observation AS
SELECT o.source_id, o.state_id, s.extraction_method, s.selection_json AS filter_json,
       w.workbook_id, w.tableau_name AS workbook_name,
       src.title_hy AS source_title_hy, src.title_en AS source_title_en, src.title_ru AS source_title_ru,
       s.dashboard_hy, s.dashboard_en, s.dashboard_ru,
       o.worksheet_index, ws.worksheet_id, ws.worksheet_name,
       o.row_num, o.field_key, f.field_caption,
       f.label_hy AS field_label_hy, f.label_en AS field_label_en, f.label_ru AS field_label_ru,
       o.period_year, o.region_id, r.name_hy AS region_hy, r.name_en AS region_en, r.name_ru AS region_ru,
       o.value_kind, o.value_number, o.value_text, o.value_bool, o.alias_text, o.text_raw,
       o.label_hy, t.en AS label_en, t.ru AS label_ru,
       snap.local_path AS snapshot_file, src.tableau_url, src.blog_url
FROM observation o
JOIN meta_source src USING (source_id)
JOIN meta_workbook w USING (workbook_id)
JOIN meta_state s USING (source_id, state_id, workbook_id)
JOIN meta_worksheet_snapshot snap USING (source_id, state_id, worksheet_index)
JOIN meta_worksheet ws ON ws.worksheet_id = snap.worksheet_id AND ws.workbook_id = w.workbook_id
JOIN dim_field f ON f.field_id = o.field_id AND f.workbook_id = w.workbook_id
LEFT JOIN dim_region r USING (region_id)
LEFT JOIN translation t ON t.hy = o.label_hy;
COMMENT ON VIEW v_observation IS 'All collected field observations with trilingual labels, year, region, exact filter state and source lineage.';

CREATE VIEW v_default_observation AS
SELECT * FROM v_observation
WHERE extraction_method IN ('initial', 'navigation');
COMMENT ON VIEW v_default_observation IS 'Only the initially published and directly navigated dashboard states, excluding additional filter-value expansions.';

CREATE VIEW v_filter_observation AS
SELECT * FROM v_observation
WHERE extraction_method = 'filter_value';
COMMENT ON VIEW v_filter_observation IS 'Additional observations collected for every published filter value and their within-worksheet combinations.';

CREATE VIEW v_state_filter AS
SELECT f.source_id, f.state_id, f.filter_seq, f.column_hy, ft.en AS column_en, ft.ru AS column_ru,
       f.global_field_name, f.value_hy, vt.en AS value_en, vt.ru AS value_ru
FROM state_filter f
LEFT JOIN translation ft ON ft.hy = f.column_hy
LEFT JOIN translation vt ON vt.hy = f.value_hy;
COMMENT ON VIEW v_state_filter IS 'Filter combinations with English and Russian labels where translations are available.';

CREATE VIEW v_source_inventory AS
SELECT src.source_id, src.workbook_id, src.title_hy, src.title_en, src.title_ru, src.tableau_url, src.blog_url,
       snap.fetched_at, snap.state_count, snap.worksheet_count, snap.row_count AS worksheet_rows,
       (SELECT count(*) FROM raw_tableau_cell c WHERE c.source_id = src.source_id) AS raw_cells,
       (SELECT count(*) FROM observation o WHERE o.source_id = src.source_id) AS observations,
       (SELECT count(*) FROM observation o WHERE o.source_id = src.source_id AND o.value_number IS NOT NULL) AS numeric_observations,
       (SELECT count(DISTINCT o.period_year) FROM observation o WHERE o.source_id = src.source_id AND o.period_year IS NOT NULL) AS years,
       (SELECT min(o.period_year) FROM observation o WHERE o.source_id = src.source_id) AS first_year,
       (SELECT max(o.period_year) FROM observation o WHERE o.source_id = src.source_id) AS last_year
FROM meta_source src
JOIN meta_snapshot snap USING (source_id);
COMMENT ON VIEW v_source_inventory IS 'Coverage and collection counts for each of the 15 NIH-linked dashboard pages.';

CREATE VIEW v_workbook_inventory AS
SELECT w.workbook_id, w.tableau_name, w.last_published_at,
       (SELECT count(*) FROM meta_source s WHERE s.workbook_id = w.workbook_id) AS source_pages,
       (SELECT count(*) FROM meta_state s WHERE s.workbook_id = w.workbook_id) AS states,
       (SELECT count(*) FROM meta_worksheet ws WHERE ws.workbook_id = w.workbook_id) AS logical_worksheets,
       (SELECT count(*) FROM observation o JOIN meta_source s USING (source_id)
        WHERE s.workbook_id = w.workbook_id) AS observations
FROM meta_workbook w;
COMMENT ON VIEW v_workbook_inventory IS 'Logical workbook coverage after shared-link resolution and consolidation of pages sharing a workbook.';

CREATE VIEW qc_summary AS
SELECT 'source_pages' AS check_name,
       CASE WHEN count(*) = 15 THEN 'PASS' ELSE 'ERROR' END AS status,
       count(*)::VARCHAR || ' NIH-linked dashboard pages; expected 15' AS details
FROM meta_source
UNION ALL
SELECT 'canonical_workbooks', CASE WHEN count(*) = 11 THEN 'PASS' ELSE 'ERROR' END,
       count(*)::VARCHAR || ' canonical workbooks; expected 11' FROM meta_workbook
UNION ALL
SELECT 'raw_cell_cardinality',
       CASE WHEN (SELECT count(*) FROM raw_tableau_cell) = (SELECT sum(row_count * column_count) FROM meta_worksheet_snapshot)
            THEN 'PASS' ELSE 'ERROR' END,
       (SELECT count(*) FROM raw_tableau_cell)::VARCHAR || ' cells; expected ' ||
       (SELECT sum(row_count * column_count) FROM meta_worksheet_snapshot)::VARCHAR
UNION ALL
SELECT 'filter_state_targets',
       CASE WHEN count(*) = 0 THEN 'PASS' ELSE 'ERROR' END,
       count(*)::VARCHAR || ' filter states without their target worksheet'
FROM meta_state WHERE extraction_method = 'filter_value' AND worksheet_count = 0
UNION ALL
SELECT 'empty_filter_results', CASE WHEN count(*) <= 1 THEN 'PASS' ELSE 'WARN' END,
       count(*)::VARCHAR || ' filter states with zero observations; raw response retained (Bnakan ach absolute value)'
FROM meta_state WHERE extraction_method = 'filter_value' AND row_count = 0
UNION ALL
SELECT 'english_translation_coverage',
       CASE WHEN count(*) = 0 THEN 'PASS' ELSE 'WARN' END,
       count(*)::VARCHAR || ' Armenian strings missing English translation'
FROM qc_missing_translation WHERE missing_en
UNION ALL
SELECT 'russian_translation_coverage',
       CASE WHEN count(*) = 0 THEN 'PASS' ELSE 'WARN' END,
       count(*)::VARCHAR || ' Armenian strings missing Russian translation'
FROM qc_missing_translation WHERE missing_ru
UNION ALL
SELECT 'year_domain', CASE WHEN count(*) = 0 THEN 'PASS' ELSE 'ERROR' END,
       count(*)::VARCHAR || ' derived years outside 2000-2100'
FROM observation WHERE period_year < 2000 OR period_year > 2100
UNION ALL
SELECT 'observation_values', 'PASS',
       count(*)::VARCHAR || ' observations, including ' || count(o.value_number)::VARCHAR || ' numeric values'
FROM observation o
UNION ALL
SELECT 'collection_states', 'PASS',
       count(*)::VARCHAR || ' states: ' || count(*) FILTER (WHERE extraction_method = 'filter_value')::VARCHAR ||
       ' filter-value, ' || count(*) FILTER (WHERE extraction_method = 'navigation')::VARCHAR || ' navigation, ' ||
       count(*) FILTER (WHERE extraction_method = 'initial')::VARCHAR || ' initial'
FROM meta_state;
COMMENT ON VIEW qc_summary IS 'Source cardinality, lossless-cell, filter-target, translation and observation checks.';
