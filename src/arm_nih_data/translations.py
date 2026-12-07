import csv
import html
import logging
import re
import time

import duckdb

from . import config
from .http import Client
from .utils import clean_text, stable_id

log = logging.getLogger(__name__)
LABELS_PATH = config.DATA_DIR / "translations" / "labels.csv"
MODEL_PATH = config.DATA_DIR / "translations" / "model_translations.csv"
OVERRIDES_PATH = config.DATA_DIR / "translations" / "overrides.csv"
FIELDS = ("text_id", "hy", "en", "ru", "method", "reviewed")
ENDPOINT = "https://translate.googleapis.com/translate_a/single"


def contains_armenian(value) -> bool:
    return bool(value and re.search(r"[\u0531-\u0587]", str(value)))


def embedded_english(value) -> str | None:
    if not contains_armenian(value) or "/" not in value:
        return None
    left, right = value.rsplit("/", 1)
    right = clean_text(right)
    if contains_armenian(left) and right and not contains_armenian(right) and re.search(r"[A-Za-z]", right):
        return right
    return None


def is_reviewed(value) -> bool:
    return str(value or "").strip().casefold() in ("1", "true", "yes")


def read_csv(path) -> dict[str, dict]:
    if not path.exists():
        return {}
    records = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for record in csv.DictReader(stream):
            source_text = clean_text(record.get("hy"))
            if source_text:
                record["hy"] = source_text
                records[source_text] = record
    return records


def translation_map() -> dict[str, dict]:
    records = read_csv(LABELS_PATH)
    for source_text, model in read_csv(MODEL_PATH).items():
        record = records.get(source_text, {
            "text_id": stable_id("translation", source_text),
            "hy": source_text,
            "en": "",
            "ru": "",
            "method": "",
            "reviewed": "false",
        })
        applied = False
        for lang in ("en", "ru"):
            if not record.get(lang) and model.get(lang):
                record[lang] = model[lang]
                applied = True
        if applied:
            methods = {part for part in record.get("method", "").split("+") if part}
            methods.add("model_translation")
            record["method"] = "+".join(sorted(methods))
        record["text_id"] = stable_id("translation", source_text)
        records[source_text] = record
    for source_text, override in read_csv(OVERRIDES_PATH).items():
        records[source_text] = {
            "text_id": stable_id("translation", source_text),
            "hy": source_text,
            "en": override.get("en"),
            "ru": override.get("ru"),
            "method": "manual_override",
            # An override is a correction, not proof of review: the file says whether a person has checked the entry.
            "reviewed": "true" if is_reviewed(override.get("reviewed")) else "false",
        }
    return records


def translated(records, source_text, lang: str):
    source_text = clean_text(source_text)
    if source_text is None or lang == "hy":
        return source_text
    record = records.get(source_text)
    if record and record.get(lang):
        return record[lang]
    if lang == "en":
        return embedded_english(source_text)
    return None


def required_texts(db_path=None, connection=None) -> list[str]:
    owns_connection = connection is None
    if owns_connection:
        db_path = db_path or config.DUCKDB_PATH
        connection = duckdb.connect(str(db_path), read_only=True)
    queries = [
        "SELECT title_hy FROM meta_source",
        "SELECT nih_link_title FROM meta_source",
        "SELECT dashboard_hy FROM meta_state",
        "SELECT name_hy FROM meta_worksheet",
        "SELECT title_text FROM meta_worksheet_snapshot",
        "SELECT unnest(from_json(dashboard_texts_json, '[\"VARCHAR\"]')) FROM meta_state",
        "SELECT label_hy FROM dim_field",
        "SELECT label_hy FROM observation",
        "SELECT column_hy FROM state_filter",
        "SELECT value_hy FROM state_filter",
    ]
    texts = set()
    for query in queries:
        texts.update(row[0] for row in connection.execute(query).fetchall())
    if owns_connection:
        connection.close()
    return sorted({clean_text(text) for text in texts if contains_armenian(text)})


def write_labels(records: dict[str, dict]) -> None:
    LABELS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LABELS_PATH.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for source_text in sorted(records):
            record = records[source_text]
            writer.writerow({field: record.get(field, "") for field in FIELDS})


def decode_response(payload) -> str:
    return clean_text(html.unescape("".join(segment[0] for segment in payload[0] if segment and segment[0])))


def translate(offline: bool = False) -> None:
    texts = required_texts()
    existing = translation_map()
    overrides = read_csv(OVERRIDES_PATH)
    records = {}
    pending = []
    for source_text in texts:
        record = existing.get(source_text, {
            "text_id": stable_id("translation", source_text),
            "hy": source_text,
            "en": "",
            "ru": "",
            "method": "",
            "reviewed": "false",
        })
        record["hy"] = source_text
        record["text_id"] = stable_id("translation", source_text)
        if not record.get("en") and embedded_english(source_text):
            record["en"] = embedded_english(source_text)
            methods = {part for part in record.get("method", "").split("+") if part}
            methods.add("source_alias_en")
            record["method"] = "+".join(sorted(methods))
        records[source_text] = record
        for lang in ("en", "ru"):
            if not record.get(lang) and source_text not in overrides:
                pending.append((source_text, lang))
    log.info("Translation memory: %d texts, %d missing translations", len(records), len(pending))
    if offline:
        write_labels(records)
        return
    client = Client(delay=0.25)
    try:
        for index, (source_text, lang) in enumerate(pending, 1):
            for attempt in range(4):
                try:
                    response = client.get(ENDPOINT, params={"client": "gtx", "sl": "hy", "tl": lang, "dt": "t", "q": source_text})
                    break
                except RuntimeError as error:
                    response = getattr(error.__cause__, "response", None)
                    if response is None or response.status_code != 429 or attempt == 3:
                        raise
                    wait = 60 * (attempt + 1)
                    write_labels(records)
                    log.warning("Translation rate limit (HTTP 429); waiting %d seconds", wait)
                    time.sleep(wait)
            target = decode_response(response.json())
            if not target:
                raise ValueError(f"Empty {lang} translation for {source_text!r}")
            record = records[source_text]
            record[lang] = target
            methods = {part for part in record.get("method", "").split("+") if part}
            methods.add(f"google_{lang}")
            record["method"] = "+".join(sorted(methods))
            if index % 20 == 0 or index == len(pending):
                write_labels(records)
                log.info("Translated %d/%d missing strings", index, len(pending))
    finally:
        write_labels(records)
