import json
import unittest

from arm_nih_data.decode import (
    DecodeError,
    VizState,
    cell_count,
    decode_worksheet,
    is_complete,
    is_expandable,
    parse_filters,
    serialize_table,
    shown_values,
    shows_all,
    table_signature,
)


def segment(**columns):
    return {"dataColumns": [{"dataType": data_type, "dataValues": values} for data_type, values in columns.items()]}


def pane_column(values=(), aliases=(), tuple_ids=()):
    return {"tupleIds": list(tuple_ids), "valueIndices": list(values), "aliasIndices": list(aliases), "formatstrIndices": []}


def column(caption, name, data_type, panes, positions, role="dimension"):
    return {"fieldCaption": caption, "fn": name, "dataType": data_type, "fieldRole": role,
            "paneIndices": panes, "columnIndices": positions}


TUPLE_ID = {"fn": "[system:visual].[tuple_id]", "dataType": "integer", "paneIndices": [0, 1], "columnIndices": [0, 0]}

# Two panes share the year dimension but list the years in a different order, as Tableau does for dual axes.
TWO_PANES = {"paneColumnsData": {
    "vizDataColumns": [
        TUPLE_ID,
        column("Year", "[ds].[none:Year:ok]", "integer", [0, 1], [1, 1]),
        column("Deaths", "[ds].[sum:Deaths:qk]", "integer", [0], [2], "measure"),
        column("Rate", "[ds].[sum:Rate:qk]", "real", [1], [2], "measure"),
    ],
    "paneColumnsList": [
        {"paneDescriptor": {"xFields": ["[ds].[none:Year:ok]"], "yFields": ["[ds].[sum:Deaths:qk]"]},
         "vizPaneColumns": [pane_column(tuple_ids=[1, 2, 3]), pane_column(values=[0, 1, 2], aliases=[0, 1, 2]),
                            pane_column(values=[3, 4, 5])]},
        {"paneDescriptor": {"xFields": ["[ds].[none:Year:ok]"], "yFields": ["[ds].[sum:Rate:qk]"]},
         "vizPaneColumns": [pane_column(tuple_ids=[4, 5, 6]), pane_column(values=[2, 0, 1], aliases=[2, 0, 1]),
                            pane_column(values=[0, 1, 2], aliases=[-1, -2, -3])]},
    ],
}}
VALUES = {"integer": [2022, 2023, 2024, 100, 200, 300], "real": [3.5, 1.5, 2.5], "cstring": ["3.50", "1.50", "2.50", "%null%"]}


def zone(worksheet, viz_data=None, filters=None, title=None):
    visual = {}
    if viz_data is not None:
        visual["vizData"] = viz_data
    if filters is not None:
        visual["filtersJson"] = json.dumps(filters)
    if title is not None:
        visual["visualTitle"] = {"caption": title}
    return {"worksheet": worksheet, "presModelHolder": {"visual": visual}}


def text_zone(caption, x=None, y=None):
    placed = {"zoneCommon": {"x": x, "y": y}} if x is not None else {}
    return {**placed, "presModelHolder": {"dashboardText": {"caption": caption}}}


def response(zones, segments=None, new_world=False, sheet="Board"):
    return {"vqlCmdResponse": {"layoutStatus": {"isWorldNew": new_world, "applicationPresModel": {
        "dataDictionary": {"dataSegments": segments or {}},
        "workbookPresModel": {"dashboardPresModel": {"sheetPath": {"sheetName": sheet}, "zones": zones}},
    }}}}


def region_filter(selected, **options):
    """A quick filter on three regions that marks the given ones."""
    schema = [{"caption": "Region", "name": ["ds", "none:Region:nk"], "ordinal": 0}]
    tuples = [{"s": value in selected, "t": [{"v": value}]} for value in ("A", "B", "C")[:options.pop("size", 3)]]
    columns = schema * options.pop("columns", 1)
    return parse_filters(json.dumps([{"name": ["ds", "none:Region:nk"], "table": {"schema": columns, "tuples": tuples}, **options}]))[0]


def single_pane(indices):
    return {"paneColumnsData": {
        "vizDataColumns": [column("Value", "[ds].[sum:Value:qk]", "integer", [0], [0], "measure")],
        "paneColumnsList": [{"paneDescriptor": {}, "vizPaneColumns": [pane_column(values=indices)]}],
    }}


class DecodeWorksheetTest(unittest.TestCase):
    def test_panes_are_stacked_and_never_joined_by_position(self):
        table = decode_worksheet("deaths", TWO_PANES, VALUES)
        self.assertEqual(table["columns"], ["Year-value", "Year-alias", "Deaths-value", "Rate-value", "Rate-alias"])
        self.assertEqual(table["row_pane"], [0, 0, 0, 1, 1, 1])
        self.assertEqual(table["data"], [
            [2022, 2022, 100, None, None],
            [2023, 2023, 200, None, None],
            [2024, 2024, 300, None, None],
            [2024, 2024, None, 3.5, "3.50"],
            [2022, 2022, None, 1.5, "1.50"],
            [2023, 2023, None, 2.5, "2.50"],
        ])
        self.assertEqual([pane["columns"] for pane in table["panes"]], [[0, 1, 2], [0, 1, 3, 4]])
        self.assertEqual(cell_count(table), 3 * 3 + 3 * 4)
        self.assertEqual(json.loads(serialize_table(table)), table)

    def test_null_marker_becomes_null(self):
        viz_data = single_pane([0])
        viz_data["paneColumnsData"]["paneColumnsList"][0]["vizPaneColumns"][0]["aliasIndices"] = [-4]
        self.assertEqual(decode_worksheet("w", viz_data, VALUES)["data"], [[2022, None]])

    def test_index_outside_the_dictionary_is_an_error(self):
        with self.assertRaises(DecodeError):
            decode_worksheet("w", single_pane([99]), VALUES)

    def test_columns_of_one_pane_must_have_the_same_length(self):
        broken = json.loads(json.dumps(TWO_PANES))
        broken["paneColumnsData"]["paneColumnsList"][0]["vizPaneColumns"][2]["valueIndices"] = [3, 4]
        with self.assertRaises(DecodeError):
            decode_worksheet("deaths", broken, VALUES)

    def test_fields_sharing_a_caption_keep_separate_keys(self):
        viz_data = {"paneColumnsData": {
            "vizDataColumns": [column("Patients", "[ds].[sum:Patients:qk]", "integer", [0], [0], "measure"),
                               column("Patients", "[ds].[pcto:sum:Patients:qk]", "real", [0], [1], "measure")],
            "paneColumnsList": [{"paneDescriptor": {}, "vizPaneColumns": [pane_column(values=[3]), pane_column(values=[0])]}],
        }}
        table = decode_worksheet("w", viz_data, VALUES)
        self.assertEqual(table["columns"], ["Patients-value", "Patients-[ds].[pcto:sum:Patients:qk]-value"])
        self.assertEqual(table["data"], [[100, 3.5]])

    def test_signature_ignores_mark_order_inside_a_pane_only(self):
        table = decode_worksheet("deaths", TWO_PANES, VALUES)
        reordered = json.loads(json.dumps(table))
        reordered["data"][0], reordered["data"][1] = reordered["data"][1], reordered["data"][0]
        self.assertEqual(table_signature(table), table_signature(reordered))
        moved = json.loads(json.dumps(table))
        moved["row_pane"] = [1, 0, 0, 0, 1, 1]
        self.assertNotEqual(table_signature(table), table_signature(moved))


class VizStateTest(unittest.TestCase):
    def test_deleted_segments_and_unchanged_zones(self):
        state = VizState()
        state.apply_command(response({"1": zone("a", single_pane([0, 1])), "2": zone("b", single_pane([1]))},
                                     {"0": segment(integer=[10, 20])}, new_world=True))
        self.assertEqual(state.tables["a"]["data"], [[10], [20]])
        # The server compacts the dictionary: segment 0 is deleted and only worksheet a is sent again.
        rendered = state.apply_command(response({"1": zone("a", single_pane([0]))}, {"0": None, "1": segment(integer=[30])}))
        self.assertEqual(rendered, ["a"])
        self.assertEqual(state.tables["a"]["data"], [[30]])
        self.assertEqual(state.tables["b"]["data"], [[20]])

    def test_new_world_discards_worksheets_of_the_previous_dashboard(self):
        state = VizState()
        state.apply_command(response({"1": zone("a", single_pane([0]))}, {"0": segment(integer=[10])}, new_world=True))
        state.apply_command(response({"1": zone("c", single_pane([0]))}, {"0": segment(integer=[70])}, new_world=True, sheet="Other"))
        self.assertEqual(state.dashboard, "Other")
        self.assertEqual(list(state.tables), ["c"])
        self.assertEqual(state.tables["c"]["data"], [[70]])

    def test_titles_and_texts_stay_until_the_server_sends_them_again(self):
        state = VizState()
        state.apply_command(response({
            "1": zone("a", single_pane([0]), title="Cases, 2024"), "2": zone("b", single_pane([0])),
            "7": text_zone("Second note", 0, 200), "8": text_zone("First note", 50, 10), "9": text_zone("  ", 0, 0),
        }, {"0": segment(integer=[10])}, new_world=True))
        self.assertEqual(state.titles, {"a": "Cases, 2024"})
        # Reading order, not zone order; a text zone without text is not a text.
        self.assertEqual(state.dashboard_texts(), ["First note", "Second note"])
        # A command sends only what changed: the title of a, and a text without its position.
        state.apply_command(response({"1": zone("a", title="Cases, 2023"), "7": text_zone("Second note, changed")}))
        self.assertEqual(state.titles, {"a": "Cases, 2023"})
        self.assertEqual(state.dashboard_texts(), ["First note", "Second note, changed"])
        state.apply_command(response({"1": zone("c", single_pane([0]))}, {"0": segment(integer=[70])}, new_world=True, sheet="Other"))
        self.assertEqual((state.titles, state.dashboard_texts()), ({}, []))


class FilterTest(unittest.TestCase):
    def test_filter_is_addressed_by_its_own_name(self):
        filters = parse_filters(json.dumps([{
            "caption": "Value", "fieldCaption": "F3 Set", "name": ["ds", "F3 Set"], "mode": "radiolist", "targetSheets": ["w"],
            "table": {"schema": [{"caption": "Kind", "name": ["ds", "F3"], "ordinal": 0}],
                      "tuples": [{"s": False, "t": [{"v": "absolute"}]}, {"s": True, "t": [{"v": "rate"}]}]},
        }, {"caption": "No domain", "name": ["ds", "x"]}]))
        self.assertEqual(len(filters), 1)
        self.assertEqual(filters[0]["global_field_name"], "[ds].[F3 Set]")
        self.assertEqual(filters[0]["domain_field_name"], "[ds].[F3]")
        self.assertEqual(filters[0]["values"], ["absolute", "rate"])
        self.assertEqual(filters[0]["selection"], ["rate"])

    def test_all_selects_the_whole_domain(self):
        filters = parse_filters(json.dumps([{
            "caption": "Region", "name": ["ds", "none:Region:nk"], "all": True,
            "table": {"schema": [{"caption": "Region", "name": ["ds", "none:Region:nk"], "ordinal": 0}],
                      "tuples": [{"t": [{"v": "A"}]}, {"t": [{"v": "B"}]}]},
        }]))
        self.assertTrue(filters[0]["all"])
        self.assertEqual(filters[0]["selection"], ["A", "B"])

    def test_filters_are_expanded_by_their_published_selection(self):
        kinds = {
            "part of the domain": region_filter("A"),
            "flag all": region_filter("", all=True),
            "every value checked": region_filter("ABC"),
            "single value": region_filter("A", size=1),
            "exclude nothing": region_filter("", all=True, exclude=True),
            "exclude nothing of one value": region_filter("", all=True, exclude=True, size=1),
            "exclude a part": region_filter("A", exclude=True),
            "two columns": region_filter("A", columns=2),
            "exclude nothing of two columns": region_filter("", all=True, exclude=True, columns=2),
        }
        self.assertEqual({name: (is_expandable(item), is_complete(item)) for name, item in kinds.items()}, {
            "part of the domain": (True, False), "flag all": (False, True), "every value checked": (False, True),
            "single value": (False, False), "exclude nothing": (False, True), "exclude nothing of one value": (False, False),
            "exclude a part": (False, False), "two columns": (False, False), "exclude nothing of two columns": (False, False),
        })

    def test_exclude_filter_shows_the_values_that_it_does_not_exclude(self):
        nothing, part, include = region_filter("", all=True, exclude=True), region_filter("AC", exclude=True), region_filter("AC")
        self.assertEqual([shown_values(item) for item in (nothing, part, include)], [["A", "B", "C"], ["B"], ["A", "C"]])
        self.assertEqual([shows_all(item) for item in (nothing, part, include, region_filter("", exclude=True), region_filter("ABC"))],
                         [True, False, False, True, True])


if __name__ == "__main__":
    unittest.main()
