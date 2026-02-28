"""
Dataset metrics for Milestone 3+.

Computes label distribution, language distribution, evidence coverage,
and schema version stats across processed JSONL records.

Usage:
    python -m src.eval.metrics --dir data/processed/vishvas
    python -m src.eval.metrics --dir data/processed/vishvas --json
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))

from src.schema.models import FactCheckClaim

LABEL_SKEW_THRESHOLD = 0.60  # Gate 3: no single label > 60%


def compute_metrics(directory: Path) -> dict:
    """
    Load all JSONL records in directory and compute dataset metrics.

    Returns a dict with all statistics.
    """
    records = []
    errors = []

    for path in sorted(directory.glob("*.jsonl")):
        with open(path, encoding="utf-8") as f:
            content = f.read().strip()
        if not content:
            continue
        try:
            data = json.loads(content)
            claim = FactCheckClaim.model_validate(data)
            records.append(claim)
        except Exception as e:
            errors.append({"file": path.name, "error": str(e)})

    total = len(records)
    if total == 0:
        return {"total": 0, "errors": errors, "error": "No valid records found"}

    # Label distribution
    label_counts = Counter(r.normalized_label.value for r in records)
    label_dist = dict(sorted(label_counts.items(), key=lambda x: -x[1]))
    most_common_label_pct = max(label_counts.values()) / total

    # Language distribution
    lang_counts = Counter(r.claim_language for r in records)
    lang_dist = dict(sorted(lang_counts.items(), key=lambda x: -x[1]))

    # Evidence coverage
    with_evidence = sum(1 for r in records if len(r.evidence_qa_pairs) > 0)
    avg_evidence = sum(len(r.evidence_qa_pairs) for r in records) / total

    # Evidence type breakdown (across all QA pairs)
    evidence_type_counts: Counter = Counter()
    for r in records:
        for qa in r.evidence_qa_pairs:
            evidence_type_counts[qa.evidence_type] += 1
    evidence_types = dict(sorted(evidence_type_counts.items(), key=lambda x: -x[1]))

    # Provenance coverage
    with_provenance = sum(1 for r in records if r.provenance is not None)

    # Schema version distribution
    schema_versions = Counter(r.schema_version for r in records)

    # Gate 3 checks
    gate3_checks = {
        "total_gte_500": total >= 500,
        "hi_gte_100": lang_counts.get("hi", 0) >= 100,
        "bn_gte_100": lang_counts.get("bn", 0) >= 100,
        "te_gte_100": lang_counts.get("te", 0) >= 100,
        "no_label_dominates": most_common_label_pct <= LABEL_SKEW_THRESHOLD,
    }
    gate3_pass = all(gate3_checks.values())

    return {
        "total": total,
        "label_distribution": label_dist,
        "label_most_common_pct": round(most_common_label_pct * 100, 1),
        "language_distribution": lang_dist,
        "evidence_coverage_pct": round(with_evidence / total * 100, 1),
        "evidence_coverage_count": with_evidence,
        "avg_evidence_per_record": round(avg_evidence, 2),
        "evidence_type_breakdown": evidence_types,
        "provenance_coverage_pct": round(with_provenance / total * 100, 1),
        "schema_versions": dict(schema_versions),
        "gate3_checks": gate3_checks,
        "gate3_pass": gate3_pass,
        "validation_errors": errors,
    }


def print_metrics(metrics: dict) -> None:
    """Print a human-readable metrics report."""
    if "error" in metrics:
        print(f"[ERROR] {metrics['error']}")
        return

    total = metrics["total"]
    print(f"\n=== Dataset Metrics ===")
    print(f"  Total records:        {total}")
    print(f"  Schema versions:      {metrics['schema_versions']}")

    print(f"\n  Language distribution:")
    for lang, count in metrics["language_distribution"].items():
        pct = count / total * 100
        print(f"    {lang:4s}  {count:5d}  ({pct:.1f}%)")

    print(f"\n  Label distribution:")
    for label, count in metrics["label_distribution"].items():
        pct = count / total * 100
        flag = " ← SKEW WARNING" if pct > 60 else ""
        print(f"    {label:20s}  {count:5d}  ({pct:.1f}%){flag}")

    print(f"\n  Evidence:")
    print(f"    With ≥1 QA pair:    {metrics['evidence_coverage_count']}/{total} ({metrics['evidence_coverage_pct']}%)")
    print(f"    Avg per record:     {metrics['avg_evidence_per_record']}")
    print(f"    Type breakdown:     {metrics['evidence_type_breakdown']}")
    print(f"    Provenance:         {metrics['provenance_coverage_pct']}%")

    print(f"\n  Gate 3 checks:")
    for check, result in metrics["gate3_checks"].items():
        status = "PASS" if result else "FAIL"
        print(f"    [{status}] {check}")
    overall = "PASS" if metrics["gate3_pass"] else "FAIL"
    print(f"\n  Gate 3 overall: [{overall}]")

    if metrics["validation_errors"]:
        print(f"\n  Validation errors: {len(metrics['validation_errors'])}")
        for e in metrics["validation_errors"][:5]:
            print(f"    {e['file']}: {e['error']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Compute dataset metrics")
    parser.add_argument("--dir", default="data/processed/vishvas", help="Directory of JSONL records")
    parser.add_argument("--json", action="store_true", help="Output raw JSON instead of report")
    parser.add_argument("--save", help="Save JSON metrics to this file path")
    args = parser.parse_args()

    directory = Path(args.dir)
    if not directory.exists():
        print(f"[ERROR] Directory not found: {directory}", file=sys.stderr)
        sys.exit(1)

    metrics = compute_metrics(directory)

    if args.json:
        print(json.dumps(metrics, indent=2, ensure_ascii=False))
    else:
        print_metrics(metrics)

    if args.save:
        save_path = Path(args.save)
        save_path.parent.mkdir(parents=True, exist_ok=True)
        with open(save_path, "w", encoding="utf-8") as f:
            json.dump(metrics, f, indent=2, ensure_ascii=False)
        print(f"\nMetrics saved to {save_path}")

    if not metrics.get("gate3_pass", True) and metrics.get("total", 0) >= 100:
        sys.exit(1)


if __name__ == "__main__":
    main()
