"""
Fact Crescendo scraping pipeline for Milestone 4+.

Orchestrates: scrape → parse → enrich → log.
Writes a JSONL run log to logs/runs/fact_crescendo_<timestamp>.jsonl.
Records written to data/processed/fact_crescendo/.

Usage:
    python scripts/run_fc_scraper.py --languages ta mr ml --limit 200
    python scripts/run_fc_scraper.py --languages bn --limit 50 --no-enrich
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from src.crawl.fact_crescendo_scraper import (
    fetch_links_from_subdomain,
    fetch_and_save_article,
    load_config as load_scraper_config,
    make_session,
)
from src.parse.fact_crescendo_parser import load_config as load_parser_config, parse_html_file
from src.retrieve.evidence_collector import collect_evidence
from src.schema.models import FactCheckClaim

SITE = "fact_crescendo"
RAW_DIR = Path("data/raw/fact_crescendo")
INTERIM_DIR = Path("data/interim/fact_crescendo")
PROCESSED_DIR = Path("data/processed/fact_crescendo")
LOGS_DIR = Path("logs/runs")

PARSER_VERSION = "fact_crescendo_parser_v1"


def _run_log_path() -> Path:
    ts = datetime.now(tz=timezone.utc).strftime("%Y%m%d_%H%M%S")
    return LOGS_DIR / f"{SITE}_{ts}.jsonl"


def _log_event(log_fh, url: str, status: str, record_id: str | None, error: str | None) -> None:
    entry = {
        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
        "site": SITE,
        "url": url,
        "status": status,
        "record_id": record_id,
        "error": error,
    }
    log_fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    log_fh.flush()


def run_pipeline(languages: list[str] | None, limit: int, enrich: bool) -> dict:
    """
    Full scrape → parse → enrich pipeline for Fact Crescendo.
    Returns summary dict with counts.
    """
    for d in [LOGS_DIR, RAW_DIR, INTERIM_DIR, PROCESSED_DIR]:
        d.mkdir(parents=True, exist_ok=True)

    log_path = _run_log_path()
    scraper_config = load_scraper_config()
    parser_config = load_parser_config()
    session = make_session(scraper_config)

    target_langs = languages or list(scraper_config["base_domains"].keys())

    print(f"[{SITE}] Run log: {log_path}", file=sys.stderr)
    print(f"[{SITE}] Languages: {target_langs}  Limit: {limit}/lang  Enrich: {enrich}",
          file=sys.stderr)

    scraped = 0
    parsed = 0
    enriched_count = 0
    skipped = 0
    lang_counts: dict[str, int] = {}
    new_html_paths: list[tuple[Path, str]] = []  # (path, lang)

    with open(log_path, "w", encoding="utf-8") as log_fh:
        # --- Phase 1: Scrape ---
        for lang in target_langs:
            urls = fetch_links_from_subdomain(session, lang, scraper_config)
            lang_scraped = 0

            for url in urls:
                if lang_scraped >= limit:
                    break

                import hashlib
                url_hash = hashlib.md5(url.encode()).hexdigest()[:12]
                html_path = RAW_DIR / f"{url_hash}.html"

                if html_path.exists():
                    _log_event(log_fh, url, "skip_exists", url_hash, None)
                    skipped += 1
                    continue

                saved = fetch_and_save_article(session, url, lang, scraper_config)
                if saved:
                    _log_event(log_fh, url, "success", url_hash, None)
                    new_html_paths.append((saved, lang))
                    lang_scraped += 1
                    scraped += 1
                else:
                    _log_event(log_fh, url, "fail", None, "fetch_failed")

            lang_counts[lang] = lang_scraped
            print(f"[{SITE}/{lang}] Scraped {lang_scraped} new articles", file=sys.stderr)

        # --- Phase 2: Parse ---
        print(f"\n[{SITE}] Parsing {len(new_html_paths)} new HTML files...", file=sys.stderr)
        for html_path, lang in new_html_paths:
            existing = list(INTERIM_DIR.glob(f"{html_path.stem}*.jsonl"))
            if existing:
                continue

            record = parse_html_file(html_path, parser_config)
            if record is None:
                _log_event(log_fh, str(html_path), "parse_fail", html_path.stem, "no_claim_text")
                continue

            interim_path = INTERIM_DIR / f"{record.claim_id}.jsonl"
            with open(interim_path, "w", encoding="utf-8") as f:
                f.write(record.model_dump_json() + "\n")
            parsed += 1
            _log_event(log_fh, record.fact_check_url, "parsed", record.claim_id, None)

        # --- Phase 3: Enrich ---
        if enrich:
            print(f"\n[{SITE}] Enriching records...", file=sys.stderr)
            for interim_path in INTERIM_DIR.glob("*.jsonl"):
                claim_id = interim_path.stem
                processed_path = PROCESSED_DIR / f"{claim_id}.jsonl"
                if processed_path.exists():
                    continue

                html_path = RAW_DIR / f"{claim_id[:12]}.html"
                if not html_path.exists():
                    continue

                with open(interim_path, encoding="utf-8") as f:
                    record_dict = json.loads(f.read().strip())

                scraped_at_str = record_dict.get("scraped_at", "")
                try:
                    scraped_at = datetime.fromisoformat(scraped_at_str.replace("Z", "+00:00"))
                except (ValueError, AttributeError):
                    scraped_at = datetime.now(tz=timezone.utc)

                qa_pairs, provenance = collect_evidence(html_path, PARSER_VERSION, scraped_at)
                enriched = {
                    **record_dict,
                    "schema_version": "2.0",
                    "evidence_qa_pairs": [qa.model_dump() for qa in qa_pairs],
                    "provenance": {
                        **provenance.model_dump(),
                        "scraped_at": provenance.scraped_at.isoformat(),
                    },
                }

                try:
                    FactCheckClaim.model_validate(enriched)
                except Exception as e:
                    _log_event(log_fh, record_dict.get("fact_check_url", ""),
                               "enrich_fail", claim_id, str(e))
                    continue

                with open(processed_path, "w", encoding="utf-8") as f:
                    f.write(json.dumps(enriched, ensure_ascii=False) + "\n")
                enriched_count += 1

    total_processed = len(list(PROCESSED_DIR.glob("*.jsonl")))
    return {
        "run_log": str(log_path),
        "scraped_new": scraped,
        "skipped_existing": skipped,
        "parsed_new": parsed,
        "enriched_new": enriched_count,
        "total_processed_fc": total_processed,
        "per_language": lang_counts,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Fact Crescendo scraping pipeline")
    parser.add_argument("--languages", nargs="+", default=None,
                        help="ISO 639-1 codes (e.g. ta mr ml). Default: all.")
    parser.add_argument("--limit", type=int, default=200,
                        help="Max new articles per language (default: 200)")
    parser.add_argument("--no-enrich", action="store_true", help="Skip evidence enrichment")
    args = parser.parse_args()

    summary = run_pipeline(
        languages=args.languages,
        limit=args.limit,
        enrich=not args.no_enrich,
    )

    print("\n=== Run Summary ===")
    for k, v in summary.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
