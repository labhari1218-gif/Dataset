"""
Fact Crescendo scraper (Milestone 4).

Fetches article HTML from language-specific Fact Crescendo subdomains
and saves raw HTML to data/raw/fact_crescendo/.

Language subdomains (confirmed active 2026-03-01):
  bn → bangla.factcrescendo.com
  ta → tamil.factcrescendo.com
  mr → marathi.factcrescendo.com
  ml → malayalam.factcrescendo.com
  gu → gujarati.factcrescendo.com
  or → odia.factcrescendo.com
  en → www.factcrescendo.com

URL discovery uses language-specific post-sitemap.xml sitemaps
(up to post-sitemap5.xml per subdomain; stops on empty/missing).

Each saved HTML file contains a metadata comment at the top:
  <!-- FC_META: url=<fact_check_url> lang=<iso_code> -->
This allows the parser to recover language and URL without HTTP calls.

Usage:
    python -m src.crawl.fact_crescendo_scraper --languages ta mr --limit 50
"""

import argparse
import hashlib
import re
import sys
import time
from pathlib import Path

import requests
import yaml
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
import warnings

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

RAW_DIR = Path(__file__).parents[2] / "data" / "raw" / "fact_crescendo"
CONFIG_PATH = Path(__file__).parents[2] / "configs" / "fact_crescendo.yaml"
FAILED_URLS_FILE = RAW_DIR / "failed_urls.txt"


def load_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def make_session(config: dict) -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": config["request"]["user_agent"]})
    return session


def is_article_url(href: str, base_domain: str, config: dict) -> bool:
    """Return True if the URL looks like a Fact Crescendo article (not category/nav)."""
    filter_cfg = config["url_filter"]

    if not href.startswith(base_domain):
        return False
    for forbidden in filter_cfg["forbidden_segments"]:
        if forbidden in href:
            return False

    path = href.replace(base_domain, "").rstrip("/")
    parts = [p for p in path.split("/") if p]
    if len(parts) < filter_cfg["min_path_parts"]:
        return False
    slug = parts[-1]
    if len(slug) < filter_cfg["min_slug_length"] or "-" not in slug:
        return False
    return True


def fetch_sitemap_urls(
    session: requests.Session,
    base_domain: str,
    config: dict,
) -> list[str]:
    """
    Fetch article URLs from all paginated sitemaps for one language subdomain.

    Tries post-sitemap.xml, post-sitemap2.xml, ... up to max_sitemap_pages.
    Stops early when a sitemap returns 0 article URLs.
    """
    timeout = config["request"]["timeout_seconds"]
    pattern = config["sitemap_pattern"]
    max_pages = config["max_sitemap_pages"]
    delay = config["request"]["delay_seconds"]

    all_urls: list[str] = []
    seen: set[str] = set()

    for n in range(1, max_pages + 1):
        page_str = "" if n == 1 else str(n)
        sitemap_url = f"{base_domain}/{pattern.replace('{n}', page_str)}"

        try:
            resp = session.get(sitemap_url, timeout=timeout)
            if resp.status_code == 404:
                break
            resp.raise_for_status()
        except requests.RequestException as e:
            print(f"[WARN] Sitemap fetch failed {sitemap_url}: {e}", file=sys.stderr)
            break

        soup = BeautifulSoup(resp.text, "xml")
        locs = [loc.get_text().strip() for loc in soup.find_all("loc")]
        article_urls = [
            u for u in locs
            if u not in seen and is_article_url(u, base_domain, config)
        ]
        seen.update(article_urls)
        all_urls.extend(article_urls)

        print(
            f"  sitemap page {n}: {len(article_urls)} article URLs",
            file=sys.stderr,
        )

        if len(article_urls) == 0:
            break

        time.sleep(delay)

    return all_urls


def fetch_and_save_article(
    session: requests.Session,
    url: str,
    lang: str,
    config: dict,
) -> Path | None:
    """
    Fetch one article HTML and save to data/raw/fact_crescendo/.

    Prepends an FC_META comment with URL and language for the parser.
    Returns saved path or None on failure.
    """
    timeout = config["request"]["timeout_seconds"]
    delay = config["request"]["delay_seconds"]
    max_retries = config["request"]["max_retries"]

    url_hash = hashlib.md5(url.encode()).hexdigest()[:12]
    save_path = RAW_DIR / f"{url_hash}.html"

    if save_path.exists():
        return save_path

    for attempt in range(1, max_retries + 1):
        try:
            resp = session.get(url, timeout=timeout)
            resp.raise_for_status()
            meta_comment = f"<!-- FC_META: url={url} lang={lang} -->\n"
            save_path.write_text(meta_comment + resp.text, encoding="utf-8")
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


def fetch_links_from_subdomain(
    session: requests.Session,
    lang: str,
    config: dict,
) -> list[str]:
    """Fetch all article URLs for one language subdomain."""
    base_domains: dict[str, str] = config["base_domains"]
    base_domain = base_domains.get(lang)
    if not base_domain:
        print(f"[WARN] No base_domain configured for lang={lang}", file=sys.stderr)
        return []

    print(f"\n[fact_crescendo/{lang}] Fetching sitemaps from {base_domain}...",
          file=sys.stderr)
    urls = fetch_sitemap_urls(session, base_domain, config)
    print(f"[fact_crescendo/{lang}] {len(urls)} article URLs found", file=sys.stderr)
    return urls


def run(
    limit: int = 50,
    languages: list[str] | None = None,
) -> list[Path]:
    """
    Fetch and save article HTML files for the specified languages.

    Args:
        limit: Max articles to save per language.
        languages: ISO 639-1 codes (e.g. ['ta', 'mr']). Default: all configured.

    Returns:
        List of saved HTML file paths.
    """
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    config = load_config()
    session = make_session(config)

    target_langs = languages or list(config["base_domains"].keys())
    saved: list[Path] = []

    for lang in target_langs:
        urls = fetch_links_from_subdomain(session, lang, config)
        lang_saved = 0

        for url in urls:
            if lang_saved >= limit:
                break
            path = fetch_and_save_article(session, url, lang, config)
            if path:
                saved.append(path)
                lang_saved += 1

        print(f"[fact_crescendo/{lang}] Saved {lang_saved} articles", file=sys.stderr)

    print(f"\nTotal saved: {len(saved)} articles to {RAW_DIR}", file=sys.stderr)
    return saved


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fact Crescendo scraper")
    parser.add_argument("--limit", type=int, default=50,
                        help="Max articles per language (default: 50)")
    parser.add_argument("--languages", nargs="+", default=None,
                        help="ISO 639-1 codes (e.g. ta mr ml). Default: all.")
    args = parser.parse_args()
    run(limit=args.limit, languages=args.languages)
