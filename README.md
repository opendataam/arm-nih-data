# Armenia NIH health analytics data

**English** | [Հայերեն](README.hy.md) | [Русский](README.ru.md)

A reproducible collector, trilingual [DuckDB](https://duckdb.org/) database and documentation for the Tableau Public dashboards linked from the National Institute of Health of Armenia's [Health Analytics Center](https://nih.am/am/subdivisions/health_analytical_center?block=cucahartak).

The current snapshot covers **15 NIH-linked Blogger pages and 11 canonical Tableau workbooks**. It contains **993 dashboard states**, **6,376 worksheet snapshots**, **65,636 worksheet rows**, **448,023 lossless source cells** and **267,911 normalized observations**. Annual series cover 2010–2025 or 2020–2025; cross-sectional dashboards retain their published form.

## Deliverables

- `data/arm_nih_data.duckdb` — consolidated database with trilingual labels, normalized observations, exact filter and parameter states and source lineage;
- `data/raw/` — NIH/Blogger HTML, Blogger feed, Tableau configuration and bootstrap responses, the ordered log of every command response and normalized worksheet JSON;
- `data/catalog/` — source and collection manifests with row counts, paths and SHA-256 checksums;
- `data/translations/` — persistent Armenian–English–Russian translation memory and terminology overrides;
- `docs/` — documentation and executable Jupyter notebooks in English, Armenian and Russian.

## Build and query

Python 3.10+ is required. `make install` uses `uv` when available and otherwise creates a standard virtual environment.

```bash
make install
make build      # local rebuild from the collected snapshot; no network access
make qc
make replay     # decode the stored raw Tableau responses again and compare checksums; no network access
make redecode   # after a decoder change: write the decoded states again from the stored raw responses; no network access
make test
make docs
make notebook   # execute all three notebooks and save their outputs
```

For a complete refresh from NIH, Blogger and Tableau:

```bash
make all        # catalog → fetch → build → translate → build → docs → notebook → snapshot
```

The fetch stage visits every visible dashboard tab, every published value of partially selected filters, including within-worksheet filter combinations, every value of the filters that are published with all values selected, one filter at a time, and every value of dashboard list parameters such as the year selector of the new Oncology and CVD workbooks. A filter or parameter state keeps every worksheet that the selection changed. Worksheets are decoded pane by pane, and every server response is stored so that the decoded snapshots can be reproduced offline with `make replay`. The collector does not infer access to the original patient-level data: the database contains the aggregates exposed by the dashboard models.

The committed snapshot combines official English aliases, terminology overrides (`overrides.csv`) and offline model translations (`model_translations.csv`). For newly discovered missing strings, `make translate` can use the public Google Translate endpoint without credentials. Merged results are stored in `data/translations/labels.csv`. The method of every translation is recorded in `translation.method`; neither the overrides nor the machine translations are represented as human-reviewed. To refresh the manifest without translating online:

```bash
PYTHONPATH=src .venv/bin/python -m arm_nih_data translate --offline
make build
```

Example query:

```bash
duckdb data/arm_nih_data.duckdb -readonly -c "
SELECT period_year, region_en, field_label_en, value_number, alias_text
FROM v_observation
WHERE source_id = 'blog-page_21'
  AND period_year = 2025
  AND value_number IS NOT NULL
LIMIT 20"
```

## Portable snapshots

```bash
make snapshot
```

This creates `data/parquet/<object>.parquet` for every table and view, `data/parquet/manifest.json` with schemas, row counts and SHA-256, and `data/arm_nih_data.duckdb.zst` using ZStandard level 19. It also packages `data/release/arm_nih_data-parquet.zip` and `data/release/arm_nih_data-raw.zip`; the raw package includes catalogs and translation memories for offline rebuilding. Every Parquet object passes an exact two-way `EXCEPT ALL` comparison; the compressed stream is decompressed and checked against the DuckDB SHA-256. The `zstd` command-line tool is required (`brew install zstd` on macOS or `apt install zstd` on Debian/Ubuntu).

To restore the working database without a source rebuild:

```bash
make clean
make decompress
make qc
```

## Main tables and views

| object | contents |
|---|---|
| `raw_tableau_cell` | every source cell, with typed value, Tableau pane and zero-based row/column coordinates |
| `observation` | value/alias pairs in long format, one record per field of a mark, with pane, year, region and Armenian source label |
| `v_observation` | all observations with trilingual labels, filter JSON and source links |
| `v_default_observation` | initial and directly navigated states only, excluding filter and parameter expansions |
| `v_filter_observation` | additional states collected for individual filter values and combinations |
| `v_parameter_observation` | additional states collected for the other values of dashboard parameters |
| `v_source_inventory` | coverage and row/cell counts for each of the 15 pages |
| `v_workbook_inventory` | coverage for the 11 canonical workbooks |
| `meta_state`, `state_filter` | exact dashboard state and selected filter or parameter values |
| `meta_worksheet_snapshot` | worksheet schema, JSON path, row, pane and cell counts, parameter context and SHA-256 |
| `meta_control` | quick filters and parameters of every dashboard, the size of their domain and how far each was expanded into states |
| `dim_field`, `dim_region` | translated Tableau fields and canonical Armenian regions |
| `translation` | translation method and review flag for every collected Armenian label |
| `qc_summary`, `qc_collection_issue`, `qc_title_year_conflict`, `qc_parameter_year_conflict` | source coverage, lossless-cell, pane-alignment, worksheet-composition, selection, value-coverage, year and translation checks; the individual findings of the collection checks; worksheet titles that state another year than their marks, and year parameters that give another year than the worksheet states |

See the [database guide](docs/en/database.md), [source inventory](docs/en/inventory.md) and [data dictionary](docs/data_dictionary.md).

## Jupyter notebooks

- [English notebook](docs/en/examples.ipynb)
- [Հայերեն notebook](docs/hy/examples.ipynb)
- [Русская тетрадь](docs/ru/examples.ipynb)

Each notebook inventories all 15 topics, demonstrates default, filter-state and parameter-state queries, uses numeric observations, years and regions, visualizes selected series, and traces a value to its raw worksheet snapshot. Outputs are stored so the notebooks can be read without running them.

```bash
make notebook
make lab           # English notebook (default)
make lab LANG=ru   # Russian notebook
make lab LANG=hy   # Armenian notebook
make lab LANG=all  # all three notebooks in the JupyterLab file browser
```

## Repository layout

```text
├── .github/workflows/   CI: lint, tests, replay, build and quality checks
├── LICENSE              MIT licence of the code
├── Makefile
├── pyproject.toml
├── src/arm_nih_data/
│   ├── catalog.py       NIH/Blogger discovery and source manifests
│   ├── tableau.py       current Tableau startSession/bootstrap/command protocol
│   ├── decode.py        pane-aware decoding of Tableau responses
│   ├── fetch.py         atomic snapshots, dashboard tabs, filter combinations, parameters and raw command log
│   ├── checks.py        semantic checks of a stored collection
│   ├── build.py         checksums, normalization and atomic DuckDB rebuild
│   ├── translations.py  persistent trilingual translation memory
│   └── docs.py          generated inventories and data dictionary
├── sql/
│   ├── schema.sql       tables and catalog comments
│   └── views.sql        analytical views and quality checks
├── scripts/
│   ├── generate_notebooks.py
│   └── run_notebook.py
├── tests/               offline tests: decoder, collector against a fake Tableau server, checks and build
├── data/
│   ├── catalog/
│   ├── translations/
│   ├── raw/
│   ├── parquet/
│   ├── arm_nih_data.duckdb
│   └── arm_nih_data.duckdb.zst
└── docs/{en,hy,ru}/
```

## Important caveats

- **Aggregates, not patient records.** The collector preserves measures exposed in Tableau visualizations. It does not claim to reconstruct the original databases behind Tableau.
- **States are deliberate, not duplicates to discard blindly.** Initial, navigation, filter-value and parameter-value states can repeat a worksheet with different selections. Use `v_default_observation` for the published default view; use `v_filter_observation`, `v_parameter_observation` and `filter_json` for expanded coverage. `same_as_state_id` marks a table that an earlier state already holds: two filters on one classification, such as the ICD-10 code and the name of a disease, publish the same tables twice.
- **A row is a mark of one pane.** A Tableau worksheet can draw several panes — dual axes, layers, totals next to breakdowns. Fields are comparable only within the same `row_num`; different panes of a worksheet can repeat the same marks or hold different measures, so select by `pane_index` or field before aggregating.
- **Values retain published conventions.** No unit conversion, percent scaling or recalculation is applied. A number published only as formatted text is parsed strictly by the convention of its workbook — a decimal point with comma grouping, or a decimal comma with space grouping — which is recorded in `meta_snapshot.number_format`; ranges and percent-formatted strings remain text.
- **Year and region are contextual.** A year comes from the most specific statement that the source publishes: a year field of the mark, the year of a quick filter, the single year in the worksheet title, the year parameter of the dashboard for the worksheets that it changes, a period stated in a dashboard text or the single year in the page title; `period_year_basis` names it, and a record without such a statement has no year. A single unambiguous year or region in a source row is propagated to its other fields; ambiguous multi-region rows are left unassigned. A year chosen through a dashboard parameter dates only the worksheets that the parameter changes; a worksheet that repeats another one a year or two late is dated that much earlier.
- **Translations are traceable.** `manual_override` is a terminology correction from `overrides.csv`, `source_alias_en` comes from Tableau, `model_translation` is the committed offline translation, and `google_en`/`google_ru` would indicate endpoint-generated additions. No label has been reviewed by a person yet, so `reviewed` is `false` throughout. Verify terminology before official or clinical use.
- Empty navigation screens are intentional. The new Oncology and CVD workbooks open on navigation pages; their analytical tabs are collected separately.

Data source: National Institute of Health of Armenia and its National Center for Health Statistics and Research, <https://nih.am> and <https://nhiac-armenia.blogspot.com>. The code of this repository is released under the [MIT License](LICENSE). The licence does not cover the collected data: source-data rights remain with the original publisher.
