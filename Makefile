VENV ?= .venv
PY ?= $(if $(wildcard $(VENV)/bin/python),$(VENV)/bin/python,python3)
UV := $(shell command -v uv 2>/dev/null)
RUN = PYTHONPATH=src $(PY) -m arm_nih_data

.PHONY: help install all catalog fetch replay redecode build translate docs notebook lab snapshot decompress qc lint test clean

help:
	@echo "make install   create $(VENV) and install the package"
	@echo "make all       catalog -> fetch -> build -> translate -> build -> docs -> notebook -> snapshot"
	@echo "make catalog   collect NIH and Blogger source manifests"
	@echo "make fetch     download every catalogued Tableau view"
	@echo "make replay    decode the stored raw Tableau responses again and compare checksums; no network access"
	@echo "make redecode  write the decoded states and manifests again from the stored raw responses; no network access"
	@echo "make build     rebuild data/arm_nih_data.duckdb from local snapshots"
	@echo "make translate update the persistent hy/en/ru translation memory"
	@echo "make docs      generate inventories and the data dictionary"
	@echo "make notebook  execute docs/{en,hy,ru}/examples.ipynb"
	@echo "make lab       open a notebook in JupyterLab (LANG=en, hy, ru or all)"
	@echo "make snapshot  export Parquet and compress DuckDB with ZStandard"
	@echo "make decompress restore DuckDB from .duckdb.zst (after make clean)"
	@echo "make qc        run database quality checks"
	@echo "make lint      run ruff"
	@echo "make test      run the unit tests"

install:
ifdef UV
	$(UV) sync --frozen --python 3.12 --extra dev --extra notebook
else
	python3 -m venv $(VENV)
	$(VENV)/bin/python -m pip install -e '.[dev,notebook]'
endif

all: catalog fetch build translate build docs notebook snapshot

catalog:
	$(RUN) catalog

fetch:
	$(RUN) fetch

replay:
	$(RUN) replay

redecode:
	$(RUN) redecode

build:
	$(RUN) build

translate:
	$(RUN) translate

docs:
	$(RUN) docs

notebook:
	$(PY) scripts/run_notebook.py

NOTEBOOK_LANG := $(if $(filter en hy ru all,$(LANG)),$(LANG),en)
NOTEBOOK_FILES := $(if $(filter all,$(NOTEBOOK_LANG)),docs/en/examples.ipynb docs/hy/examples.ipynb docs/ru/examples.ipynb,docs/$(NOTEBOOK_LANG)/examples.ipynb)
NOTEBOOK_TARGET := $(if $(filter all,$(NOTEBOOK_LANG)),docs,docs/$(NOTEBOOK_LANG)/examples.ipynb)
lab:
	$(VENV)/bin/jupyter trust $(NOTEBOOK_FILES)
	$(VENV)/bin/jupyter lab --config scripts/jupyter_lab_config.py $(NOTEBOOK_TARGET)

snapshot:
	$(RUN) snapshot

decompress:
	$(RUN) decompress

qc:
	$(RUN) qc

lint:
	$(PY) -m ruff check src scripts tests

test:
	PYTHONPATH=src $(PY) -m unittest discover -s tests

clean:
	rm -f data/arm_nih_data.duckdb data/*.building.duckdb data/*.duckdb.wal
