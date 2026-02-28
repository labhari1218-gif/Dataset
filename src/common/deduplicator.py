"""
Cross-site duplicate detection (Milestone 4).

Detects duplicate fact-check records across multiple scraping sites
using a content hash of (claim_text + fact_check_url).

Usage:
    from src.common.deduplicator import Deduplicator

    dedup = Deduplicator()
    for record in records:
        if dedup.is_duplicate(record):
            print(f"Duplicate: {record['claim_id']}")
        else:
            dedup.add(record)

    # Or batch-check a directory of JSONL files
    report = dedup.check_directory(Path("data/processed"))
"""

import hashlib
import json
from pathlib import Path


def _content_hash(claim_text: str, fact_check_url: str) -> str:
    """
    SHA256 of normalised (claim_text + fact_check_url).

    Normalisation: lowercase, strip whitespace.
    Returns 16-char hex prefix (collision probability negligible for <10k records).
    """
    key = f"{claim_text.strip().lower()}|{fact_check_url.strip().lower()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


class Deduplicator:
    """
    Stateful duplicate detector for FactCheckClaim dicts.

    Maintains a set of content hashes seen so far.
    Thread-unsafe (single-process use only).
    """

    def __init__(self) -> None:
        self._seen: dict[str, str] = {}  # hash → claim_id of first seen

    def is_duplicate(self, record: dict) -> bool:
        """Return True if this record's content hash has been seen before."""
        h = _content_hash(
            record.get("claim_text", ""),
            record.get("fact_check_url", ""),
        )
        return h in self._seen

    def add(self, record: dict) -> None:
        """Register a record as seen. Call only after is_duplicate() returns False."""
        h = _content_hash(
            record.get("claim_text", ""),
            record.get("fact_check_url", ""),
        )
        self._seen[h] = record.get("claim_id", "")

    def check_directory(self, directory: Path) -> dict:
        """
        Scan all JSONL files in directory for duplicates.

        Returns:
            {
                "total": int,
                "unique": int,
                "duplicate_count": int,
                "duplicate_rate_pct": float,
                "duplicates": [{"first": claim_id, "duplicate": claim_id}],
            }
        """
        seen: dict[str, str] = {}
        duplicates: list[dict] = []
        total = 0

        for path in sorted(directory.rglob("*.jsonl")):
            with open(path, encoding="utf-8") as f:
                content = f.read().strip()
            if not content:
                continue
            try:
                record = json.loads(content)
            except json.JSONDecodeError:
                continue

            claim_text = record.get("claim_text", "")
            fact_check_url = record.get("fact_check_url", "")
            claim_id = record.get("claim_id", path.stem)

            if not claim_text:
                continue

            h = _content_hash(claim_text, fact_check_url)
            total += 1

            if h in seen:
                duplicates.append({"first": seen[h], "duplicate": claim_id})
            else:
                seen[h] = claim_id

        unique = total - len(duplicates)
        rate = round(len(duplicates) / total * 100, 1) if total > 0 else 0.0

        return {
            "total": total,
            "unique": unique,
            "duplicate_count": len(duplicates),
            "duplicate_rate_pct": rate,
            "duplicates": duplicates[:20],  # show first 20 only
        }
