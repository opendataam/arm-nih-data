"""An in-memory stand-in for Tableau Public and a temporary project root for offline tests.

`FakeTableau` speaks the part of the VizQL protocol that the collector uses: the bootstrap response and the
`goto-sheet`, `categorical-filter-by-index` and `set-parameter-value` commands. Like the real server it sends only
the zones that a command re-rendered and replaces the data dictionary with every response, so a worksheet decoded
late or against the wrong dictionary gets wrong values. Like the real server it also returns a filter to "all" only
when `filter-all` comes with an empty index list, and once a filter has been used it lists an additional empty member
at the head of its domain, which shifts the position of every value. With `exclude_sex` the sex filter is published
in exclude mode with nothing excluded: the members that a command names disappear. Like the real server it sends the title of a
worksheet again only when the title changed, and the text zones of a dashboard only when the dashboard opens.
With `relative` the Main dashboard has two more worksheets that depend on the year parameter and state no year:
`count` shows the selected year and `count -1` the year before it.

The workbook has two visible dashboards and a hidden one:

Main    by sex   depends on its own quick filter, which publishes all values selected; its title states no year
        share    depends on the region filter; its title states one year
        total    depends on the year parameter; published only as formatted text; its title names the selected year
        trend    depends on the region filter and on the year parameter; its marks carry the year, its title a range
Second  map      static; two panes that list the regions in a different order; no title, the dashboard states a period
Hidden  secret   never shown
"""

import json
import logging
import tempfile
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest import mock

from arm_nih_data import config, fetch, translations
from arm_nih_data.utils import write_json

REGIONS = ["Երևան", "Լոռի", "Շիրակ"]
CASES = {"Երևան": 100, "Լոռի": 200, "Շիրակ": 300}
SHARES = {"Երևան": (0.5, "50,0%"), "Լոռի": (0.3, "30,0%"), "Շիրակ": (0.2, "20,0%")}
YEARS = ["2023", "2024", "2025"]
SEXES = ["Female", "Male"]
SEX_CASES = {"Female": 10, "Male": 12}
REGION_FILTER = "[ds].[Region Set]"
SEX_FILTER = "[ds].[none:Sex:nk]"
YEAR_PARAMETER = "[Parameters].[Year]"
MAIN = ["by sex", "share", "total", "trend"]
TITLES = {"by sex": "Cases by sex", "share": " Share of cases by region, 2025\n\n", "trend": "Cases, 2010-2025"}
# Text zones as (zone id, text, x, y); the zone ids are not in reading order.
TEXTS = {"Main": [("90", "Source: demo data", 10, 300), ("91", "Demo dashboard", 10, 5)],
         "Second": [("90", "Period: 01/01/2024-01/09/2024", 0, 0)]}
SHEETS = [
    {"sheet": "Main", "isDashboard": True, "isVisible": True, "namesOfSubsheets": MAIN, "windowId": "{MAIN}"},
    {"sheet": "Second", "isDashboard": True, "isVisible": True, "namesOfSubsheets": ["map"], "windowId": "{SECOND}"},
    {"sheet": "Hidden", "isDashboard": True, "isVisible": False, "namesOfSubsheets": ["secret"], "windowId": "{HIDDEN}"},
    {"sheet": "trend", "isDashboard": False, "isVisible": False, "namesOfSubsheets": [], "windowId": "{TREND}"},
]
WORKBOOK = {"workbook_repo_url": "Demo", "workbookName": "Demo workbook", "workbookLastPublishedAt": "2026-01-01T00:00:00Z",
            "workbookContentVersion": 1, "current_workbook_twbx_size": 1000, "vizql_root": "/vizql/w/Demo/v/Main"}


class Pool:
    """Values of one response; a worksheet refers to them by position."""

    def __init__(self, generation: int):
        # The padding shifts every position from one response to the next.
        self.values = {"integer": list(range(-generation, 0)), "real": [], "cstring": ["pad"] * generation}

    def typed(self, data_type: str, value) -> int:
        self.values[data_type].append(value)
        return len(self.values[data_type]) - 1

    def text(self, value: str) -> int:
        self.values["cstring"].append(value)
        return -len(self.values["cstring"])

    def segment(self) -> dict:
        return {"dataColumns": [{"dataType": data_type, "dataValues": values} for data_type, values in self.values.items()]}


def viz_data(pool: Pool, panes: list[list[tuple]]) -> dict:
    """Each pane is a list of (caption, data type, role, values or None, formatted aliases or None)."""
    columns = [{"fn": "[system:visual].[tuple_id]", "dataType": "integer",
                "paneIndices": list(range(len(panes))), "columnIndices": [0] * len(panes)}]
    by_caption = {}
    pane_list = []
    for pane_index, pane in enumerate(panes):
        marks = len(next(values if values is not None else aliases for _, _, _, values, aliases in pane))
        pane_columns = [{"tupleIds": list(range(1, marks + 1)), "valueIndices": [], "aliasIndices": [], "formatstrIndices": []}]
        for position, (caption, data_type, role, values, aliases) in enumerate(pane, 1):
            if caption not in by_caption:
                aggregation = "sum" if role == "measure" else "none"
                by_caption[caption] = {"fieldCaption": caption, "fn": f"[ds].[{aggregation}:{caption}:qk]", "dataType": data_type,
                                       "fieldRole": role, "paneIndices": [], "columnIndices": []}
                columns.append(by_caption[caption])
            by_caption[caption]["paneIndices"].append(pane_index)
            by_caption[caption]["columnIndices"].append(position)
            pane_columns.append({
                "tupleIds": [],
                "valueIndices": [pool.typed(data_type, value) for value in values or []],
                "aliasIndices": [pool.text(alias) for alias in aliases or []],
                "formatstrIndices": [],
            })
        pane_list.append({"paneDescriptor": {"xFields": [], "yFields": []}, "vizPaneColumns": pane_columns})
    return {"paneColumnsData": {"vizDataColumns": columns, "paneColumnsList": pane_list}}


class FakeTableau:
    def __init__(self, refuse=(), forget_default: bool = False, forget_all: bool = False, exclude_sex: bool = False,
                 relative: bool = False):
        self.main = [*MAIN, "count", "count -1"] if relative else MAIN
        self.sheets = [{**sheet, "namesOfSubsheets": self.main} if sheet["sheet"] == "Main" else sheet for sheet in SHEETS]
        self.dashboard = "Main"
        self.regions = [REGIONS[0]]
        self.sexes = list(SEXES)
        self.all_sexes = True
        self.sex_domain = list(SEXES)
        self.forget_all = forget_all
        self.exclude_sex = exclude_sex
        self.year = YEARS[-1]
        self.generation = 0
        self.refuse = set(refuse)
        self.forget_default = forget_default
        self.sent_titles = {}
        self.requests = []

    # Content

    def worksheet(self, name: str, pool: Pool) -> dict:
        year = int(self.year)
        if name == "by sex":
            return viz_data(pool, [[("Sex", "cstring", "dimension", list(self.sexes), None),
                                    ("Cases", "integer", "measure", [SEX_CASES[sex] for sex in self.sexes], None)]])
        if name == "share":
            return viz_data(pool, [[("Region", "cstring", "dimension", list(self.regions), None),
                                    ("Share", "real", "measure", [SHARES[region][0] for region in self.regions],
                                     [SHARES[region][1] for region in self.regions])]])
        if name == "total":
            return viz_data(pool, [[("Total", "real", "measure", None, [f"1 {year - 2000:03d}"])]])
        if name == "trend":
            base = sum(CASES[region] for region in self.regions)
            return viz_data(pool, [[("Year", "integer", "dimension", [year - 1, year], None),
                                    ("Cases", "integer", "measure", [base + year - 2001, base + year - 2000], None)]])
        if name in ("count", "count -1"):
            shown = year - 1 if name == "count -1" else year
            return viz_data(pool, [[("Count", "integer", "measure", [1000 + (shown - 2000) ** 2], None)]])
        if name == "map":
            return viz_data(pool, [
                [("Region", "cstring", "dimension", REGIONS, None), ("Cases", "integer", "measure", [100, 200, 300], None)],
                [("Region", "cstring", "dimension", REGIONS[::-1], None), ("Rate", "real", "measure", [3.5, 2.5, 1.5], None)],
            ])
        raise KeyError(name)

    def filters(self, name: str) -> list[dict]:
        if name in ("share", "trend"):
            return [{
                "caption": "Region", "fieldCaption": "Region Set", "name": ["ds", "Region Set"], "mode": "radiolist",
                "targetSheets": ["share", "trend"],
                "table": {"schema": [{"caption": "Region", "name": ["ds", "none:Region:nk"], "ordinal": 0}],
                          "tuples": [{"s": region in self.regions, "t": [{"v": region}]} for region in REGIONS]},
            }]
        if name == "by sex":
            # An include filter marks the members it shows, an exclude filter the members it hides.
            marked = [sex for sex in self.sex_domain if (sex in self.sexes) != self.exclude_sex]
            return [{
                "caption": "Sex", "fieldCaption": "Sex", "name": ["ds", "none:Sex:nk"], "mode": "checklist", "all": self.all_sexes,
                "exclude": self.exclude_sex, "targetSheets": ["by sex"],
                # A filter on "all" marks no member; a partial selection marks its members.
                "table": {"schema": [{"caption": "Sex", "name": ["ds", "none:Sex:nk"], "ordinal": 0}],
                          "tuples": [{"t": [{"v": sex}]} if self.all_sexes else {"s": sex in marked, "t": [{"v": sex}]}
                                     for sex in self.sex_domain]},
            }]
        return []

    def title(self, name: str) -> str | None:
        return f"Total, {self.year}" if name == "total" else TITLES.get(name)

    def zones(self, names: list[str], pool: Pool | None, parameter: bool, opened: bool = False) -> dict:
        zones = {}
        if opened:
            self.sent_titles = {}
            for zone_id, text, x, y in TEXTS.get(self.dashboard, []):
                zones[zone_id] = {"zoneCommon": {"x": x, "y": y}, "presModelHolder": {"dashboardText": {"caption": text}}}
        for name in names:
            visual = {"filtersJson": json.dumps(self.filters(name), ensure_ascii=False)}
            if pool is not None:
                visual["vizData"] = self.worksheet(name, pool)
            title = self.title(name)
            if title is not None and self.sent_titles.get(name) != title:
                visual["visualTitle"] = {"caption": title}
                self.sent_titles[name] = title
            zones[str(len(zones) + 1)] = {"worksheet": name, "presModelHolder": {"visual": visual}}
        if parameter:
            zones[str(len(zones) + 1)] = {"presModelHolder": {"parameterControl": {
                "fieldCaption": "Year", "parameterName": YEAR_PARAMETER, "formattedValue": self.year, "formattedValues": YEARS,
                "parameterDomainType": "list", "dataType": "integer",
            }}}
        return zones

    # Protocol

    def bootstrap(self) -> str:
        pool = Pool(self.generation)
        worksheets = {name: {"presModelHolder": {"genVizDataPresModel": self.worksheet(name, pool)}} for name in self.main}
        info = {"sheetName": "Main", "worldUpdate": {"applicationPresModel": {
            "workbookPresModel": {"sheetsInfo": self.sheets, "dashboardPresModel": {
                "sheetPath": {"sheetName": "Main"}, "zones": self.zones(self.main, None, True, opened=True)}},
            "dataDictionary": {"dataSegments": {}},
        }}}
        data = {"secondaryInfo": {"presModelMap": {
            "dataDictionary": {"presModelHolder": {"genDataDictionaryPresModel": {"dataSegments": {"0": pool.segment()}}}},
            "vizData": {"presModelHolder": {"genPresModelMapPresModel": {"presModelMap": worksheets}}},
        }}}
        chunks = [json.dumps(chunk, ensure_ascii=False) for chunk in (info, data)]
        return "".join(f"{len(chunk)};{chunk}" for chunk in chunks)

    def respond(self, names: list[str], parameter: bool, new_world: bool = False) -> dict:
        previous = self.generation
        self.generation += 1
        pool = Pool(self.generation)
        zones = self.zones(names, pool, parameter, opened=new_world)
        return {"vqlCmdResponse": {"layoutStatus": {"isWorldNew": new_world, "applicationPresModel": {
            "dataDictionary": {"dataSegments": {str(previous): None, str(self.generation): pool.segment()}},
            "workbookPresModel": {"dashboardPresModel": {"sheetPath": {"sheetName": self.dashboard}, "zones": zones}},
        }}}}

    def send(self, name: str, fields: dict[str, str]) -> dict:
        self.requests.append((name, dict(fields)))
        if name == "goto-sheet":
            sheet = next(item for item in self.sheets if item["windowId"] == fields["windowId"])
            self.dashboard = sheet["sheet"]
            return self.respond(sheet["namesOfSubsheets"], self.dashboard == "Main", new_world=True)
        if name == "categorical-filter-by-index":
            visual = json.loads(fields["visualIdPresModel"])
            assert visual == {"worksheet": visual["worksheet"], "dashboard": self.dashboard}
            assert fields["membershipTarget"] == "filter" and fields["filterUpdateType"] in ("filter-replace", "filter-all")
            if fields["globalFieldName"] == SEX_FILTER:
                if fields["filterUpdateType"] == "filter-all":
                    # Without the empty index list the real server answers HTTP 500.
                    assert fields["filterIndices"] == "[]", fields
                    if not self.forget_all:
                        self.sexes, self.all_sexes = list(SEXES), True
                else:
                    selection = [self.sex_domain[index] for index in json.loads(fields["filterIndices"])]
                    if self.exclude_sex:
                        selection = [sex for sex in SEXES if sex not in selection]
                    if not self.refuse.intersection(selection):
                        self.sexes, self.all_sexes = selection, False
                self.sex_domain = [None, *SEXES]
                return self.respond(["by sex"], False)
            # A command that names the domain column instead of the filter would add a second filter on the real server.
            assert fields["globalFieldName"] == REGION_FILTER and fields["filterUpdateType"] == "filter-replace", fields
            selection = [REGIONS[index] for index in json.loads(fields["filterIndices"])]
            forgotten = self.forget_default and selection == [REGIONS[0]]
            if not self.refuse.intersection(selection) and not forgotten:
                self.regions = selection
            return self.respond(["share", "trend"], False)
        if name == "set-parameter-value":
            assert fields["globalFieldName"] == YEAR_PARAMETER and fields["valueString"] in YEARS
            self.year = fields["valueString"]
            return self.respond(["total", "trend", *self.main[len(MAIN):]], True)
        raise AssertionError(f"Unexpected command {name}")


class OfflineClient:
    session = None

    def wait(self) -> None:
        pass

    def mark(self) -> None:
        pass


def source_record(source_id: str) -> dict:
    return {
        "source_id": source_id, "blog_page_id": "1", "title_hy": "Ցուցանիշներ", "nih_link_title": "Ցուցանիշներ",
        "blog_url": f"https://example.org/{source_id}.html", "canonical_url": f"https://example.org/{source_id}.html",
        "blog_updated": None, "tableau_url": f"https://public.tableau.com/views/Demo/{source_id}", "workbook_slug": "Demo",
        "view_slug": source_id, "local_page_path": f"data/raw/pages/{source_id}.html", "page_sha256": "0" * 64,
        "fetched_at": "2026-01-01T00:00:00+00:00",
    }


@contextmanager
def workspace(source_ids=("page",)):
    """A temporary project root with a source catalogue; every configured path points into it."""
    with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
        root = Path(directory).resolve()
        data = root / "data"
        paths = {"ROOT": root, "DATA_DIR": data, "RAW_DIR": data / "raw", "PAGES_DIR": data / "raw" / "pages",
                 "TABLEAU_DIR": data / "raw" / "tableau", "CATALOG_DIR": data / "catalog", "DUCKDB_PATH": data / "arm_nih_data.duckdb"}
        for name, value in paths.items():
            stack.enter_context(mock.patch.object(config, name, value))
        stack.enter_context(mock.patch.object(config, "HTTP_RETRIES", 1))
        for name in ("LABELS_PATH", "MODEL_PATH", "OVERRIDES_PATH"):
            stack.enter_context(mock.patch.object(translations, name, data / "translations" / f"{name.lower()}.csv"))
        write_json(config.CATALOG_DIR / "sources.json", [source_record(source_id) for source_id in source_ids])
        logging.disable(logging.CRITICAL)
        stack.callback(logging.disable, logging.NOTSET)
        yield root


@contextmanager
def offline(factory=FakeTableau):
    """Route the collector to a new fake session for every view it opens; yields the sessions it opened."""
    sessions = []

    def fetch_snapshot(session, tableau_url):
        server = factory()
        sessions.append(server)
        tableau_config = {**WORKBOOK, "sessionid": str(len(sessions) - 1)}
        return b"<html></html>", tableau_config, server.bootstrap(), {"x-tsi-request-id": "test"}

    def run_command(session, tableau_config, name, fields):
        return sessions[int(tableau_config["sessionid"])].send(name, fields)

    with mock.patch.object(fetch, "fetch_snapshot", fetch_snapshot), mock.patch.object(fetch, "run_command", run_command), \
            mock.patch.object(fetch, "Client", OfflineClient), mock.patch.object(fetch.time, "sleep", lambda seconds: None):
        yield sessions


def collect(source_ids=None, factory=FakeTableau) -> list[FakeTableau]:
    with offline(factory) as sessions:
        fetch.download_all(source_ids)
    return sessions
