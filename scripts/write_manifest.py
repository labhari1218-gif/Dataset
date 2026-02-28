"""
Dataset manifest writer for Milestone 3+.

Creates a versioned JSONL manifest with per-record SHA256 hashes and summary stats.
Writes to data/manifests/v<version>.jsonl.

Usage:
    python scripts/write_manifest.py --dir data/processed/vishvas --version 0.1
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from src.eval.metrics import compute_metrics
from src.schema.models import FactCheckClaim

MANIFESTS_DIR = Path("data/manifests")


def make_record_hash(record_path: Path) -> str:
    """SHA256 of the raw JSONL record file content."""
    return hashlib.sha256(record_path.read_bytes()).hexdigest()


def write_manifest(directory: Path, version: str) -> Path:
    """
    Write a manifest JSONL file for all valid records in directory.

    Each line of the manifest is a JSON object with:
      - claim_id, claim_language, normalized_label, fact_check_url
      - record_sha256 (hash of the JSONL file content for reproducibility)

    Final line: summary statistics block (type="summary").
    """
    MANIFESTS_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = MANIFESTS_DIR / f"v{version}.jsonl"

    records_meta: list[dict] = []
    errors: list[str] = []

    for path in sorted(directory.glob("*.jsonl")):
        with open(path, encoding="utf-8") as f:
            content = f.read().strip()
        if not content:
            continue
        try:
            data = json.loads(content)
            claim = FactCheckClaim.model_validate(data)
        except Exception as e:
            errors.append(f"{path.name}: {e}")
            continue

        records_meta.append({
            "claim_id": claim.claim_id,
            "claim_language": claim.claim_language,
            "normalized_label": claim.normalized_label.value,
            "fact_check_url": claim.fact_check_url,
            "schema_version": claim.schema_version,
            "record_sha256": make_record_hash(path),
        })

    # Compute full metrics for the summary block
    metrics = compute_metrics(directory)
    summary = {
        "type": "summary",
        "manifest_version": version,
        "created_at": datetime.now(tz=timezone.utc).isoformat(),
        "source_dir": str(directory),
        "total_records": len(records_meta),
        "language_distribution": metrics.get("language_distribution", {}),
        "label_distribution": metrics.get("label_distribution", {}),
        "evidence_coverage_pct": metrics.get("evidence_coverage_pct", 0),
        "gate3_pass": metrics.get("gate3_pass", False),
        "validation_errors": errors,
    }

    with open(manifest_path, "w", encoding="utf-8") as f:
        for meta in records_meta:
            f.write(json.dumps(meta, ensure_ascii=False) + "\n")
        f.write(json.dumps(summary, ensure_ascii=False) + "\n")

    print(f"Manifest written: {manifest_path}")
    print(f"  Records: {len(records_meta)}")
    print(f"  Errors:  {len(errors)}")
    if errors:
        for e in errors[:5]:
            print(f"  {e}")
    return manifest_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Write dataset manifest")
    parser.add_argument("--dir", default="data/processed/vishvas", help="Directory of JSONL records")
    parser.add_argument("--version", default="0.1", help="Manifest version string (default: 0.1)")
    args = parser.parse_args()

    directory = Path(args.dir)
    if not directory.exists():
        print(f"[ERROR] Directory not found: {directory}", file=sys.stderr)
        sys.exit(1)

    write_manifest(directory, args.version)


if __name__ == "__main__":
    main()
