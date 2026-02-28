"""
Baseline evaluation for Milestone 5.

Two baselines:
  1. BM25NearestNeighbour — retrieves the most similar training record by claim_text
     using BM25, then assigns that record's label (retrieval-based verdict prediction).
  2. ZeroShotLLMPredictor — sends claim_text to Claude and asks for a verdict label.
     Requires ANTHROPIC_API_KEY in environment. Gracefully skipped if absent.

Helper functions:
  - evaluate_predictions(y_true, y_pred) → accuracy, macro F1, per-label F1, per-lang
  - random_baseline(y_true)             → random label predictions (reproducible)
  - majority_baseline(y_true)           → always predicts most-frequent label
  - train_test_split_records(records)   → stratified 80/10/10 split (seed=42)
"""

import json
import os
import random
from collections import Counter
from pathlib import Path

from rank_bm25 import BM25Okapi
from sklearn.metrics import accuracy_score, f1_score, classification_report

from src.schema.labels import VerdictLabel

# ──────────────────────────────────────────────────────────────────────────────
# Data helpers
# ──────────────────────────────────────────────────────────────────────────────

def load_all_records(processed_dirs: list[Path]) -> list[dict]:
    """Load all JSONL records from a list of processed directories."""
    records = []
    for d in processed_dirs:
        for f in sorted(d.glob("*.jsonl")):
            try:
                rec = json.loads(f.read_text(encoding="utf-8").strip())
                records.append(rec)
            except Exception:
                pass
    return records


def train_test_split_records(
    records: list[dict],
    test_frac: float = 0.10,
    val_frac: float = 0.10,
    seed: int = 42,
) -> tuple[list[dict], list[dict], list[dict]]:
    """
    Stratified split by normalized_label.
    Returns (train, val, test).
    test_frac and val_frac are fractions of total; remainder is train.
    """
    rng = random.Random(seed)
    by_label: dict[str, list[dict]] = {}
    for rec in records:
        label = rec.get("normalized_label", "UNVERIFIABLE")
        by_label.setdefault(label, []).append(rec)

    train, val, test = [], [], []
    for label_recs in by_label.values():
        shuffled = list(label_recs)
        rng.shuffle(shuffled)
        n = len(shuffled)
        n_test = max(1, round(n * test_frac))
        n_val = max(1, round(n * val_frac))
        test.extend(shuffled[:n_test])
        val.extend(shuffled[n_test : n_test + n_val])
        train.extend(shuffled[n_test + n_val :])

    rng.shuffle(train)
    rng.shuffle(val)
    rng.shuffle(test)
    return train, val, test


def _tokenize(text: str) -> list[str]:
    """Simple whitespace tokenizer (works for all scripts)."""
    return text.lower().split()


# ──────────────────────────────────────────────────────────────────────────────
# BM25 nearest-neighbour baseline
# ──────────────────────────────────────────────────────────────────────────────

class BM25NearestNeighbour:
    """
    For each test claim, retrieves the most BM25-similar training claim and
    assigns that record's normalized_label as the predicted label.
    """

    def __init__(self, train_records: list[dict]) -> None:
        self._labels = [r["normalized_label"] for r in train_records]
        corpus = [_tokenize(r.get("claim_text", "")) for r in train_records]
        self._bm25 = BM25Okapi(corpus)

    def predict_one(self, claim_text: str) -> str:
        tokens = _tokenize(claim_text)
        scores = self._bm25.get_scores(tokens)
        best_idx = int(scores.argmax())
        return self._labels[best_idx]

    def predict_batch(self, records: list[dict]) -> list[str]:
        return [self.predict_one(r.get("claim_text", "")) for r in records]


# ──────────────────────────────────────────────────────────────────────────────
# Zero-shot LLM baseline (Claude via Anthropic SDK)
# ──────────────────────────────────────────────────────────────────────────────

_VALID_LABELS = [v.value for v in VerdictLabel]
_LABEL_LIST_STR = ", ".join(_VALID_LABELS)

_SYSTEM_PROMPT = (
    "You are a multilingual fact-checking assistant. "
    "Given a claim text, output exactly one verdict label from this list:\n"
    f"{_LABEL_LIST_STR}\n\n"
    "Respond with only the label name, nothing else."
)


class ZeroShotLLMPredictor:
    """
    Zero-shot verdict prediction using Claude via Anthropic SDK.
    Requires ANTHROPIC_API_KEY environment variable.
    Skipped gracefully if the key is absent or the package is not installed.
    """

    def __init__(self, model: str = "claude-haiku-4-5-20251001") -> None:
        self.model = model
        self._client = None
        self._available = False
        try:
            import anthropic  # noqa: PLC0415
            api_key = os.environ.get("ANTHROPIC_API_KEY", "")
            if not api_key:
                return
            self._client = anthropic.Anthropic(api_key=api_key)
            self._available = True
        except ImportError:
            pass

    @property
    def available(self) -> bool:
        return self._available

    def predict_one(self, claim_text: str) -> str:
        if not self._available:
            return "UNVERIFIABLE"
        msg = self._client.messages.create(
            model=self.model,
            max_tokens=16,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": claim_text[:1000]}],
        )
        raw = msg.content[0].text.strip().upper()
        # Normalise to exact label name
        for label in _VALID_LABELS:
            if label.upper() in raw:
                return label
        return "UNVERIFIABLE"

    def predict_batch(self, records: list[dict]) -> list[str]:
        results = []
        for rec in records:
            results.append(self.predict_one(rec.get("claim_text", "")))
        return results


# ──────────────────────────────────────────────────────────────────────────────
# Simple baselines
# ──────────────────────────────────────────────────────────────────────────────

def random_baseline(y_true: list[str], seed: int = 42) -> list[str]:
    """Random predictions drawn from the label distribution of y_true."""
    rng = random.Random(seed)
    labels = list(y_true)
    return [rng.choice(labels) for _ in y_true]


def majority_baseline(y_true: list[str]) -> list[str]:
    """Always predicts the most frequent label in y_true."""
    majority = Counter(y_true).most_common(1)[0][0]
    return [majority] * len(y_true)


# ──────────────────────────────────────────────────────────────────────────────
# Evaluation helpers
# ──────────────────────────────────────────────────────────────────────────────

def evaluate_predictions(
    y_true: list[str],
    y_pred: list[str],
    records: list[dict] | None = None,
) -> dict:
    """
    Compute accuracy, macro-F1, per-label F1, and (optionally) per-language accuracy.

    Args:
        y_true: Ground-truth labels.
        y_pred: Predicted labels.
        records: If provided, per-language breakdown is computed.

    Returns dict with keys: accuracy, macro_f1, per_label_f1, per_language (optional).
    """
    labels = sorted(set(y_true) | set(y_pred))
    acc = accuracy_score(y_true, y_pred)
    macro_f1 = f1_score(y_true, y_pred, average="macro", zero_division=0, labels=labels)
    per_label = f1_score(
        y_true, y_pred, average=None, zero_division=0, labels=labels
    )
    per_label_f1 = dict(zip(labels, [round(float(v), 4) for v in per_label]))

    result: dict = {
        "accuracy": round(float(acc), 4),
        "macro_f1": round(float(macro_f1), 4),
        "per_label_f1": per_label_f1,
        "n": len(y_true),
    }

    if records is not None:
        lang_true: dict[str, list[str]] = {}
        lang_pred: dict[str, list[str]] = {}
        for rec, yt, yp in zip(records, y_true, y_pred):
            lang = rec.get("claim_language", "?")
            lang_true.setdefault(lang, []).append(yt)
            lang_pred.setdefault(lang, []).append(yp)
        per_lang = {}
        for lang in sorted(lang_true):
            per_lang[lang] = round(
                float(accuracy_score(lang_true[lang], lang_pred[lang])), 4
            )
        result["per_language_accuracy"] = per_lang

    return result
