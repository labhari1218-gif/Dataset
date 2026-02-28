"""
Fact Crescendo HTML parser (Milestone 4).

Parses saved HTML files from data/raw/fact_crescendo/ and returns FactCheckClaim dicts.
Does not fetch — fetching is handled by src/crawl/fact_crescendo_scraper.py.

Confirmed HTML structure (2026-03-01):
  Verdict block: <div class="container">
    <img src="...False.png" />          ← verdict image (backup)
    <p><span>Title:</span> CLAIM</p>    ← claim text
    <p><strong>Result:</strong> False</p> ← verdict label
  </div>

For articles without div.container (oldest ~2018):
  - Claim text: <h1>
  - Verdict: inferred from category button text (div.post-cats-list)

Language: stored in FC_META comment by scraper (e.g. <!-- FC_META: url=... lang=bn -->)
Date: article:published_time meta tag
"""

import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from src.parse.base_parser import normalize_label, detect_language_from_html
from src.schema.models import FactCheckClaim

CONFIG_PATH = Path(__file__).parents[2] / "configs" / "fact_crescendo.yaml"
PARSER_VERSION = "fact_crescendo_parser_v1"

# Regex to parse the FC_META comment written by the scraper
_META_RE = re.compile(r"<!-- FC_META: url=(\S+) lang=(\S+) -->")


def load_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _parse_meta_comment(html: str) -> tuple[str, str]:
    """Extract (fact_check_url, lang) from FC_META comment. Returns ('', '') if absent."""
    m = _META_RE.search(html)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return "", ""


def _extract_from_container(
    soup: BeautifulSoup, config: dict
) -> tuple[str, str]:
    """
    Extract (claim_text, coarse_label) from div.container.

    Returns ('', '') if container is absent or fields cannot be found.
    """
    selectors = config["article_selectors"]
    title_marker = selectors["title_marker"]
    result_marker = selectors["result_marker"]

    container = soup.find("div", class_="container")
    if not container:
        return "", ""

    claim_text = ""
    coarse_label = ""

    for p in container.find_all("p"):
        p_text = p.get_text(" ", strip=True)
        # Title paragraph: "<span>Title:</span> CLAIM TEXT"
        if title_marker.lower() in p_text.lower() and not claim_text:
            # Remove the "Title:" prefix
            span = p.find("span")
            if span:
                full = p.get_text(" ", strip=True)
                prefix = span.get_text(strip=True)
                claim_text = full[len(prefix):].strip().lstrip(":").strip()
            else:
                claim_text = p_text

        # Result paragraph: "<strong>Result:</strong> False"
        strong = p.find("strong")
        if strong and result_marker.lower() in strong.get_text(strip=True).lower():
            full = p.get_text(" ", strip=True)
            label_text = strong.get_text(strip=True)
            coarse_label = full[len(label_text):].strip().lstrip(":").strip()

    return claim_text, coarse_label


def _extract_fallback(soup: BeautifulSoup, config: dict) -> tuple[str, str]:
    """
    Fallback extraction for older articles without div.container.

    claim_text: h1 title
    coarse_label: first verdict-like category button text
    """
    selectors = config["article_selectors"]

    # Claim text from h1
    claim_text = ""
    h1 = soup.select_one(selectors["claim_text_fallback"])
    if h1:
        claim_text = h1.get_text(separator=" ", strip=True)

    # Verdict from category buttons (e.g. "False", "Misleading")
    coarse_label = ""
    cats_div = soup.find("div", class_="post-cats-list")
    if cats_div:
        for btn in cats_div.find_all("a"):
            txt = btn.get_text(strip=True)
            # Attempt normalise; if it resolves to non-UNVERIFIABLE, use it
            from src.schema.labels import VerdictLabel
            candidate = normalize_label(txt)
            if candidate != VerdictLabel.UNVERIFIABLE:
                coarse_label = txt
                break

    return claim_text, coarse_label


def _extract_source_url(soup: BeautifulSoup, fact_check_url: str) -> str:
    """
    Extract source URL (original viral claim) from entry-content.

    Prioritises social-media links (facebook, twitter, instagram, youtube).
    Falls back to fact_check_url.
    """
    entry = soup.find("div", class_="entry-content")
    if not entry:
        return fact_check_url

    social_domains = ("facebook.com", "twitter.com", "x.com", "instagram.com",
                      "youtube.com", "youtu.be", "t.co")

    for a in entry.find_all("a", href=True):
        href = a["href"].strip()
        if not href.startswith("http"):
            continue
        if any(d in href for d in social_domains):
            return href

    # Fall back to first external link
    for a in entry.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith("http") and "factcrescendo.com" not in href:
            return href

    return fact_check_url


def _extract_published_date(soup: BeautifulSoup, html_path: Path) -> datetime:
    """Extract published date from article:published_time meta. Falls back to file mtime."""
    meta = soup.find("meta", property="article:published_time")
    if meta and meta.get("content"):
        try:
            dt_str = meta["content"].replace("Z", "+00:00")
            return datetime.fromisoformat(dt_str)
        except (ValueError, AttributeError):
            pass
    return datetime.fromtimestamp(html_path.stat().st_mtime, tz=timezone.utc)


def parse_html_file(html_path: Path, config: dict) -> FactCheckClaim | None:
    """
    Parse a saved Fact Crescendo HTML file and return a FactCheckClaim.

    Returns None if required fields cannot be extracted.
    """
    html = html_path.read_text(encoding="utf-8")

    fact_check_url, lang_from_meta = _parse_meta_comment(html)
    soup = BeautifulSoup(html, "lxml")

    # Primary: div.container verdict block
    claim_text, coarse_label = _extract_from_container(soup, config)

    # Fallback for older articles
    if not claim_text:
        claim_text, coarse_label = _extract_fallback(soup, config)

    if not claim_text:
        print(f"[SKIP] No claim_text found in {html_path.name}", file=sys.stderr)
        return None

    if not coarse_label:
        coarse_label = "Unknown"

    normalized_label = normalize_label(coarse_label)

    # Language: FC_META comment (most reliable) > html lang attr > fallback
    claim_language = (
        lang_from_meta
        or detect_language_from_html(soup)
        or "en"
    )

    source_url = _extract_source_url(soup, fact_check_url)
    scraped_at = _extract_published_date(soup, html_path)
    claim_id = FactCheckClaim.make_claim_id(fact_check_url) if fact_check_url else html_path.stem

    try:
        return FactCheckClaim(
            claim_id=claim_id,
            claim_text=claim_text,
            claim_language=claim_language,
            coarse_label=coarse_label,
            normalized_label=normalized_label,
            source_url=source_url,
            fact_check_url=fact_check_url,
            scraped_at=scraped_at,
        )
    except Exception as e:
        print(f"[ERROR] Schema validation failed for {html_path.name}: {e}", file=sys.stderr)
        return None


def parse_directory(raw_dir: Path) -> list[FactCheckClaim]:
    """Parse all HTML files in raw_dir and return valid FactCheckClaim records."""
    config = load_config()
    records: list[FactCheckClaim] = []

    html_files = sorted(raw_dir.glob("*.html"))
    if not html_files:
        print(f"[WARN] No HTML files in {raw_dir}", file=sys.stderr)
        return records

    for html_path in html_files:
        record = parse_html_file(html_path, config)
        if record:
            records.append(record)

    print(f"Parsed {len(records)}/{len(html_files)} records", file=sys.stderr)
    return records
