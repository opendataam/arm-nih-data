import json
import unittest

from fake_tableau import REGION_FILTER, REGIONS, SEX_FILTER, SEXES, TITLES, YEAR_PARAMETER, FakeTableau, collect, workspace

from arm_nih_data import config, fetch, tableau
from arm_nih_data.utils import read_json, sha256_file, write_json


def manifests() -> list[dict]:
    return read_json(config.CATALOG_DIR / "tableau.json")


def worksheet_names(manifest: dict, state_id: str) -> list[str]:
    return [record["worksheet_name"] for record in manifest["worksheets"] if record["state_id"] == state_id]


def stored_files() -> dict[str, str]:
    return {str(path.relative_to(config.TABLEAU_DIR)): sha256_file(path) for path in sorted(config.TABLEAU_DIR.rglob("*")) if path.is_file()}


def break_first_response(source_id: str) -> None:
    path = config.TABLEAU_DIR / source_id / "commands" / "0000_categorical-filter-by-index.json.gz"
    payload = fetch.read_gzip_json(path)
    payload["vqlCmdResponse"]["layoutStatus"]["isWorldNew"] = True
    fetch.write_gzip_json(path, payload)


def table(manifest: dict, state_id: str, worksheet: str) -> list[list]:
    record = next(item for item in manifest["worksheets"] if item["state_id"] == state_id and item["worksheet_name"] == worksheet)
    return read_json(config.ROOT / record["local_path"])["data"]


class CollectionTest(unittest.TestCase):
    def test_every_dashboard_filter_value_and_parameter_value_becomes_a_state(self):
        with workspace():
            collect()
            manifest = manifests()[0]
            states = {state["state_id"]: state for state in manifest["states"]}
            self.assertEqual(list(states), ["initial", "filter_initial_01_001", "filter_initial_01_002",
                                            "filter_initial_00_00_000", "filter_initial_00_00_001",
                                            "parameter_initial_00_000", "parameter_initial_00_001", "navigation_001"])
            self.assertEqual(worksheet_names(manifest, "initial"), ["by sex", "share", "total", "trend"])
            self.assertEqual(worksheet_names(manifest, "navigation_001"), ["map"])
            self.assertEqual(states["navigation_001"]["dashboard_name"], "Second")
            self.assertEqual(states["initial"]["missing_worksheets"], [])
            self.assertEqual(table(manifest, "initial", "trend"), [[2024, 124], [2025, 125]])
            self.assertEqual(table(manifest, "initial", "total"), [["1 025"]])

    def test_filter_state_keeps_every_worksheet_that_the_filter_changed(self):
        with workspace():
            collect()
            manifest = manifests()[0]
            state = next(item for item in manifest["states"] if item["state_id"] == "filter_initial_01_002")
            self.assertEqual(state["target_worksheet_name"], "share")
            self.assertEqual(state["changed_worksheets"], ["share", "trend"])
            self.assertEqual(state["selection"], [{"column": "Region", "caption": "Region", "global_field_name": REGION_FILTER,
                                                   "value": REGIONS[2]}])
            self.assertEqual(worksheet_names(manifest, "filter_initial_01_002"), ["share", "trend"])
            self.assertEqual(table(manifest, "filter_initial_01_002", "trend"), [[2024, 324], [2025, 325]])
            self.assertEqual(table(manifest, "filter_initial_01_002", "share"), [[REGIONS[2], 0.2, "20,0%"]])
            # The worksheet index is the position in the default state, not in the filter state.
            self.assertEqual([record["worksheet_index"] for record in manifest["worksheets"]
                              if record["state_id"] == "filter_initial_01_002"], [1, 3])

    def test_filter_shared_by_two_worksheets_is_collected_once(self):
        with workspace():
            server = collect()[0]
            filter_commands = [fields for name, fields in server.requests
                               if name == "categorical-filter-by-index" and fields["globalFieldName"] == REGION_FILTER]
            # Two other values and the restore; the worksheet trend lists the same filter and adds no commands.
            self.assertEqual([fields["filterIndices"] for fields in filter_commands], ["[1]", "[2]", "[0]"])
            self.assertEqual({json.loads(fields["visualIdPresModel"])["worksheet"] for fields in filter_commands}, {"share"})

    def test_every_value_of_a_filter_that_publishes_all_values_becomes_a_state(self):
        with workspace():
            server = collect()[0]
            manifest = manifests()[0]
            state = next(item for item in manifest["states"] if item["state_id"] == "filter_initial_00_00_001")
            self.assertEqual((state["extraction_method"], state["parent_state_id"], state["target_worksheet_name"]),
                             ("filter_value", "initial", "by sex"))
            self.assertEqual(state["selection"], [{"column": "Sex", "caption": "Sex", "global_field_name": SEX_FILTER, "value": "Male"}])
            self.assertEqual(state["changed_worksheets"], ["by sex"])
            self.assertEqual(worksheet_names(manifest, "filter_initial_00_00_001"), ["by sex"])
            self.assertEqual(table(manifest, "initial", "by sex"), [["Female", 10], ["Male", 12]])
            self.assertEqual(table(manifest, "filter_initial_00_00_000", "by sex"), [["Female", 10]])
            self.assertEqual(table(manifest, "filter_initial_00_00_001", "by sex"), [["Male", 12]])
            reported = {record["state_id"]: (record["filters"][0]["all"], record["filters"][0]["selection"])
                        for record in manifest["worksheets"] if record["worksheet_name"] == "by sex"}
            self.assertEqual(reported, {"initial": (True, SEXES), "filter_initial_00_00_000": (False, ["Female"]),
                                        "filter_initial_00_00_001": (False, ["Male"])})
            # One value at a time, then back to "all": the command that the server accepts carries an empty index list.
            # A value is addressed by its position in the current domain, which gains an empty member after the first command.
            sex_commands = [(fields["filterUpdateType"], fields["filterIndices"]) for name, fields in server.requests
                            if name == "categorical-filter-by-index" and fields["globalFieldName"] == SEX_FILTER]
            self.assertEqual(sex_commands, [("filter-replace", "[0]"), ("filter-replace", "[2]"), ("filter-all", "[]")])
            self.assertEqual(server.sex_domain, [None, *SEXES])

    def test_exclude_filter_shows_one_value_when_every_other_value_is_excluded(self):
        with workspace():
            server = collect(factory=lambda: FakeTableau(exclude_sex=True))[0]
            manifest = manifests()[0]
            commands = [(fields["filterUpdateType"], fields["filterIndices"]) for name, fields in server.requests
                        if name == "categorical-filter-by-index" and fields["globalFieldName"] == SEX_FILTER]
            # Naming a value of an exclude filter removes it, so the collector names every other member of the current domain.
            self.assertEqual(commands, [("filter-replace", "[1]"), ("filter-replace", "[0, 1]"), ("filter-all", "[]")])
            self.assertEqual(len(manifest["states"]), 8)
            state = next(item for item in manifest["states"] if item["state_id"] == "filter_initial_00_00_001")
            self.assertEqual(state["selection"], [{"column": "Sex", "caption": "Sex", "global_field_name": SEX_FILTER, "value": "Male"}])
            self.assertEqual(table(manifest, "filter_initial_00_00_000", "by sex"), [["Female", 10]])
            self.assertEqual(table(manifest, "filter_initial_00_00_001", "by sex"), [["Male", 12]])
            reported = {record["state_id"]: (record["filters"][0]["exclude"], record["filters"][0]["all"], record["filters"][0]["selection"])
                        for record in manifest["worksheets"] if record["worksheet_name"] == "by sex"}
            self.assertEqual(reported, {"initial": (True, True, SEXES), "filter_initial_00_00_000": (True, False, [None, "Male"]),
                                        "filter_initial_00_00_001": (True, False, [None, "Female"])})
            self.assertEqual(read_json(config.TABLEAU_DIR / "page" / "discovery.json")["skipped_combinations"], [])
            fetch.replay_all()

    def test_refused_value_of_a_filter_that_publishes_all_values_is_recorded(self):
        with workspace():
            server = collect(factory=lambda: FakeTableau(refuse={"Male"}))[0]
            manifest = manifests()[0]
            self.assertNotIn("filter_initial_00_00_001", [state["state_id"] for state in manifest["states"]])
            skipped = read_json(config.TABLEAU_DIR / "page" / "discovery.json")["skipped_combinations"]
            self.assertEqual([(item["state_id"], item["worksheet_name"], item["selection"][0]["value"]) for item in skipped],
                             [("filter_initial_00_00_001", "by sex", "Male")])
            self.assertIn("differs from the requested value", skipped[0]["reason"])
            self.assertEqual((server.sexes, server.all_sexes), (SEXES, True))
            fetch.replay_all()

    def test_filter_that_does_not_return_to_all_values_stops_the_source(self):
        with workspace():
            with self.assertRaises(RuntimeError) as failure:
                collect(factory=lambda: FakeTableau(forget_all=True))
            self.assertIsInstance(failure.exception.__cause__, fetch.CollectionError)
            self.assertIn("cannot restore filter 'Sex' of by sex to all values", str(failure.exception.__cause__))
            self.assertFalse((config.TABLEAU_DIR / "page").exists())

    def test_parameter_state_keeps_the_dependent_worksheets_and_their_parameter_value(self):
        with workspace():
            collect()
            manifest = manifests()[0]
            state = next(item for item in manifest["states"] if item["state_id"] == "parameter_initial_00_000")
            self.assertEqual(state["selection"][0]["value"], "2023")
            self.assertEqual(worksheet_names(manifest, "parameter_initial_00_000"), ["total", "trend"])
            self.assertEqual(table(manifest, "parameter_initial_00_000", "trend"), [[2022, 122], [2023, 123]])
            context = {(record["state_id"], record["worksheet_name"]): [item["value"] for item in record["parameters"]]
                       for record in manifest["worksheets"]}
            self.assertEqual(context[("parameter_initial_00_000", "trend")], ["2023"])
            self.assertEqual(context[("initial", "trend")], ["2025"])
            self.assertEqual(context[("filter_initial_01_001", "trend")], ["2025"])
            self.assertEqual(context[("initial", "share")], [])
            discovery = read_json(config.TABLEAU_DIR / "page" / "discovery.json")
            self.assertEqual(discovery["dashboards"][0]["parameter_worksheets"], {YEAR_PARAMETER: ["total", "trend"]})

    def test_titles_and_dashboard_texts_are_stored_with_their_state(self):
        with workspace():
            collect()
            manifest = manifests()[0]
            titles = {(record["state_id"], record["worksheet_name"]): record["title"] for record in manifest["worksheets"]}
            # The title follows the parameter and comes back with the default value.
            self.assertEqual([titles[(state_id, "total")] for state_id in ("initial", "parameter_initial_00_000", "parameter_initial_00_001")],
                             ["Total, 2025", "Total, 2023", "Total, 2024"])
            # A title that a command did not send again is the title that the dashboard showed before.
            self.assertEqual(titles[("filter_initial_01_002", "share")], TITLES["share"])
            self.assertEqual(titles[("filter_initial_01_002", "trend")], "Cases, 2010-2025")
            self.assertEqual(titles[("navigation_001", "map")], "")
            texts = {state["state_id"]: state["dashboard_texts"] for state in manifest["states"]}
            self.assertEqual(texts["initial"], ["Demo dashboard", "Source: demo data"])
            self.assertEqual(texts["filter_initial_01_002"], texts["initial"])
            self.assertEqual(texts["navigation_001"], ["Period: 01/01/2024-01/09/2024"])
            self.assertEqual(read_json(config.TABLEAU_DIR / "page" / "states" / "navigation_001" / "state.json")["dashboard_texts"],
                             texts["navigation_001"])

    def test_defaults_are_restored_before_the_next_control_and_dashboard(self):
        with workspace():
            server = collect()[0]
            commands = read_json(config.TABLEAU_DIR / "page" / "commands.json")
            self.assertEqual([(entry["command"], entry["purpose"]) for entry in commands], [
                ("categorical-filter-by-index", "filter"), ("categorical-filter-by-index", "filter"),
                ("categorical-filter-by-index", "restore"),
                ("categorical-filter-by-index", "filter"), ("categorical-filter-by-index", "filter"),
                ("categorical-filter-by-index", "restore"),
                ("set-parameter-value", "parameter"), ("set-parameter-value", "parameter"), ("set-parameter-value", "restore"),
                ("goto-sheet", "navigation"),
            ])
            self.assertEqual((server.regions, server.sexes, server.all_sexes, server.year), ([REGIONS[0]], SEXES, True, "2025"))
            self.assertEqual(manifests()[0]["command_count"], 10)

    def test_value_refused_by_the_server_is_recorded_and_has_no_state(self):
        with workspace():
            collect(factory=lambda: FakeTableau(refuse={REGIONS[2]}))
            manifest = manifests()[0]
            self.assertNotIn("filter_initial_01_002", [state["state_id"] for state in manifest["states"]])
            self.assertEqual(manifest["skipped_combination_count"], 1)
            skipped = read_json(config.TABLEAU_DIR / "page" / "discovery.json")["skipped_combinations"]
            self.assertEqual([(item["worksheet_name"], item["selection"][0]["value"]) for item in skipped], [("share", REGIONS[2])])
            self.assertIn("differs from the requested combination", skipped[0]["reason"])

    def test_failed_restore_stops_the_source_and_keeps_the_previous_collection(self):
        with workspace():
            collect()
            before = manifests()
            with self.assertRaises(RuntimeError) as failure:
                collect(factory=lambda: FakeTableau(forget_default=True))
            self.assertIsInstance(failure.exception.__cause__, fetch.CollectionError)
            self.assertIn("default state was not restored", str(failure.exception.__cause__))
            self.assertFalse((config.TABLEAU_DIR / "page.previous").exists())
            self.assertEqual(manifests(), before)
            fetch.replay_all()

    def test_stored_configuration_does_not_keep_the_guest_session(self):
        with workspace():
            # The fake server finds its session by the live session id, so a collection proves that commands still carry it.
            collect()
            stored = read_json(config.TABLEAU_DIR / "page" / "config.json")
            self.assertEqual(stored["sessionid"], tableau.REDACTED_SESSION)
            self.assertEqual(stored["vizql_root"], "/vizql/w/Demo/v/Main")
            fetch.replay_all()

    def test_one_source_can_be_collected_again_without_touching_the_others(self):
        with workspace(("first", "second")):
            collect()
            before = manifests()
            collect(["second"], factory=lambda: FakeTableau(refuse={REGIONS[1]}))
            after = manifests()
            self.assertEqual([manifest["source_id"] for manifest in after], ["first", "second"])
            self.assertEqual(after[0], before[0])
            self.assertEqual((after[0]["state_count"], after[1]["state_count"]), (8, 7))
            with self.assertRaises(RuntimeError):
                collect(["unknown"])


class ReplayTest(unittest.TestCase):
    def test_stored_responses_reproduce_the_collection_without_a_server(self):
        with workspace(("first", "second")):
            collect()
            fetch.replay_all()
            fetch.replay_all(["second"])
            self.assertFalse(list(config.TABLEAU_DIR.glob("*.replay")))

    def test_changed_response_is_detected(self):
        with workspace():
            collect()
            break_first_response("page")
            with self.assertRaises(fetch.CollectionError):
                fetch.replay_all()

    def test_changed_worksheet_snapshot_is_detected(self):
        with workspace():
            collect()
            manifest = read_json(config.TABLEAU_DIR / "page" / "manifest.json")
            manifest["worksheets"][0]["sha256"] = "0" * 64
            write_json(config.TABLEAU_DIR / "page" / "manifest.json", manifest)
            with self.assertRaises(fetch.CollectionError):
                fetch.replay_all()


class RedecodeTest(unittest.TestCase):
    def test_stored_responses_are_decoded_again_into_the_same_collection(self):
        with workspace(("first", "second")):
            collect()
            before = manifests()
            files = stored_files()
            fetch.redecode_all()
            self.assertEqual(manifests(), before)
            self.assertEqual(stored_files(), files)
            self.assertEqual(sorted(path.name for path in config.TABLEAU_DIR.iterdir()), ["first", "second"])
            fetch.replay_all()

    def test_decoder_change_is_applied_to_the_stored_responses(self):
        with workspace(("first", "second")):
            collect()
            before = manifests()
            # The source as an older decoder left it: no titles in its manifest.
            stale = read_json(config.TABLEAU_DIR / "second" / "manifest.json")
            for record in stale["worksheets"]:
                del record["title"]
            write_json(config.TABLEAU_DIR / "second" / "manifest.json", stale)
            write_json(config.CATALOG_DIR / "tableau.json", [before[0], stale])
            with self.assertRaisesRegex(fetch.CollectionError, "run redecode"):
                fetch.replay_all(["second"])
            fetch.redecode_all(["second"])
            self.assertEqual(manifests(), before)
            self.assertEqual(read_json(config.TABLEAU_DIR / "second" / "manifest.json"), before[1])
            fetch.replay_all()

    def test_changed_response_stops_the_decoding_and_keeps_the_stored_source(self):
        with workspace():
            collect()
            before = manifests()
            break_first_response("page")
            files = stored_files()
            with self.assertRaises(fetch.CollectionError):
                fetch.redecode_all()
            self.assertEqual(manifests(), before)
            self.assertEqual(stored_files(), files)
            self.assertEqual(sorted(path.name for path in config.TABLEAU_DIR.iterdir()), ["page"])


if __name__ == "__main__":
    unittest.main()
