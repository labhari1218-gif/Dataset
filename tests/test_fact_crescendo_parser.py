"""
Unit tests for src/parse/fact_crescendo_parser.py and src/parse/base_parser.py
(Milestone 4).

Tests run fully offline using tests/fixtures/fc_sample_bn.html.
"""

import json
from pathlib import Path

import pytest

from src.parse.base_parser import normalize_label, detect_language_from_html, BASE_LABEL_MAP
from src.parse.fact_crescendo_parser import (
    load_config,
    parse_html_file,
    _parse_meta_comment,
    _extract_from_container,
    _extract_fallback,
)
from src.schema.labels import VerdictLabel
from src.schema.models import FactCheckClaim

from bs4 import BeautifulSoup

FIXTURE = Path("tests/fixtures/fc_sample_bn.html")
CONFIG = load_config()


# ---------------------------------------------------------------------------
# Base parser: normalize_label
# ---------------------------------------------------------------------------

class TestNormalizeLabel:
    def test_false(self):
        assert normalize_label("False") == VerdictLabel.FALSE

    def test_fake(self):
        assert normalize_label("Fake News") == VerdictLabel.FALSE

    def test_misleading(self):
        assert normalize_label("Misleading") == VerdictLabel.MISLEADING

    def test_mixture_maps_to_partially_true(self):
        assert normalize_label("Mixture") == VerdictLabel.PARTIALLY_TRUE

    def test_partly_true(self):
        assert normalize_label("Partly True") == VerdictLabel.PARTIALLY_TRUE

    def test_true(self):
        assert normalize_label("True") == VerdictLabel.TRUE

    def test_altered(self):
        assert normalize_label("Altered Image") == VerdictLabel.ALTERED

    def test_out_of_context(self):
        assert normalize_label("Out of Context") == VerdictLabel.OUT_OF_CONTEXT

    def test_satire(self):
        assert normalize_label("Satire") == VerdictLabel.SATIRE

    def test_ai_generated(self):
        assert normalize_label("AI Generated") == VerdictLabel.AI_GENERATED

    def test_unknown_falls_back_to_unverifiable(self):
        assert normalize_label("Unrecognised verdict xyz") == VerdictLabel.UNVERIFIABLE

    def test_empty_string_falls_back(self):
        assert normalize_label("") == VerdictLabel.UNVERIFIABLE

    def test_case_insensitive(self):
        assert normalize_label("FALSE") == VerdictLabel.FALSE
        assert normalize_label("mixture") == VerdictLabel.PARTIALLY_TRUE


# ---------------------------------------------------------------------------
# Base parser: detect_language_from_html
# ---------------------------------------------------------------------------

class TestDetectLanguageFromHtml:
    def _soup(self, lang_attr: str) -> BeautifulSoup:
        return BeautifulSoup(f'<html lang="{lang_attr}"><body></body></html>', "lxml")

    def test_bn_lang(self):
        assert detect_language_from_html(self._soup("bn")) == "bn"

    def test_regional_tag_stripped(self):
        assert detect_language_from_html(self._soup("hi-IN")) == "hi"

    def test_unknown_code_returns_none(self):
        assert detect_language_from_html(self._soup("zz")) is None

    def test_missing_lang_returns_none(self):
        soup = BeautifulSoup("<html><body></body></html>", "lxml")
        assert detect_language_from_html(soup) is None


# ---------------------------------------------------------------------------
# FC_META comment parsing
# ---------------------------------------------------------------------------

class TestParseMetaComment:
    def test_valid_comment(self):
        html = "<!-- FC_META: url=https://example.com/article/ lang=bn -->\n<html></html>"
        url, lang = _parse_meta_comment(html)
        assert url == "https://example.com/article/"
        assert lang == "bn"

    def test_missing_comment(self):
        url, lang = _parse_meta_comment("<html></html>")
        assert url == ""
        assert lang == ""


# ---------------------------------------------------------------------------
# Container extraction
# ---------------------------------------------------------------------------

class TestExtractFromContainer:
    def _soup_with_container(self, title: str, result: str) -> BeautifulSoup:
        html = f"""
        <html><body>
        <div class="container">
          <p><span>Title:</span> {title}</p>
          <p><strong>Result:</strong> {result}</p>
        </div>
        </body></html>
        """
        return BeautifulSoup(html, "lxml")

    def test_extracts_claim_and_label(self):
        soup = self._soup_with_container("Test claim text", "False")
        claim, label = _extract_from_container(soup, CONFIG)
        assert claim == "Test claim text"
        assert label == "False"

    def test_missing_container_returns_empty(self):
        soup = BeautifulSoup("<html><body><h1>Article</h1></body></html>", "lxml")
        claim, label = _extract_from_container(soup, CONFIG)
        assert claim == ""
        assert label == ""

    def test_mixture_label(self):
        soup = self._soup_with_container("A claim", "Mixture")
        _, label = _extract_from_container(soup, CONFIG)
        assert label == "Mixture"


# ---------------------------------------------------------------------------
# Full parse on real fixture
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not FIXTURE.exists(), reason="fc_sample_bn.html fixture not available")
class TestParseFixture:
    def test_returns_fact_check_claim(self):
        record = parse_html_file(FIXTURE, CONFIG)
        assert record is not None
        assert isinstance(record, FactCheckClaim)

    def test_claim_language_is_bn(self):
        record = parse_html_file(FIXTURE, CONFIG)
        assert record.claim_language == "bn"

    def test_coarse_label_is_false(self):
        record = parse_html_file(FIXTURE, CONFIG)
        assert record.coarse_label == "False"

    def test_normalized_label_is_false(self):
        record = parse_html_file(FIXTURE, CONFIG)
        assert record.normalized_label == VerdictLabel.FALSE

    def test_claim_text_nonempty(self):
        record = parse_html_file(FIXTURE, CONFIG)
        assert len(record.claim_text) > 10

    def test_fact_check_url_populated(self):
        record = parse_html_file(FIXTURE, CONFIG)
        assert record.fact_check_url.startswith("https://bangla.factcrescendo.com/")

    def test_source_url_is_social_media(self):
        record = parse_html_file(FIXTURE, CONFIG)
        # Should pick up a Facebook/Twitter link from entry-content
        assert "http" in record.source_url

    def test_scraped_at_from_published_date(self):
        record = parse_html_file(FIXTURE, CONFIG)
        # Published 2020-07-14 per article:published_time
        assert record.scraped_at.year == 2020

    def test_schema_validates(self):
        record = parse_html_file(FIXTURE, CONFIG)
        # Re-validate to confirm schema compliance
        FactCheckClaim.model_validate(record.model_dump())

    def test_claim_id_is_16_hex_chars(self):
        record = parse_html_file(FIXTURE, CONFIG)
        assert len(record.claim_id) == 16
        assert all(c in "0123456789abcdef" for c in record.claim_id)


# ---------------------------------------------------------------------------
# Deduplicator
# ---------------------------------------------------------------------------

class TestDeduplicator:
    def test_no_duplicates_in_empty(self):
        from src.common.deduplicator import Deduplicator
        d = Deduplicator()
        rec = {"claim_text": "test", "fact_check_url": "https://example.com/1", "claim_id": "abc"}
        assert not d.is_duplicate(rec)
        d.add(rec)

    def test_detects_duplicate(self):
        from src.common.deduplicator import Deduplicator
        d = Deduplicator()
        rec = {"claim_text": "test claim", "fact_check_url": "https://example.com/1", "claim_id": "abc"}
        d.add(rec)
        assert d.is_duplicate(rec)

    def test_different_records_not_duplicate(self):
        from src.common.deduplicator import Deduplicator
        d = Deduplicator()
        r1 = {"claim_text": "claim A", "fact_check_url": "https://example.com/1", "claim_id": "aaa"}
        r2 = {"claim_text": "claim B", "fact_check_url": "https://example.com/2", "claim_id": "bbb"}
        d.add(r1)
        assert not d.is_duplicate(r2)

    def test_case_insensitive_detection(self):
        from src.common.deduplicator import Deduplicator
        d = Deduplicator()
        r1 = {"claim_text": "Test Claim", "fact_check_url": "https://example.com/1", "claim_id": "a"}
        r2 = {"claim_text": "test claim", "fact_check_url": "https://example.com/1", "claim_id": "b"}
        d.add(r1)
        assert d.is_duplicate(r2)

    def test_check_directory_no_duplicates(self, tmp_path):
        from src.common.deduplicator import Deduplicator
        import json
        records = [
            {"claim_text": f"claim {i}", "fact_check_url": f"https://example.com/{i}", "claim_id": f"id{i}"}
            for i in range(3)
        ]
        for i, r in enumerate(records):
            (tmp_path / f"r{i}.jsonl").write_text(json.dumps(r), encoding="utf-8")
        d = Deduplicator()
        result = d.check_directory(tmp_path)
        assert result["duplicate_count"] == 0
        assert result["total"] == 3
