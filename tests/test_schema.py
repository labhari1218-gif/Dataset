"""
Unit tests for src/schema/labels.py and src/schema/models.py (Milestone 1 pilot schema).
"""

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from src.schema.labels import VerdictLabel
from src.schema.models import FactCheckClaim


VALID_CLAIM = {
    "claim_id": "abc123def456789",
    "claim_text": "This is a test claim about a viral image.",
    "claim_language": "hi",
    "coarse_label": "FAKE",
    "normalized_label": VerdictLabel.FALSE,
    "source_url": "https://example.com/viral-post",
    "fact_check_url": "https://vishvasnews.com/hindi/fact-check/test-article",
    "scraped_at": datetime(2026, 2, 28, 12, 0, 0, tzinfo=timezone.utc),
}


class TestVerdictLabel:
    def test_all_nine_labels_exist(self):
        labels = {l.value for l in VerdictLabel}
        assert labels == {
            "FALSE", "MISLEADING", "ALTERED", "OUT_OF_CONTEXT",
            "PARTIALLY_TRUE", "TRUE", "UNVERIFIABLE", "AI_GENERATED", "SATIRE",
        }

    def test_label_is_string_enum(self):
        assert isinstance(VerdictLabel.FALSE, str)
        assert VerdictLabel.FALSE == "FALSE"

    def test_label_from_string(self):
        assert VerdictLabel("TRUE") == VerdictLabel.TRUE


class TestFactCheckClaim:
    def test_valid_claim_passes(self):
        claim = FactCheckClaim(**VALID_CLAIM)
        assert claim.claim_id == "abc123def456789"
        assert claim.normalized_label == VerdictLabel.FALSE
        assert claim.schema_version == "2.0"

    def test_missing_required_field_raises(self):
        data = {**VALID_CLAIM}
        del data["claim_text"]
        with pytest.raises(ValidationError):
            FactCheckClaim(**data)

    def test_invalid_language_code_raises(self):
        data = {**VALID_CLAIM, "claim_language": "hindi"}
        with pytest.raises(ValidationError):
            FactCheckClaim(**data)

    def test_empty_claim_text_raises(self):
        data = {**VALID_CLAIM, "claim_text": "   "}
        with pytest.raises(ValidationError):
            FactCheckClaim(**data)

    def test_invalid_normalized_label_raises(self):
        data = {**VALID_CLAIM, "normalized_label": "NOT_A_LABEL"}
        with pytest.raises(ValidationError):
            FactCheckClaim(**data)

    def test_language_code_lowercased(self):
        data = {**VALID_CLAIM, "claim_language": "HI"}
        claim = FactCheckClaim(**data)
        assert claim.claim_language == "hi"

    def test_claim_text_stripped(self):
        data = {**VALID_CLAIM, "claim_text": "  some claim  "}
        claim = FactCheckClaim(**data)
        assert claim.claim_text == "some claim"

    def test_schema_version_default(self):
        claim = FactCheckClaim(**VALID_CLAIM)
        assert claim.schema_version == "2.0"

    def test_model_validate_from_dict(self):
        claim = FactCheckClaim.model_validate(VALID_CLAIM)
        assert claim.claim_language == "hi"

    def test_make_claim_id_is_deterministic(self):
        url = "https://vishvasnews.com/test-article"
        id1 = FactCheckClaim.make_claim_id(url)
        id2 = FactCheckClaim.make_claim_id(url)
        assert id1 == id2
        assert len(id1) == 16

    def test_make_claim_id_differs_for_different_urls(self):
        id1 = FactCheckClaim.make_claim_id("https://example.com/a")
        id2 = FactCheckClaim.make_claim_id("https://example.com/b")
        assert id1 != id2
