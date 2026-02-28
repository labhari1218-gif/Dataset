"""
Unit tests for src/eval/metrics.py (Milestone 3).
Tests run fully offline using the existing data/processed/vishvas/ records.
"""

import json
import tempfile
from pathlib import Path

import pytest

from src.eval.metrics import compute_metrics, LABEL_SKEW_THRESHOLD


PROCESSED_DIR = Path("data/processed/vishvas")
VALID_RECORD = {
    "claim_id": "abc123def456789a",
    "claim_text": "Test claim text",
    "claim_language": "hi",
    "coarse_label": "False",
    "normalized_label": "FALSE",
    "source_url": "https://example.com/post",
    "fact_check_url": "https://vishvasnews.com/hindi/test/",
    "scraped_at": "2026-03-01T00:00:00+00:00",
    "schema_version": "2.0",
    "evidence_qa_pairs": [
        {
            "question": "What is the source?",
            "answer": "viral post",
            "source_url": "https://x.com/user/status/123",
            "link_text": "user",
            "evidence_type": "social_media",
        }
    ],
    "provenance": {
        "html_hash": "a" * 64,
        "parser_version": "vishvas_parser_v2",
        "scraped_at": "2026-03-01T00:00:00+00:00",
    },
}


def _write_record(directory: Path, record: dict, filename: str = "test.jsonl") -> Path:
    path = directory / filename
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    return path


class TestComputeMetricsBasic:
    def test_empty_directory_returns_zero(self, tmp_path):
        result = compute_metrics(tmp_path)
        assert result["total"] == 0

    def test_single_record_metrics(self, tmp_path):
        _write_record(tmp_path, VALID_RECORD)
        result = compute_metrics(tmp_path)
        assert result["total"] == 1
        assert result["label_distribution"]["FALSE"] == 1
        assert result["language_distribution"]["hi"] == 1
        assert result["evidence_coverage_pct"] == 100.0
        assert result["avg_evidence_per_record"] == 1.0
        assert result["provenance_coverage_pct"] == 100.0

    def test_schema_version_counted(self, tmp_path):
        _write_record(tmp_path, VALID_RECORD)
        result = compute_metrics(tmp_path)
        assert result["schema_versions"]["2.0"] == 1

    def test_label_pct_computed(self, tmp_path):
        for i in range(3):
            rec = {**VALID_RECORD, "claim_id": f"abc123def45678{i:02d}", "normalized_label": "FALSE"}
            _write_record(tmp_path, rec, f"false_{i}.jsonl")
        rec2 = {**VALID_RECORD, "claim_id": "abc123def4567890", "normalized_label": "MISLEADING"}
        _write_record(tmp_path, rec2, "mislead.jsonl")
        result = compute_metrics(tmp_path)
        assert result["label_distribution"]["FALSE"] == 3
        assert result["label_distribution"]["MISLEADING"] == 1
        assert result["label_most_common_pct"] == 75.0

    def test_evidence_type_breakdown(self, tmp_path):
        _write_record(tmp_path, VALID_RECORD)
        result = compute_metrics(tmp_path)
        assert result["evidence_type_breakdown"]["social_media"] == 1


class TestComputeMetricsGate3:
    def _make_records(self, tmp_path, lang_counts: dict[str, int]) -> None:
        idx = 0
        for lang, count in lang_counts.items():
            for i in range(count):
                rec = {
                    **VALID_RECORD,
                    "claim_id": f"{'a' * 14}{idx:02d}",
                    "claim_language": lang,
                }
                _write_record(tmp_path, rec, f"r_{idx}.jsonl")
                idx += 1

    def test_gate3_fails_below_500(self, tmp_path):
        self._make_records(tmp_path, {"hi": 10, "bn": 10, "te": 10})
        result = compute_metrics(tmp_path)
        assert result["gate3_checks"]["total_gte_500"] is False
        assert result["gate3_pass"] is False

    def test_gate3_fails_missing_language(self, tmp_path):
        # 500+ records but no bn
        self._make_records(tmp_path, {"hi": 250, "te": 250})
        result = compute_metrics(tmp_path)
        assert result["gate3_checks"]["bn_gte_100"] is False
        assert result["gate3_pass"] is False

    def test_gate3_label_skew_threshold(self, tmp_path):
        # All FALSE → skew warning
        self._make_records(tmp_path, {"hi": 100, "bn": 100, "te": 100})
        result = compute_metrics(tmp_path)
        # All records are FALSE → 100% > 60% threshold
        assert result["gate3_checks"]["no_label_dominates"] is False

    def test_label_skew_threshold_constant(self):
        assert LABEL_SKEW_THRESHOLD == 0.60

    def test_no_gate3_exit_on_small_dataset(self, tmp_path):
        """gate3_pass=False should not cause crash for small datasets."""
        self._make_records(tmp_path, {"hi": 5})
        result = compute_metrics(tmp_path)
        assert "gate3_pass" in result


@pytest.mark.skipif(
    not PROCESSED_DIR.exists() or not any(PROCESSED_DIR.glob("*.jsonl")),
    reason="data/processed/vishvas not available",
)
class TestComputeMetricsOnRealData:
    def test_real_data_has_records(self):
        result = compute_metrics(PROCESSED_DIR)
        assert result["total"] > 0

    def test_real_data_has_languages(self):
        result = compute_metrics(PROCESSED_DIR)
        assert len(result["language_distribution"]) > 0

    def test_real_data_schema_version_2(self):
        result = compute_metrics(PROCESSED_DIR)
        assert result["schema_versions"].get("2.0", 0) > 0

    def test_real_data_evidence_coverage_high(self):
        result = compute_metrics(PROCESSED_DIR)
        # Our corpus should have very high evidence coverage
        assert result["evidence_coverage_pct"] >= 80.0

    def test_real_data_no_validation_errors(self):
        result = compute_metrics(PROCESSED_DIR)
        assert result["validation_errors"] == []
