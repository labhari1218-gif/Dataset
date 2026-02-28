"""
Vishvas News pilot scraper (Milestone 1).

Fetches article HTML from Vishvas News and saves raw HTML to data/raw/vishvas/.
Does not parse — parsing is handled by src/parse/vishvas_parser.py.

URL discovery uses a URL-pattern filter (not CSS selectors) because
Vishvas News renders article listings via JavaScript; only navigation
links and inline cross-links are present in the raw HTML response.

Usage:
    .venv/bin/python -m src.crawl.vishvas_scraper --limit 5
"""

import argparse
import hashlib
import sys
import time
from pathlib import Path

import requests
import yaml
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
import warnings
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

RAW_DIR = Path(__file__).parents[2] / "data" / "raw" / "vishvas"
CONFIG_PATH = Path(__file__).parents[2] / "configs" / "vishvas_news.yaml"
FAILED_URLS_FILE = RAW_DIR / "failed_urls.txt"


def load_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def make_session(config: dict) -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": config["request"]["user_agent"]})
    return session


def is_article_url(href: str, config: dict) -> bool:
    """Return True if the URL looks like a Vishvas News article (not a category/nav link)."""
    base = config["base_url"]
    filter_cfg = config["url_filter"]

    if not href.startswith(base):
        return False
    for forbidden in filter_cfg["forbidden_segments"]:
        if forbidden in href:
            return False
    path = href.replace(base, "").rstrip("/")
    parts = [p for p in path.split("/") if p]
    if len(parts) < filter_cfg["min_path_parts"]:
        return False
    slug = parts[-1]
    if len(slug) < filter_cfg["min_slug_length"] or "-" not in slug:
        return False
    return True


def fetch_links_from_sitemap(session: requests.Session, sitemap_url: str, config: dict) -> list[str]:
    """Fetch article URLs from a language-specific XML sitemap."""
    timeout = config["request"]["timeout_seconds"]
    try:
        resp = session.get(sitemap_url, timeout=timeout)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"[WARN] Sitemap fetch failed {sitemap_url}: {e}", file=sys.stderr)
        return []

    soup = BeautifulSoup(resp.text, "xml")
    urls = [loc.get_text().strip() for loc in soup.find_all("loc")]
    # Filter to actual article URLs only (exclude image/media paths)
    article_urls = [u for u in urls if is_article_url(u, config)]
    return article_urls


def fetch_article_links(
    session: requests.Session,
    config: dict,
    limit: int,
    languages: list[str] | None = None,
) -> list[str]:
    """
    Fetch article URLs from language-specific sitemaps (preferred) then list pages.

    Args:
        languages: ISO 639-1 codes to include (e.g. ['hi', 'en', 'te']).
                   If None, uses all configured sitemaps.
    """
    delay = config["request"]["delay_seconds"]
    sitemaps: dict[str, str] = config.get("sitemaps", {})
    seen: set[str] = set()
    links: list[str] = []

    target_langs = languages or list(sitemaps.keys())

    for lang in target_langs:
        sitemap_url = sitemaps.get(lang)
        if not sitemap_url:
            continue
        print(f"Fetching sitemap [{lang}]: {sitemap_url}", file=sys.stderr)
        urls = fetch_links_from_sitemap(session, sitemap_url, config)
        for url in urls:
            if url not in seen:
                seen.add(url)
                links.append(url)
        print(f"  → {len(urls)} article URLs from [{lang}] sitemap", file=sys.stderr)
        time.sleep(delay)
        if len(links) >= limit * 6:
            break

    # Fallback: list pages if sitemaps yielded nothing
    if not links:
        print("[WARN] Sitemaps empty; falling back to list pages", file=sys.stderr)
        for list_url in config.get("list_urls", []):
            print(f"Fetching list page: {list_url}", file=sys.stderr)
            try:
                resp = session.get(list_url, timeout=config["request"]["timeout_seconds"])
                resp.raise_for_status()
                soup = BeautifulSoup(resp.text, "lxml")
                for a in soup.find_all("a", href=True):
                    href = a["href"].strip()
                    if is_article_url(href, config) and href not in seen:
                        seen.add(href)
                        links.append(href)
            except requests.RequestException as e:
                print(f"[ERROR] {list_url}: {e}", file=sys.stderr)
            time.sleep(delay)
            if len(links) >= limit * 4:
                break

    print(f"Total candidate article links: {len(links)}", file=sys.stderr)
    return links


def fetch_and_save_article(
    session: requests.Session,
    url: str,
    config: dict,
) -> Path | None:
    """Fetch one article HTML and save to data/raw/vishvas/. Returns saved path or None."""
    timeout = config["request"]["timeout_seconds"]
    delay = config["request"]["delay_seconds"]
    max_retries = config["request"]["max_retries"]

    url_hash = hashlib.md5(url.encode()).hexdigest()[:12]
    save_path = RAW_DIR / f"{url_hash}.html"

    if save_path.exists():
        print(f"[SKIP] Already saved: {save_path.name}", file=sys.stderr)
        return save_path

    for attempt in range(1, max_retries + 1):
        try:
            resp = session.get(url, timeout=timeout)
            resp.raise_for_status()
            # Embed the source URL as a comment at the top of the HTML for the parser
            html_with_meta = f"<!-- SOURCE_URL: {url} -->\n{resp.text}"
            save_path.write_text(html_with_meta, encoding="utf-8")
            print(f"[SAVED] {save_path.name} ← {url}", file=sys.stderr)
            time.sleep(delay)
            return save_path
        except requests.RequestException as e:
            print(f"[RETRY {attempt}/{max_retries}] {url}: {e}", file=sys.stderr)
            time.sleep(delay * attempt)

    with open(FAILED_URLS_FILE, "a", encoding="utf-8") as f:
        f.write(url + "\n")
    print(f"[FAILED] {url}", file=sys.stderr)
    return None


def run(limit: int = 5, languages: list[str] | None = None) -> list[Path]:
    """
    Main entry point. Returns list of saved HTML paths.

    Args:
        limit: Max number of articles to save.
        languages: ISO 639-1 codes to fetch (e.g. ['hi', 'en', 'te']).
                   If None, fetches from all configured sitemaps.
    """
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    config = load_config()
    session = make_session(config)

    links = fetch_article_links(session, config, limit, languages=languages)
    if not links:
        print("[ERROR] No article links found.", file=sys.stderr)
        return []

    saved: list[Path] = []
    for url in links:
        path = fetch_and_save_article(session, url, config)
        if path:
            saved.append(path)
        if len(saved) >= limit:
            break

    print(f"\nSaved {len(saved)}/{limit} articles to {RAW_DIR}", file=sys.stderr)
    return saved


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Vishvas News pilot scraper")
    parser.add_argument("--limit", type=int, default=5, help="Number of articles to fetch")
    parser.add_argument(
        "--languages", nargs="+", default=None,
        help="ISO 639-1 language codes to fetch (e.g. hi en te). Default: all."
    )
    args = parser.parse_args()
    run(limit=args.limit, languages=args.languages)
