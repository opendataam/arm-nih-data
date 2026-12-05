import logging

import duckdb

from . import config
from .utils import read_json

log = logging.getLogger(__name__)
PREFIXES = [
    ("meta_", "Metadata and provenance"),
    ("dim_", "Dimensions"),
    ("raw_", "Lossless source cells"),
    ("observation", "Normalized observations"),
    ("state_", "Filter states"),
    ("translation", "Translations"),
    ("qc_", "Data quality"),
    ("v_", "Views"),
]
TEXT = {
    "en": {
        "title": "Source inventory",
        "generated": "Generated from DuckDB by `make docs`; do not edit manually.",
        "summary": "The snapshot contains **{sources} NIH-linked pages**, **{workbooks} canonical workbooks**, **{states} states**, **{rows:,} worksheet rows**, **{cells:,} raw cells** and **{observations:,} normalized observations**.",
        "headers": ["source", "workbook", "states", "worksheet rows", "raw cells", "observations", "numeric", "years", "title"],
    },
    "hy": {
        "title": "Աղբյուրների ցանկ",
        "generated": "Ստեղծված է DuckDB բազայից `make docs` հրամանով․ ձեռքով մի խմբագրեք։",
        "summary": "Պատկերացուցանիշը ներառում է **{sources} NIH-ի հղումով էջ**, **{workbooks} աշխատանքային գիրք**, **{states} վիճակ**, **{rows:,} տող թերթերում**, **{cells:,} սկզբնական բջիջ** և **{observations:,} նորմալացված դիտարկում**։",
        "headers": ["աղբյուր", "աշխատանքային գիրք", "վիճակներ", "տողեր", "բջիջներ", "դիտարկումներ", "թվային", "տարիներ", "անվանում"],
    },
    "ru": {
        "title": "Перечень источников",
        "generated": "Создано из DuckDB командой `make docs`; не редактировать вручную.",
        "summary": "Снимок содержит **{sources} страниц по ссылкам NIH**, **{workbooks} рабочих книг**, **{states} состояний**, **{rows:,} строк листов**, **{cells:,} исходных ячеек** и **{observations:,} нормализованных наблюдений**.",
        "headers": ["источник", "рабочая книга", "состояний", "строк листов", "ячеек", "наблюдений", "числовых", "годы", "название"],
    },
}


def md(value) -> str:
    return "" if value is None else str(value).replace("|", "\\|").replace("\n", " ")


def row(values) -> str:
    return "| " + " | ".join(md(value) for value in values) + " |"


def write_inventory(connection) -> None:
    records = connection.execute("""
        SELECT source_id, workbook_id, state_count, worksheet_rows, raw_cells, observations,
               numeric_observations, first_year, last_year, title_hy, title_en, title_ru, tableau_url
        FROM v_source_inventory
    """).fetchall()
    source_order = {record["source_id"]: index for index, record in enumerate(read_json(config.CATALOG_DIR / "sources.json"))}
    records.sort(key=lambda record: source_order[record[0]])
    workbooks = connection.execute("SELECT count(*) FROM meta_workbook").fetchone()[0]
    states = connection.execute("SELECT count(*) FROM meta_state").fetchone()[0]
    for lang, text in TEXT.items():
        lines = [f"# {text['title']}", "", text["generated"], ""]
        summary = text["summary"].format(
            sources=len(records), workbooks=workbooks, states=states,
            rows=sum(record[3] for record in records), cells=sum(record[4] for record in records),
            observations=sum(record[5] for record in records),
        )
        lines.extend([summary, "", row(text["headers"]), "|" + "---|" * len(text["headers"])])
        for source_id, workbook, state_count, rows, cells, observations, numeric, first, last, hy, en, ru, url in records:
            years = f"{first}–{last}" if first is not None else "—"
            title = {"hy": hy, "en": en, "ru": ru}[lang]
            lines.append(row([f"[{source_id}]({url})", workbook, state_count, rows, cells, observations, numeric, years, title]))
        path = config.DOCS_DIR / lang / "inventory.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_dictionary(connection) -> None:
    objects = connection.execute("""
        SELECT table_name, 'table', comment FROM duckdb_tables() WHERE schema_name = 'main'
        UNION ALL
        SELECT view_name, 'view', comment FROM duckdb_views() WHERE schema_name = 'main' AND NOT internal
        ORDER BY 1
    """).fetchall()
    columns = connection.execute("""
        SELECT table_name, column_name, data_type, comment
        FROM duckdb_columns() WHERE schema_name = 'main' ORDER BY table_name, column_index
    """).fetchall()
    by_table = {}
    for table, name, data_type, comment in columns:
        by_table.setdefault(table, []).append((name, data_type, comment))
    lines = ["# Data dictionary", "",
             "Generated from DuckDB catalog comments by `make docs`; do not edit manually. Localized schema overviews are in [Armenian](hy/database.md) and [Russian](ru/database.md).", ""]
    for prefix, title in PREFIXES:
        selected = [record for record in objects if record[0].startswith(prefix)]
        if not selected:
            continue
        lines.extend([f"## {title}", ""])
        for name, kind, comment in selected:
            count = connection.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]
            lines.extend([f"### `{name}` ({kind}, {count:,} rows)", "", md(comment) or "No description.", "",
                          "| column | type | description |", "|---|---|---|"])
            for column, data_type, column_comment in by_table.get(name, []):
                lines.append(row([f"`{column}`", data_type, column_comment]))
            lines.append("")
    path = config.DOCS_DIR / "data_dictionary.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def generate() -> None:
    if not config.DUCKDB_PATH.exists():
        raise FileNotFoundError("Build the database first")
    connection = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
    write_inventory(connection)
    write_dictionary(connection)
    connection.close()
    log.info("Generated the data dictionary and source inventories in three languages")
