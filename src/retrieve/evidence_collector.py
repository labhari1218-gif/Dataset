"""
Evidence collector for Vishvas News articles (Milestone 2).

Extracts QAPair evidence items and Provenance from saved raw HTML files.
Does not make network requests — works entirely from saved HTML.

Evidence strategy:
  1. Parse div.lhs-area for all anchor links
  2. Filter out site navigation and known non-evidence URLs
  3. Classify each link by evidence type (original_claim, archive, etc.)
  4. Build QAPair objects using question templates
  5. Sort by priority; keep top N per article
  6. Compute SHA256 of raw HTML for Provenance
"""

import hashlib
import sys
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from src.schema.models import Provenance, QAPair

CONFIG_PATH = Path(__file__).parents[2] / "configs" / "evidence_config.yaml"


def load_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def classify_evidence_type(url: str, rules: list[dict]) -> str:
    """Classify a URL into an evidence type using ordered rule matching."""
    for rule in rules:
        if rule["match"] in url:
            return rule["type"]
    return "reference"


def should_skip_url(url: str, skip_substrings: list[str]) -> bool:
    """Return True if this URL should be excluded from evidence."""
    return any(s in url for s in skip_substrings)


def extract_evidence_links(
    soup: BeautifulSoup,
    config: dict,
) -> list[dict]:
    """
    Extract candidate evidence links from the article body.

    Returns a list of dicts: {url, link_text, evidence_type}
    """
    body_selector: str = config["body_selector"]
    skip_substrings: list[str] = config["skip_url_substrings"]
    type_rules: list[dict] = config["evidence_type_rules"]
    min_text_len: int = config["min_link_text_length"]

    body = soup.select_one(body_selector)
    if not body:
        return []

    seen_urls: set[str] = set()
    links: list[dict] = []

    for a in body.find_all("a", href=True):
        url = a["href"].strip()
        text = a.get_text(strip=True)

        if not url.startswith("http"):
            continue
        if url in seen_urls:
            continue
        if should_skip_url(url, skip_substrings):
            continue
        if len(text) < min_text_len and not url:
            continue

        seen_urls.add(url)
        evidence_type = classify_evidence_type(url, type_rules)
        if evidence_type == "other":
            continue  # Skip WhatsApp contacts etc.

        links.append({
            "url": url,
            "link_text": text,
            "evidence_type": evidence_type,
        })

    return links


def build_qa_pairs(
    evidence_links: list[dict],
    config: dict,
) -> list[QAPair]:
    """
    Convert evidence links into QAPair objects.

    Sorted by priority; limited to max_evidence_per_article.
    """
    priority_map: dict[str, int] = config["evidence_priority"]
    question_templates: dict[str, str] = config["question_templates"]
    max_pairs: int = config["max_evidence_per_article"]

    # Sort by descending priority
    sorted_links = sorted(
        evidence_links,
        key=lambda x: priority_map.get(x["evidence_type"], 0),
        reverse=True,
    )

    pairs: list[QAPair] = []
    for link in sorted_links[:max_pairs]:
        etype = link["evidence_type"]
        question = question_templates.get(etype, "What source was linked in this fact-check?")
        answer = link["link_text"] if link["link_text"] else link["url"]

        pairs.append(
            QAPair(
                question=question,
                answer=answer,
                source_url=link["url"],
                link_text=link["link_text"],
                evidence_type=etype,
            )
        )

    return pairs


def compute_html_hash(html_path: Path) -> str:
    """Compute SHA256 hex digest of the raw HTML file."""
    content = html_path.read_bytes()
    return hashlib.sha256(content).hexdigest()


def collect_evidence(
    html_path: Path,
    parser_version: str,
    scraped_at,
) -> tuple[list[QAPair], Provenance]:
    """
    Extract evidence and provenance from a saved HTML file.

    Returns (qa_pairs, provenance).
    qa_pairs may be empty if no evidence links are found.
    """
    config = load_config()
    html = html_path.read_text(encoding="utf-8")
    soup = BeautifulSoup(html, "lxml")

    evidence_links = extract_evidence_links(soup, config)
    qa_pairs = build_qa_pairs(evidence_links, config)

    provenance = Provenance(
        html_hash=compute_html_hash(html_path),
        parser_version=parser_version,
        scraped_at=scraped_at,
    )

    if not qa_pairs:
        print(f"[WARN] No evidence links found in {html_path.name}", file=sys.stderr)

    return qa_pairs, provenance
