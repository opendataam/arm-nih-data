import json
import logging
import math
import re
from itertools import islice

import duckdb

from . import config
from .checks import collection_report
from .decode import FORMAT_VERSION
from .translations import contains_armenian, required_texts, translated, translation_map
from .utils import clean_text, read_json, sha256_file, stable_id

log = logging.getLogger(__name__)
YEAR = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
# A date range such as 01/01/2025-01/09/2025; only the two years are read, so the order of day and month does not matter.
PERIOD = re.compile(r"(?<!\d)\d{1,2}[./]\d{1,2}[./]((?:19|20)\d{2})\s*[-–—]\s*\d{1,2}[./]\d{1,2}[./]((?:19|20)\d{2})(?!\d)")
GROUP_SPACE = " \u00a0\u202f"
INTEGER = re.compile(r"[+-]?\d+")
DOT_NUMBER = re.compile(r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")
COMMA_NUMBER = re.compile(rf"[+-]?(?:\d{{1,3}}(?:[{GROUP_SPACE}]\d{{3}})+|\d+)(?:,\d+)?")
# Formatted numbers that can be read in one way only. One separator followed by exactly three digits is ambiguous:
# "1,234" is 1234 with a decimal point and 1.234 with a decimal comma, so it is no evidence for either.
DOT_EVIDENCE = re.compile(r"[+-]?(?:\d{1,3}(?:,\d{3})+\.\d+|\d+\.(?:\d{1,2}|\d{4,})|\d{1,3}(?:,\d{3}){2,})\s?%?")
COMMA_EVIDENCE = re.compile(rf"[+-]?(?:\d{{1,3}}(?:[{GROUP_SPACE}]\d{{3}})+(?:,\d+)?|\d+,(?:\d{{1,2}}|\d{{4,}}))\s?%?")
YEAR_CONTEXT = ("year", "yr:", "թվական", "տարեթիվ", "ամսաթիվ")
YEAR_CAPTIONS = {"թ", "թ․", "թ.", "թվ", "թվ.", "տ/թ", "year", "yr"}
# A column that is named by a year, such as «2010թ» or «2025», in a table with one column per year.
YEAR_COLUMN = re.compile(r"((?:19|20)\d{2})\s*թ?[.․]?")
# A worksheet name that marks a year relative to the selected one, such as «cure_date -1» or «female -1-».
RELATIVE_NAME = re.compile(r"-\s*\d\s*-?\s*$")
REGIONS = [
    {"region_id": "armenia", "region_code": "AM", "name_hy": "Հայաստան", "name_en": "Armenia", "name_ru": "Армения"},
    {"region_id": "aragatsotn", "region_code": "AM-AG", "name_hy": "Արագածոտն", "name_en": "Aragatsotn", "name_ru": "Арагацотн"},
    {"region_id": "ararat", "region_code": "AM-AR", "name_hy": "Արարատ", "name_en": "Ararat", "name_ru": "Арарат"},
    {"region_id": "armavir", "region_code": "AM-AV", "name_hy": "Արմավիր", "name_en": "Armavir", "name_ru": "Армавир"},
    {"region_id": "gegharkunik", "region_code": "AM-GR", "name_hy": "Գեղարքունիք", "name_en": "Gegharkunik", "name_ru": "Гегаркуник"},
    {"region_id": "yerevan", "region_code": "AM-ER", "name_hy": "Երևան", "name_en": "Yerevan", "name_ru": "Ереван"},
    {"region_id": "lori", "region_code": "AM-LO", "name_hy": "Լոռի", "name_en": "Lori", "name_ru": "Лори"},
    {"region_id": "kotayk", "region_code": "AM-KT", "name_hy": "Կոտայք", "name_en": "Kotayk", "name_ru": "Котайк"},
    {"region_id": "shirak", "region_code": "AM-SH", "name_hy": "Շիրակ", "name_en": "Shirak", "name_ru": "Ширак"},
    {"region_id": "syunik", "region_code": "AM-SU", "name_hy": "Սյունիք", "name_en": "Syunik", "name_ru": "Сюник"},
    {"region_id": "vayots_dzor", "region_code": "AM-VD", "name_hy": "Վայոց ձոր", "name_en": "Vayots Dzor", "name_ru": "Вайоц Дзор"},
    {"region_id": "tavush", "region_code": "AM-TV", "name_hy": "Տավուշ", "name_en": "Tavush", "name_ru": "Тавуш"},
]
REGION_ALIASES = {
    "armenia": ("հհ", "հայաստան", "armenia"),
    "aragatsotn": ("արագածոտն", "aragatsotn"),
    "ararat": ("արարատ", "ararat"),
    "armavir": ("արմավիր", "armavir"),
    "gegharkunik": ("գեղարքունիք", "gegharkunik", "gegharqunik"),
    "yerevan": ("երևան", "երեւան", "yerevan"),
    "lori": ("լոռի", "lori"),
    "kotayk": ("կոտայք", "kotayk"),
    "shirak": ("շիրակ", "shirak"),
    "syunik": ("սյունիք", "syunik"),
    "vayots_dzor": ("վայոց ձոր", "vayots dzor"),
    "tavush": ("տավուշ", "tavush"),
}


def insert(connection, table: str, records, batch_size: int = 5000) -> int:
    columns = [row[0] for row in connection.execute(f"DESCRIBE {table}").fetchall()]
    iterator = iter(records)
    total = 0
    while True:
        batch = list(islice(iterator, batch_size))
        if not batch:
            break
        values = [record.get(column) for record in batch for column in columns]
        row_placeholders = "(" + ", ".join("?" for _ in columns) + ")"
        placeholders = ", ".join(row_placeholders for _ in batch)
        connection.execute(f"INSERT INTO {table} VALUES {placeholders}", values)
        total += len(batch)
    return total


def boolean(value) -> bool:
    return value is True or str(value).casefold() in ("1", "true", "yes")


def localized(records, value, lang: str):
    if value is None:
        return None
    if contains_armenian(value):
        return translated(records, value, lang)
    return value


def numeric(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def number_format(texts) -> str:
    """Convention of the numbers that a source publishes as formatted text: dot, comma or mixed.

    Workbooks differ: some print 27,754 and 4.94, others 1 560 and 28,82%. The convention is decided by the strings
    that can be read in one way only. Without such strings the decimal point is assumed; when both kinds occur the
    source is mixed and only plain integers are parsed.
    """
    dot = comma = False
    for text in texts:
        candidate = text.strip()
        dot = dot or bool(DOT_EVIDENCE.fullmatch(candidate))
        comma = comma or bool(COMMA_EVIDENCE.fullmatch(candidate))
        if dot and comma:
            return "mixed"
    return "comma" if comma else "dot"


def observation_number(value, convention: str = "dot"):
    """A typed number, or a number published as text and parsed strictly by the convention of its source."""
    number = numeric(value)
    if number is not None:
        return number
    if not isinstance(value, str):
        return None
    text = value.strip()
    if INTEGER.fullmatch(text):
        return float(text)
    if convention == "dot" and DOT_NUMBER.fullmatch(text):
        return float(text.replace(",", ""))
    if convention == "comma" and COMMA_NUMBER.fullmatch(text):
        return float(re.sub(f"[{GROUP_SPACE}]", "", text).replace(",", "."))
    return None


def state_year(state: dict) -> int | None:
    """Year selected by a quick filter. The year of a parameter depends on the worksheet, see parameter_years."""
    if state["extraction_method"] != "filter_value":
        return None
    for selection in state.get("selection") or []:
        match = YEAR.search(str(selection.get("value", "")))
        if match:
            return int(match.group(1))
    return None


def stated_year(text: str | None) -> int | None:
    """The year that a title states, when it states exactly one; a range or a list of years is not a year."""
    years = set(YEAR.findall(text or ""))
    return int(years.pop()) if len(years) == 1 else None


def period_year(texts) -> int | None:
    """The year of the date ranges that the dashboard texts state, when all of them lie within one year."""
    years = {year for text in texts or [] for match in PERIOD.finditer(text) for year in match.groups()}
    return int(years.pop()) if len(years) == 1 else None


def inherited_year(filter_year, title_year, parameter_year, text_year, source_year) -> tuple[int | None, str | None]:
    """Year of the marks that carry no year field, from the most specific statement that exists, and its basis."""
    for year, basis in ((filter_year, "filter"), (title_year, "worksheet_title"), (parameter_year, "parameter"),
                        (text_year, "dashboard_text"), (source_year, "source_title")):
        if year is not None:
            return year, basis
    return None, None


def value_signature(payload: dict) -> tuple:
    """Numbers of a worksheet in ascending order, or its texts when it holds no number.

    Worksheets that show the same values have the same signature, whatever their fields are called.
    """
    cells = [value for row in payload["data"] for value in row]
    numbers = sorted(number for number in map(numeric, cells) if number is not None)
    return tuple(numbers) if numbers else tuple(sorted(value for value in cells if isinstance(value, str)))


def year_offsets(series: dict[str, dict[int, tuple]]) -> dict[str, int | None]:
    """Years between the selected year and the year that each worksheet of a dashboard shows.

    `series` gives, for every worksheet that the year parameter changes, its value signature by selected year.
    A worksheet shows the selected year (offset 0) unless it repeats another worksheet with a delay: when it shows
    for every selected year the values that the other one shows for an earlier year, it is that many years behind
    the other. The delay has to hold for all selected years that can be compared and for two different sets of
    values at least. A worksheet has no offset (None) when its name marks a relative year, such as «-1», and its
    values confirm no delay, or when its delays contradict each other.
    """
    years = [year for own in series.values() for year in own]
    delays = {}
    for name, own in series.items():
        for other, base in series.items():
            for delay in range(1, max(years) - min(years) + 1) if other != name else ():
                pairs = [(values, base[year - delay]) for year, values in own.items() if year - delay in base]
                if len({values for values, _ in pairs if values}) > 1 and all(values == earlier for values, earlier in pairs):
                    delays.setdefault(name, []).append((other, delay))

    def offset(name: str, trail: tuple = ()) -> int | None:
        if name in trail:
            return None
        if name not in delays:
            return None if RELATIVE_NAME.search(name) else 0
        bases = [(offset(other, (*trail, name)), delay) for other, delay in delays[name]]
        found = {base - delay for base, delay in bases if base is not None}
        return found.pop() if len(found) == 1 else None

    return {name: offset(name) for name in series}


def year_parameter(manifest: dict) -> str | None:
    """Global name of the parameter of the workbook that selects a year: the only one that took several values, all of them years."""
    values = {}
    for snapshot in manifest["worksheets"]:
        for parameter in snapshot["parameters"]:
            values.setdefault(parameter["global_field_name"], set()).add(str(parameter["value"]))
    names = [name for name, found in values.items() if len(found) > 1 and all(YEAR.fullmatch(value) for value in found)]
    return names[0] if len(names) == 1 else None


def parameter_years(manifest: dict) -> dict[tuple[str, int], int]:
    """Year that the year parameter gives to the worksheet snapshots of a source, by (state_id, worksheet_index).

    Only a worksheet that the parameter changes gets a year: one that has a snapshot in the state of another value
    of the parameter. Its year is the selected year, moved by the offset that its values show, see year_offsets.
    The offsets of a dashboard are read from its default state and its parameter states; the filter states of the
    dashboard were collected with the default value of the parameter and take their year in the same way. A year
    that the parameter does not offer is not given: a worksheet that shows the year before the first one of the
    parameter has no data to show.
    """
    name = year_parameter(manifest)
    if name is None:
        return {}
    selected = {}
    for snapshot in manifest["worksheets"]:
        for parameter in snapshot["parameters"]:
            if parameter["global_field_name"] == name:
                selected[(snapshot["state_id"], snapshot["worksheet_index"])] = int(parameter["value"])
    dashboards = {state["state_id"]: state.get("parent_state_id") or state["state_id"] for state in manifest["states"]}
    parameter_states = {state["state_id"] for state in manifest["states"] if state["extraction_method"] == "parameter_value"
                        and any(item.get("global_field_name") == name for item in state.get("selection") or [])}
    changed = {(dashboards[snapshot["state_id"]], snapshot["worksheet_name"])
               for snapshot in manifest["worksheets"] if snapshot["state_id"] in parameter_states}
    series = {}
    for snapshot in manifest["worksheets"]:
        state_id, worksheet = snapshot["state_id"], snapshot["worksheet_name"]
        year = selected.get((state_id, snapshot["worksheet_index"]))
        if year is not None and (dashboards[state_id], worksheet) in changed and (state_id in parameter_states or state_id == dashboards[state_id]):
            series.setdefault(dashboards[state_id], {}).setdefault(worksheet, {})[year] = value_signature(load_snapshot(snapshot))
    offsets = {dashboard: year_offsets(worksheets) for dashboard, worksheets in series.items()}
    offered = set(selected.values())
    years = {}
    for snapshot in manifest["worksheets"]:
        key = (snapshot["state_id"], snapshot["worksheet_index"])
        offset = offsets.get(dashboards[snapshot["state_id"]], {}).get(snapshot["worksheet_name"])
        if offset is not None and key in selected and selected[key] + offset in offered:
            years[key] = selected[key] + offset
    return years


def repeated_snapshots(manifest: dict) -> dict[tuple[str, int], str]:
    """First state with the same table, by (state_id, worksheet_index), for every snapshot that repeats an earlier one.

    Two selections can show the same table of a worksheet: a code and the name of the same disease, for example.
    States are taken in the order of collection, so a default state comes before the states of its filters.
    """
    order = {state["state_id"]: position for position, state in enumerate(manifest["states"])}
    first = {}
    repeats = {}
    for snapshot in sorted(manifest["worksheets"], key=lambda record: order[record["state_id"]]):
        original = first.setdefault((snapshot["worksheet_name"], snapshot["sha256"]), snapshot["state_id"])
        if original != snapshot["state_id"]:
            repeats[(snapshot["state_id"], snapshot["worksheet_index"])] = original
    return repeats


def row_year(field_key: str, caption: str, value, alias, fallback: int | None) -> int | None:
    context = f"{field_key} {caption}".casefold()
    normalized_caption = caption.casefold().strip()
    aggregate = re.fullmatch(r"(?:sum|agg|attr|avg|min|max)\((.*)\)", normalized_caption)
    if aggregate:
        normalized_caption = aggregate.group(1).strip()
    if any(marker in context for marker in YEAR_CONTEXT) or normalized_caption in YEAR_CAPTIONS:
        number = numeric(value)
        if number is not None and number.is_integer() and 1900 <= number <= 2100:
            return int(number)
        for candidate in (value, alias):
            if isinstance(candidate, str):
                # A year label may carry the Armenian year mark, such as «2023թ», when it has no published alias.
                match = YEAR_COLUMN.fullmatch(clean_text(candidate) or "")
                if match:
                    return int(match.group(1))
    column = YEAR_COLUMN.fullmatch(normalized_caption)
    if column:
        return int(column.group(1))
    return fallback


def region_id(*values) -> str | None:
    for value in values:
        text = clean_text(value)
        if not text:
            continue
        candidates = {text.casefold()}
        if "/" in text:
            left = clean_text(text.rsplit("/", 1)[0])
            right = clean_text(text.rsplit("/", 1)[1])
            if left:
                candidates.add(left.casefold())
            if right:
                candidates.add(right.casefold())
        for region, aliases in REGION_ALIASES.items():
            if candidates.intersection(aliases):
                return region
    return None


def source_workbook(source: dict) -> dict:
    tableau_config = read_json(config.ROOT / "data" / "raw" / "tableau" / source["source_id"] / "config.json")
    return {
        "workbook_id": tableau_config.get("workbook_repo_url") or source["workbook_slug"],
        "tableau_name": tableau_config.get("workbookName"),
        "last_published_at": tableau_config.get("workbookLastPublishedAt"),
        "content_version": tableau_config.get("workbookContentVersion"),
        "twbx_size_bytes": tableau_config.get("current_workbook_twbx_size"),
    }


def load_metadata(connection, sources, manifests, translations):
    insert(connection, "meta_language", [
        {"lang": "hy", "name_en": "Armenian", "name_native": "Հայերեն"},
        {"lang": "en", "name_en": "English", "name_native": "English"},
        {"lang": "ru", "name_en": "Russian", "name_native": "Русский"},
    ])
    workbooks = {}
    source_workbooks = {}
    for source in sources:
        workbook = source_workbook(source)
        source_workbooks[source["source_id"]] = workbook["workbook_id"]
        workbooks.setdefault(workbook["workbook_id"], workbook)
    insert(connection, "meta_workbook", workbooks.values())
    source_years = {source["source_id"]: stated_year(source["title_hy"]) for source in sources}
    insert(connection, "meta_source", [{
        **source,
        "workbook_id": source_workbooks[source["source_id"]],
        "title_en": translated(translations, source["title_hy"], "en"),
        "title_ru": translated(translations, source["title_hy"], "ru"),
        "title_year": source_years[source["source_id"]],
    } for source in sources])
    states = []
    filters = []
    worksheets = {}
    snapshots = []
    state_years = {}
    years = {}
    for manifest in manifests:
        source_id = manifest["source_id"]
        workbook_id = source_workbooks[source_id]
        for state in manifest["states"]:
            year = state_year(state)
            text_year = period_year(state["dashboard_texts"])
            state_years[(source_id, state["state_id"])] = (year, text_year)
            selection = state.get("selection") or []
            states.append({
                "source_id": source_id,
                "state_id": state["state_id"],
                "workbook_id": workbook_id,
                "parent_state_id": state.get("parent_state_id"),
                "extraction_method": state["extraction_method"],
                "dashboard_hy": state["dashboard_name"] if contains_armenian(state["dashboard_name"]) else None,
                "dashboard_en": localized(translations, state["dashboard_name"], "en"),
                "dashboard_ru": localized(translations, state["dashboard_name"], "ru"),
                "target_worksheet_name": state.get("target_worksheet_name"),
                "selection_json": json.dumps(selection, ensure_ascii=False),
                "worksheet_count": state["worksheet_count"],
                "row_count": state["row_count"],
                "state_year": year,
                "dashboard_texts_json": json.dumps(state["dashboard_texts"], ensure_ascii=False),
                **{f"dashboard_texts_{lang}_json": json.dumps([localized(translations, text, lang) for text in state["dashboard_texts"]],
                                                              ensure_ascii=False) for lang in ("en", "ru")},
                "text_year": text_year,
            })
            for index, selected in enumerate(selection):
                filters.append({
                    "source_id": source_id,
                    "state_id": state["state_id"],
                    "filter_seq": index,
                    "control": "parameter" if state["extraction_method"] == "parameter_value" else "filter",
                    "column_name": selected.get("column"),
                    "column_hy": clean_text(selected.get("column")) if contains_armenian(selected.get("column")) else None,
                    "global_field_name": selected.get("global_field_name"),
                    "value": selected.get("value"),
                    "value_hy": clean_text(selected.get("value")) if contains_armenian(selected.get("value")) else None,
                })
        selected_years = parameter_years(manifest)
        repeats = repeated_snapshots(manifest)
        for snapshot in manifest["worksheets"]:
            name = snapshot["worksheet_name"]
            title = snapshot["title"].strip()
            title_year = stated_year(title)
            parameter_year = selected_years.get((snapshot["state_id"], snapshot["worksheet_index"]))
            filter_year, text_year = state_years[(source_id, snapshot["state_id"])]
            years[(source_id, snapshot["state_id"], snapshot["worksheet_index"])] = inherited_year(
                filter_year, title_year, parameter_year, text_year, source_years[source_id])
            worksheet_id = stable_id("worksheet", workbook_id + "\0" + name)
            worksheets[worksheet_id] = {
                "worksheet_id": worksheet_id,
                "workbook_id": workbook_id,
                "worksheet_name": name,
                "name_hy": name if contains_armenian(name) else None,
                "name_en": localized(translations, name, "en"),
                "name_ru": localized(translations, name, "ru"),
            }
            snapshots.append({
                "source_id": source_id,
                "state_id": snapshot["state_id"],
                "worksheet_index": snapshot["worksheet_index"],
                "worksheet_id": worksheet_id,
                "row_count": snapshot["row_count"],
                "column_count": snapshot["column_count"],
                "pane_count": snapshot["pane_count"],
                "cell_count": snapshot["cell_count"],
                "columns_json": json.dumps(snapshot["columns"], ensure_ascii=False),
                "local_path": snapshot["local_path"],
                "sha256": snapshot["sha256"],
                "title_text": title or None,
                "title_en": localized(translations, title or None, "en"),
                "title_ru": localized(translations, title or None, "ru"),
                "title_year": title_year,
                "parameter_year": parameter_year,
                "same_as_state_id": repeats.get((snapshot["state_id"], snapshot["worksheet_index"])),
                "filters_json": json.dumps(snapshot["filters"], ensure_ascii=False),
                "parameters_json": json.dumps(snapshot["parameters"], ensure_ascii=False),
            })
    insert(connection, "meta_state", states)
    insert(connection, "state_filter", filters)
    insert(connection, "meta_worksheet", worksheets.values())
    insert(connection, "meta_worksheet_snapshot", snapshots)
    insert(connection, "dim_region", REGIONS)
    return source_workbooks, years


def snapshot_record(manifest: dict, convention: str) -> dict:
    return {
        "source_id": manifest["source_id"],
        "fetched_at": manifest["fetched_at"],
        "config_path": manifest["config_path"],
        "config_sha256": manifest["config_sha256"],
        "bootstrap_path": manifest["bootstrap_path"],
        "bootstrap_sha256": manifest["bootstrap_sha256"],
        "commands_path": manifest["commands_path"],
        "commands_sha256": manifest["commands_sha256"],
        "response_headers_json": json.dumps(manifest.get("response_headers"), ensure_ascii=False),
        "state_count": manifest["state_count"],
        "worksheet_count": manifest["worksheet_count"],
        "row_count": manifest["row_count"],
        "cell_count": manifest["cell_count"],
        "command_count": manifest["command_count"],
        "skipped_combination_count": manifest["skipped_combination_count"],
        "number_format": convention,
    }


def verified(local_path: str, checksum: str):
    path = config.ROOT / local_path
    if not path.exists():
        raise FileNotFoundError(path)
    if sha256_file(path) != checksum:
        raise ValueError(f"SHA-256 changed for {path}")
    return path


def load_snapshot(snapshot: dict) -> dict:
    path = verified(snapshot["local_path"], snapshot["sha256"])
    payload = read_json(path)
    if payload.get("format") != FORMAT_VERSION:
        raise ValueError(f"Unsupported worksheet snapshot format in {path}; collect the source again")
    return payload


def process_snapshot(connection, snapshot, payload, workbook_id, inherited, fields, convention):
    path = config.ROOT / snapshot["local_path"]
    columns = payload["columns"]
    rows = payload["data"]
    panes = payload["panes"]
    row_pane = payload["row_pane"]
    if (len(columns) != snapshot["column_count"] or len(rows) != snapshot["row_count"]
            or len(panes) != snapshot["pane_count"] or len(row_pane) != len(rows)):
        raise ValueError(f"Snapshot cardinality changed for {path}")
    column_info = []
    for field_index, representation in payload["column_fields"]:
        field = payload["fields"][field_index]
        field_id = stable_id("field", "\0".join((workbook_id, field["caption"], field["fn"] or "")))
        fields.setdefault(field_id, {
            "field_id": field_id,
            "workbook_id": workbook_id,
            "field_caption": field["caption"],
            "full_field_name": field["fn"],
            "field_role": field["role"],
            "data_type": field["data_type"],
        })
        column_info.append((field["key"], representation, field["caption"], field_id))
    # A pane only has some of the worksheet columns; the others do not exist for its marks and are not cells.
    pane_columns = [set(pane["columns"]) for pane in panes]
    raw_records = []
    observations = []
    for row_num, (pane_index, row) in enumerate(zip(row_pane, rows, strict=True)):
        if len(row) != len(columns):
            raise ValueError(f"Row width changed in {path} at zero-based row {row_num}")
        groups = {}
        for col_num, (value, info) in enumerate(zip(row, column_info, strict=True)):
            if col_num not in pane_columns[pane_index]:
                if value is not None:
                    raise ValueError(f"Value outside its pane in {path} at zero-based row {row_num}, column {col_num}")
                continue
            field_key, representation, caption, field_id = info
            number = numeric(value)
            raw_records.append({
                "source_id": snapshot["source_id"],
                "state_id": snapshot["state_id"],
                "worksheet_index": snapshot["worksheet_index"],
                "row_num": row_num,
                "col_num": col_num,
                "pane_index": pane_index,
                "field_id": field_id,
                "representation": representation,
                "value_text": value if isinstance(value, str) else None,
                "value_number": number,
                "value_bool": value if isinstance(value, bool) else None,
                "is_null": value is None,
            })
            groups.setdefault(field_key, {})[representation] = (value, caption, field_id)
        row_years = set()
        row_regions = set()
        for field_key, pair in groups.items():
            value = pair.get("value", (None,))[0]
            alias = pair.get("alias", (None,))[0]
            caption = pair["value"][1] if "value" in pair else pair["alias"][1]
            candidate_year = row_year(field_key, caption, value if value is not None else alias, alias, None)
            if candidate_year is not None:
                row_years.add(candidate_year)
            candidate_region = region_id(value, alias)
            if candidate_region is not None:
                row_regions.add(candidate_region)
        record_year, record_basis = (row_years.pop(), "mark") if len(row_years) == 1 else inherited
        record_region = row_regions.pop() if len(row_regions) == 1 else None
        for field_key, pair in groups.items():
            if "value" in pair:
                value, caption, field_id = pair["value"]
            else:
                value, caption, field_id = None, pair["alias"][1], pair["alias"][2]
            alias = pair.get("alias", (None,))[0]
            effective_value = value if value is not None else alias
            number = observation_number(effective_value, convention)
            value_text = value if isinstance(value, str) else None
            alias_text = clean_text(alias) if isinstance(alias, str) else None
            text_raw = clean_text(value) if isinstance(value, str) else alias_text
            label = alias_text if contains_armenian(alias_text) else None
            if label is None and contains_armenian(value_text):
                label = clean_text(value_text)
            own_year = row_year(field_key, caption, effective_value, alias, None)
            year, basis = (own_year, "mark") if own_year is not None else (record_year, record_basis)
            observations.append({
                "source_id": snapshot["source_id"],
                "state_id": snapshot["state_id"],
                "worksheet_index": snapshot["worksheet_index"],
                "row_num": row_num,
                "pane_index": pane_index,
                "field_key": field_key,
                "field_id": field_id,
                "period_year": year,
                "period_year_basis": basis,
                "region_id": region_id(value, alias) or record_region,
                "value_kind": "number" if number is not None else "boolean" if isinstance(effective_value, bool)
                              else "text" if text_raw is not None else "null",
                "value_text": value_text,
                "value_number": number,
                "value_bool": effective_value if isinstance(effective_value, bool) else None,
                "alias_text": alias_text,
                "text_raw": text_raw,
                "label_hy": label,
            })
    if len(raw_records) != snapshot["cell_count"]:
        raise ValueError(f"Cell count changed for {path}")
    insert(connection, "raw_tableau_cell", raw_records)
    insert(connection, "observation", observations)
    return len(raw_records), len(observations)


def add_translations(connection, translations) -> None:
    for text in required_texts(connection=connection):
        if text not in translations:
            translations[text] = {
                "text_id": stable_id("translation", text),
                "hy": text,
                "en": translated(translations, text, "en"),
                "ru": None,
                "method": "source_alias_en" if translated(translations, text, "en") else None,
                "reviewed": "false",
            }
    insert(connection, "translation", [{
        "text_id": record["text_id"],
        "hy": text,
        "en": record.get("en") or None,
        "ru": record.get("ru") or None,
        "method": record.get("method") or None,
        "reviewed": boolean(record.get("reviewed")),
    } for text, record in sorted(translations.items())])
    missing = [{
        "hy": text,
        "missing_en": translated(translations, text, "en") is None,
        "missing_ru": translated(translations, text, "ru") is None,
    } for text in required_texts(connection=connection)]
    insert(connection, "qc_missing_translation", [record for record in missing if record["missing_en"] or record["missing_ru"]])


def build() -> None:
    sources = read_json(config.CATALOG_DIR / "sources.json", [])
    manifests = read_json(config.CATALOG_DIR / "tableau.json", [])
    if not sources or [source["source_id"] for source in sources] != [manifest["source_id"] for manifest in manifests]:
        raise RuntimeError("The Tableau collection does not match the source catalogue; run catalog and fetch first")
    outdated = [manifest["source_id"] for manifest in manifests if manifest.get("format") != FORMAT_VERSION]
    if outdated:
        raise RuntimeError(f"Sources collected in an older snapshot format; run fetch again: {outdated}")
    untitled = [manifest["source_id"] for manifest in manifests
                if any("dashboard_texts" not in state for state in manifest["states"])
                or any("title" not in record for record in manifest["worksheets"])]
    if untitled:
        raise RuntimeError(f"Sources decoded before worksheet titles and dashboard texts were kept; run redecode: {untitled}")
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    temporary = config.DATA_DIR / "arm_nih_data.building.duckdb"
    temporary.unlink(missing_ok=True)
    connection = duckdb.connect(str(temporary))
    translations = translation_map()
    fields = {}
    try:
        connection.execute("PRAGMA disable_progress_bar")
        connection.execute((config.SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
        source_workbooks, years = load_metadata(connection, sources, manifests, translations)
        raw_cells = 0
        observations = 0
        for index, manifest in enumerate(manifests, 1):
            for key in ("config", "bootstrap", "commands", "discovery"):
                verified(manifest[f"{key}_path"], manifest[f"{key}_sha256"])
            commands = read_json(config.ROOT / manifest["commands_path"])
            for command in commands:
                verified(command["local_path"], command["sha256"])
            controls, issues = collection_report(manifest, read_json(config.ROOT / manifest["discovery_path"]), commands)
            insert(connection, "meta_control", controls)
            insert(connection, "qc_collection_issue", issues)
            # The number convention is a property of the workbook, so it is detected over all worksheets of the source.
            payloads = [load_snapshot(snapshot) for snapshot in manifest["worksheets"]]
            convention = number_format(value for payload in payloads for row in payload["data"] for value in row if isinstance(value, str))
            insert(connection, "meta_snapshot", [snapshot_record(manifest, convention)])
            workbook_id = source_workbooks[manifest["source_id"]]
            for snapshot, payload in zip(manifest["worksheets"], payloads, strict=True):
                inherited = years[(manifest["source_id"], snapshot["state_id"], snapshot["worksheet_index"])]
                cells, values = process_snapshot(connection, snapshot, payload, workbook_id, inherited, fields, convention)
                raw_cells += cells
                observations += values
            log.info("[%d/%d] %s: %d worksheet snapshots", index, len(manifests), manifest["source_id"], len(manifest["worksheets"]))
        insert(connection, "dim_field", [{
            **field,
            "label_hy": field["field_caption"] if contains_armenian(field["field_caption"]) else None,
            "label_en": localized(translations, field["field_caption"], "en"),
            "label_ru": localized(translations, field["field_caption"], "ru"),
        } for field in fields.values()])
        add_translations(connection, translations)
        connection.execute((config.SQL_DIR / "views.sql").read_text(encoding="utf-8"))
        counts = dict(connection.execute("SELECT check_name, details FROM qc_summary").fetchall())
        errors = connection.execute("SELECT check_name, details FROM qc_summary WHERE status = 'ERROR'").fetchall()
        connection.close()
        if errors:
            raise RuntimeError(f"Database quality checks failed: {errors}")
        temporary.replace(config.DUCKDB_PATH)
        log.info("Built %s: %d raw cells, %d observations, %d fields", config.DUCKDB_PATH, raw_cells, observations, len(fields))
        log.info("Coverage: %s", counts.get("observation_values"))
    except Exception:
        connection.close()
        temporary.unlink(missing_ok=True)
        raise


def print_qc() -> None:
    if not config.DUCKDB_PATH.exists():
        raise FileNotFoundError("Build the database first")
    connection = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
    rows = connection.execute("SELECT check_name, status, details FROM qc_summary ORDER BY check_name").fetchall()
    connection.close()
    for name, status, details in rows:
        print(f"{status:5} {name:32} {details}")
    if any(status == "ERROR" for _, status, _ in rows):
        raise RuntimeError("Database has failed quality checks")
