"""
Milestone 5 evaluation runner.

Runs all baselines on a stratified test split and saves results to
data/results/baseline_results_v1.json.

Usage:
    python scripts/run_eval.py
    python scripts/run_eval.py --test-frac 0.10 --seed 42
    python scripts/run_eval.py --no-llm           # skip LLM baseline
    python scripts/run_eval.py --sample 50        # quick smoke test on 50 records
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from src.eval.baselines import (
    BM25NearestNeighbour,
    ZeroShotLLMPredictor,
    evaluate_predictions,
    load_all_records,
    majority_baseline,
    random_baseline,
    train_test_split_records,
)

PROCESSED_DIRS = [
    Path("data/processed/vishvas"),
    Path("data/processed/fact_crescendo"),
]
RESULTS_DIR = Path("data/results")


def _print_result(name: str, result: dict) -> None:
    print(f"\n  {name}")
    print(f"    Accuracy : {result['accuracy']:.4f}  ({result['accuracy']*100:.1f}%)")
    print(f"    Macro F1 : {result['macro_f1']:.4f}")
    print(f"    n        : {result['n']}")
    if "per_language_accuracy" in result:
        print("    Per-lang accuracy:")
        for lang, acc in sorted(result["per_language_accuracy"].items()):
            print(f"      {lang}: {acc:.3f}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Milestone 5 baselines")
    parser.add_argument("--test-frac", type=float, default=0.10,
                        help="Fraction of data for test set (default: 0.10)")
    parser.add_argument("--val-frac", type=float, default=0.10,
                        help="Fraction of data for val set (default: 0.10)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--no-llm", action="store_true",
                        help="Skip zero-shot LLM baseline")
    parser.add_argument("--sample", type=int, default=0,
                        help="If >0, run on only this many test records (smoke test)")
    args = parser.parse_args()

    # ── Load data ──────────────────────────────────────────────────────────
    print(f"Loading records from {[str(d) for d in PROCESSED_DIRS]}...")
    all_records = load_all_records(PROCESSED_DIRS)
    print(f"  Loaded {len(all_records)} records")

    train, val, test = train_test_split_records(
        all_records,
        test_frac=args.test_frac,
        val_frac=args.val_frac,
        seed=args.seed,
    )
    print(f"  Split: train={len(train)} val={len(val)} test={len(test)}")

    if args.sample > 0:
        import random as _rng
        _rng.seed(args.seed)
        test = _rng.sample(test, min(args.sample, len(test)))
        print(f"  (Smoke test: using {len(test)} test records)")

    y_true = [r["normalized_label"] for r in test]

    label_dist = {}
    for lbl in y_true:
        label_dist[lbl] = label_dist.get(lbl, 0) + 1
    print(f"  Test label distribution: {dict(sorted(label_dist.items(), key=lambda x: -x[1]))}")

    results: dict = {
        "generated_at": datetime.now(tz=timezone.utc).isoformat(),
        "split": {
            "train": len(train),
            "val": len(val),
            "test": len(test),
            "seed": args.seed,
            "test_frac": args.test_frac,
        },
        "baselines": {},
    }

    # ── Random baseline ────────────────────────────────────────────────────
    print("\nRunning baselines...")
    y_rand = random_baseline(y_true, seed=args.seed)
    results["baselines"]["random"] = evaluate_predictions(y_true, y_rand, test)
    _print_result("Random baseline", results["baselines"]["random"])

    # ── Majority baseline ──────────────────────────────────────────────────
    y_maj = majority_baseline(y_true)
    results["baselines"]["majority"] = evaluate_predictions(y_true, y_maj, test)
    _print_result("Majority baseline", results["baselines"]["majority"])

    # ── BM25 nearest-neighbour ─────────────────────────────────────────────
    print("\n  Training BM25 index on train set...")
    bm25 = BM25NearestNeighbour(train)
    y_bm25 = bm25.predict_batch(test)
    results["baselines"]["bm25_nn"] = evaluate_predictions(y_true, y_bm25, test)
    _print_result("BM25 nearest-neighbour", results["baselines"]["bm25_nn"])

    # ── Zero-shot LLM ──────────────────────────────────────────────────────
    if not args.no_llm:
        llm = ZeroShotLLMPredictor()
        if llm.available:
            print(f"\n  Running zero-shot LLM ({llm.model}) on {len(test)} test records...")
            y_llm = llm.predict_batch(test)
            results["baselines"]["zero_shot_llm"] = evaluate_predictions(y_true, y_llm, test)
            results["baselines"]["zero_shot_llm"]["model"] = llm.model
            _print_result("Zero-shot LLM", results["baselines"]["zero_shot_llm"])
        else:
            print("\n  Zero-shot LLM skipped (ANTHROPIC_API_KEY not set or anthropic not installed)")
            results["baselines"]["zero_shot_llm"] = {"skipped": True, "reason": "ANTHROPIC_API_KEY not set"}
    else:
        results["baselines"]["zero_shot_llm"] = {"skipped": True, "reason": "--no-llm flag"}

    # ── Save results ───────────────────────────────────────────────────────
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = RESULTS_DIR / "baseline_results_v1.json"
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[SAVED] {out_path}")

    # ── Summary ────────────────────────────────────────────────────────────
    print("\n=== Baseline Summary (test set) ===")
    print(f"  {'Baseline':<28} {'Accuracy':>10} {'Macro F1':>10}")
    print(f"  {'-'*50}")
    for name, res in results["baselines"].items():
        if res.get("skipped"):
            print(f"  {name:<28} {'(skipped)':>10}")
        else:
            print(f"  {name:<28} {res['accuracy']:>10.4f} {res['macro_f1']:>10.4f}")


if __name__ == "__main__":
    main()
