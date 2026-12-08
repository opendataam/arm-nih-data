import csv
import unittest
from unittest import mock

import duckdb
from fake_tableau import REGIONS, TEXTS, TITLES, FakeTableau, collect, source_record, workspace

from arm_nih_data import config, translations
from arm_nih_data.build import (
    build,
    inherited_year,
    number_format,
    observation_number,
    period_year,
    region_id,
    repeated_snapshots,
    row_year,
    state_year,
    stated_year,
    value_signature,
    year_offsets,
    year_parameter,
)
from arm_nih_data.utils import read_json, sha256_file, write_json


class NumberTest(unittest.TestCase):
    def test_typed_numbers_are_kept_and_other_types_are_not_numbers(self):
        self.assertEqual(observation_number(7), 7.0)
        self.assertEqual(observation_number(0.25), 0.25)
        for value in (True, None, float("nan"), float("inf"), "", "n/a", "10-14", "C50"):
            self.assertIsNone(observation_number(value), value)

    def test_plain_integers_are_parsed_in_every_convention(self):
        for convention in ("dot", "comma", "mixed"):
            self.assertEqual(observation_number(" 2016 ", convention), 2016.0)
            self.assertEqual(observation_number("-3", convention), -3.0)

    def test_decimal_point_convention(self):
        self.assertEqual(observation_number("27,754", "dot"), 27754.0)
        self.assertEqual(observation_number("1,234,567.5", "dot"), 1234567.5)
        self.assertEqual(observation_number("4.94", "dot"), 4.94)
        for value in ("1 560", "28,82", "12,3456", "50.00%"):
            self.assertIsNone(observation_number(value, "dot"), value)

    def test_decimal_comma_convention(self):
        self.assertEqual(observation_number("1 560", "comma"), 1560.0)
        self.assertEqual(observation_number("12 345,5", "comma"), 12345.5)
        self.assertEqual(observation_number("28,82", "comma"), 28.82)
        # The string that the decimal-point convention reads as 1234.
        self.assertEqual(observation_number("1,234", "comma"), 1.234)
        for value in ("4.94", "1,234,567", "28,82%"):
            self.assertIsNone(observation_number(value, "comma"), value)

    def test_mixed_convention_parses_no_separators(self):
        for value in ("1,234", "4.94", "1 560", "28,82"):
            self.assertIsNone(observation_number(value, "mixed"), value)

    def test_convention_is_decided_by_unambiguous_strings(self):
        self.assertEqual(number_format(["27,754", "4.94", "Lori"]), "dot")
        self.assertEqual(number_format(["1 560", "x"]), "comma")
        self.assertEqual(number_format(["28,82%"]), "comma")
        self.assertEqual(number_format(["0,5", "12.75%"]), "mixed")
        self.assertEqual(number_format(["1,234,567"]), "dot")

    def test_ambiguous_strings_keep_the_default_convention(self):
        self.assertEqual(number_format([]), "dot")
        self.assertEqual(number_format(["1,234", "12.500", "2024", "10-14"]), "dot")


class ContextTest(unittest.TestCase):
    def test_year_is_read_from_year_fields_only(self):
        self.assertEqual(row_year("Year", "Year", 2024, None, None), 2024)
        self.assertEqual(row_year("Թվական", "Թվական", "2021", "2021", None), 2021)
        self.assertEqual(row_year("yr", "SUM(Yr)", 2019.0, None, None), 2019)
        self.assertEqual(row_year("Cases", "SUM(Cases)", 2024, None, 2020), 2020)
        self.assertEqual(row_year("Year", "Year", 20245, None, None), None)
        self.assertEqual(row_year("Year", "Year", "2020-2024", None, 2023), 2023)

    def test_column_named_by_a_year_dates_its_value(self):
        self.assertEqual(row_year("2010թ", "2010թ", 224.0, None, None), 2010)
        self.assertEqual(row_year("2025", "2025", 1236.0, None, None), 2025)
        self.assertEqual(row_year("sum:2024թ․", "SUM(2024թ․)", None, None, 2020), 2024)
        # A name that only contains a year, or a range of years, states no year of the value.
        self.assertEqual(row_year("Plan 2025", "Plan 2025", 5, None, None), None)
        self.assertEqual(row_year("2020-2025", "2020-2025", 5, None, 2023), 2023)
        self.assertEqual(row_year("20255", "20255", 5, None, None), None)

    def test_year_label_with_the_armenian_year_mark_dates_its_row(self):
        # Published aliases read «2022», but a year without an alias keeps its label «2023թ».
        self.assertEqual(row_year("Թվական", "Թվական", "2022թ", "2022", None), 2022)
        self.assertEqual(row_year("Թվական", "Թվական", "2023թ", "2023թ", None), 2023)
        self.assertEqual(row_year("Թվական", "Թվական", "2024 թ․", None, None), 2024)
        # A range of years is no year of the row.
        self.assertEqual(row_year("Տարեթվեր", "Տարեթվեր", "2003-2005", "2003-2005", None), None)

    def test_region_is_recognized_from_exact_labels(self):
        self.assertEqual(region_id("Երևան"), "yerevan")
        self.assertEqual(region_id(None, "Լոռի / Lori"), "lori")
        self.assertEqual(region_id("  Վայոց   ձոր "), "vayots_dzor")
        self.assertIsNone(region_id("Երևանի հիվանդանոց", 12, None))

    def test_only_a_quick_filter_gives_a_state_its_year(self):
        selection = [{"column": "Year", "value": "2021"}]
        self.assertEqual(state_year({"extraction_method": "filter_value", "selection": selection}), 2021)
        self.assertIsNone(state_year({"extraction_method": "parameter_value", "selection": selection}))
        self.assertIsNone(state_year({"extraction_method": "filter_value", "selection": [{"value": REGIONS[0]}]}))
        self.assertIsNone(state_year({"extraction_method": "initial"}))

    def test_title_states_a_year_only_when_it_names_exactly_one(self):
        self.assertEqual(stated_year("Մահերը ԱՇՀՀ–ից մարզերում\nDeaths from CSD in regions, 2025\n\n"), 2025)
        self.assertEqual(stated_year("Բուժման տեսակները 2023թ․"), 2023)
        self.assertEqual(stated_year("Թերապևտների թիվը մարզերում.2025"), 2025)
        self.assertEqual(stated_year("Հիվանդացություն, 2025\nIncidence, 2025"), 2025)
        for title in ("Deaths from CSD, 2010-2025", "Ըստ տարիների, 2010-2024\nBy year, 2010-2025", "per 100000 residents",
                      "Sheet 20251", "", None):
            self.assertIsNone(stated_year(title), title)

    def test_dashboard_text_gives_a_year_only_as_a_period_within_one_year(self):
        self.assertEqual(period_year(["տեստավորման փուլ\nԺամանակահատված՝ 01/01/2025-01/09/2025"]), 2025)
        self.assertEqual(period_year(["Notes", "Period: 1.1.2024 – 30.6.2024"]), 2024)
        # The year of publication, a range of years and a period over two years are not the year of the data.
        for texts in (["Երևան 2026թ․"], ["2020-2025թթ․"], ["01/07/2024-30/06/2025"],
                      ["01/01/2024-01/09/2024", "01/01/2025-01/09/2025"], [], None):
            self.assertIsNone(period_year(texts), texts)

    def test_most_specific_statement_gives_the_year(self):
        self.assertEqual(inherited_year(2021, 2025, 2023, 2024, 2022), (2021, "filter"))
        self.assertEqual(inherited_year(None, 2025, 2023, 2024, 2022), (2025, "worksheet_title"))
        self.assertEqual(inherited_year(None, None, 2023, 2024, 2022), (2023, "parameter"))
        self.assertEqual(inherited_year(None, None, None, 2024, 2022), (2024, "dashboard_text"))
        self.assertEqual(inherited_year(None, None, None, None, 2022), (2022, "source_title"))
        self.assertEqual(inherited_year(None, None, None, None, None), (None, None))

    def test_worksheets_that_show_the_same_values_have_the_same_signature(self):
        self.assertEqual(value_signature({"data": [[3, "a"], [None, 1.5]]}), (1.5, 3.0))
        self.assertEqual(value_signature({"data": [[1.5, "other name", 3]]}), (1.5, 3.0))
        self.assertEqual(value_signature({"data": [["b", None], ["a", True]]}), ("a", "b"))
        self.assertEqual(value_signature({"data": []}), ())

    def test_worksheet_that_repeats_another_with_a_delay_shows_an_earlier_year(self):
        current = {2023: (10.0,), 2024: (20.0,), 2025: (30.0,)}
        previous = {2023: (5.0,), 2024: (10.0,), 2025: (20.0,)}
        before = {2023: (), 2024: (5.0,), 2025: (10.0,)}
        # The names say nothing: a delay is read from the values, also through another delayed worksheet.
        self.assertEqual(year_offsets({"now": current, "copy (2)": previous, "copy (3)": before, "table": {2023: (1.0, 2.0), 2025: (3.0,)}}),
                         {"now": 0, "copy (2)": -1, "copy (3)": -2, "table": 0})

    def test_delay_needs_two_different_sets_of_values_and_no_exception(self):
        current = {2023: (10.0,), 2024: (20.0,), 2025: (30.0,)}
        flat = {2023: (7.0,), 2024: (7.0,), 2025: (7.0,)}
        # A worksheet named as relative gets no year from the parameter unless its values confirm the delay.
        self.assertEqual(year_offsets({"now": current, "now -1": {2024: (10.0,), 2025: (99.0,)}, "once -1-": {2025: (20.0,)},
                                       "flat": flat, "flat -1 ": dict(flat)}),
                         {"now": 0, "now -1": None, "once -1-": None, "flat": 0, "flat -1 ": None})
        # Two worksheets that repeat each other show no order of years.
        odd = {2022: (1.0,), 2023: (2.0,), 2024: (1.0,), 2025: (2.0,)}
        even = {2022: (2.0,), 2023: (1.0,), 2024: (2.0,), 2025: (1.0,)}
        self.assertEqual(year_offsets({"odd": odd, "even": even}), {"odd": None, "even": None})

    def test_snapshot_that_repeats_an_earlier_table_names_the_first_state(self):
        def record(state_id, worksheet, checksum, index=0):
            return {"state_id": state_id, "worksheet_name": worksheet, "worksheet_index": index, "sha256": checksum}

        manifest = {"states": [{"state_id": state_id} for state_id in ("initial", "code_b", "code_a", "name_a", "name_b")],
                    # The worksheet records are not in the order of collection.
                    "worksheets": [record("name_a", "table", "A"), record("name_b", "table", "B"), record("code_a", "table", "A"),
                                   record("code_b", "table", "B"), record("initial", "table", "all"),
                                   record("initial", "other", "A", 1), record("name_a", "other", "A", 1)]}
        self.assertEqual(repeated_snapshots(manifest), {("name_a", 0): "code_a", ("name_b", 0): "code_b", ("name_a", 1): "initial"})

    def test_year_parameter_is_the_only_parameter_set_to_several_years(self):
        def manifest(*parameters):
            return {"worksheets": [{"parameters": [{"global_field_name": name, "value": value}]} for name, value in parameters]}

        year, top = "[Parameters].[Year]", "[Parameters].[Top]"
        self.assertEqual(year_parameter(manifest((year, "2024"), (year, "2025"), (top, "10"), (top, "20"))), year)
        self.assertEqual(year_parameter(manifest((year, "2025"), (top, "10"))), None)
        self.assertEqual(year_parameter(manifest((top, "10"), (top, "2025"))), None)
        self.assertEqual(year_parameter(manifest((year, "2024"), (year, "2025"), (top, "2020"), (top, "2021"))), None)


class BuildTest(unittest.TestCase):
    def query(self, sql: str) -> list[tuple]:
        connection = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
        try:
            return connection.execute(sql).fetchall()
        finally:
            connection.close()

    def test_database_holds_every_state_cell_and_mark(self):
        with workspace():
            collect()
            build()
            self.assertEqual(self.query("SELECT extraction_method, count(*) FROM meta_state GROUP BY ALL ORDER BY 1"),
                             [("filter_value", 4), ("initial", 1), ("navigation", 1), ("parameter_value", 2)])
            manifest = read_json(config.CATALOG_DIR / "tableau.json")[0]
            self.assertEqual(self.query("SELECT count(*) FROM raw_tableau_cell"), [(manifest["cell_count"],)])
            self.assertEqual(self.query("SELECT count(*) FROM meta_worksheet_snapshot"), [(15,)])
            self.assertEqual(self.query("SELECT status, count(*) FROM qc_summary WHERE status = 'ERROR' GROUP BY ALL"), [])
            self.assertEqual(self.query("SELECT count(*) FROM qc_collection_issue"), [(0,)])
            self.assertEqual(self.query("SELECT control, expansion, count(*) FROM meta_control GROUP BY ALL ORDER BY 1, 2"),
                             [("filter", "expanded", 2), ("filter", "expanded_from_all", 1), ("parameter", "expanded", 1)])
            expanded = ("2 partially selected quick filters, 1 quick filters with all values selected and 1 parameters expanded by value; "
                        "0 filters kept with all values selected; 0 controls not expandable")
            self.assertEqual(self.query("SELECT details FROM qc_summary WHERE check_name = 'expanded_controls'"), [(expanded,)])
            self.assertFalse(list(config.DATA_DIR.glob("*.building.duckdb")))

    def test_marks_of_different_panes_are_never_joined(self):
        with workspace():
            collect()
            build()
            pairs = self.query("""
                SELECT region.pane_index, region.region_id, measure.field_key, measure.value_number
                FROM observation region JOIN observation measure USING (source_id, state_id, worksheet_index, row_num)
                WHERE region.state_id = 'navigation_001' AND region.field_key = 'Region' AND measure.field_key <> 'Region'
                ORDER BY region.row_num""")
            self.assertEqual(pairs, [(0, "yerevan", "Cases", 100.0), (0, "lori", "Cases", 200.0), (0, "shirak", "Cases", 300.0),
                                     (1, "shirak", "Rate", 3.5), (1, "lori", "Rate", 2.5), (1, "yerevan", "Rate", 1.5)])
            self.assertEqual(self.query("SELECT pane_count, row_count, cell_count FROM meta_worksheet_snapshot "
                                        "WHERE state_id = 'navigation_001'"), [(2, 6, 12)])

    def test_filter_and_parameter_states_keep_their_own_values(self):
        with workspace():
            collect()
            build()
            cases = self.query("""
                SELECT state_id, period_year, value_number FROM v_observation
                WHERE worksheet_name = 'trend' AND field_key = 'Cases' AND row_num = 1 ORDER BY state_id""")
            self.assertEqual(cases, [("filter_initial_01_001", 2025, 225.0), ("filter_initial_01_002", 2025, 325.0),
                                     ("initial", 2025, 125.0), ("parameter_initial_00_000", 2023, 123.0),
                                     ("parameter_initial_00_001", 2024, 124.0)])
            self.assertEqual(self.query("SELECT DISTINCT region_id FROM v_filter_observation WHERE worksheet_name = 'share' "
                                        "ORDER BY 1"), [("lori",), ("shirak",)])
            self.assertEqual(self.query("SELECT state_id, control, column_name, value, value_hy FROM state_filter ORDER BY 1"), [
                ("filter_initial_00_00_000", "filter", "Sex", "Female", None),
                ("filter_initial_00_00_001", "filter", "Sex", "Male", None),
                ("filter_initial_01_001", "filter", "Region", REGIONS[1], REGIONS[1]),
                ("filter_initial_01_002", "filter", "Region", REGIONS[2], REGIONS[2]),
                ("parameter_initial_00_000", "parameter", "Year", "2023", None),
                ("parameter_initial_00_001", "parameter", "Year", "2024", None)])
            # A value of a filter that publishes all values selected is a state of its own and holds only the marks of that value.
            self.assertEqual(self.query("""
                SELECT state_id, sum(value_number) FROM v_filter_observation
                WHERE worksheet_name = 'by sex' AND field_key = 'Cases' GROUP BY ALL ORDER BY 1"""),
                             [("filter_initial_00_00_000", 10.0), ("filter_initial_00_00_001", 12.0)])
            # The year of a parameter is not a year of the state: it depends on the worksheet, see parameter_year.
            self.assertEqual(self.query("SELECT DISTINCT state_year FROM meta_state"), [(None,)])
            self.assertEqual(self.query("""
                SELECT DISTINCT json_extract_string(parameter_json, '$[0].value') FROM v_parameter_observation ORDER BY 1"""),
                             [("2023",), ("2024",)])
            self.assertEqual(self.query("SELECT count(*) FROM v_default_observation WHERE state_id LIKE 'parameter%'"), [(0,)])

    def test_year_comes_from_the_most_specific_published_statement(self):
        with workspace():
            collect()
            build()
            self.assertEqual(self.query("""
                SELECT worksheet_name, extraction_method, period_year, period_year_basis, count(*) FROM v_observation
                GROUP BY ALL ORDER BY 1, 2, 3"""), [
                ("by sex", "filter_value", None, None, 4), ("by sex", "initial", None, None, 4),
                ("map", "navigation", 2024, "dashboard_text", 12),
                ("share", "filter_value", 2025, "worksheet_title", 4), ("share", "initial", 2025, "worksheet_title", 2),
                ("total", "initial", 2025, "worksheet_title", 1),
                ("total", "parameter_value", 2023, "worksheet_title", 1), ("total", "parameter_value", 2024, "worksheet_title", 1),
                ("trend", "filter_value", 2024, "mark", 4), ("trend", "filter_value", 2025, "mark", 4),
                ("trend", "initial", 2024, "mark", 2), ("trend", "initial", 2025, "mark", 2),
                ("trend", "parameter_value", 2022, "mark", 2), ("trend", "parameter_value", 2023, "mark", 4),
                ("trend", "parameter_value", 2024, "mark", 2)])
            self.assertEqual(self.query("SELECT DISTINCT title_text, title_year FROM meta_worksheet_snapshot ORDER BY 1 NULLS FIRST"), [
                (None, None), ("Cases by sex", None), ("Cases, 2010-2025", None), ("Share of cases by region, 2025", 2025),
                ("Total, 2023", 2023), ("Total, 2024", 2024), ("Total, 2025", 2025)])
            self.assertEqual(self.query("SELECT DISTINCT dashboard_texts_json, text_year FROM meta_state ORDER BY 1"), [
                ('["Demo dashboard", "Source: demo data"]', None), ('["Period: 01/01/2024-01/09/2024"]', 2024)])
            self.assertEqual(self.query("SELECT DISTINCT worksheet_title FROM v_observation WHERE worksheet_name = 'share'"),
                             [("Share of cases by region, 2025",)])
            evidence = ("41 observations with a year: 20 from a year field of the mark, 0 from a year filter, 9 from the worksheet title, "
                        "0 from the year parameter, 12 from a dashboard text and 0 from the page title; 8 without a year; "
                        "0 worksheet snapshots whose title states another year than their marks or filter; "
                        "0 whose year parameter gives another year than the one they state")
            self.assertEqual(self.query("SELECT status, details FROM qc_summary WHERE check_name = 'year_evidence'"), [("PASS", evidence)])

    def test_page_title_dates_what_nothing_more_specific_dates(self):
        with workspace():
            write_json(config.CATALOG_DIR / "sources.json", [{**source_record("page"), "title_hy": "Ցուցանիշներ (2022թ․)"}])
            collect()
            build()
            self.assertEqual(self.query("SELECT title_year FROM meta_source"), [(2022,)])
            self.assertEqual(self.query("""
                SELECT DISTINCT worksheet_name, period_year, period_year_basis FROM v_observation
                WHERE worksheet_name IN ('by sex', 'map', 'share') ORDER BY 1"""),
                             [("by sex", 2022, "source_title"), ("map", 2024, "dashboard_text"), ("share", 2025, "worksheet_title")])

    def test_title_that_contradicts_the_marks_is_reported_and_not_used(self):
        with workspace():
            collect()
            manifests = read_json(config.CATALOG_DIR / "tableau.json")
            for record in manifests[0]["worksheets"]:
                if (record["state_id"], record["worksheet_name"]) == ("initial", "trend"):
                    record["title"] = "Cases, 2020"
            write_json(config.CATALOG_DIR / "tableau.json", manifests)
            build()
            self.assertEqual(self.query("SELECT state_id, title_year, first_year, last_year FROM qc_title_year_conflict"),
                             [("initial", 2020, 2024, 2025)])
            self.assertEqual(self.query("SELECT status FROM qc_summary WHERE check_name = 'year_evidence'"), [("WARN",)])
            self.assertEqual(self.query("SELECT DISTINCT period_year_basis FROM v_observation WHERE worksheet_name = 'trend'"), [("mark",)])

    def test_every_table_of_the_demo_workbook_is_published_once(self):
        with workspace():
            collect()
            build()
            self.assertEqual(self.query("SELECT DISTINCT same_as_state_id FROM v_observation"), [(None,)])
            snapshots = self.query("SELECT count(*) FROM meta_worksheet_snapshot")[0][0]
            self.assertEqual(self.query("SELECT status, details FROM qc_summary WHERE check_name = 'repeated_tables'"), [
                ("PASS", f"0 of {snapshots} worksheet snapshots hold the same table as an earlier state of their source; 0 of them are empty")])

    def test_year_parameter_dates_the_worksheets_that_it_changes(self):
        with workspace():
            collect(factory=lambda: FakeTableau(relative=True))
            build()
            # `count -1` shows for every selected year what `count` shows a year earlier, so it is a year behind.
            # The parameter offers no 2022, so the year before 2023 is not given.
            self.assertEqual(self.query("""
                SELECT worksheet_name, extraction_method, period_year, period_year_basis, value_number FROM v_observation
                WHERE worksheet_name LIKE 'count%' ORDER BY 1, 3 NULLS FIRST"""), [
                ("count", "parameter_value", 2023, "parameter", 1529.0), ("count", "parameter_value", 2024, "parameter", 1576.0),
                ("count", "initial", 2025, "parameter", 1625.0),
                ("count -1", "parameter_value", None, None, 1484.0), ("count -1", "parameter_value", 2023, "parameter", 1529.0),
                ("count -1", "initial", 2024, "parameter", 1576.0)])
            self.assertEqual(self.query("""
                SELECT DISTINCT w.worksheet_name,
                       snap.parameter_year - CAST(json_extract_string(snap.parameters_json, '$[0].value') AS INTEGER)
                FROM meta_worksheet_snapshot snap JOIN meta_worksheet w USING (worksheet_id) ORDER BY 1, 2 NULLS FIRST"""), [
                ("by sex", None), ("count", 0), ("count -1", None), ("count -1", -1), ("map", None), ("share", None),
                ("total", 0), ("trend", 0)])
            # A year that the worksheet states itself comes first: the title of `total` and the year field of `trend`.
            self.assertEqual(self.query("""
                SELECT DISTINCT worksheet_name, period_year_basis FROM v_observation
                WHERE worksheet_name IN ('total', 'trend') ORDER BY 1"""), [("total", "worksheet_title"), ("trend", "mark")])
            self.assertEqual(self.query("SELECT count(*) FROM qc_parameter_year_conflict"), [(0,)])
            self.assertEqual(self.query("SELECT status FROM qc_summary WHERE check_name = 'year_evidence'"), [("PASS",)])

    def test_year_parameter_that_contradicts_a_stated_year_is_reported_and_not_used(self):
        with workspace():
            collect()
            manifests = read_json(config.CATALOG_DIR / "tableau.json")
            for record in manifests[0]["worksheets"]:
                if (record["state_id"], record["worksheet_name"]) == ("initial", "total"):
                    record["title"] = "Total, 2020"
            write_json(config.CATALOG_DIR / "tableau.json", manifests)
            build()
            self.assertEqual(self.query("SELECT state_id, parameter_year, stated_year, stated_basis FROM qc_parameter_year_conflict"),
                             [("initial", 2025, 2020, "worksheet_title")])
            self.assertEqual(self.query("SELECT status FROM qc_summary WHERE check_name = 'year_evidence'"), [("WARN",)])
            self.assertEqual(self.query("""
                SELECT period_year, period_year_basis FROM v_observation WHERE worksheet_name = 'total' AND state_id = 'initial'"""),
                             [(2020, "worksheet_title")])

    def test_text_numbers_follow_the_convention_of_the_source(self):
        with workspace():
            collect()
            build()
            self.assertEqual(self.query("SELECT number_format FROM meta_snapshot"), [("comma",)])
            self.assertEqual(self.query("""
                SELECT state_id, value_number, alias_text, value_kind FROM v_observation WHERE worksheet_name = 'total'
                ORDER BY state_id"""), [("initial", 1025.0, "1 025", "number"), ("parameter_initial_00_000", 1023.0, "1 023", "number"),
                                        ("parameter_initial_00_001", 1024.0, "1 024", "number")])
            # A percentage is kept as published: the typed value is the number, the formatted text is never rescaled.
            self.assertEqual(self.query("SELECT value_number, alias_text FROM v_observation WHERE state_id = 'initial' "
                                        "AND field_key = 'Share'"), [(0.5, "50,0%")])

    def test_labels_are_translated_and_missing_translations_are_reported(self):
        with workspace():
            collect()
            translations.LABELS_PATH.parent.mkdir(parents=True)
            with translations.LABELS_PATH.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=translations.FIELDS)
                writer.writeheader()
                writer.writerow({"text_id": "", "hy": REGIONS[0], "en": "Yerevan", "ru": "Ереван", "method": "test", "reviewed": "false"})
            build()
            self.assertEqual(self.query(f"SELECT DISTINCT label_en, label_ru FROM v_observation WHERE label_hy = '{REGIONS[0]}'"),
                             [("Yerevan", "Ереван")])
            self.assertEqual(self.query("SELECT hy FROM qc_missing_translation ORDER BY 1"),
                             sorted([(REGIONS[1],), (REGIONS[2],), ("Ցուցանիշներ",)]))
            self.assertEqual(self.query("SELECT status FROM qc_summary WHERE check_name = 'russian_translation_coverage'"), [("WARN",)])

    def test_titles_and_dashboard_texts_are_translated(self):
        title, note, period = "Դեպքերն ըստ սեռի", "Աղբյուր՝ ցուցադրական տվյալներ", "Period: 01/01/2024-01/09/2024"
        with workspace(), mock.patch.dict(TITLES, {"by sex": f" {title}\n"}), \
                mock.patch.dict(TEXTS, {"Second": [("90", note, 0, 0), ("91", period, 0, 9)]}):
            collect()
            translations.LABELS_PATH.parent.mkdir(parents=True)
            with translations.LABELS_PATH.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=translations.FIELDS)
                writer.writeheader()
                writer.writerow({"text_id": "", "hy": title, "en": "Cases by sex", "ru": "Случаи по полу", "method": "test", "reviewed": "false"})
            build()
            self.assertEqual(self.query("""
                SELECT DISTINCT worksheet_name, worksheet_title, worksheet_title_en, worksheet_title_ru FROM v_observation
                WHERE worksheet_name IN ('by sex', 'map', 'share') ORDER BY 1"""), [
                ("by sex", title, "Cases by sex", "Случаи по полу"), ("map", None, None, None),
                # A title without Armenian letters needs no translation.
                ("share", "Share of cases by region, 2025", "Share of cases by region, 2025", "Share of cases by region, 2025")])
            # A text without a translation leaves a gap in the translated lists and is reported.
            self.assertEqual(self.query("""
                SELECT dashboard_texts_json, dashboard_texts_en_json, dashboard_texts_ru_json FROM meta_state
                WHERE state_id = 'navigation_001'"""),
                             [(f'["{note}", "{period}"]', f'[null, "{period}"]', f'[null, "{period}"]')])
            missing = {row[0] for row in self.query("SELECT hy FROM qc_missing_translation")}
            self.assertIn(note, missing)
            self.assertNotIn(title, missing)

    def test_override_is_marked_as_reviewed_only_when_its_file_says_so(self):
        with workspace():
            collect()
            translations.OVERRIDES_PATH.parent.mkdir(parents=True)
            with translations.OVERRIDES_PATH.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=translations.FIELDS)
                writer.writeheader()
                for hy, en, reviewed in zip(REGIONS, ("Yerevan", "Lori", "Shirak"), ("true", "false", "")):
                    writer.writerow({"text_id": "", "hy": hy, "en": en, "ru": en, "method": "manual_override", "reviewed": reviewed})
            build()
            self.assertEqual(self.query("SELECT en, method, reviewed FROM translation WHERE method = 'manual_override' ORDER BY en"),
                             [("Lori", "manual_override", False), ("Shirak", "manual_override", False), ("Yerevan", "manual_override", True)])

    def test_pages_of_one_workbook_share_its_fields_and_worksheets(self):
        with workspace(("first", "second")):
            collect()
            build()
            self.assertEqual(self.query("SELECT count(*) FROM meta_source"), [(2,)])
            self.assertEqual(self.query("SELECT count(*) FROM meta_workbook"), [(1,)])
            self.assertEqual(self.query("SELECT count(*), count(DISTINCT field_id) FROM dim_field"), [(7, 7)])
            self.assertEqual(self.query("SELECT count(*) FROM meta_worksheet"), [(5,)])
            self.assertEqual(self.query("SELECT status FROM qc_summary WHERE check_name = 'source_pages'"), [("PASS",)])

    def test_changed_snapshot_stops_the_build(self):
        with workspace():
            collect()
            build()
            checksum = sha256_file(config.DUCKDB_PATH)
            record = read_json(config.CATALOG_DIR / "tableau.json")[0]["worksheets"][0]
            path = config.ROOT / record["local_path"]
            path.write_text(path.read_text(encoding="utf-8").replace("10", "11"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "SHA-256 changed"):
                build()
            self.assertEqual(sha256_file(config.DUCKDB_PATH), checksum)
            self.assertFalse(list(config.DATA_DIR.glob("*.building.duckdb")))

    def test_changed_raw_response_stops_the_build(self):
        with workspace():
            collect()
            path = next((config.TABLEAU_DIR / "page" / "commands").iterdir())
            path.write_bytes(path.read_bytes() + b"\0")
            with self.assertRaisesRegex(ValueError, "SHA-256 changed"):
                build()
            self.assertFalse(config.DUCKDB_PATH.exists())

    def test_incomplete_collection_stops_the_build(self):
        with workspace():
            collect()
            build()
            checksum = sha256_file(config.DUCKDB_PATH)
            manifests = read_json(config.CATALOG_DIR / "tableau.json")
            manifests[0]["states"] = [state for state in manifests[0]["states"] if state["state_id"] != "filter_initial_01_002"]
            manifests[0]["worksheets"] = [record for record in manifests[0]["worksheets"] if record["state_id"] != "filter_initial_01_002"]
            write_json(config.CATALOG_DIR / "tableau.json", manifests)
            with self.assertRaisesRegex(RuntimeError, "value_coverage"):
                build()
            self.assertEqual(sha256_file(config.DUCKDB_PATH), checksum)

    def test_collection_must_match_the_catalogue(self):
        with workspace():
            collect()
            write_json(config.CATALOG_DIR / "sources.json", [source_record("page"), source_record("new")])
            with self.assertRaisesRegex(RuntimeError, "does not match the source catalogue"):
                build()

    def test_collection_decoded_without_titles_is_refused(self):
        with workspace():
            collect()
            manifests = read_json(config.CATALOG_DIR / "tableau.json")
            for record in manifests[0]["worksheets"]:
                del record["title"]
            write_json(config.CATALOG_DIR / "tableau.json", manifests)
            with self.assertRaisesRegex(RuntimeError, "run redecode"):
                build()

    def test_snapshot_of_an_older_format_is_refused(self):
        with workspace():
            collect()
            manifests = read_json(config.CATALOG_DIR / "tableau.json")
            manifests[0]["format"] = 1
            write_json(config.CATALOG_DIR / "tableau.json", manifests)
            with self.assertRaisesRegex(RuntimeError, "older snapshot format"):
                build()


if __name__ == "__main__":
    unittest.main()
