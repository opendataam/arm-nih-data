import json
import logging
import shutil
import time
from itertools import product
from pathlib import Path
from types import SimpleNamespace

from tableauscraper import api, dashboard

from . import config
from .http import Client
from .tableau import fetch_snapshot, redact_text, redact_value, scraper_from_snapshot
from .utils import read_json, safe_name, sha256_file, utc_now, write_json

log = logging.getLogger(__name__)


def json_value(value):
    return json.loads(json.dumps(value, ensure_ascii=False, default=str))


def final_path(source_id: str, path: Path, output_dir: Path) -> str:
    relative = path.relative_to(output_dir)
    return str((config.TABLEAU_DIR / source_id / relative).relative_to(config.ROOT))


def save_state(source: dict, output_dir: Path, state_id: str, workbook, method: str, dashboard_name: str,
               parent_state_id: str | None = None, commands: list[dict] | None = None) -> tuple[dict, list[dict]]:
    state_dir = output_dir / "states" / state_id
    worksheet_dir = state_dir / "worksheets"
    worksheet_dir.mkdir(parents=True, exist_ok=True)
    worksheets = []
    for index, worksheet in enumerate(workbook.worksheets):
        path = worksheet_dir / f"{index:03d}_{safe_name(worksheet.name)}.json"
        serialized = worksheet.data.to_json(orient="split", index=False, force_ascii=False, date_format="iso") + "\n"
        path.write_text(redact_text(serialized), encoding="utf-8")
        worksheets.append({
            "source_id": source["source_id"],
            "state_id": state_id,
            "worksheet_index": index,
            "worksheet_name": worksheet.name,
            "row_count": len(worksheet.data.index),
            "column_count": len(worksheet.data.columns),
            "columns": list(worksheet.data.columns),
            "local_path": final_path(source["source_id"], path, output_dir),
            "sha256": sha256_file(path),
            "filters": json_value(worksheet.getFilters()),
        })
    state = {
        "state_id": state_id,
        "extraction_method": method,
        "dashboard_name": dashboard_name,
        "parent_state_id": parent_state_id,
        "worksheet_count": len(worksheets),
        "row_count": sum(record["row_count"] for record in worksheets),
        "commands": commands or [],
    }
    write_json(state_dir / "state.json", redact_value(state))
    return state, worksheets


def is_partial_filter(filter_definition: dict) -> bool:
    values = filter_definition.get("values", [])
    selection = [value for value in filter_definition.get("selection", []) if value != "all"]
    return bool(values) and len(selection) < len(values)


def expand_filter_values(source: dict, output_dir: Path, workbook, parent_state_id: str,
                         dashboard_name: str) -> list[tuple[dict, list[dict]]]:
    results = []
    for worksheet_index, worksheet in enumerate(workbook.worksheets):
        filters = [item for item in worksheet.getFilters() if is_partial_filter(item)]
        if not filters:
            continue
        combinations = product(*(item["values"] for item in filters))
        emitted = 0
        for combination_index, values in enumerate(combinations):
            is_default = all(
                len([selected for selected in item.get("selection", []) if selected != "all"]) == 1
                and next(selected for selected in item["selection"] if selected != "all") == value
                for item, value in zip(filters, values, strict=True)
            )
            if is_default:
                continue
            state_id = f"filter_{parent_state_id}_{worksheet_index:02d}_{combination_index:03d}"
            state_dir = output_dir / "states" / state_id
            command_dir = state_dir / "filter_commands"
            command_dir.mkdir(parents=True, exist_ok=True)
            commands = []
            response = None
            for filter_index, (filter_definition, value) in enumerate(zip(filters, values, strict=True)):
                response = api.filter(
                    worksheet._scraper,
                    worksheetName=worksheet.name,
                    globalFieldName=filter_definition["globalFieldName"],
                    selection=[filter_definition["values"].index(value)],
                    selectionToRemove=[],
                    membershipTarget=True,
                    filterDelta=False,
                    storyboard=filter_definition.get("storyboard"),
                    storyboardId=filter_definition.get("storyboardId"),
                    dashboard=filter_definition.get("dashboard") or worksheet._scraper.dashboard,
                )
                worksheet.updateFullData(response)
                command_path = command_dir / f"{filter_index:03d}.json"
                write_json(command_path, redact_value(response))
                commands.append({
                    "worksheet_name": worksheet.name,
                    "global_field_name": filter_definition["globalFieldName"],
                    "column": filter_definition["column"],
                    "selected_value": value,
                    "local_path": final_path(source["source_id"], command_path, output_dir),
                    "sha256": sha256_file(command_path),
                })
            response_workbook = dashboard.getWorksheetsCmdResponse(worksheet._scraper, response)
            target = next((item for item in response_workbook.worksheets if item.name == worksheet.name), None)
            single_worksheet = SimpleNamespace(worksheets=[target] if target is not None else [])
            state, records = save_state(source, output_dir, state_id, single_worksheet, "filter_value",
                                        dashboard_name, parent_state_id=parent_state_id, commands=commands)
            state["target_worksheet_name"] = worksheet.name
            state["selection"] = [{"column": item["column"], "global_field_name": item["globalFieldName"], "value": value}
                                  for item, value in zip(filters, values, strict=True)]
            write_json(state_dir / "state.json", redact_value(state))
            results.append((state, records))
            emitted += 1
        log.info("%s / %s: collected %d filter combinations for %s", source["source_id"], dashboard_name, emitted, worksheet.name)
    return results


def fetch_view(client: Client, source: dict) -> dict:
    output_dir = config.TABLEAU_DIR / f"{source['source_id']}.building"
    shutil.rmtree(output_dir, ignore_errors=True)
    output_dir.mkdir(parents=True)
    initial, tableau_config, bootstrap, response_headers = fetch_snapshot(client.session, source["tableau_url"])
    client.session.headers["Global-Session-Header"] = tableau_config["vizqlRoutingKey"]
    (output_dir / "initial.html").write_bytes(initial)
    write_json(output_dir / "config.json", tableau_config)
    (output_dir / "bootstrap.txt").write_text(bootstrap, encoding="utf-8")
    scraper = scraper_from_snapshot(tableau_config, bootstrap)
    scraper.session = client.session
    workbook = scraper.getWorkbook()
    states = []
    worksheets = []
    state, records = save_state(source, output_dir, "initial", workbook, "initial", scraper.dashboard)
    states.append(state)
    worksheets.extend(records)
    for state, records in expand_filter_values(source, output_dir, workbook, "initial", scraper.dashboard):
        states.append(state)
        worksheets.extend(records)

    discovery_sheets = json_value(workbook.getSheets())
    dashboards = [sheet for sheet in discovery_sheets if sheet["isDashboard"] and sheet["isVisible"] and sheet["sheet"] != scraper.dashboard]
    for index, sheet in enumerate(dashboards, 1):
        navigated = workbook.goToSheet(sheet["sheet"])
        state_id = f"navigation_{index:03d}"
        navigation_dir = output_dir / "states" / state_id
        navigation_dir.mkdir(parents=True, exist_ok=True)
        navigation_path = navigation_dir / "command.json"
        write_json(navigation_path, redact_value(navigated.cmdResponse))
        state, records = save_state(source, output_dir, state_id, navigated, "navigation", sheet["sheet"])
        state["command"] = {
            "local_path": final_path(source["source_id"], navigation_path, output_dir),
            "sha256": sha256_file(navigation_path),
        }
        write_json(navigation_dir / "state.json", redact_value(state))
        states.append(state)
        worksheets.extend(records)
        for filter_state, records in expand_filter_values(source, output_dir, navigated, state_id, sheet["sheet"]):
            states.append(filter_state)
            worksheets.extend(records)
        log.info("%s: navigated to %s (%d worksheets)", source["source_id"], sheet["sheet"], state["worksheet_count"])

    discovery = {
        "sheet_name": scraper.dashboard,
        "sheets": discovery_sheets,
        "parameters": json_value(workbook.getParameters()),
        "filters": json_value(scraper.filters),
        "visible_sheets": tableau_config.get("visible_sheets"),
        "workbook_last_published_at": tableau_config.get("workbookLastPublishedAt"),
    }
    write_json(output_dir / "discovery.json", redact_value(discovery))
    manifest = {
        "source_id": source["source_id"],
        "fetched_at": utc_now(),
        "tableau_url": source["tableau_url"],
        "config_path": final_path(source["source_id"], output_dir / "config.json", output_dir),
        "config_sha256": sha256_file(output_dir / "config.json"),
        "bootstrap_path": final_path(source["source_id"], output_dir / "bootstrap.txt", output_dir),
        "bootstrap_sha256": sha256_file(output_dir / "bootstrap.txt"),
        "response_headers": response_headers,
        "state_count": len(states),
        "worksheet_count": len(worksheets),
        "row_count": sum(record["row_count"] for record in worksheets),
        "states": states,
        "worksheets": worksheets,
    }
    write_json(output_dir / "manifest.json", manifest)
    final_dir = config.TABLEAU_DIR / source["source_id"]
    previous_dir = config.TABLEAU_DIR / f"{source['source_id']}.previous"
    shutil.rmtree(previous_dir, ignore_errors=True)
    if final_dir.exists():
        final_dir.rename(previous_dir)
    output_dir.rename(final_dir)
    shutil.rmtree(previous_dir, ignore_errors=True)
    return manifest


def download_all() -> None:
    sources = read_json(config.CATALOG_DIR / "sources.json", [])
    if not sources:
        raise RuntimeError("The source catalogue is empty; run the catalog command first")
    client = Client()
    manifests = []
    for index, source in enumerate(sources, 1):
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
        manifests.append(manifest)
        write_json(config.CATALOG_DIR / "tableau.json", manifests)
        log.info("[%d/%d] %s: %d states, %d worksheet snapshots, %d rows", index, len(sources), source["source_id"],
                 manifest["state_count"], manifest["worksheet_count"], manifest["row_count"])
    log.info("Collected %d Tableau views, %d states and %d worksheet rows", len(manifests),
             sum(record["state_count"] for record in manifests), sum(record["row_count"] for record in manifests))
