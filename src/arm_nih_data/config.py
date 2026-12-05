from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PAGES_DIR = RAW_DIR / "pages"
TABLEAU_DIR = RAW_DIR / "tableau"
CATALOG_DIR = DATA_DIR / "catalog"
SQL_DIR = ROOT / "sql"
DOCS_DIR = ROOT / "docs"
DUCKDB_PATH = DATA_DIR / "arm_nih_data.duckdb"
ZSTD_PATH = DATA_DIR / "arm_nih_data.duckdb.zst"
PARQUET_DIR = DATA_DIR / "parquet"
RELEASE_DIR = DATA_DIR / "release"
PARQUET_ZIP_PATH = RELEASE_DIR / "arm_nih_data-parquet.zip"
RAW_ZIP_PATH = RELEASE_DIR / "arm_nih_data-raw.zip"

NIH_URL = "https://nih.am/am/subdivisions/health_analytical_center?block=cucahartak"
BLOGGER_FEED_URL = "https://nhiac-armenia.blogspot.com/feeds/pages/default?alt=json&max-results=100"
TABLEAU_HOST = "https://public.tableau.com"
USER_AGENT = "arm-nih-data-collector/0.1 (open data research; python-requests)"
HTTP_TIMEOUT = 120
HTTP_RETRIES = 4
HTTP_DELAY = 0.5
