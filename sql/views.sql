CREATE VIEW v_observation AS
SELECT o.source_id, o.state_id, s.extraction_method, s.selection_json AS filter_json, snap.parameters_json AS parameter_json,
       w.workbook_id, w.tableau_name AS workbook_name,
       src.title_hy AS source_title_hy, src.title_en AS source_title_en, src.title_ru AS source_title_ru,
       s.dashboard_hy, s.dashboard_en, s.dashboard_ru,
       o.worksheet_index, ws.worksheet_id, ws.worksheet_name, snap.title_text AS worksheet_title,
       snap.title_en AS worksheet_title_en, snap.title_ru AS worksheet_title_ru, snap.same_as_state_id,
       o.row_num, o.pane_index, o.field_key, f.field_caption, f.field_role,
       f.label_hy AS field_label_hy, f.label_en AS field_label_en, f.label_ru AS field_label_ru,
       o.period_year, o.period_year_basis, o.region_id, r.name_hy AS region_hy, r.name_en AS region_en, r.name_ru AS region_ru,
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
COMMENT ON VIEW v_observation IS 'All collected field observations with trilingual labels, year, region, exact filter or parameter state and source lineage.';
COMMENT ON COLUMN v_observation.filter_json IS 'Selection that defines the state: quick-filter values of a filter_value state or the parameter value of a parameter_value state.';
COMMENT ON COLUMN v_observation.worksheet_title IS 'Title of the worksheet in this state as published; it often names the indicator, the unit and the year. worksheet_title_en and worksheet_title_ru are its translations.';
COMMENT ON COLUMN v_observation.same_as_state_id IS 'First state of the source that holds exactly the same table of this worksheet; NULL when no earlier state does. The condition same_as_state_id IS NULL keeps every distinct table once, see meta_worksheet_snapshot.same_as_state_id.';
COMMENT ON COLUMN v_observation.period_year_basis IS 'mark | filter | worksheet_title | parameter | dashboard_text | source_title: where period_year comes from, see observation.period_year_basis.';
COMMENT ON COLUMN v_observation.parameter_json IS 'Dashboard parameters that the worksheet depends on and their value in this snapshot, including the published default.';

CREATE VIEW v_default_observation AS
SELECT * FROM v_observation
WHERE extraction_method IN ('initial', 'navigation');
COMMENT ON VIEW v_default_observation IS 'Only the initially published and directly navigated dashboard states, excluding additional filter-value and parameter-value expansions.';

CREATE VIEW v_filter_observation AS
SELECT * FROM v_observation
WHERE extraction_method = 'filter_value';
COMMENT ON VIEW v_filter_observation IS 'Additional observations collected for every published filter value and their within-worksheet combinations, for every worksheet that the filter changes.';

CREATE VIEW v_parameter_observation AS
SELECT * FROM v_observation
WHERE extraction_method = 'parameter_value';
COMMENT ON VIEW v_parameter_observation IS 'Additional observations collected for every other value of a dashboard list parameter, for every worksheet that the parameter changes.';

CREATE VIEW v_state_filter AS
SELECT f.source_id, f.state_id, f.filter_seq, f.control, f.column_name, f.column_hy,
       coalesce(ft.en, CASE WHEN f.column_hy IS NULL THEN f.column_name END) AS column_en,
       coalesce(ft.ru, CASE WHEN f.column_hy IS NULL THEN f.column_name END) AS column_ru,
       f.global_field_name, f.value, f.value_hy,
       coalesce(vt.en, CASE WHEN f.value_hy IS NULL THEN f.value END) AS value_en,
       coalesce(vt.ru, CASE WHEN f.value_hy IS NULL THEN f.value END) AS value_ru
FROM state_filter f
LEFT JOIN translation ft ON ft.hy = f.column_hy
LEFT JOIN translation vt ON vt.hy = f.value_hy;
COMMENT ON VIEW v_state_filter IS 'Filter combinations and parameter values with English and Russian labels where translations are available; values without Armenian text are shown as published.';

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
COMMENT ON VIEW v_source_inventory IS 'Coverage and collection counts for each NIH-linked dashboard page.';

CREATE VIEW v_workbook_inventory AS
SELECT w.workbook_id, w.tableau_name, w.last_published_at,
       (SELECT count(*) FROM meta_source s WHERE s.workbook_id = w.workbook_id) AS source_pages,
       (SELECT count(*) FROM meta_state s WHERE s.workbook_id = w.workbook_id) AS states,
       (SELECT count(*) FROM meta_worksheet ws WHERE ws.workbook_id = w.workbook_id) AS logical_worksheets,
       (SELECT count(*) FROM observation o JOIN meta_source s USING (source_id)
        WHERE s.workbook_id = w.workbook_id) AS observations
FROM meta_workbook w;
COMMENT ON VIEW v_workbook_inventory IS 'Logical workbook coverage after shared-link resolution and consolidation of pages sharing a workbook.';

CREATE VIEW qc_title_year_conflict AS
SELECT snap.source_id, snap.state_id, snap.worksheet_index, snap.title_text, snap.title_year,
       min(o.period_year) AS first_year, max(o.period_year) AS last_year
FROM meta_worksheet_snapshot snap
JOIN observation o USING (source_id, state_id, worksheet_index)
WHERE snap.title_year IS NOT NULL AND o.period_year_basis IN ('mark', 'filter')
GROUP BY ALL
HAVING min(o.period_year) <> snap.title_year OR max(o.period_year) <> snap.title_year;
COMMENT ON VIEW qc_title_year_conflict IS 'Worksheet snapshots whose title states one year while their marks or the year filter of their state give another; the year of the mark or filter is kept.';

CREATE VIEW qc_parameter_year_conflict AS
SELECT snap.source_id, snap.state_id, snap.worksheet_index, snap.parameter_year, min(o.period_year) AS stated_year,
       min(o.period_year_basis) AS stated_basis
FROM meta_worksheet_snapshot snap
JOIN observation o USING (source_id, state_id, worksheet_index)
WHERE snap.parameter_year IS NOT NULL AND o.period_year_basis IN ('mark', 'filter', 'worksheet_title')
GROUP BY ALL
HAVING min(o.period_year) = max(o.period_year) AND min(o.period_year) <> snap.parameter_year;
COMMENT ON VIEW qc_parameter_year_conflict IS 'Worksheet snapshots whose marks, year filter or title state one single year while the year parameter gives another; the stated year is kept. A worksheet whose marks carry several years is not compared.';

CREATE VIEW qc_summary AS
SELECT 'source_pages' AS check_name,
       CASE WHEN count(*) > 0 AND count(*) = count(snap.source_id) AND count(*) = count(init.source_id) THEN 'PASS' ELSE 'ERROR' END AS status,
       count(*)::VARCHAR || ' NIH-linked dashboard pages in the catalogue; ' || count(init.source_id)::VARCHAR ||
       ' collected with their initial state' AS details
FROM meta_source src
LEFT JOIN meta_snapshot snap USING (source_id)
LEFT JOIN meta_state init ON init.source_id = src.source_id AND init.state_id = 'initial'
UNION ALL
SELECT 'canonical_workbooks',
       CASE WHEN count(*) > 0 AND (SELECT count(*) FROM meta_source WHERE workbook_id NOT IN (SELECT workbook_id FROM meta_workbook)) = 0
            THEN 'PASS' ELSE 'ERROR' END,
       count(*)::VARCHAR || ' canonical workbooks behind ' || (SELECT count(*) FROM meta_source)::VARCHAR || ' pages'
FROM meta_workbook
UNION ALL
SELECT 'raw_cell_cardinality',
       CASE WHEN (SELECT count(*) FROM raw_tableau_cell) = (SELECT sum(cell_count) FROM meta_worksheet_snapshot)
            THEN 'PASS' ELSE 'ERROR' END,
       (SELECT count(*) FROM raw_tableau_cell)::VARCHAR || ' cells; expected ' ||
       (SELECT sum(cell_count) FROM meta_worksheet_snapshot)::VARCHAR
UNION ALL
SELECT 'pane_alignment', CASE WHEN count(*) = 0 THEN 'PASS' ELSE 'ERROR' END,
       count(*)::VARCHAR || ' marks whose cells or observations disagree on the pane'
FROM (SELECT source_id, state_id, worksheet_index, row_num FROM raw_tableau_cell
      GROUP BY ALL HAVING count(DISTINCT pane_index) > 1
      UNION ALL
      SELECT source_id, state_id, worksheet_index, row_num FROM observation
      GROUP BY ALL HAVING count(DISTINCT pane_index) > 1)
UNION ALL
SELECT 'filter_state_targets',
       CASE WHEN count(*) = 0 THEN 'PASS' ELSE 'ERROR' END,
       count(*)::VARCHAR || ' filter or parameter states without a worksheet'
FROM meta_state WHERE extraction_method IN ('filter_value', 'parameter_value') AND worksheet_count = 0
UNION ALL
SELECT 'empty_filter_results', CASE WHEN count(*) = 0 THEN 'PASS' ELSE 'WARN' END,
       count(*)::VARCHAR || ' filter or parameter states with zero marks; raw responses retained'
FROM meta_state WHERE extraction_method IN ('filter_value', 'parameter_value') AND row_count = 0
UNION ALL
SELECT 'skipped_filter_combinations', CASE WHEN coalesce(sum(skipped_combination_count), 0) = 0 THEN 'PASS' ELSE 'WARN' END,
       coalesce(sum(skipped_combination_count), 0)::VARCHAR || ' filter combinations not accepted by the server; listed in discovery.json'
FROM meta_snapshot
UNION ALL
SELECT c.check_name,
       CASE WHEN count(*) FILTER (WHERE i.severity = 'ERROR') > 0 THEN 'ERROR' WHEN count(i.severity) > 0 THEN 'WARN' ELSE 'PASS' END,
       count(i.severity)::VARCHAR || ' ' || c.subject
FROM (VALUES ('worksheet_composition', 'states that hold a worksheet outside their dashboard or miss one of its worksheets'),
             ('selection_applied', 'worksheets that report another filter or parameter value than their state'),
             ('state_effect', 'filter or parameter states with a worksheet identical to the default state'),
             ('value_coverage', 'controls with a published combination or value that has neither a state nor a recorded reason')
     ) AS c(check_name, subject)
LEFT JOIN qc_collection_issue i USING (check_name)
GROUP BY c.check_name, c.subject
UNION ALL
SELECT 'expanded_controls',
       CASE WHEN count(*) FILTER (WHERE expansion IN ('expanded', 'expanded_from_all') AND collected_value_count = 0) = 0 THEN 'PASS' ELSE 'ERROR' END,
       count(*) FILTER (WHERE control = 'filter' AND expansion = 'expanded')::VARCHAR || ' partially selected quick filters, ' ||
       count(*) FILTER (WHERE expansion = 'expanded_from_all')::VARCHAR || ' quick filters with all values selected and ' ||
       count(*) FILTER (WHERE control = 'parameter' AND expansion = 'expanded')::VARCHAR || ' parameters expanded by value; ' ||
       count(*) FILTER (WHERE expansion = 'all_selected')::VARCHAR || ' filters kept with all values selected; ' ||
       count(*) FILTER (WHERE expansion = 'not_expandable')::VARCHAR || ' controls not expandable'
FROM meta_control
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
SELECT 'year_evidence',
       CASE WHEN count(*) FILTER (WHERE (period_year IS NULL) <> (period_year_basis IS NULL)) > 0 THEN 'ERROR'
            WHEN (SELECT count(*) FROM qc_title_year_conflict) + (SELECT count(*) FROM qc_parameter_year_conflict) > 0 THEN 'WARN'
            ELSE 'PASS' END,
       count(period_year)::VARCHAR || ' observations with a year: ' ||
       count(*) FILTER (WHERE period_year_basis = 'mark')::VARCHAR || ' from a year field of the mark, ' ||
       count(*) FILTER (WHERE period_year_basis = 'filter')::VARCHAR || ' from a year filter, ' ||
       count(*) FILTER (WHERE period_year_basis = 'worksheet_title')::VARCHAR || ' from the worksheet title, ' ||
       count(*) FILTER (WHERE period_year_basis = 'parameter')::VARCHAR || ' from the year parameter, ' ||
       count(*) FILTER (WHERE period_year_basis = 'dashboard_text')::VARCHAR || ' from a dashboard text and ' ||
       count(*) FILTER (WHERE period_year_basis = 'source_title')::VARCHAR || ' from the page title; ' ||
       count(*) FILTER (WHERE period_year IS NULL)::VARCHAR || ' without a year; ' ||
       (SELECT count(*) FROM qc_title_year_conflict)::VARCHAR || ' worksheet snapshots whose title states another year than their marks or filter; ' ||
       (SELECT count(*) FROM qc_parameter_year_conflict)::VARCHAR || ' whose year parameter gives another year than the one they state'
FROM observation
UNION ALL
SELECT 'observation_values', 'PASS',
       count(*)::VARCHAR || ' observations, including ' || count(o.value_number)::VARCHAR || ' numeric values'
FROM observation o
UNION ALL
SELECT 'collection_states', 'PASS',
       count(*)::VARCHAR || ' states: ' || count(*) FILTER (WHERE extraction_method = 'filter_value')::VARCHAR ||
       ' filter-value, ' || count(*) FILTER (WHERE extraction_method = 'parameter_value')::VARCHAR || ' parameter-value, ' || count(*) FILTER (WHERE extraction_method = 'navigation')::VARCHAR || ' navigation, ' ||
       count(*) FILTER (WHERE extraction_method = 'initial')::VARCHAR || ' initial'
FROM meta_state
UNION ALL
SELECT 'repeated_tables', 'PASS',
       count(same_as_state_id)::VARCHAR || ' of ' || count(*)::VARCHAR ||
       ' worksheet snapshots hold the same table as an earlier state of their source; ' ||
       count(*) FILTER (WHERE same_as_state_id IS NOT NULL AND row_count = 0)::VARCHAR || ' of them are empty'
FROM meta_worksheet_snapshot;
COMMENT ON VIEW qc_summary IS 'Source coverage, lossless-cell, pane-alignment, worksheet-composition, selection, value-coverage, translation and observation checks.';
