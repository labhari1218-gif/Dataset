"""
Unit tests for src/parse/vishvas_parser.py (Milestone 1 pilot parser).

Tests use the saved fixture at tests/fixtures/vishvas_sample.html.
All tests run fully offline — no network calls.
"""

from pathlib import Path

import pytest

from src.parse.vishvas_parser import (
    detect_language_from_html,
    detect_language_from_url,
    load_config,
    normalize_label,
    parse_html_file,
)
from src.schema.labels import VerdictLabel
from src.schema.models import FactCheckClaim

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "vishvas_sample.html"


class TestNormalizeLabel:
    def test_fake_maps_to_false(self):
        assert normalize_label("FAKE") == VerdictLabel.FALSE

    def test_false_maps_to_false(self):
        assert normalize_label("False News") == VerdictLabel.FALSE

    def test_hindi_jhooth_maps_to_false(self):
        assert normalize_label("झूठ") == VerdictLabel.FALSE

    def test_misleading_maps_to_misleading(self):
        assert normalize_label("Misleading Content") == VerdictLabel.MISLEADING

    def test_true_maps_to_true(self):
        assert normalize_label("TRUE") == VerdictLabel.TRUE

    def test_partial_maps_to_partially_true(self):
        assert normalize_label("Partially True") == VerdictLabel.PARTIALLY_TRUE

    def test_unknown_falls_back_to_unverifiable(self):
        assert normalize_label("some unknown verdict xyz") == VerdictLabel.UNVERIFIABLE

    def test_empty_string_falls_back_to_unverifiable(self):
        assert normalize_label("") == VerdictLabel.UNVERIFIABLE


class TestDetectLanguageFromUrl:
    def setup_method(self):
        self.config = load_config()

    def test_hindi_url_detected(self):
        url = "https://www.vishvasnews.com/hindi/fact-check/article/"
        assert detect_language_from_url(url, self.config) == "hi"

    def test_bengali_url_detected(self):
        url = "https://www.vishvasnews.com/bangla/fact-check/article/"
        assert detect_language_from_url(url, self.config) == "bn"

    def test_telugu_url_detected(self):
        url = "https://www.vishvasnews.com/telugu/fact-check/article/"
        assert detect_language_from_url(url, self.config) == "te"

    def test_unknown_url_defaults_to_config_default(self):
        url = "https://www.vishvasnews.com/unknown/article/"
        result = detect_language_from_url(url, self.config)
        assert result == self.config.get("default_language", "en")


class TestDetectLanguageFromHtml:
    def test_hi_in_tag(self):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup('<html lang="hi-IN"><body></body></html>', "lxml")
        assert detect_language_from_html(soup) == "hi"

    def test_en_us_tag(self):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup('<html lang="en-US"><body></body></html>', "lxml")
        assert detect_language_from_html(soup) == "en"

    def test_te_in_tag(self):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup('<html lang="te-IN"><body></body></html>', "lxml")
        assert detect_language_from_html(soup) == "te"

    def test_no_lang_returns_none(self):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup('<html><body></body></html>', "lxml")
        assert detect_language_from_html(soup) is None

    def test_unknown_lang_returns_none(self):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup('<html lang="xx-YY"><body></body></html>', "lxml")
        assert detect_language_from_html(soup) is None


class TestParseHtmlFile:
    def setup_method(self):
        self.config = load_config()

    def test_fixture_exists(self):
        assert FIXTURE_PATH.exists(), f"Fixture not found: {FIXTURE_PATH}"

    def test_parse_returns_fact_check_claim(self):
        result = parse_html_file(FIXTURE_PATH, self.config)
        assert result is not None
        assert isinstance(result, FactCheckClaim)

    def test_claim_text_extracted(self):
        result = parse_html_file(FIXTURE_PATH, self.config)
        assert result is not None
        assert len(result.claim_text) > 10

    def test_normalized_label_extracted(self):
        result = parse_html_file(FIXTURE_PATH, self.config)
        assert result is not None
        assert result.normalized_label == VerdictLabel.FALSE

    def test_fact_check_url_extracted(self):
        result = parse_html_file(FIXTURE_PATH, self.config)
        assert result is not None
        assert "vishvasnews.com" in result.fact_check_url

    def test_claim_language_detected(self):
        # Fixture has lang="hi-IN" → html-lang detection returns "hi"
        result = parse_html_file(FIXTURE_PATH, self.config)
        assert result is not None
        assert result.claim_language == "hi"

    def test_claim_id_is_16_chars(self):
        result = parse_html_file(FIXTURE_PATH, self.config)
        assert result is not None
        assert len(result.claim_id) == 16

    def test_schema_version_is_2_0(self):
        result = parse_html_file(FIXTURE_PATH, self.config)
        assert result is not None
        assert result.schema_version == "2.0"

    def test_record_passes_model_validate(self):
        result = parse_html_file(FIXTURE_PATH, self.config)
        assert result is not None
        # Round-trip through model_validate
        validated = FactCheckClaim.model_validate(result.model_dump())
        assert validated.claim_id == result.claim_id
