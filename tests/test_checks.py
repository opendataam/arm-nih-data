import copy
import unittest

from fake_tableau import REGIONS, SEX_FILTER, YEAR_PARAMETER, FakeTableau, collect, workspace

from arm_nih_data import config
from arm_nih_data.checks import collection_report
from arm_nih_data.utils import read_json


def found(issues: list[dict]) -> list[tuple]:
    return sorted((issue["check_name"], issue["severity"], issue["state_id"] or "", issue["worksheet_name"] or "") for issue in issues)


def drop_state(manifest: dict, state_id: str) -> None:
    manifest["states"] = [state for state in manifest["states"] if state["state_id"] != state_id]
    manifest["worksheets"] = [record for record in manifest["worksheets"] if record["state_id"] != state_id]


class CollectionReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with workspace():
            collect()
            source_dir = config.TABLEAU_DIR / "page"
            cls.stored = tuple(read_json(source_dir / name) for name in ("manifest.json", "discovery.json", "commands.json"))

    def setUp(self):
        self.manifest, self.discovery, self.commands = copy.deepcopy(self.stored)

    def report(self) -> tuple[list[dict], list[dict]]:
        return collection_report(self.manifest, self.discovery, self.commands)

    def snapshot(self, state_id: str, worksheet: str) -> dict:
        return next(record for record in self.manifest["worksheets"]
                    if record["state_id"] == state_id and record["worksheet_name"] == worksheet)

    def test_complete_collection_has_no_issues(self):
        controls, issues = self.report()
        self.assertEqual(issues, [])
        self.assertEqual([(item["state_id"], item["control"], item["worksheet_name"], item["column_name"], item["domain_count"],
                           item["selected_count"], item["default_value"], item["expansion"], item["collected_value_count"],
                           item["affected_worksheet_count"]) for item in controls], [
            ("initial", "filter", "by sex", "Sex", 2, 2, None, "expanded_from_all", 2, 1),
            ("initial", "filter", "share", "Region", 3, 1, REGIONS[0], "expanded", 3, 2),
            ("initial", "filter", "trend", "Region", 3, 1, REGIONS[0], "expanded", 3, 2),
            ("initial", "parameter", None, "Year", 3, 1, "2025", "expanded", 3, 2),
        ])
        self.assertEqual([item["control_seq"] for item in controls], [0, 1, 2, 3])

    def test_filter_value_without_a_state_is_an_error(self):
        drop_state(self.manifest, "filter_initial_01_002")
        controls, issues = self.report()
        self.assertEqual(found(issues), [("value_coverage", "ERROR", "initial", "share")])
        self.assertIn("1 of 2 filter combinations", issues[0]["details"])
        self.assertEqual([item["collected_value_count"] for item in controls if item["column_name"] == "Region"], [2, 2])

    def test_recorded_skip_accounts_for_a_filter_value(self):
        state = next(item for item in self.manifest["states"] if item["state_id"] == "filter_initial_01_002")
        self.discovery["skipped_combinations"].append({"state_id": state["state_id"], "dashboard_name": "Main",
                                                       "worksheet_name": "share", "selection": state["selection"], "reason": "refused"})
        drop_state(self.manifest, "filter_initial_01_002")
        self.assertEqual(self.report()[1], [])

    def test_filter_state_outside_the_published_domain_is_an_error(self):
        state = next(item for item in self.manifest["states"] if item["state_id"] == "filter_initial_01_002")
        state["selection"][0]["value"] = "Atlantis"
        self.snapshot("filter_initial_01_002", "share")["filters"][0]["selection"] = ["Atlantis"]
        self.assertEqual(found(self.report()[1]), [("value_coverage", "ERROR", "initial", "share")] * 2)

    def test_value_of_an_all_selected_filter_without_a_state_is_an_error(self):
        state = next(item for item in self.manifest["states"] if item["state_id"] == "filter_initial_00_00_001")
        drop_state(self.manifest, "filter_initial_00_00_001")
        controls, issues = self.report()
        self.assertEqual(found(issues), [("value_coverage", "ERROR", "initial", "by sex")])
        self.assertIn("1 of 2 values", issues[0]["details"])
        self.assertEqual([item["collected_value_count"] for item in controls if item["column_name"] == "Sex"], [1])
        self.discovery["skipped_combinations"].append({"state_id": state["state_id"], "dashboard_name": "Main",
                                                       "worksheet_name": "by sex", "selection": state["selection"], "reason": "refused"})
        self.assertEqual(self.report()[1], [])

    def test_state_of_an_all_selected_filter_outside_the_published_domain_is_an_error(self):
        state = next(item for item in self.manifest["states"] if item["state_id"] == "filter_initial_00_00_001")
        state["selection"][0]["value"] = "Other"
        self.snapshot("filter_initial_00_00_001", "by sex")["filters"][0]["selection"] = ["Other"]
        self.assertEqual(found(self.report()[1]), [("value_coverage", "ERROR", "initial", "by sex")] * 2)

    def test_values_of_an_all_selected_filter_are_counted_apart_from_the_combinations_of_its_worksheet(self):
        # Move the all-selected filter and its states to the worksheet that also owns the partially selected filter.
        filters = self.discovery["dashboards"][0]["filters"]
        filters["share"].extend(filters.pop("by sex"))
        for state in self.manifest["states"]:
            if [item["global_field_name"] for item in state.get("selection") or []] == [SEX_FILTER]:
                state["target_worksheet_name"] = "share"
        controls, issues = self.report()
        self.assertEqual([issue for issue in issues if issue["check_name"] == "value_coverage"], [])
        self.assertEqual([(item["column_name"], item["expansion"], item["collected_value_count"]) for item in controls
                          if item["worksheet_name"] == "share"], [("Region", "expanded", 3), ("Sex", "expanded_from_all", 2)])
        drop_state(self.manifest, "filter_initial_00_00_000")
        drop_state(self.manifest, "filter_initial_01_001")
        issues = [issue for issue in self.report()[1] if issue["check_name"] == "value_coverage"]
        self.assertEqual(found(issues), [("value_coverage", "ERROR", "initial", "share")] * 2)
        self.assertEqual(sorted("combinations" in issue["details"] for issue in issues), [False, True])

    def test_exclude_filter_is_checked_by_the_values_that_it_shows(self):
        with workspace():
            collect(factory=lambda: FakeTableau(exclude_sex=True))
            manifest, discovery, commands = (read_json(config.TABLEAU_DIR / "page" / name)
                                             for name in ("manifest.json", "discovery.json", "commands.json"))
        controls, issues = collection_report(manifest, discovery, commands)
        self.assertEqual(issues, [])
        self.assertEqual([(item["expansion"], item["domain_count"], item["selected_count"], item["collected_value_count"])
                          for item in controls if item["column_name"] == "Sex"], [("expanded_from_all", 2, 2, 2)])
        # The state of Female has to exclude Male; a worksheet that excludes Female instead shows another value.
        record = next(item for item in manifest["worksheets"]
                      if item["state_id"] == "filter_initial_00_00_000" and item["worksheet_name"] == "by sex")
        record["filters"][0]["selection"] = [None, "Female"]
        self.assertEqual(found(collection_report(manifest, discovery, commands)[1]),
                         [("selection_applied", "ERROR", "filter_initial_00_00_000", "by sex")])

    def test_parameter_value_needs_a_state_or_a_recorded_command(self):
        drop_state(self.manifest, "parameter_initial_00_000")
        controls, issues = self.report()
        # The command for 2023 is in the log: the value was requested and may simply change nothing.
        self.assertEqual(issues, [])
        self.assertEqual(controls[-1]["collected_value_count"], 2)
        self.commands = [entry for entry in self.commands if entry["form"].get("valueString") != "2023"]
        self.assertEqual(found(self.report()[1]), [("value_coverage", "ERROR", "initial", "")])

    def test_worksheet_outside_the_dashboard_is_an_error(self):
        foreign = copy.deepcopy(self.snapshot("navigation_001", "map"))
        foreign.update(state_id="initial", worksheet_index=9)
        self.manifest["worksheets"].append(foreign)
        self.assertEqual(found(self.report()[1]), [("worksheet_composition", "ERROR", "initial", "map")])

    def test_dashboard_worksheet_that_was_not_rendered_is_a_warning(self):
        self.manifest["worksheets"].remove(self.snapshot("navigation_001", "map"))
        self.assertEqual(found(self.report()[1]), [("worksheet_composition", "WARN", "navigation_001", "map")])

    def test_additional_state_must_stay_inside_its_default_state(self):
        self.manifest["worksheets"].remove(self.snapshot("initial", "trend"))
        issues = found(self.report()[1])
        self.assertIn(("worksheet_composition", "WARN", "initial", "trend"), issues)
        self.assertEqual([issue for issue in issues if issue[1] == "ERROR"], [
            ("worksheet_composition", "ERROR", state_id, "trend") for state_id in
            ("filter_initial_01_001", "filter_initial_01_002", "parameter_initial_00_000", "parameter_initial_00_001")])
        # The states of the filter of another worksheet do not hold the removed worksheet and stay valid.
        self.assertFalse([issue for issue in issues if issue[2].startswith("filter_initial_00_")])

    def test_worksheet_index_is_the_same_in_every_state_of_a_dashboard(self):
        self.snapshot("filter_initial_01_001", "trend")["worksheet_index"] = 0
        self.assertEqual(found(self.report()[1]), [("worksheet_composition", "ERROR", "filter_initial_01_001", "trend")])

    def test_visible_dashboard_that_was_not_collected_is_an_error(self):
        self.discovery["dashboards"] = [item for item in self.discovery["dashboards"] if item["dashboard_name"] != "Second"]
        drop_state(self.manifest, "navigation_001")
        issues = self.report()[1]
        self.assertEqual(found(issues), [("worksheet_composition", "ERROR", "", "")])
        self.assertIn("'Second'", issues[0]["details"])

    def test_state_without_a_collected_parent_is_an_error(self):
        next(item for item in self.manifest["states"] if item["state_id"] == "parameter_initial_00_001")["parent_state_id"] = "lost"
        self.assertIn(("worksheet_composition", "ERROR", "parameter_initial_00_001", ""), found(self.report()[1]))

    def test_stored_worksheet_must_report_the_selection_of_its_state(self):
        self.snapshot("filter_initial_01_002", "share")["filters"][0]["selection"] = [REGIONS[0]]
        self.assertEqual(found(self.report()[1]), [("selection_applied", "ERROR", "filter_initial_01_002", "share")])

    def test_filter_state_must_hold_the_worksheet_that_owns_the_filter(self):
        self.manifest["worksheets"].remove(self.snapshot("filter_initial_01_002", "share"))
        self.assertEqual(found(self.report()[1]), [("selection_applied", "ERROR", "filter_initial_01_002", "share")])

    def test_stored_worksheet_must_record_the_parameter_of_its_state(self):
        self.snapshot("parameter_initial_00_000", "trend")["parameters"][0]["value"] = "2025"
        self.snapshot("parameter_initial_00_001", "total")["parameters"] = []
        self.snapshot("filter_initial_01_001", "trend")["parameters"][0]["value"] = "2023"
        self.assertEqual(found(self.report()[1]), [
            ("selection_applied", "ERROR", "filter_initial_01_001", "trend"),
            ("selection_applied", "ERROR", "parameter_initial_00_000", "trend"),
            ("selection_applied", "ERROR", "parameter_initial_00_001", "total"),
        ])
        self.assertIn(YEAR_PARAMETER, self.report()[1][0]["details"])

    def test_state_identical_to_the_default_state_is_reported(self):
        self.snapshot("filter_initial_01_001", "share")["sha256"] = self.snapshot("initial", "share")["sha256"]
        self.snapshot("filter_initial_01_001", "trend")["sha256"] = self.snapshot("initial", "trend")["sha256"]
        self.assertEqual(found(self.report()[1]), [
            ("state_effect", "ERROR", "filter_initial_01_001", "trend"),
            ("state_effect", "WARN", "filter_initial_01_001", "share"),
        ])


if __name__ == "__main__":
    unittest.main()
