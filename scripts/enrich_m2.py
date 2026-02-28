"""
Milestone 2 enrichment script.

Reads each interim JSONL record, matches it to its raw HTML file,
runs evidence collection, and writes enriched records to data/processed/vishvas/.

Usage:
    python scripts/enrich_m2.py

Output:
    data/processed/vishvas/<claim_id>.jsonl  — one enriched record per file
    Prints evidence coverage summary at end.
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# Add project root to path so src/ imports work
sys.path.insert(0, str(Path(__file__).parents[1]))

from src.retrieve.evidence_collector import collect_evidence
from src.schema.models import FactCheckClaim

INTERIM_DIR = Path("data/interim/vishvas")
RAW_DIR = Path("data/raw/vishvas")
PROCESSED_DIR = Path("data/processed/vishvas")
PARSER_VERSION = "vishvas_parser_v2"


def enrich_record(interim_path: Path) -> dict | None:
    """Load an interim record, enrich it with evidence + provenance."""
    with open(interim_path, encoding="utf-8") as f:
        record = json.loads(f.read().strip())

    claim_id = record["claim_id"]
    # Raw HTML filename = first 12 chars of claim_id
    html_path = RAW_DIR / f"{claim_id[:12]}.html"

    if not html_path.exists():
        print(f"[WARN] HTML not found for {claim_id}: {html_path}", file=sys.stderr)
        return None

    # Use scraped_at from the existing record
    scraped_at_str = record.get("scraped_at", "")
    try:
        scraped_at = datetime.fromisoformat(scraped_at_str.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        scraped_at = datetime.now(tz=timezone.utc)

    qa_pairs, provenance = collect_evidence(html_path, PARSER_VERSION, scraped_at)

    # Build the enriched record
    enriched = {
        **record,
        "schema_version": "2.0",
        "evidence_qa_pairs": [qa.model_dump() for qa in qa_pairs],
        "provenance": provenance.model_dump(),
    }

    # Convert datetime back to ISO string for JSON
    enriched["provenance"]["scraped_at"] = provenance.scraped_at.isoformat()

    return enriched


def main() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    interim_files = sorted(INTERIM_DIR.glob("*.jsonl"))
    if not interim_files:
        print("No interim records found.", file=sys.stderr)
        sys.exit(1)

    total = 0
    with_evidence = 0
    no_html = 0
    validation_errors = 0

    for interim_path in interim_files:
        enriched = enrich_record(interim_path)
        if enriched is None:
            no_html += 1
            continue

        claim_id = enriched["claim_id"]
        qa_count = len(enriched["evidence_qa_pairs"])

        # Validate the enriched record
        try:
            FactCheckClaim.model_validate(enriched)
        except Exception as e:
            print(f"[ERROR] Validation failed for {claim_id}: {e}", file=sys.stderr)
            validation_errors += 1
            continue

        out_path = PROCESSED_DIR / f"{claim_id}.jsonl"
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(json.dumps(enriched, ensure_ascii=False) + "\n")

        total += 1
        if qa_count > 0:
            with_evidence += 1
            print(f"  OK  {claim_id[:12]}  lang={enriched['claim_language']}  evidence={qa_count}")
        else:
            print(f"  NO_EV  {claim_id[:12]}  lang={enriched['claim_language']}")

    print()
    print(f"=== Enrichment complete ===")
    print(f"  Total enriched:    {total}")
    print(f"  With evidence:     {with_evidence} ({with_evidence/total*100:.0f}% of {total})")
    print(f"  Without evidence:  {total - with_evidence}")
    print(f"  Missing HTML:      {no_html}")
    print(f"  Validation errors: {validation_errors}")

    coverage = with_evidence / total if total else 0
    if coverage < 0.8:
        print(f"\n[WARN] Evidence coverage {coverage:.0%} < 80% Gate 2 threshold", file=sys.stderr)
    else:
        print(f"\n[PASS] Evidence coverage {coverage:.0%} meets Gate 2 threshold (≥80%)")


if __name__ == "__main__":
    main()
