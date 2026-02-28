"""
Vishvas News HTML parser (Milestone 1).

Parses saved HTML files from data/raw/vishvas/ and returns FactCheckClaim dicts.
Does not fetch — fetching is handled by src/crawl/vishvas_scraper.py.

Confirmed HTML structure (2026-03-01):
  Verdict block: <ul class="claim-review">
    <li><strong>Claim Review :</strong> <span>CLAIM TEXT</span></li>
    <li><strong>Fact Check :</strong>   <span>VERDICT</span></li>
  </ul>
"""

import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from src.schema.labels import VerdictLabel
from src.schema.models import FactCheckClaim

CONFIG_PATH = Path(__file__).parents[2] / "configs" / "vishvas_news.yaml"

# Mapping from raw Vishvas News verdict strings to normalized VerdictLabel.
# Keys are lowercase substrings; first match wins.
LABEL_MAP: list[tuple[str, VerdictLabel]] = [
    ("false", VerdictLabel.FALSE),
    ("fake", VerdictLabel.FALSE),
    ("झूठ", VerdictLabel.FALSE),
    ("फेक", VerdictLabel.FALSE),
    ("mislead", VerdictLabel.MISLEADING),
    ("भ्रामक", VerdictLabel.MISLEADING),
    ("altered", VerdictLabel.ALTERED),
    ("edited", VerdictLabel.ALTERED),
    ("out of context", VerdictLabel.OUT_OF_CONTEXT),
    ("संदर्भ से", VerdictLabel.OUT_OF_CONTEXT),
    ("partial", VerdictLabel.PARTIALLY_TRUE),
    ("आंशिक", VerdictLabel.PARTIALLY_TRUE),
    ("true", VerdictLabel.TRUE),
    ("सच", VerdictLabel.TRUE),
    ("verified", VerdictLabel.TRUE),
    ("satire", VerdictLabel.SATIRE),
    ("ai generated", VerdictLabel.AI_GENERATED),
    ("ai-generated", VerdictLabel.AI_GENERATED),
    ("deepfake", VerdictLabel.AI_GENERATED),
]


def normalize_label(raw: str) -> VerdictLabel:
    """Map a raw verdict string to VerdictLabel. Falls back to UNVERIFIABLE."""
    lower = raw.lower().strip()
    for substring, label in LABEL_MAP:
        if substring in lower:
            return label
    return VerdictLabel.UNVERIFIABLE


def detect_language_from_html(soup: BeautifulSoup) -> str | None:
    """
    Extract ISO 639-1 code from the HTML <html lang="..."> attribute.
    Handles regional tags like 'hi-IN' → 'hi', 'en-US' → 'en'.
    Returns None if absent or unrecognised.
    """
    html_tag = soup.find("html")
    if not html_tag:
        return None
    lang_attr = html_tag.get("lang", "").strip().lower()
    if not lang_attr:
        return None
    # Strip regional subtag: "hi-in" → "hi"
    code = lang_attr.split("-")[0]
    # Accept only known 2-letter ISO codes
    valid_codes = {"hi", "en", "bn", "te", "ta", "mr", "ml", "gu", "pa", "ur", "or", "sat", "mni"}
    return code if code in valid_codes else None


def detect_language_from_url(url: str, config: dict) -> str:
    """Infer ISO 639-1 language code from URL path segments."""
    lang_map: dict[str, str] = config.get("language_url_map", {})
    for lang_code, path_segment in lang_map.items():
        if path_segment in url:
            return lang_code
    return config.get("default_language", "en")


def extract_claim_review_block(
    soup: BeautifulSoup, config: dict
) -> tuple[str, str]:
    """
    Extract (claim_text, coarse_label) from the ul.claim-review block.

    Returns ("", "") if the block is not found.
    """
    claim_marker = config["article_selectors"]["claim_marker"]
    label_marker = config["article_selectors"]["coarse_label_marker"]

    claim_text = ""
    coarse_label = ""

    claim_review = soup.find("ul", class_="claim-review")
    if not claim_review:
        return claim_text, coarse_label

    for li in claim_review.find_all("li"):
        strong = li.find("strong")
        span = li.find("span")
        if not strong or not span:
            continue
        strong_text = strong.get_text(strip=True)
        span_text = span.get_text(strip=True)
        if claim_marker.lower() in strong_text.lower():
            claim_text = span_text
        elif label_marker.lower() in strong_text.lower():
            coarse_label = span_text

    return claim_text, coarse_label


def extract_claim_text_fallback(soup: BeautifulSoup, config: dict) -> str:
    """Fallback: extract claim text from h1 if claim-review block is absent."""
    selectors = config["article_selectors"]["claim_text_fallback"].split(", ")
    for selector in selectors:
        tag = soup.select_one(selector)
        if tag:
            text = tag.get_text(separator=" ", strip=True)
            if text:
                return text
    return ""


def extract_source_url(soup: BeautifulSoup, config: dict, fact_check_url: str) -> str:
    """
    Extract the URL of the original viral claim from the claim-review block.
    Falls back to the fact_check_url itself.
    """
    selector = config["article_selectors"]["source_url"]
    tag = soup.select_one(selector)
    if tag:
        href = tag.get("href", "").strip()
        if href and href.startswith("http"):
            return href
    return fact_check_url


def parse_html_file(html_path: Path, config: dict) -> FactCheckClaim | None:
    """
    Parse a saved HTML file and return a FactCheckClaim.

    Returns None if required fields cannot be extracted.
    """
    html = html_path.read_text(encoding="utf-8")

    # Extract the article URL embedded by scraper
    source_url_match = re.match(r"<!-- SOURCE_URL: (.+?) -->", html)
    fact_check_url = source_url_match.group(1).strip() if source_url_match else ""

    soup = BeautifulSoup(html, "lxml")

    # Primary: extract from claim-review block
    claim_text, coarse_label = extract_claim_review_block(soup, config)

    # Fallback for claim_text
    if not claim_text:
        claim_text = extract_claim_text_fallback(soup, config)

    if not claim_text:
        print(f"[SKIP] No claim_text found in {html_path.name}", file=sys.stderr)
        return None

    if not coarse_label:
        coarse_label = "Unknown"

    normalized_label = normalize_label(coarse_label)
    source_url = extract_source_url(soup, config, fact_check_url)
    # Primary: html lang attribute; fallback: URL path detection
    claim_language = detect_language_from_html(soup) or detect_language_from_url(fact_check_url, config)
    claim_id = FactCheckClaim.make_claim_id(fact_check_url)

    try:
        record = FactCheckClaim(
            claim_id=claim_id,
            claim_text=claim_text,
            claim_language=claim_language,
            coarse_label=coarse_label,
            normalized_label=normalized_label,
            source_url=source_url,
            fact_check_url=fact_check_url,
            scraped_at=datetime.fromtimestamp(html_path.stat().st_mtime, tz=timezone.utc),
        )
        return record
    except Exception as e:
        print(f"[ERROR] Schema validation failed for {html_path.name}: {e}", file=sys.stderr)
        return None


def load_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def parse_directory(raw_dir: Path) -> list[FactCheckClaim]:
    """Parse all HTML files in raw_dir and return valid FactCheckClaim records."""
    config = load_config()
    records: list[FactCheckClaim] = []

    html_files = sorted(raw_dir.glob("*.html"))
    if not html_files:
        print(f"[WARN] No HTML files found in {raw_dir}", file=sys.stderr)
        return records

    for html_path in html_files:
        record = parse_html_file(html_path, config)
        if record:
            records.append(record)

    print(f"Parsed {len(records)}/{len(html_files)} records successfully", file=sys.stderr)
    return records
