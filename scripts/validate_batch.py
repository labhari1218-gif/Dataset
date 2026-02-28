"""
Batch schema validation script for Milestone 3+.

Validates all JSONL records in a directory against FactCheckClaim schema.
Prints a summary and exits with code 1 if any record fails validation.

Usage:
    python scripts/validate_batch.py --dir data/processed/vishvas
    python scripts/validate_batch.py --dir data/interim/vishvas --strict
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from src.schema.models import FactCheckClaim


def validate_directory(directory: Path, strict: bool = False) -> tuple[int, int, list[str]]:
    """
    Validate all JSONL files in directory.

    Returns (valid_count, fail_count, list_of_error_messages).
    If strict=True, also check schema_version == "2.0" and provenance present.
    """
    jsonl_files = sorted(directory.glob("*.jsonl"))
    if not jsonl_files:
        return 0, 0, ["No JSONL files found"]

    valid = 0
    fail = 0
    errors: list[str] = []

    for path in jsonl_files:
        with open(path, encoding="utf-8") as f:
            content = f.read().strip()
        if not content:
            fail += 1
            errors.append(f"{path.name}: empty file")
            continue

        try:
            data = json.loads(content)
        except json.JSONDecodeError as e:
            fail += 1
            errors.append(f"{path.name}: JSON parse error: {e}")
            continue

        try:
            claim = FactCheckClaim.model_validate(data)
        except Exception as e:
            fail += 1
            errors.append(f"{path.name}: schema error: {e}")
            continue

        if strict:
            if claim.schema_version != "2.0":
                fail += 1
                errors.append(f"{path.name}: schema_version={claim.schema_version!r} (expected '2.0')")
                continue
            if claim.provenance is None:
                fail += 1
                errors.append(f"{path.name}: provenance is None (strict mode requires provenance)")
                continue

        valid += 1

    return valid, fail, errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Batch schema validation")
    parser.add_argument(
        "--dir", required=True,
        help="Directory of JSONL records to validate",
    )
    parser.add_argument(
        "--strict", action="store_true",
        help="Also require schema_version=='2.0' and provenance present",
    )
    parser.add_argument(
        "--quiet", action="store_true",
        help="Only print summary, not individual errors",
    )
    args = parser.parse_args()

    directory = Path(args.dir)
    if not directory.exists():
        print(f"[ERROR] Directory not found: {directory}", file=sys.stderr)
        sys.exit(1)

    valid, fail, errors = validate_directory(directory, strict=args.strict)
    total = valid + fail

    print(f"\n=== Batch Validation: {directory} ===")
    print(f"  Total records:  {total}")
    print(f"  Valid:          {valid}")
    print(f"  Invalid:        {fail}")
    if args.strict:
        print(f"  Mode:           strict (schema_version + provenance required)")

    if errors and not args.quiet:
        print(f"\nErrors:")
        for e in errors[:20]:
            print(f"  {e}")
        if len(errors) > 20:
            print(f"  ... and {len(errors) - 20} more")

    if fail > 0:
        print(f"\n[FAIL] {fail} record(s) did not pass validation.")
        sys.exit(1)
    else:
        print(f"\n[PASS] All {valid} records valid.")


if __name__ == "__main__":
    main()
