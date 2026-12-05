import json
import logging
import re
import uuid
from urllib.parse import quote, urlsplit

import requests
from tableauscraper import TableauScraper as TS
from tableauscraper import utils as tableau_utils

from . import config

log = logging.getLogger(__name__)
MAPBOX_TOKEN = re.compile(r"\b(?:pk|sk|tk)\.[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*")
REDACTED_MAPBOX = "[redacted-mapbox-token]"


def redact_text(text: str) -> str:
    return MAPBOX_TOKEN.sub(REDACTED_MAPBOX, text)


def redact_value(value):
    if isinstance(value, dict):
        return {key: redact_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact_value(item) for item in value]
    return redact_text(value) if isinstance(value, str) else value


def redact_bootstrap(text: str) -> str:
    output = []
    position = 0
    while position < len(text):
        match = re.match(r"(\d+);", text[position:])
        if not match:
            if text[position:].strip():
                raise ValueError(f"Invalid Tableau chunk at byte {position}")
            output.append(redact_text(text[position:]))
            break
        length = int(match.group(1))
        start = position + match.end()
        payload = text[start:start + length]
        if len(payload) != length:
            raise ValueError("Truncated Tableau JSON chunk")
        payload = redact_text(payload)
        output.append(f"{len(payload)};{payload}")
        position = start + length
    result = "".join(output)
    parse_chunks(result)
    return result


def parse_chunks(text: str) -> list[dict]:
    chunks = []
    position = 0
    while position < len(text):
        match = re.match(r"(\d+);", text[position:])
        if not match:
            if text[position:].strip():
                raise ValueError(f"Invalid Tableau chunk at byte {position}")
            break
        length = int(match.group(1))
        start = position + match.end()
        payload = text[start:start + length]
        if len(payload) != length:
            raise ValueError("Truncated Tableau JSON chunk")
        chunks.append(json.loads(payload))
        position = start + length
    if len(chunks) < 2:
        raise ValueError(f"Expected primary and secondary Tableau payloads, found {len(chunks)}")
    return chunks


def scraper_from_snapshot(tableau_config: dict, bootstrap: str) -> TS:
    chunks = parse_chunks(bootstrap)
    scraper = TS(delayMs=250, logLevel=logging.WARNING)
    scraper.tableauData = tableau_config
    scraper.host = config.TABLEAU_HOST
    scraper.info = chunks[0]
    scraper.data = chunks[1]
    secondary = scraper.data.get("secondaryInfo", {})
    if "presModelMap" in secondary:
        pres_model = secondary["presModelMap"]
        scraper.dataSegments = pres_model["dataDictionary"]["presModelHolder"]["genDataDictionaryPresModel"]["dataSegments"]
    else:
        scraper.dataSegments = {}
    scraper.parameters = tableau_utils.getParameterControlInput(scraper.info)
    scraper.dashboard = scraper.info["sheetName"]
    scraper.filters = tableau_utils.getFiltersForAllWorksheet(scraper.logger, scraper.data, scraper.info, rootDashboard=scraper.dashboard)
    return scraper


def start_session_url(tableau_url: str) -> str:
    parsed = urlsplit(tableau_url)
    parts = parsed.path.strip("/").split("/")
    if parts[0] == "views" and len(parts) >= 3:
        workbook = quote(parts[1], safe="")
        view = "/".join(quote(part, safe="") for part in parts[2:])
        return f"{config.TABLEAU_HOST}/vizql/w/{workbook}/v/{view}/startSession/viewing"
    if parts[0] == "shared" and len(parts) == 2:
        return f"{config.TABLEAU_HOST}/vizql/startSession/shared/{quote(parts[1], safe='')}"
    raise ValueError(f"Unsupported Tableau URL: {tableau_url}")


def bootstrap_form(tableau_config: dict) -> dict[str, str]:
    size = json.dumps({"w": 1220, "h": 1000})
    form = {
        "worksheetPortSize": size,
        "dashboardPortSize": size,
        "renderMapsClientSide": "true",
        "isBrowserRendering": str(tableau_config["is_browser_rendering_requested"]).lower(),
        "browserRenderingThreshold": str(tableau_config["browser_rendering_threshold"]),
        "formatDataValueLocally": str(tableau_config["formatDataValueLocally"]).lower(),
        "navType": "Nav",
        "navSrc": "Boot",
        "devicePixelRatio": "1",
        "allowAutogenWorksheetPhoneLayouts": "false",
        "sheet_id": tableau_config["sheetId"],
        "filterTileSize": str(tableau_config["filterTileSize"]),
        "workbookLocale": tableau_config["workbookLocale"],
        "locale": tableau_config["locale"],
        "language": tableau_config["language"],
        "can_data_orientation_auto_open": "false",
    }
    optional = {
        "showParams": "showParams",
        "stickySessionKey": "stickySessionKey",
        ":session_feature_flags": "features_json",
        "keychain_version": "keychain_version",
    }
    for target, source in optional.items():
        value = tableau_config.get(source)
        if value is not None:
            form[target] = str(value)
    return form


def fetch_snapshot(session: requests.Session, tableau_url: str) -> tuple[bytes, dict, str, dict]:
    session.headers.pop("Global-Session-Header", None)
    params = {":embed": "y", ":showVizHome": "no", ":redirect": "auth"}
    initial = session.get(tableau_url, params=params, timeout=config.HTTP_TIMEOUT)
    initial.raise_for_status()
    location = initial.url
    trace_id = uuid.uuid4().hex
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/x-www-form-urlencoded",
        "Tableau-Viz-Location": location,
        "Tableau-Viz-Path": "#0",
        "X-B3-TraceID": trace_id,
        "X-B3-SpanID": uuid.uuid4().hex[:16],
        "X-B3-Sampled": "1",
        "Referer": location,
    }
    response = session.post(start_session_url(tableau_url), params=params, headers=headers, timeout=config.HTTP_TIMEOUT)
    response.raise_for_status()
    tableau_config = response.json()
    tableau_config["vizqlRoutingHeaderName"] = "Global-Session-Header"
    tableau_config["vizqlRoutingKey"] = response.headers.get("Global-Session-Header", "")
    session.headers["Global-Session-Header"] = tableau_config["vizqlRoutingKey"]
    bootstrap_url = config.TABLEAU_HOST + tableau_config["vizql_root"] + "/bootstrapSession/sessions/" + tableau_config["sessionid"]
    bootstrap_headers = {
        "Accept": "text/javascript",
        "Content-Type": "application/x-www-form-urlencoded",
        "X-Tsi-Active-Tab": tableau_config["sheetId"],
        "X-B3-TraceId": tableau_config.get("traceId") or trace_id,
        "X-B3-SpanId": uuid.uuid4().hex,
        "X-B3-Sampled": "1",
        "Referer": location,
        "Global-Session-Header": tableau_config["vizqlRoutingKey"],
    }
    bootstrap = session.post(bootstrap_url, data=bootstrap_form(tableau_config), headers=bootstrap_headers, timeout=config.HTTP_TIMEOUT)
    bootstrap.raise_for_status()
    request_headers = {key: value for key, value in bootstrap.headers.items() if key.lower() in {"x-tsi-request-id", "x-b3-traceid"}}
    initial_content = redact_text(initial.text).encode("utf-8")
    return initial_content, redact_value(tableau_config), redact_bootstrap(bootstrap.text), redact_value(request_headers)
