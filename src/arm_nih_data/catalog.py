import logging
from urllib.parse import unquote, urlsplit

from lxml import html

from . import config
from .http import Client
from .tableau import redact_text
from .utils import clean_text, read_json, sha256_file, utc_now, write_json

log = logging.getLogger(__name__)


def save_response(path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        content = redact_text(content.decode("utf-8")).encode("utf-8")
    except UnicodeDecodeError:
        pass
    path.write_bytes(content)


def embed_url(content: str) -> str:
    root = html.fromstring(content)
    params = {node.get("name"): node.get("value", "") for node in root.xpath("//object[contains(@class, 'tableauViz')]/param")}
    if not params:
        raise ValueError("No Tableau embed found in Blogger page")
    host = unquote(params.get("host_url", config.TABLEAU_HOST)).rstrip("/")
    if params.get("name"):
        return f"{host}/views/{params['name']}"
    path = params.get("path", "").split("?", 1)[0]
    if path.startswith(("views/", "shared/")):
        return f"{host}/{path}"
    raise ValueError(f"Unsupported Tableau embed parameters: {params}")


def catalogue_changes(previous: list[dict], current: list[dict]) -> tuple[list[str], list[str]]:
    """Source ids that appeared on the NIH page and that disappeared from it since the stored catalogue."""
    before = [record["source_id"] for record in previous]
    after = [record["source_id"] for record in current]
    return [source_id for source_id in after if source_id not in before], [source_id for source_id in before if source_id not in after]


def crawl(accept_removed: bool = False) -> None:
    client = Client()
    fetched_at = utc_now()
    nih_response = client.get(config.NIH_URL)
    nih_path = config.PAGES_DIR / "nih_am_cucahartak.html"
    save_response(nih_path, nih_response.content)
    feed_response = client.get(config.BLOGGER_FEED_URL)
    feed_path = config.PAGES_DIR / "blogger_pages.json"
    save_response(feed_path, feed_response.content)
    feed = feed_response.json()
    entries = feed.get("feed", {}).get("entry", [])
    by_path = {}
    for entry in entries:
        alternate = next(link["href"] for link in entry["link"] if link["rel"] == "alternate")
        by_path[urlsplit(alternate).path] = (entry, alternate)

    document = html.fromstring(nih_response.content)
    sources = []
    for anchor in document.xpath("//a[contains(@href, 'nhiac-armenia.blogspot.com')]"):
        blog_url = anchor.get("href")
        path = urlsplit(blog_url).path
        if path not in by_path:
            raise ValueError(f"Blogger page is absent from the pages feed: {blog_url}")
        entry, canonical_url = by_path[path]
        source_id = path.rsplit("/", 1)[-1].removesuffix(".html")
        content = entry.get("content", {}).get("$t", "")
        tableau_url = embed_url(content)
        page_path = config.PAGES_DIR / f"{source_id}.html"
        page_response = client.get(blog_url)
        save_response(page_path, page_response.content)
        path_parts = urlsplit(tableau_url).path.strip("/").split("/")
        if path_parts[0] == "views":
            workbook_slug, view_slug = path_parts[1], "/".join(path_parts[2:])
        else:
            workbook_slug, view_slug = path_parts[1], path_parts[0]
        sources.append({
            "source_id": source_id,
            "blog_page_id": entry["id"]["$t"].rsplit("-", 1)[-1],
            "title_hy": clean_text(entry["title"]["$t"]),
            "nih_link_title": clean_text(anchor.text_content()),
            "blog_url": blog_url,
            "canonical_url": canonical_url,
            "blog_updated": entry.get("updated", {}).get("$t"),
            "tableau_url": tableau_url,
            "workbook_slug": workbook_slug,
            "view_slug": view_slug,
            "local_page_path": str(page_path.relative_to(config.ROOT)),
            "page_sha256": sha256_file(page_path),
            "fetched_at": fetched_at,
        })
        log.info("Catalogued %s -> %s", source_id, tableau_url)
    distinct = len({record["source_id"] for record in sources})
    if not sources or distinct != len(sources):
        raise RuntimeError(f"Expected distinct NIH dashboard links, found {len(sources)} links to {distinct} pages")
    # The number of dashboards is not fixed. A new page is collected; a page that disappeared is never dropped silently,
    # because a broken or partial NIH page would otherwise shrink the dataset.
    previous = read_json(config.CATALOG_DIR / "sources.json", [])
    added, removed = catalogue_changes(previous, sources)
    if previous and added:
        log.warning("New dashboard pages linked from the NIH page: %s", added)
    if removed and not accept_removed:
        raise RuntimeError(f"Dashboard pages are no longer linked from the NIH page: {removed}. The stored catalogue is kept; "
                           "check the page and run the catalog command with --accept-removed to drop them")
    if removed:
        log.warning("Dropped dashboard pages that the NIH page no longer links: %s", removed)
    write_json(config.CATALOG_DIR / "sources.json", sources)
    write_json(config.CATALOG_DIR / "catalog.json", {
        "generated_at": fetched_at,
        "nih_url": config.NIH_URL,
        "blogger_feed_url": config.BLOGGER_FEED_URL,
        "nih_local_path": str(nih_path.relative_to(config.ROOT)),
        "nih_sha256": sha256_file(nih_path),
        "feed_local_path": str(feed_path.relative_to(config.ROOT)),
        "feed_sha256": sha256_file(feed_path),
        "source_count": len(sources),
        "workbook_count": len({record["workbook_slug"] for record in sources}),
    })
    log.info("Catalogue complete: %d pages, %d unique workbooks", len(sources), len({r['workbook_slug'] for r in sources}))
