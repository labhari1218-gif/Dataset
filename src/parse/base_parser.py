"""
Shared parser utilities (Milestone 4).

Extracted when two site parsers (Vishvas News + Fact Crescendo) existed
and needed a common label normalization layer.

Provides:
  - BASE_LABEL_MAP: ordered substring → VerdictLabel mapping
  - normalize_label(): shared verdict string → VerdictLabel
  - detect_language_from_html(): shared HTML lang-attribute extractor

Individual site parsers import from here instead of maintaining
their own copies.
"""

from bs4 import BeautifulSoup

from src.schema.labels import VerdictLabel

# Ordered substring → VerdictLabel mapping.
# Keys are lowercase substrings; first match wins.
# Covers Vishvas News + Fact Crescendo label strings (English + Hindi).
BASE_LABEL_MAP: list[tuple[str, VerdictLabel]] = [
    ("false", VerdictLabel.FALSE),
    ("fake", VerdictLabel.FALSE),
    ("झूठ", VerdictLabel.FALSE),
    ("फेक", VerdictLabel.FALSE),
    ("mislead", VerdictLabel.MISLEADING),
    ("भ्रामक", VerdictLabel.MISLEADING),
    ("mixture", VerdictLabel.PARTIALLY_TRUE),
    ("partly true", VerdictLabel.PARTIALLY_TRUE),
    ("partial", VerdictLabel.PARTIALLY_TRUE),
    ("आंशिक", VerdictLabel.PARTIALLY_TRUE),
    ("altered", VerdictLabel.ALTERED),
    ("edited", VerdictLabel.ALTERED),
    ("doctored", VerdictLabel.ALTERED),
    ("out of context", VerdictLabel.OUT_OF_CONTEXT),
    ("संदर्भ से", VerdictLabel.OUT_OF_CONTEXT),
    ("true", VerdictLabel.TRUE),
    ("सच", VerdictLabel.TRUE),
    ("verified", VerdictLabel.TRUE),
    ("satire", VerdictLabel.SATIRE),
    ("ai generated", VerdictLabel.AI_GENERATED),
    ("ai-generated", VerdictLabel.AI_GENERATED),
    ("deepfake", VerdictLabel.AI_GENERATED),
]

# ISO 639-1 codes recognised in html lang attributes
VALID_LANG_CODES = frozenset({
    "hi", "en", "bn", "te", "ta", "mr", "ml", "gu", "pa", "ur", "or", "sat", "mni",
})


def normalize_label(
    raw: str,
    label_map: list[tuple[str, VerdictLabel]] | None = None,
) -> VerdictLabel:
    """
    Map a raw verdict string to VerdictLabel.

    Uses BASE_LABEL_MAP by default; callers may pass a custom map.
    Falls back to UNVERIFIABLE if no match is found.
    """
    effective_map = label_map if label_map is not None else BASE_LABEL_MAP
    lower = raw.lower().strip()
    for substring, label in effective_map:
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
    code = lang_attr.split("-")[0]
    return code if code in VALID_LANG_CODES else None
