"""Decode Tableau presentation models into mark tables without mixing panes.

A Tableau worksheet is rendered as one or more panes. Every pane has its own marks (tuples) and its own columns;
the same field can appear in several panes with a different mark order. Columns are therefore only aligned inside
a pane. The tables produced here keep one row per mark and record the pane of every row, so a measure is never
placed next to a dimension value of another mark.

The module is pure: it performs no network or file access and keeps no state between sources.
"""

import hashlib
import json

FORMAT_VERSION = 2
NULL_MARKER = "%null%"
TUPLE_ID_FIELD = "[system:visual].[tuple_id]"
REPRESENTATIONS = (("value", "valueIndices"), ("alias", "aliasIndices"))


class DecodeError(ValueError):
    pass


def segment_order(key) -> tuple[int, int | str]:
    text = str(key)
    return (0, int(text)) if text.isdigit() else (1, text)


class DataDictionary:
    """The session data dictionary: numbered segments that the server adds, replaces and deletes."""

    def __init__(self):
        self.segments = {}
        self._values = None

    def reset(self) -> None:
        self.segments = {}
        self._values = None

    def update(self, segments: dict | None) -> None:
        for key, segment in (segments or {}).items():
            if segment is None:
                self.segments.pop(key, None)
            else:
                self.segments[key] = segment
        self._values = None

    def values(self) -> dict[str, list]:
        if self._values is None:
            values = {}
            for key in sorted(self.segments, key=segment_order):
                for column in self.segments[key]["dataColumns"]:
                    values.setdefault(column["dataType"], []).extend(column["dataValues"])
            self._values = values
        return self._values


def lookup(index: int, typed: list, strings: list):
    try:
        value = typed[index] if index >= 0 else strings[-index - 1]
    except IndexError as error:
        raise DecodeError(f"Data dictionary index {index} is out of range") from error
    return None if value == NULL_MARKER else value


def empty_table(name: str) -> dict:
    return {"format": FORMAT_VERSION, "worksheet": name, "columns": [], "column_fields": [], "fields": [],
            "panes": [], "row_pane": [], "data": []}


def decode_worksheet(name: str, viz_data: dict, values: dict[str, list]) -> dict:
    """Return the mark table of one worksheet; panes are stacked, never joined by position."""
    columns_data = viz_data.get("paneColumnsData")
    if not columns_data:
        return empty_table(name)
    strings = values.get("cstring", [])
    panes = columns_data["paneColumnsList"]
    fields = []
    field_index = {}
    key_owner = {}
    cells = [{} for _ in panes]
    pane_rows = [None] * len(panes)

    def set_rows(pane: int, count: int) -> None:
        if pane_rows[pane] is None:
            pane_rows[pane] = count
        elif pane_rows[pane] != count:
            raise DecodeError(f"{name}: pane {pane} has columns of {pane_rows[pane]} and {count} marks")

    for column in columns_data["vizDataColumns"]:
        occurrences = list(zip(column["paneIndices"], column["columnIndices"], strict=True))
        caption = column.get("fieldCaption")
        if not caption:
            if column.get("fn") == TUPLE_ID_FIELD:
                for pane, position in occurrences:
                    set_rows(pane, len(panes[pane]["vizPaneColumns"][position].get("tupleIds") or []))
            continue
        full_name = column.get("fn") or ""
        identity = (caption, full_name)
        if identity not in field_index:
            key = caption if key_owner.setdefault(caption, full_name) == full_name else f"{caption}-{full_name}"
            if key_owner.setdefault(key, full_name) != full_name:
                raise DecodeError(f"{name}: ambiguous field key {key!r}")
            field_index[identity] = len(fields)
            fields.append({"key": key, "caption": caption, "fn": full_name or None,
                           "role": column.get("fieldRole"), "data_type": column.get("dataType")})
        index = field_index[identity]
        typed = values.get(column.get("dataType"), strings)
        for pane, position in occurrences:
            pane_column = panes[pane]["vizPaneColumns"][position]
            for representation, source in REPRESENTATIONS:
                indices = pane_column.get(source) or []
                if not indices:
                    continue
                decoded = [lookup(item, typed, strings) for item in indices]
                set_rows(pane, len(decoded))
                if cells[pane].setdefault((index, representation), decoded) != decoded:
                    raise DecodeError(f"{name}: field {fields[index]['key']!r} occurs twice in pane {pane} with different values")

    column_fields = [[index, representation] for index in range(len(fields)) for representation, _ in REPRESENTATIONS
                     if any((index, representation) in pane for pane in cells)]
    position_of = {tuple(item): position for position, item in enumerate(column_fields)}
    table = empty_table(name)
    table["columns"] = [f"{fields[index]['key']}-{representation}" for index, representation in column_fields]
    table["column_fields"] = column_fields
    table["fields"] = fields
    for pane, pane_cells in enumerate(cells):
        count = pane_rows[pane] or 0
        present = sorted(position_of[item] for item in pane_cells)
        descriptor = panes[pane].get("paneDescriptor") or {}
        table["panes"].append({"rows": count, "columns": present,
                               "x_fields": descriptor.get("xFields") or [], "y_fields": descriptor.get("yFields") or []})
        for row in range(count):
            record = [None] * len(column_fields)
            for item, decoded in pane_cells.items():
                record[position_of[item]] = decoded[row]
            table["data"].append(record)
            table["row_pane"].append(pane)
    return table


def table_signature(table: dict) -> str:
    """Content hash that ignores the order of marks inside a pane."""
    rows = sorted(json.dumps([pane, row], ensure_ascii=False, sort_keys=True)
                  for pane, row in zip(table["row_pane"], table["data"], strict=True))
    payload = json.dumps([table["columns"], [pane["columns"] for pane in table["panes"]], rows], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def cell_count(table: dict) -> int:
    return sum(pane["rows"] * len(pane["columns"]) for pane in table["panes"])


def serialize_table(table: dict) -> str:
    """Compact JSON with one mark per line, so that snapshots diff by row."""
    head = {key: value for key, value in table.items() if key != "data"}
    prefix = json.dumps(head, ensure_ascii=False, allow_nan=False, separators=(",", ":"))[:-1]
    rows = ",\n".join(json.dumps(row, ensure_ascii=False, allow_nan=False, separators=(",", ":")) for row in table["data"])
    return prefix + ',"data":[\n' + rows + ("\n" if rows else "") + "]}\n"


def global_field_name(name: list[str]) -> str:
    return f"[{name[0]}].[{name[1]}]"


def parse_filters(filters_json: str) -> list[dict]:
    """Categorical quick filters of a worksheet with their domain and current selection.

    A filter is addressed by its own name. The name of the domain column can differ (a filter on a set shows the
    members of the underlying field); sending a command with the column name would add a second filter instead of
    changing the published one.
    """
    filters = []
    for item in json.loads(filters_json):
        table = item.get("table") or {}
        schema = table.get("schema") or []
        if not schema or "tuples" not in table or not item.get("name"):
            continue
        members = [member for member in table["tuples"] if member.get("t")]
        values = [member["t"][0]["v"] for member in members]
        everything = bool(item.get("all") or item.get("allChecked"))
        filters.append({
            "column": schema[0]["caption"],
            "caption": item.get("caption") or None,
            "field_caption": item.get("fieldCaption"),
            "global_field_name": global_field_name(item["name"]),
            "domain_field_name": global_field_name(schema[0]["name"]),
            "column_count": len(schema),
            "values": values,
            "selection": values if everything else [member["t"][0]["v"] for member in members if member.get("s") is True],
            "all": everything,
            "exclude": bool(item.get("exclude")),
            "mode": item.get("mode"),
            "domain_type": item.get("domainType"),
            "target_sheets": list(item.get("targetSheets") or []),
        })
    return filters


def is_selectable(definition: dict) -> bool:
    """A single-column include filter that publishes its domain: one of its values can be selected by position."""
    return definition["column_count"] == 1 and not definition["exclude"] and bool(definition["values"])


def selects_all(definition: dict) -> bool:
    return bool(definition["all"]) or len(definition["selection"]) >= len(definition["values"])


def is_expandable(definition: dict) -> bool:
    """A selectable filter that publishes a part of its domain selected; its values are collected in combinations."""
    return is_selectable(definition) and not selects_all(definition)


def excludes_nothing(definition: dict) -> bool:
    """A single-column exclude filter on "all": it shows every value, and excluding all values but one shows that one."""
    return definition["column_count"] == 1 and definition["exclude"] and bool(definition["all"]) and bool(definition["values"])


def shown_values(definition: dict) -> list:
    """Values that the filter lets through: the selected ones, or for an exclude filter the ones it does not exclude."""
    if not definition["exclude"]:
        return list(definition["selection"])
    if definition["all"]:
        return list(definition["values"])
    return [value for value in definition["values"] if value not in definition["selection"]]


def shows_all(definition: dict) -> bool:
    return bool(definition["all"]) or not definition["selection"] if definition["exclude"] else selects_all(definition)


def is_complete(definition: dict) -> bool:
    """A filter that shows all of at least two values; its values are collected one at a time.

    Either a selectable filter that publishes all values selected or an exclude filter that excludes none.
    """
    return len(definition["values"]) > 1 and (is_selectable(definition) and selects_all(definition) or excludes_nothing(definition))


def filter_identity(worksheet: str, definition: dict) -> tuple[str, tuple[str, ...]]:
    """Identity of a quick filter inside a dashboard.

    A filter applied to several worksheets is listed by each of them and is one control. A filter that does not
    list its own worksheet among the targets is local to that worksheet.
    """
    targets = tuple(sorted(definition["target_sheets"])) if worksheet in definition["target_sheets"] else (worksheet,)
    return definition["global_field_name"], targets


def parse_parameter(control: dict) -> dict:
    return {
        "column": control.get("fieldCaption"),
        "global_field_name": control["parameterName"],
        "value": control.get("formattedValue"),
        "values": list(control.get("formattedValues") or []),
        "domain_type": control.get("parameterDomainType"),
        "data_type": control.get("dataType"),
    }


class VizState:
    """Client-side view of one Tableau session, updated by the bootstrap and by every command response.

    Worksheets are decoded when their zone arrives, against the dictionary of that response. A zone that the
    server does not send again keeps its decoded table, so no stale indices are ever resolved later. The same
    holds for the worksheet titles and the dashboard texts: the server sends them again only when they change.
    """

    def __init__(self):
        self.dictionary = DataDictionary()
        self.dashboard = None
        self.sheets = []
        self.tables = {}
        self.filters = {}
        self.parameters = {}
        self.titles = {}
        self.texts = {}

    def _reset_world(self) -> None:
        self.dictionary.reset()
        self.tables = {}
        self.filters = {}
        self.parameters = {}
        self.titles = {}
        self.texts = {}

    def dashboard_texts(self) -> list[str]:
        """Texts of the text zones of the dashboard in reading order: top to bottom, then left to right."""
        ordered = sorted(self.texts.items(), key=lambda item: (item[1]["y"], item[1]["x"], segment_order(item[0])))
        return [text["text"] for _, text in ordered if text["text"].strip()]

    def _apply_workbook(self, workbook: dict) -> list[tuple[str, dict]]:
        if workbook.get("sheetsInfo"):
            self.sheets = [{"sheet": sheet["sheet"], "isDashboard": sheet["isDashboard"], "isVisible": sheet["isVisible"],
                            "namesOfSubsheets": sheet.get("namesOfSubsheets") or [], "windowId": sheet["windowId"]}
                           for sheet in workbook["sheetsInfo"]]
        dashboard = workbook.get("dashboardPresModel") or {}
        sheet_path = dashboard.get("sheetPath") or {}
        if sheet_path.get("sheetName"):
            self.dashboard = sheet_path["sheetName"]
        rendered = []
        for zone_id, zone in (dashboard.get("zones") or {}).items():
            holder = (zone or {}).get("presModelHolder") or {}
            if "parameterControl" in holder:
                parameter = parse_parameter(holder["parameterControl"])
                self.parameters[parameter["global_field_name"]] = parameter
            if "dashboardText" in holder:
                # A zone that is sent again without its position keeps the position it had.
                known = self.texts.get(str(zone_id), {})
                common = (zone or {}).get("zoneCommon") or {}
                self.texts[str(zone_id)] = {"x": common.get("x", known.get("x", 0)), "y": common.get("y", known.get("y", 0)),
                                            "text": (holder["dashboardText"] or {}).get("caption") or ""}
            visual = holder.get("visual")
            worksheet = (zone or {}).get("worksheet")
            if not visual or not worksheet:
                continue
            if "visualTitle" in visual:
                self.titles[worksheet] = (visual["visualTitle"] or {}).get("caption") or ""
            if "filtersJson" in visual:
                self.filters[worksheet] = parse_filters(visual["filtersJson"])
            if "vizData" in visual:
                rendered.append((worksheet, visual["vizData"]))
        return rendered

    def _decode(self, rendered: list[tuple[str, dict]]) -> list[str]:
        values = self.dictionary.values()
        for worksheet, viz_data in rendered:
            self.tables[worksheet] = decode_worksheet(worksheet, viz_data, values)
        return [worksheet for worksheet, _ in rendered]

    def apply_bootstrap(self, info: dict, data: dict) -> list[str]:
        self._reset_world()
        application = info["worldUpdate"]["applicationPresModel"]
        self.dashboard = info.get("sheetName")
        self._apply_workbook(application["workbookPresModel"])
        self.dictionary.update((application.get("dataDictionary") or {}).get("dataSegments"))
        model = (data.get("secondaryInfo") or {}).get("presModelMap") or {}
        dictionary = ((model.get("dataDictionary") or {}).get("presModelHolder") or {}).get("genDataDictionaryPresModel") or {}
        self.dictionary.update(dictionary.get("dataSegments"))
        worksheets = (((model.get("vizData") or {}).get("presModelHolder") or {}).get("genPresModelMapPresModel") or {})
        rendered = [(worksheet, holder["presModelHolder"]["genVizDataPresModel"])
                    for worksheet, holder in (worksheets.get("presModelMap") or {}).items()]
        return self._decode(rendered)

    def apply_command(self, response: dict) -> list[str]:
        """Apply one command response and return the worksheets it rendered again."""
        layout = response["vqlCmdResponse"]["layoutStatus"]
        application = layout.get("applicationPresModel")
        if not application:
            return []
        if layout.get("isWorldNew"):
            self._reset_world()
        self.dictionary.update((application.get("dataDictionary") or {}).get("dataSegments"))
        rendered = self._apply_workbook(application.get("workbookPresModel") or {})
        return self._decode(rendered)
