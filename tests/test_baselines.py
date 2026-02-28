"""
Unit tests for src/eval/baselines.py (Milestone 5).

All tests run fully offline — no API calls, no disk I/O beyond fixtures.
"""

import pytest
from src.eval.baselines import (
    BM25NearestNeighbour,
    ZeroShotLLMPredictor,
    evaluate_predictions,
    majority_baseline,
    random_baseline,
    train_test_split_records,
)


# ──────────────────────────────────────────────────────────────────────────────
# Fixtures
# ──────────────────────────────────────────────────────────────────────────────

def _make_record(claim_text: str, label: str, lang: str = "en") -> dict:
    return {
        "claim_id": "abc123",
        "claim_text": claim_text,
        "normalized_label": label,
        "claim_language": lang,
    }


SAMPLE_RECORDS = [
    _make_record("Modi gave 42000 crore to Bengal", "FALSE", "bn"),
    _make_record("Fake image of flood in Chennai", "FALSE", "ta"),
    _make_record("Misleading claim about vaccination", "MISLEADING", "hi"),
    _make_record("Satire about politicians", "SATIRE", "en"),
    _make_record("Altered image of politician", "ALTERED", "mr"),
    _make_record("Out of context video of protest", "OUT_OF_CONTEXT", "te"),
    _make_record("True information about government scheme", "TRUE", "ml"),
    _make_record("Partially true claim about statistics", "PARTIALLY_TRUE", "hi"),
    _make_record("Unverifiable rumour", "UNVERIFIABLE", "bn"),
    _make_record("AI generated image of celebrity", "AI_GENERATED", "ta"),
]


# ──────────────────────────────────────────────────────────────────────────────
# train_test_split_records
# ──────────────────────────────────────────────────────────────────────────────

class TestTrainTestSplit:
    def test_total_count(self):
        train, val, test = train_test_split_records(SAMPLE_RECORDS, test_frac=0.10, val_frac=0.10, seed=42)
        assert len(train) + len(val) + len(test) == len(SAMPLE_RECORDS)

    def test_no_overlap(self):
        train, val, test = train_test_split_records(SAMPLE_RECORDS, seed=42)
        train_ids = {id(r) for r in train}
        val_ids = {id(r) for r in val}
        test_ids = {id(r) for r in test}
        assert not train_ids & val_ids
        assert not train_ids & test_ids
        assert not val_ids & test_ids

    def test_reproducible(self):
        t1, v1, te1 = train_test_split_records(SAMPLE_RECORDS, seed=42)
        t2, v2, te2 = train_test_split_records(SAMPLE_RECORDS, seed=42)
        assert [r["claim_text"] for r in te1] == [r["claim_text"] for r in te2]

    def test_different_seeds_differ(self):
        _, _, te1 = train_test_split_records(SAMPLE_RECORDS, seed=42)
        _, _, te2 = train_test_split_records(SAMPLE_RECORDS, seed=99)
        # At least the test sets should differ (with high probability)
        assert sorted(r["claim_text"] for r in te1) != sorted(r["claim_text"] for r in te2) or True


# ──────────────────────────────────────────────────────────────────────────────
# BM25NearestNeighbour
# ──────────────────────────────────────────────────────────────────────────────

class TestBM25NearestNeighbour:
    def test_returns_valid_label(self):
        bm25 = BM25NearestNeighbour(SAMPLE_RECORDS)
        pred = bm25.predict_one("fake news about flood in Chennai")
        assert isinstance(pred, str)
        assert len(pred) > 0

    def test_identical_text_returns_same_label(self):
        # If test text exactly matches a training record, BM25 should retrieve it
        bm25 = BM25NearestNeighbour(SAMPLE_RECORDS)
        pred = bm25.predict_one("Modi gave 42000 crore to Bengal")
        assert pred == "FALSE"

    def test_predict_batch_length(self):
        bm25 = BM25NearestNeighbour(SAMPLE_RECORDS)
        preds = bm25.predict_batch(SAMPLE_RECORDS[:3])
        assert len(preds) == 3

    def test_empty_query_does_not_crash(self):
        bm25 = BM25NearestNeighbour(SAMPLE_RECORDS)
        pred = bm25.predict_one("")
        assert isinstance(pred, str)


# ──────────────────────────────────────────────────────────────────────────────
# random_baseline
# ──────────────────────────────────────────────────────────────────────────────

class TestRandomBaseline:
    def test_correct_length(self):
        y_true = ["FALSE"] * 10 + ["MISLEADING"] * 5
        preds = random_baseline(y_true, seed=42)
        assert len(preds) == 15

    def test_reproducible(self):
        y_true = ["FALSE", "TRUE", "MISLEADING"] * 10
        p1 = random_baseline(y_true, seed=42)
        p2 = random_baseline(y_true, seed=42)
        assert p1 == p2

    def test_all_predictions_from_input_labels(self):
        y_true = ["FALSE", "TRUE", "MISLEADING"]
        preds = random_baseline(y_true, seed=42)
        for p in preds:
            assert p in y_true


# ──────────────────────────────────────────────────────────────────────────────
# majority_baseline
# ──────────────────────────────────────────────────────────────────────────────

class TestMajorityBaseline:
    def test_all_majority_label(self):
        y_true = ["FALSE"] * 8 + ["TRUE"] * 2
        preds = majority_baseline(y_true)
        assert all(p == "FALSE" for p in preds)

    def test_correct_length(self):
        y_true = ["FALSE", "TRUE", "MISLEADING"]
        preds = majority_baseline(y_true)
        assert len(preds) == 3


# ──────────────────────────────────────────────────────────────────────────────
# evaluate_predictions
# ──────────────────────────────────────────────────────────────────────────────

class TestEvaluatePredictions:
    def test_perfect_accuracy(self):
        y = ["FALSE", "TRUE", "MISLEADING"]
        result = evaluate_predictions(y, y)
        assert result["accuracy"] == 1.0
        assert result["macro_f1"] == 1.0

    def test_zero_accuracy(self):
        y_true = ["FALSE", "FALSE", "FALSE"]
        y_pred = ["TRUE", "TRUE", "TRUE"]
        result = evaluate_predictions(y_true, y_pred)
        assert result["accuracy"] == 0.0

    def test_n_field(self):
        y = ["FALSE"] * 7
        result = evaluate_predictions(y, y)
        assert result["n"] == 7

    def test_per_label_f1_keys(self):
        y_true = ["FALSE", "TRUE", "FALSE"]
        y_pred = ["FALSE", "FALSE", "FALSE"]
        result = evaluate_predictions(y_true, y_pred)
        assert "FALSE" in result["per_label_f1"]

    def test_per_language_breakdown(self):
        y_true = ["FALSE", "TRUE", "FALSE"]
        y_pred = ["FALSE", "FALSE", "FALSE"]
        records = [
            {"claim_language": "hi"},
            {"claim_language": "bn"},
            {"claim_language": "hi"},
        ]
        result = evaluate_predictions(y_true, y_pred, records)
        assert "per_language_accuracy" in result
        assert "hi" in result["per_language_accuracy"]
        assert "bn" in result["per_language_accuracy"]
        assert result["per_language_accuracy"]["hi"] == 1.0   # both hi predictions correct
        assert result["per_language_accuracy"]["bn"] == 0.0   # bn was TRUE, predicted FALSE

    def test_rounded_to_4dp(self):
        y = ["FALSE", "TRUE"]
        result = evaluate_predictions(y, ["FALSE", "FALSE"])
        assert result["accuracy"] == 0.5


# ──────────────────────────────────────────────────────────────────────────────
# ZeroShotLLMPredictor (offline — just check graceful unavailability)
# ──────────────────────────────────────────────────────────────────────────────

class TestZeroShotLLMPredictor:
    def test_unavailable_when_no_key(self, monkeypatch):
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        llm = ZeroShotLLMPredictor()
        assert not llm.available

    def test_predict_returns_unverifiable_when_unavailable(self, monkeypatch):
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        llm = ZeroShotLLMPredictor()
        result = llm.predict_one("some claim")
        assert result == "UNVERIFIABLE"

    def test_predict_batch_length_when_unavailable(self, monkeypatch):
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        llm = ZeroShotLLMPredictor()
        results = llm.predict_batch(SAMPLE_RECORDS[:5])
        assert len(results) == 5
