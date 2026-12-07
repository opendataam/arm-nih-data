import hashlib
import logging
import shutil
import subprocess
import zipfile
from pathlib import Path

import duckdb

from . import config
from .utils import read_json, sha256_file, utc_now, write_json

log = logging.getLogger(__name__)
ZSTD_LEVEL = 19


def zstd_executable() -> str:
    executable = shutil.which("zstd")
    if not executable:
        raise RuntimeError("zstd is required (for example: brew install zstd or apt install zstd)")
    return executable


def identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def objects(connection) -> list[tuple[str, str]]:
    return connection.execute("""
        SELECT table_name AS name, 'table' AS kind FROM duckdb_tables() WHERE schema_name = 'main'
        UNION ALL
        SELECT view_name, 'view' FROM duckdb_views() WHERE schema_name = 'main' AND NOT internal
        ORDER BY kind, name
    """).fetchall()


def verify_parquet(connection, name: str, path: Path) -> int:
    source = identifier(name)
    parquet = f"read_parquet({literal(str(path))})"
    left = connection.execute(f"SELECT count(*) FROM (SELECT * FROM {source} EXCEPT ALL SELECT * FROM {parquet})").fetchone()[0]
    right = connection.execute(f"SELECT count(*) FROM (SELECT * FROM {parquet} EXCEPT ALL SELECT * FROM {source})").fetchone()[0]
    if left or right:
        raise ValueError(f"Parquet content differs for {name}: {left} missing, {right} extra")
    return connection.execute(f"SELECT count(*) FROM {source}").fetchone()[0]


def export_parquet(connection, destination: Path) -> list[dict]:
    records = []
    for name, kind in objects(connection):
        path = destination / f"{name}.parquet"
        connection.execute(f"COPY (SELECT * FROM {identifier(name)}) TO {literal(str(path))} "
                           "(FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 100000)")
        rows = verify_parquet(connection, name, path)
        columns = [{"name": column, "type": data_type} for column, data_type, *_ in
                   connection.execute(f"DESCRIBE {identifier(name)}").fetchall()]
        records.append({"name": name, "kind": kind, "file": path.name, "rows": rows, "columns": columns,
                        "size_bytes": path.stat().st_size, "sha256": sha256_file(path), "verified": True})
        log.info("Parquet %-32s %10d rows, %10d bytes", name, rows, path.stat().st_size)
    return records


def compress_database(source: Path, destination: Path) -> dict:
    temporary = destination.with_name(destination.name + ".tmp")
    temporary.unlink(missing_ok=True)
    with temporary.open("wb") as stream:
        subprocess.run([zstd_executable(), f"-{ZSTD_LEVEL}", "-q", "--stdout", str(source)], stdout=stream, check=True)
    process = subprocess.Popen([zstd_executable(), "-d", "-q", "--stdout", str(temporary)], stdout=subprocess.PIPE)
    digest = hashlib.sha256()
    for block in iter(lambda: process.stdout.read(1024 * 1024), b""):
        digest.update(block)
    if process.wait() != 0:
        raise RuntimeError("zstd failed while verifying the compressed database")
    if digest.hexdigest() != sha256_file(source):
        raise ValueError("Decompressed DuckDB does not match the source")
    temporary.replace(destination)
    return {"file": destination.name, "compression": "ZStandard", "level": ZSTD_LEVEL,
            "size_bytes": destination.stat().st_size, "sha256": sha256_file(destination)}


def replace_directory(building: Path, destination: Path) -> None:
    previous = destination.with_name(destination.name + ".previous")
    if previous.exists():
        shutil.rmtree(previous)
    if destination.exists():
        destination.replace(previous)
    building.replace(destination)
    if previous.exists():
        shutil.rmtree(previous)


def package_parquet() -> dict:
    config.RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    temporary = config.PARQUET_ZIP_PATH.with_name(config.PARQUET_ZIP_PATH.name + ".tmp")
    temporary.unlink(missing_ok=True)
    paths = sorted(path for path in config.PARQUET_DIR.iterdir() if path.suffix == ".parquet" or path.name == "manifest.json")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_STORED) as archive:
        for path in paths:
            archive.write(path, f"parquet/{path.name}")
    with zipfile.ZipFile(temporary) as archive:
        if archive.testzip() is not None or len(archive.namelist()) != len(paths):
            raise ValueError("Parquet ZIP validation failed")
    temporary.replace(config.PARQUET_ZIP_PATH)
    return {"file": config.PARQUET_ZIP_PATH.name, "size_bytes": config.PARQUET_ZIP_PATH.stat().st_size,
            "sha256": sha256_file(config.PARQUET_ZIP_PATH), "files": len(paths)}


def package_raw() -> dict:
    config.RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    paths = sorted(path for base in (config.RAW_DIR, config.CATALOG_DIR, config.DATA_DIR / "translations")
                   for path in base.rglob("*") if path.is_file())
    if not paths:
        raise FileNotFoundError("Raw source files are missing; run make catalog and make fetch first")
    temporary = config.RAW_ZIP_PATH.with_name(config.RAW_ZIP_PATH.name + ".tmp")
    temporary.unlink(missing_ok=True)
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in paths:
            archive.write(path, f"data/{path.relative_to(config.DATA_DIR)}")
    with zipfile.ZipFile(temporary) as archive:
        if archive.testzip() is not None or len(archive.namelist()) != len(paths):
            raise ValueError("Raw source ZIP validation failed")
    temporary.replace(config.RAW_ZIP_PATH)
    return {"file": config.RAW_ZIP_PATH.name, "size_bytes": config.RAW_ZIP_PATH.stat().st_size,
            "sha256": sha256_file(config.RAW_ZIP_PATH), "files": len(paths)}


def dataset_summary(connection) -> dict:
    """Figures of the release notes, read from the database so that they cannot drift from it."""
    def one(query: str) -> int:
        return connection.execute(query).fetchone()[0]

    return {
        "sources": one("SELECT count(*) FROM meta_source"),
        "workbooks": one("SELECT count(*) FROM meta_workbook"),
        "states": one("SELECT count(*) FROM meta_state"),
        "snapshots": one("SELECT count(*) FROM meta_worksheet_snapshot"),
        "rows": one("SELECT coalesce(sum(row_count), 0) FROM meta_worksheet_snapshot"),
        "cells": one("SELECT count(*) FROM raw_tableau_cell"),
        "observations": one("SELECT count(*) FROM observation"),
        "numeric": one("SELECT count(value_number) FROM observation"),
        "labels": one("SELECT count(*) FROM translation"),
        "reviewed_labels": one("SELECT count(*) FROM translation WHERE reviewed"),
        "missing_labels": one("SELECT count(*) FROM qc_missing_translation"),
        "checks": one("SELECT count(*) FROM qc_summary"),
        "passed": one("SELECT count(*) FROM qc_summary WHERE status = 'PASS'"),
    }


def write_release_metadata(manifest: dict, packages: list[dict], summary: dict) -> None:
    coverage = ("complete English and Russian coverage" if summary["missing_labels"] == 0
                else f"English and Russian coverage with {summary['missing_labels']:,} strings still missing")
    lines = [
        "# arm-nih-data v0.1.0", "",
        "Reproducible release of Armenia NIH Health Analytics Center Tableau dashboards.", "",
        "## Dataset", "",
        f"- {summary['sources']} NIH-linked Blogger pages and {summary['workbooks']} canonical Tableau workbooks;",
        f"- {summary['states']:,} dashboard states, {summary['snapshots']:,} worksheet snapshots and {summary['rows']:,} worksheet rows;",
        (f"- {summary['cells']:,} lossless cells and {summary['observations']:,} normalized observations, "
         f"including {summary['numeric']:,} numeric values;"),
        f"- {coverage} for {summary['labels']:,} Armenian labels;",
        "- documentation and executed notebooks in Armenian, English and Russian.", "",
        "## Verification", "",
        (f"{summary['passed']} of {summary['checks']} DuckDB quality checks pass. All {len(manifest['objects'])} Parquet objects pass "
         "exact two-way EXCEPT ALL comparison. The compressed DuckDB stream is verified against the source SHA-256."), "",
        "## Assets", "",
        "- `arm_nih_data.duckdb.zst`: complete compressed DuckDB database;",
        "- `arm_nih_data-parquet.zip`: every table and analytical view as Parquet, with manifest;",
        "- `arm_nih_data-raw.zip`: raw sources, catalogs and translation memories for offline rebuilding;", "",
        ("Source code, documentation and notebooks are available in the tag's source archive. "
         f"Values are published aggregates, not patient-level records. {summary['reviewed_labels']:,} of {summary['labels']:,} "
         "translated labels are marked as reviewed by a person."), "",
        f"Snapshot created at `{manifest['created_at']}`.", "",
    ]
    (config.RELEASE_DIR / "RELEASE_NOTES.md").write_text("\n".join(lines), encoding="utf-8")
    assets = [{"file": config.ZSTD_PATH.name, "size_bytes": config.ZSTD_PATH.stat().st_size,
               "sha256": sha256_file(config.ZSTD_PATH)}, *packages]
    checksum_lines = [f"{asset['sha256']}  {asset['file']}" for asset in assets]
    (config.RELEASE_DIR / "SHA256SUMS").write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")


def create_snapshot() -> dict:
    source = config.DUCKDB_PATH
    if not source.exists():
        raise FileNotFoundError("Build the DuckDB database first")
    building = config.PARQUET_DIR.with_name(config.PARQUET_DIR.name + ".building")
    if building.exists():
        shutil.rmtree(building)
    building.mkdir(parents=True)
    connection = duckdb.connect(str(source), read_only=True)
    try:
        records = export_parquet(connection, building)
        summary = dataset_summary(connection)
    finally:
        connection.close()
    database_hash = sha256_file(source)
    compressed_path = config.ZSTD_PATH.with_name(config.ZSTD_PATH.name + ".building")
    compressed = compress_database(source, compressed_path)
    compressed["file"] = config.ZSTD_PATH.name
    manifest = {
        "format_version": 1,
        "created_at": utc_now(),
        "source_database": {"file": source.name, "size_bytes": source.stat().st_size, "sha256": database_hash},
        "compressed_database": compressed,
        "parquet_compression": "ZStandard",
        "verification": "Exact two-way EXCEPT ALL comparison for every table and view",
        "compression_ratio": round(source.stat().st_size / compressed["size_bytes"], 3),
        "objects": records,
    }
    write_json(building / "manifest.json", manifest)
    replace_directory(building, config.PARQUET_DIR)
    compressed_path.replace(config.ZSTD_PATH)
    parquet_package = package_parquet()
    raw_package = package_raw()
    write_release_metadata(manifest, [parquet_package, raw_package], summary)
    log.info("Parquet ZIP: %d bytes; raw ZIP: %d bytes (%d files)", parquet_package["size_bytes"],
             raw_package["size_bytes"], raw_package["files"])
    log.info("Snapshot complete: %d objects; DuckDB %d -> %d bytes (%.2fx)", len(records), source.stat().st_size,
             compressed["size_bytes"], manifest["compression_ratio"])
    return manifest


def decompress_database() -> None:
    source = config.ZSTD_PATH
    destination = config.DUCKDB_PATH
    if not source.exists():
        raise FileNotFoundError(f"Compressed database not found: {source}; run make snapshot first")
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite {destination}; run make clean first")
    temporary = destination.with_name(destination.stem + ".decompressing" + destination.suffix)
    temporary.unlink(missing_ok=True)
    with temporary.open("wb") as stream:
        subprocess.run([zstd_executable(), "-d", "-q", "--stdout", str(source)], stdout=stream, check=True)
    manifest = read_json(config.PARQUET_DIR / "manifest.json", {})
    expected = manifest.get("source_database", {}).get("sha256")
    if expected and sha256_file(temporary) != expected:
        temporary.unlink(missing_ok=True)
        raise ValueError("Restored DuckDB checksum does not match the snapshot manifest")
    temporary.replace(destination)
    log.info("Decompressed %s -> %s", source, destination)
