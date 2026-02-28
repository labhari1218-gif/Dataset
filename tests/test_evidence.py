"""
Unit tests for Milestone 2: evidence collector and schema extensions.

Tests run fully offline using saved HTML fixtures.
"""

from datetime import datetime, timezone
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from src.retrieve.evidence_collector import (
    build_qa_pairs,
    classify_evidence_type,
    collect_evidence,
    extract_evidence_links,
    load_config,
    should_skip_url,
)
from src.schema.models import FactCheckClaim, Provenance, QAPair

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "vishvas_sample.html"
HINDI_FIXTURE = sorted(Path("data/raw/vishvas").glob("*.html"))[0] if Path("data/raw/vishvas").exists() else None


class TestQAPairSchema:
    def test_valid_qa_pair(self):
        qa = QAPair(
            question="What is the source?",
            answer="A viral Facebook post",
            source_url="https://facebook.com/reel/123",
        )
        assert qa.evidence_type == "reference"  # default
        assert qa.link_text == ""

    def test_qa_pair_requires_source_url(self):
        with pytest.raises(Exception):
            QAPair(question="Q", answer="A", source_url="")

    def test_qa_pair_with_all_fields(self):
        qa = QAPair(
            question="What is the original source?",
            answer="viral post",
            source_url="https://x.com/user/status/123",
            link_text="यूजर",
            evidence_type="social_media",
        )
        assert qa.evidence_type == "social_media"
        assert qa.link_text == "यूजर"


class TestProvenanceSchema:
    def test_valid_provenance(self):
        prov = Provenance(
            html_hash="a" * 64,
            parser_version="vishvas_parser_v2",
            scraped_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
        )
        assert prov.html_hash == "a" * 64

    def test_provenance_requires_all_fields(self):
        with pytest.raises(Exception):
            Provenance(html_hash="abc")  # missing parser_version + scraped_at


class TestFactCheckClaimM2Extensions:
    VALID_BASE = {
        "claim_id": "abc123def456789a",
        "claim_text": "Test claim text",
        "claim_language": "hi",
        "coarse_label": "झूठ",
        "normalized_label": "FALSE",
        "source_url": "https://example.com/post",
        "fact_check_url": "https://vishvasnews.com/hindi/test/",
        "scraped_at": datetime(2026, 3, 1, tzinfo=timezone.utc),
    }

    def test_m2_fields_optional(self):
        """M1 records without evidence/provenance must still validate."""
        claim = FactCheckClaim.model_validate(self.VALID_BASE)
        assert claim.evidence_qa_pairs == []
        assert claim.provenance is None
        assert claim.schema_version == "2.0"

    def test_m2_with_evidence(self):
        qa = QAPair(
            question="What is the source?",
            answer="A viral post",
            source_url="https://x.com/user/status/123",
            evidence_type="social_media",
        )
        prov = Provenance(
            html_hash="b" * 64,
            parser_version="vishvas_parser_v2",
            scraped_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
        )
        data = {**self.VALID_BASE, "evidence_qa_pairs": [qa], "provenance": prov}
        claim = FactCheckClaim.model_validate(data)
        assert len(claim.evidence_qa_pairs) == 1
        assert claim.provenance is not None

    def test_schema_version_is_2_0(self):
        claim = FactCheckClaim.model_validate(self.VALID_BASE)
        assert claim.schema_version == "2.0"


class TestClassifyEvidenceType:
    def setup_method(self):
        self.config = load_config()
        self.rules = self.config["evidence_type_rules"]

    def test_perma_cc_is_archive(self):
        assert classify_evidence_type("https://perma.cc/8FTM-MVB5", self.rules) == "archive"

    def test_facebook_reel_is_original_claim(self):
        assert classify_evidence_type("https://www.facebook.com/reel/123", self.rules) == "original_claim"

    def test_twitter_is_social_media(self):
        assert classify_evidence_type("https://twitter.com/user/status/123", self.rules) == "social_media"

    def test_youtube_watch_is_original_claim(self):
        assert classify_evidence_type("https://youtube.com/watch?v=abc", self.rules) == "original_claim"

    def test_unknown_url_is_reference(self):
        assert classify_evidence_type("https://timesofindia.indiatimes.com/article", self.rules) == "reference"


class TestShouldSkipUrl:
    def setup_method(self):
        self.config = load_config()
        self.skip_list = self.config["skip_url_substrings"]

    def test_vishvasnews_skipped(self):
        assert should_skip_url("https://www.vishvasnews.com/hindi/article/", self.skip_list)

    def test_news_google_publications_skipped(self):
        assert should_skip_url("https://news.google.com/publications/CAAq", self.skip_list)

    def test_facebook_post_not_skipped(self):
        assert not should_skip_url("https://www.facebook.com/reel/123456", self.skip_list)

    def test_perma_cc_not_skipped(self):
        assert not should_skip_url("https://perma.cc/8FTM-MVB5", self.skip_list)


class TestCollectEvidence:
    def test_fixture_provenance_generated(self):
        if not FIXTURE_PATH.exists():
            pytest.skip("Fixture not available")
        scraped_at = datetime(2026, 3, 1, tzinfo=timezone.utc)
        qa_pairs, prov = collect_evidence(FIXTURE_PATH, "vishvas_parser_v2", scraped_at)
        assert len(prov.html_hash) == 64  # SHA256 hex
        assert prov.parser_version == "vishvas_parser_v2"
        assert prov.scraped_at == scraped_at

    def test_qa_pairs_are_list(self):
        if not FIXTURE_PATH.exists():
            pytest.skip("Fixture not available")
        scraped_at = datetime(2026, 3, 1, tzinfo=timezone.utc)
        qa_pairs, _ = collect_evidence(FIXTURE_PATH, "vishvas_parser_v2", scraped_at)
        assert isinstance(qa_pairs, list)

    @pytest.mark.skipif(HINDI_FIXTURE is None, reason="data/raw/vishvas not available")
    def test_real_article_has_evidence(self):
        """At least one real saved article should have extractable evidence links."""
        scraped_at = datetime(2026, 3, 1, tzinfo=timezone.utc)
        found_evidence = False
        for html_path in sorted(Path("data/raw/vishvas").glob("*.html"))[:5]:
            qa_pairs, _ = collect_evidence(html_path, "vishvas_parser_v2", scraped_at)
            if qa_pairs:
                found_evidence = True
                # Validate each QAPair
                for qa in qa_pairs:
                    assert qa.source_url.startswith("http")
                    assert qa.question
                    assert qa.answer
                break
        assert found_evidence, "Expected at least one article with evidence links"
