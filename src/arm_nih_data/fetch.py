"""Collect every published state of a Tableau Public view.

For each visible dashboard tab the collector stores the default state, one state per value of every partially
selected quick filter (with within-worksheet combinations), one state per value of every quick filter that
shows all values (one filter at a time, every other control in its default state; an exclude filter shows one
value when every other value is excluded) and one state per value of every list parameter. A filter or parameter state keeps every worksheet that the command re-rendered with
different data, not only the worksheet that owns the control.

Every server response is written to an ordered command log. The decoded worksheets are a pure function of the
bootstrap response and that log, so `replay` can rebuild and verify them without network access, and `redecode`
can write them again after a decoder change.
"""

import copy
import gzip
import json
import logging
import shutil
import time
from itertools import product
from pathlib import Path

from . import config
from .decode import (
    FORMAT_VERSION,
    VizState,
    cell_count,
    filter_identity,
    is_complete,
    is_expandable,
    serialize_table,
    shown_values,
    shows_all,
    table_signature,
)
from .http import Client
from .tableau import fetch_snapshot, parse_chunks, redact_text, redact_value, run_command, stored_config
from .utils import read_json, safe_name, sha256_file, utc_now, write_json

log = logging.getLogger(__name__)


class CollectionError(RuntimeError):
    pass


def final_path(source_id: str, path: Path, output_dir: Path) -> str:
    relative = path.relative_to(output_dir)
    return str((config.TABLEAU_DIR / source_id / relative).relative_to(config.ROOT))


def write_gzip_json(path: Path, value) -> None:
    """Deterministic gzip: the same response always produces the same bytes and checksum."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    with path.open("wb") as stream, gzip.GzipFile(filename="", mode="wb", fileobj=stream, compresslevel=9, mtime=0) as archive:
        archive.write(payload)


def read_gzip_json(path: Path):
    with gzip.open(path, "rb") as stream:
        return json.loads(stream.read().decode("utf-8"))


class LiveTransport:
    def __init__(self, client: Client, tableau_config: dict):
        self.client = client
        self.tableau_config = tableau_config

    def send(self, name: str, fields: dict[str, str]) -> dict:
        self.client.wait()
        try:
            return run_command(self.client.session, self.tableau_config, name, fields)
        finally:
            self.client.mark()


class ReplayTransport:
    """Serves the stored command log in order and refuses any command that differs from the recorded one."""

    def __init__(self, source_dir: Path):
        self.entries = read_json(source_dir / "commands.json", [])
        self.position = 0

    def send(self, name: str, fields: dict[str, str]) -> dict:
        if self.position >= len(self.entries):
            raise CollectionError(f"Replay needs command {name} beyond the {len(self.entries)} recorded commands")
        entry = self.entries[self.position]
        if entry["command"] != name or entry["form"] != fields:
            raise CollectionError(f"Replay diverged at command {self.position}: recorded {entry['command']}, requested {name}")
        path = config.ROOT / entry["local_path"]
        if sha256_file(path) != entry["sha256"]:
            raise CollectionError(f"SHA-256 changed for {path}")
        self.position += 1
        return read_gzip_json(path)


def command_reference(entry: dict) -> dict:
    return {"index": entry["index"], "command": entry["command"], "local_path": entry["local_path"], "sha256": entry["sha256"]}


class Collector:
    def __init__(self, source: dict, output_dir: Path, transport):
        self.source_id = source["source_id"]
        self.output_dir = output_dir
        self.transport = transport
        self.viz = VizState()
        self.states = []
        self.worksheets = []
        self.commands = []
        self.dashboards = []
        self.skipped = []

    def path(self, path: Path) -> str:
        return final_path(self.source_id, path, self.output_dir)

    # Commands

    def send(self, name: str, fields: dict[str, str], purpose: str) -> dict:
        payload = self.transport.send(name, fields)
        index = len(self.commands)
        path = self.output_dir / "commands" / f"{index:04d}_{name}.json.gz"
        write_gzip_json(path, payload)
        rendered = self.viz.apply_command(payload)
        entry = {
            "index": index,
            "command": name,
            "purpose": purpose,
            "form": fields,
            "dashboard_name": self.viz.dashboard,
            "rendered_worksheets": sorted(rendered),
            "local_path": self.path(path),
            "sha256": sha256_file(path),
        }
        self.commands.append(entry)
        return entry

    def current_filter(self, worksheet: str, definition: dict) -> dict | None:
        return next((item for item in self.viz.filters.get(worksheet, [])
                     if item["global_field_name"] == definition["global_field_name"]), None)

    def set_filter(self, worksheet: str, definition: dict, values: list[str], purpose: str) -> dict | None:
        """Replace the selection of one quick filter; None when a value is absent from the current domain."""
        current = self.current_filter(worksheet, definition)
        if current is None or any(value not in current["values"] for value in values):
            return None
        return self.send("categorical-filter-by-index", {
            "visualIdPresModel": json.dumps({"worksheet": worksheet, "dashboard": self.viz.dashboard}, ensure_ascii=False),
            "globalFieldName": definition["global_field_name"],
            "membershipTarget": "filter",
            "filterIndices": json.dumps([current["values"].index(value) for value in values]),
            "filterUpdateType": "filter-replace",
        }, purpose)

    def show_only(self, worksheet: str, definition: dict, value: str, purpose: str) -> dict | None:
        """Make one quick filter show a single value; None when the value is absent from the current domain.

        An include filter selects the value. An exclude filter excludes every other value: selecting the value
        itself would remove it and keep the others.
        """
        current = self.current_filter(worksheet, definition)
        if current is None or value not in current["values"]:
            return None
        if not current["exclude"]:
            return self.set_filter(worksheet, definition, [value], purpose)
        return self.send("categorical-filter-by-index", {
            "visualIdPresModel": json.dumps({"worksheet": worksheet, "dashboard": self.viz.dashboard}, ensure_ascii=False),
            "globalFieldName": definition["global_field_name"],
            "membershipTarget": "filter",
            "filterIndices": json.dumps([index for index, item in enumerate(current["values"]) if item != value]),
            "filterUpdateType": "filter-replace",
        }, purpose)

    def select_all(self, worksheet: str, definition: dict, purpose: str) -> dict | None:
        """Return one quick filter to "all"; None when the worksheet no longer lists the filter."""
        if self.current_filter(worksheet, definition) is None:
            return None
        # The server accepts filter-all only together with an empty index list; without the list it answers HTTP 500.
        return self.send("categorical-filter-by-index", {
            "visualIdPresModel": json.dumps({"worksheet": worksheet, "dashboard": self.viz.dashboard}, ensure_ascii=False),
            "globalFieldName": definition["global_field_name"],
            "membershipTarget": "filter",
            "filterIndices": "[]",
            "filterUpdateType": "filter-all",
        }, purpose)

    def selection(self, worksheet: str, definition: dict) -> list[str] | None:
        current = self.current_filter(worksheet, definition)
        return None if current is None else list(current["selection"])

    def shown(self, worksheet: str, definition: dict) -> list[str] | None:
        current = self.current_filter(worksheet, definition)
        return None if current is None else shown_values(current)

    def shows_all(self, worksheet: str, definition: dict) -> bool:
        current = self.current_filter(worksheet, definition)
        return current is not None and shows_all(current)

    # States

    def save_state(self, state_id: str, method: str, names: list[str], order: dict[str, int],
                   parent_state_id: str | None = None, **extra) -> dict:
        state_dir = self.output_dir / "states" / state_id
        worksheet_dir = state_dir / "worksheets"
        worksheet_dir.mkdir(parents=True, exist_ok=True)
        records = []
        for name in names:
            table = self.viz.tables[name]
            path = worksheet_dir / f"{order[name]:03d}_{safe_name(name)}.json"
            path.write_text(redact_text(serialize_table(table)), encoding="utf-8")
            records.append({
                "source_id": self.source_id,
                "state_id": state_id,
                "worksheet_index": order[name],
                "worksheet_name": name,
                "row_count": len(table["data"]),
                "column_count": len(table["columns"]),
                "pane_count": len(table["panes"]),
                "cell_count": cell_count(table),
                "columns": table["columns"],
                "local_path": self.path(path),
                "sha256": sha256_file(path),
                "title": self.viz.titles.get(name, ""),
                "filters": copy.deepcopy(self.viz.filters.get(name, [])),
                "parameters": [],
            })
        state = {
            "state_id": state_id,
            "extraction_method": method,
            "dashboard_name": self.viz.dashboard,
            "parent_state_id": parent_state_id,
            "worksheet_count": len(records),
            "row_count": sum(record["row_count"] for record in records),
            "dashboard_texts": self.viz.dashboard_texts(),
            **extra,
        }
        self.states.append(state)
        self.worksheets.extend(records)
        return state

    def changed_worksheets(self, baseline: dict[str, str]) -> list[str]:
        return [name for name in baseline if table_signature(self.viz.tables[name]) != baseline[name]]

    def require_baseline(self, baseline: dict[str, str], context: str) -> None:
        changed = self.changed_worksheets(baseline)
        if changed or set(self.viz.tables) != set(baseline):
            raise CollectionError(f"{self.source_id} / {self.viz.dashboard}: default state was not restored after {context}; "
                                  f"differing worksheets: {changed}")

    def collect_dashboard(self, state_id: str, method: str, command: dict | None = None) -> None:
        viz = self.viz
        expected = next((sheet["namesOfSubsheets"] for sheet in viz.sheets if sheet["sheet"] == viz.dashboard), [])
        unexpected = sorted(set(viz.tables) - set(expected))
        if unexpected:
            raise CollectionError(f"{self.source_id} / {viz.dashboard}: worksheets outside the dashboard: {unexpected}")
        missing = sorted(set(expected) - set(viz.tables))
        if missing:
            log.warning("%s / %s: %d dashboard worksheets were not rendered: %s", self.source_id, viz.dashboard, len(missing), missing)
        names = sorted(viz.tables)
        order = {name: index for index, name in enumerate(names)}
        baseline = {name: table_signature(viz.tables[name]) for name in names}
        filters = copy.deepcopy({name: viz.filters[name] for name in names if viz.filters.get(name)})
        parameters = copy.deepcopy(viz.parameters)
        extra = {"commands": [command_reference(command)]} if command else {}
        self.save_state(state_id, method, names, order, missing_worksheets=missing, **extra)
        first_state = len(self.states) - 1
        dashboard = {
            "state_id": state_id,
            "dashboard_name": viz.dashboard,
            "worksheets": names,
            "missing_worksheets": missing,
            "filters": filters,
            "parameters": [parameters[key] for key in sorted(parameters)],
        }
        self.dashboards.append(dashboard)
        self.expand_filters(state_id, order, baseline, filters)
        self.expand_complete_filters(state_id, order, baseline, filters)
        dependencies = self.expand_parameters(state_id, order, baseline, parameters)
        dashboard["parameter_worksheets"] = dependencies
        self.annotate_parameters({state["state_id"] for state in self.states[first_state:]}, parameters, dependencies)

    def expand_filters(self, parent: str, order: dict[str, int], baseline: dict[str, str], definitions: dict[str, list[dict]]) -> None:
        collected = set()
        for worksheet, worksheet_index in order.items():
            filters = [item for item in definitions.get(worksheet, []) if is_expandable(item)]
            if not filters:
                continue
            # A filter applied to several worksheets is listed by each of them; its states are collected once.
            key = tuple(sorted(filter_identity(worksheet, item) for item in filters))
            if key in collected:
                log.info("%s / %s: filters of %s are shared with a worksheet collected earlier", self.source_id, self.viz.dashboard, worksheet)
                continue
            collected.add(key)
            defaults = [list(item["selection"]) for item in filters]
            emitted = 0
            for combination_index, values in enumerate(product(*(item["values"] for item in filters))):
                if all(default == [value] for default, value in zip(defaults, values, strict=True)):
                    continue
                state_id = f"filter_{parent}_{worksheet_index:02d}_{combination_index:03d}"
                selection = [{"column": item["column"], "caption": item["caption"], "global_field_name": item["global_field_name"],
                              "value": value} for item, value in zip(filters, values, strict=True)]
                commands = []
                reason = None
                for item, value in zip(filters, values, strict=True):
                    if self.selection(worksheet, item) == [value]:
                        continue
                    entry = self.set_filter(worksheet, item, [value], "filter")
                    if entry is None:
                        reason = f"value {value!r} is absent from the current domain of {item['column']!r}"
                        break
                    commands.append(command_reference(entry))
                if reason is None:
                    actual = [self.selection(worksheet, item) for item in filters]
                    if actual != [[value] for value in values]:
                        reason = f"server selection {actual} differs from the requested combination"
                if reason is not None:
                    log.warning("%s / %s / %s: skipped %s: %s", self.source_id, self.viz.dashboard, worksheet, list(values), reason)
                    self.skipped.append({"state_id": state_id, "dashboard_name": self.viz.dashboard, "worksheet_name": worksheet,
                                         "selection": selection, "reason": reason})
                    continue
                changed = self.changed_worksheets(baseline)
                self.save_state(state_id, "filter_value", sorted(set(changed) | {worksheet}), order, parent,
                                target_worksheet_name=worksheet, selection=selection, changed_worksheets=changed,
                                commands=commands, command_index=len(self.commands) - 1)
                emitted += 1
            for item, default in zip(filters, defaults, strict=True):
                if self.selection(worksheet, item) != default and self.set_filter(worksheet, item, default, "restore") is None:
                    raise CollectionError(f"{self.source_id} / {self.viz.dashboard}: cannot restore filter {item['column']!r} of {worksheet}")
            self.require_baseline(baseline, f"the filters of {worksheet}")
            log.info("%s / %s: collected %d filter combinations for %s", self.source_id, self.viz.dashboard, emitted, worksheet)

    def expand_complete_filters(self, parent: str, order: dict[str, int], baseline: dict[str, str],
                                definitions: dict[str, list[dict]]) -> None:
        """Collect every value of each quick filter that shows all values.

        The values are shown one at a time and one filter at a time: combinations of such filters would multiply
        to tens of thousands of states. Every other filter and parameter keeps its default state.
        """
        collected = set()
        for worksheet, worksheet_index in order.items():
            for position, item in enumerate(definitions.get(worksheet, [])):
                identity = filter_identity(worksheet, item)
                if not is_complete(item) or identity in collected:
                    continue
                collected.add(identity)
                emitted = 0
                for value_index, value in enumerate(item["values"]):
                    state_id = f"filter_{parent}_{worksheet_index:02d}_{position:02d}_{value_index:03d}"
                    selection = [{"column": item["column"], "caption": item["caption"], "global_field_name": item["global_field_name"],
                                  "value": value}]
                    entry = self.show_only(worksheet, item, value, "filter")
                    reason = None
                    if entry is None:
                        reason = f"value {value!r} is absent from the current domain of {item['column']!r}"
                    elif self.shown(worksheet, item) != [value]:
                        reason = f"server selection {self.shown(worksheet, item)} differs from the requested value"
                    if reason is not None:
                        log.warning("%s / %s / %s: skipped %r: %s", self.source_id, self.viz.dashboard, worksheet, value, reason)
                        self.skipped.append({"state_id": state_id, "dashboard_name": self.viz.dashboard, "worksheet_name": worksheet,
                                             "selection": selection, "reason": reason})
                        continue
                    changed = self.changed_worksheets(baseline)
                    self.save_state(state_id, "filter_value", sorted(set(changed) | {worksheet}), order, parent,
                                    target_worksheet_name=worksheet, selection=selection, changed_worksheets=changed,
                                    commands=[command_reference(entry)], command_index=entry["index"])
                    emitted += 1
                # The domain itself is not compared: once a worksheet is filtered the server can list an additional empty
                # member. The filter has to show everything again and the data have to equal the default state.
                if not self.shows_all(worksheet, item):
                    entry = (self.select_all(worksheet, item, "restore") if item["all"]
                             else self.set_filter(worksheet, item, list(item["selection"]), "restore"))
                    if entry is None or not self.shows_all(worksheet, item):
                        raise CollectionError(f"{self.source_id} / {self.viz.dashboard}: cannot restore filter {item['column']!r} "
                                              f"of {worksheet} to all values")
                self.require_baseline(baseline, f"filter {item['column']!r} of {worksheet}")
                log.info("%s / %s: collected %d of %d values of filter %s of %s", self.source_id, self.viz.dashboard, emitted,
                         len(item["values"]), item["column"], worksheet)

    def expand_parameters(self, parent: str, order: dict[str, int], baseline: dict[str, str], parameters: dict[str, dict]) -> dict[str, list[str]]:
        """Collect every other value of each list parameter; return the worksheets that depend on each parameter."""
        dependencies = {}
        for parameter_index, name in enumerate(sorted(parameters)):
            parameter = parameters[name]
            if parameter["domain_type"] != "list" or not parameter["values"]:
                continue
            default = parameter["value"]
            dependent = set()
            emitted = 0
            for value_index, value in enumerate(parameter["values"]):
                if value == default:
                    continue
                entry = self.set_parameter(name, value, "parameter")
                changed = self.changed_worksheets(baseline)
                dependent.update(changed)
                if not changed:
                    continue
                self.save_state(f"parameter_{parent}_{parameter_index:02d}_{value_index:03d}", "parameter_value", sorted(changed), order, parent,
                                selection=[{"column": parameter["column"], "caption": parameter["column"], "global_field_name": name, "value": value}],
                                changed_worksheets=changed, commands=[command_reference(entry)], command_index=entry["index"])
                emitted += 1
            if self.viz.parameters[name]["value"] != default:
                self.set_parameter(name, default, "restore")
            self.require_baseline(baseline, f"parameter {parameter['column']!r}")
            dependencies[name] = sorted(dependent)
            log.info("%s / %s: collected %d values of parameter %s (%d dependent worksheets)", self.source_id, self.viz.dashboard,
                     emitted, parameter["column"], len(dependent))
        return dependencies

    def set_parameter(self, name: str, value: str, purpose: str) -> dict:
        entry = self.send("set-parameter-value", {"globalFieldName": name, "valueString": value, "useUsLocale": "false"}, purpose)
        actual = (self.viz.parameters.get(name) or {}).get("value")
        if actual != value:
            raise CollectionError(f"{self.source_id} / {self.viz.dashboard}: parameter {name} is {actual!r} after requesting {value!r}")
        return entry

    def annotate_parameters(self, state_ids: set[str], parameters: dict[str, dict], dependencies: dict[str, list[str]]) -> None:
        """Record, for each worksheet snapshot, the parameter values that its data depends on."""
        selected = {state["state_id"]: {item["global_field_name"]: item["value"] for item in state.get("selection") or []}
                    for state in self.states if state["state_id"] in state_ids and state["extraction_method"] == "parameter_value"}
        for record in self.worksheets:
            if record["state_id"] not in state_ids:
                continue
            record["parameters"] = [{
                "column": parameters[name]["column"],
                "global_field_name": name,
                "value": selected.get(record["state_id"], {}).get(name, parameters[name]["value"]),
            } for name in sorted(dependencies) if record["worksheet_name"] in dependencies[name]]

    def collect(self, bootstrap: str) -> None:
        info, data = parse_chunks(bootstrap)[:2]
        self.viz.apply_bootstrap(info, data)
        start = self.viz.dashboard
        sheets = copy.deepcopy(self.viz.sheets)
        self.collect_dashboard("initial", "initial")
        others = [sheet for sheet in sheets if sheet["isDashboard"] and sheet["isVisible"] and sheet["sheet"] != start]
        for index, sheet in enumerate(others, 1):
            entry = self.send("goto-sheet", {"windowId": sheet["windowId"]}, "navigation")
            if self.viz.dashboard != sheet["sheet"]:
                raise CollectionError(f"{self.source_id}: navigation to {sheet['sheet']!r} opened {self.viz.dashboard!r}")
            self.collect_dashboard(f"navigation_{index:03d}", "navigation", entry)
            log.info("%s: navigated to %s (%d worksheets)", self.source_id, sheet["sheet"], len(self.viz.tables))
        for state in self.states:
            write_json(self.output_dir / "states" / state["state_id"] / "state.json", redact_value(state))
        write_json(self.output_dir / "commands.json", self.commands)
        write_json(self.output_dir / "discovery.json", redact_value({
            "sheet_name": start,
            "sheets": sheets,
            "dashboards": self.dashboards,
            "skipped_combinations": self.skipped,
        }))

    def manifest(self, source: dict, response_headers: dict, fetched_at: str) -> dict:
        tableau_config = read_json(self.output_dir / "config.json")
        files = {key: self.output_dir / name for key, name in
                 (("config", "config.json"), ("bootstrap", "bootstrap.txt"), ("commands", "commands.json"), ("discovery", "discovery.json"))}
        manifest = {
            "source_id": self.source_id,
            "format": FORMAT_VERSION,
            "fetched_at": fetched_at,
            "tableau_url": source["tableau_url"],
            "workbook_last_published_at": tableau_config.get("workbookLastPublishedAt"),
        }
        for key, path in files.items():
            manifest[f"{key}_path"] = self.path(path)
            manifest[f"{key}_sha256"] = sha256_file(path)
        manifest.update({
            "response_headers": response_headers,
            "state_count": len(self.states),
            "worksheet_count": len(self.worksheets),
            "row_count": sum(record["row_count"] for record in self.worksheets),
            "cell_count": sum(record["cell_count"] for record in self.worksheets),
            "command_count": len(self.commands),
            "skipped_combination_count": len(self.skipped),
            "states": self.states,
            "worksheets": self.worksheets,
        })
        return manifest


def fetch_view(client: Client, source: dict) -> dict:
    output_dir = config.TABLEAU_DIR / f"{source['source_id']}.building"
    shutil.rmtree(output_dir, ignore_errors=True)
    output_dir.mkdir(parents=True)
    initial, tableau_config, bootstrap, response_headers = fetch_snapshot(client.session, source["tableau_url"])
    client.mark()
    (output_dir / "initial.html").write_bytes(initial)
    write_json(output_dir / "config.json", stored_config(tableau_config))
    (output_dir / "bootstrap.txt").write_text(bootstrap, encoding="utf-8")
    collector = Collector(source, output_dir, LiveTransport(client, tableau_config))
    collector.collect(bootstrap)
    manifest = collector.manifest(source, response_headers, utc_now())
    write_json(output_dir / "manifest.json", manifest)
    final_dir = config.TABLEAU_DIR / source["source_id"]
    previous_dir = config.TABLEAU_DIR / f"{source['source_id']}.previous"
    shutil.rmtree(previous_dir, ignore_errors=True)
    if final_dir.exists():
        final_dir.rename(previous_dir)
    output_dir.rename(final_dir)
    shutil.rmtree(previous_dir, ignore_errors=True)
    return manifest


def write_collection(manifests: dict[str, dict], sources: list[dict]) -> None:
    """Replace the collection manifest atomically, in catalogue order."""
    path = config.CATALOG_DIR / "tableau.json"
    temporary = path.with_suffix(".json.building")
    write_json(temporary, [manifests[source["source_id"]] for source in sources if source["source_id"] in manifests])
    temporary.replace(path)


def select_sources(source_ids: list[str] | None) -> tuple[list[dict], list[dict]]:
    sources = read_json(config.CATALOG_DIR / "sources.json", [])
    if not sources:
        raise RuntimeError("The source catalogue is empty; run the catalog command first")
    unknown = sorted(set(source_ids or []) - {source["source_id"] for source in sources})
    if unknown:
        raise RuntimeError(f"Unknown source ids: {unknown}")
    return sources, [source for source in sources if not source_ids or source["source_id"] in source_ids]


def download_all(source_ids: list[str] | None = None) -> None:
    sources, selected = select_sources(source_ids)
    client = Client()
    # Entries of sources that are not collected in this run stay as they are, so the manifest always matches the disk.
    manifests = {record["source_id"]: record for record in read_json(config.CATALOG_DIR / "tableau.json", [])}
    for index, source in enumerate(selected, 1):
        for attempt in range(1, config.HTTP_RETRIES + 1):
            try:
                client.wait()
                manifest = fetch_view(client, source)
                break
            except Exception as error:
                if attempt == config.HTTP_RETRIES:
                    raise RuntimeError(f"Tableau collection failed for {source['source_id']}") from error
                log.warning("Retrying %s after %s", source["source_id"], error)
                time.sleep(3 * attempt)
        manifests[source["source_id"]] = manifest
        write_collection(manifests, sources)
        log.info("[%d/%d] %s: %d states, %d worksheet snapshots, %d rows, %d commands", index, len(selected), source["source_id"],
                 manifest["state_count"], manifest["worksheet_count"], manifest["row_count"], manifest["command_count"])
    log.info("Collected %d Tableau views, %d states and %d worksheet rows", len(selected),
             sum(manifests[source["source_id"]]["state_count"] for source in selected),
             sum(manifests[source["source_id"]]["row_count"] for source in selected))


def replayed(source: dict, output_dir: Path) -> Collector:
    """Run the collector over the stored responses of a source; the command log has to be reproduced exactly."""
    source_dir = config.TABLEAU_DIR / source["source_id"]
    shutil.rmtree(output_dir, ignore_errors=True)
    output_dir.mkdir(parents=True)
    for name in ("initial.html", "config.json", "bootstrap.txt"):
        shutil.copy2(source_dir / name, output_dir / name)
    transport = ReplayTransport(source_dir)
    collector = Collector(source, output_dir, transport)
    collector.collect((source_dir / "bootstrap.txt").read_text(encoding="utf-8"))
    if transport.position != len(transport.entries):
        raise CollectionError(f"{source['source_id']}: replay used {transport.position} of {len(transport.entries)} commands")
    if collector.commands != read_json(source_dir / "commands.json"):
        raise CollectionError(f"{source['source_id']}: replayed command log differs from the stored one")
    return collector


def replay_view(source: dict) -> dict:
    """Decode a stored source again from its raw responses and compare every state and worksheet checksum."""
    stored = read_json(config.TABLEAU_DIR / source["source_id"] / "manifest.json")
    output_dir = config.TABLEAU_DIR / f"{source['source_id']}.replay"
    try:
        collector = replayed(source, output_dir)
        for key, value in (("states", collector.states), ("worksheets", collector.worksheets)):
            if value != stored[key]:
                raise CollectionError(f"{source['source_id']}: replayed {key} differ from the stored manifest; "
                                      "after a decoder change run redecode")
    finally:
        shutil.rmtree(output_dir, ignore_errors=True)
    return stored


def replay_all(source_ids: list[str] | None = None) -> None:
    _, selected = select_sources(source_ids)
    for index, source in enumerate(selected, 1):
        manifest = replay_view(source)
        log.info("[%d/%d] %s: %d states and %d worksheet snapshots reproduced from %d raw responses", index, len(selected),
                 source["source_id"], manifest["state_count"], manifest["worksheet_count"], manifest["command_count"] + 1)


def redecode_view(source: dict) -> dict:
    """Write the decoded states and the manifest of a stored source again from its raw responses.

    This applies a decoder change without collecting the source again: the page, the configuration, the bootstrap
    and every command response are kept byte for byte, and so are the collection time and the response headers.
    """
    final_dir = config.TABLEAU_DIR / source["source_id"]
    stored = read_json(final_dir / "manifest.json")
    output_dir = config.TABLEAU_DIR / f"{source['source_id']}.replay"
    try:
        collector = replayed(source, output_dir)
        manifest = collector.manifest(source, stored["response_headers"], stored["fetched_at"])
        write_json(output_dir / "manifest.json", manifest)
        previous_dir = config.TABLEAU_DIR / f"{source['source_id']}.previous"
        shutil.rmtree(previous_dir, ignore_errors=True)
        final_dir.rename(previous_dir)
        output_dir.rename(final_dir)
        shutil.rmtree(previous_dir, ignore_errors=True)
    finally:
        shutil.rmtree(output_dir, ignore_errors=True)
    return manifest


def redecode_all(source_ids: list[str] | None = None) -> None:
    sources, selected = select_sources(source_ids)
    manifests = {record["source_id"]: record for record in read_json(config.CATALOG_DIR / "tableau.json", [])}
    for index, source in enumerate(selected, 1):
        manifest = redecode_view(source)
        manifests[source["source_id"]] = manifest
        write_collection(manifests, sources)
        log.info("[%d/%d] %s: %d states and %d worksheet snapshots decoded again from %d raw responses", index, len(selected),
                 source["source_id"], manifest["state_count"], manifest["worksheet_count"], manifest["command_count"] + 1)
