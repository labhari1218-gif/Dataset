"""
Controlled scraping pipeline for Milestone 3+.

Orchestrates: scrape → parse → enrich → log.
Writes a JSONL run log to logs/runs/<site>_<timestamp>.jsonl.

Usage:
    python scripts/run_scraper.py --site vishvas --languages hi bn te --limit 200
    python scripts/run_scraper.py --site vishvas --languages hi --limit 50 --no-enrich

Options:
    --site       Site key: currently only 'vishvas' (default: vishvas)
    --languages  ISO 639-1 codes (e.g. hi bn te). Default: all configured.
    --limit      Max articles per language to scrape. Default: 200.
    --no-enrich  Skip evidence enrichment step (write to interim/ only).
"""

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from src.crawl.vishvas_scraper import (
    fetch_article_links,
    fetch_and_save_article,
    load_config as load_scraper_config,
    make_session,
)
from src.parse.vishvas_parser import load_config as load_parser_config, parse_html_file
from src.retrieve.evidence_collector import collect_evidence
from src.schema.models import FactCheckClaim

RAW_DIR = Path("data/raw/vishvas")
INTERIM_DIR = Path("data/interim/vishvas")
PROCESSED_DIR = Path("data/processed/vishvas")
LOGS_DIR = Path("logs/runs")

PARSER_VERSION = "vishvas_parser_v2"


def _run_log_path(site: str) -> Path:
    ts = datetime.now(tz=timezone.utc).strftime("%Y%m%d_%H%M%S")
    return LOGS_DIR / f"{site}_{ts}.jsonl"


def _log_event(log_fh, site: str, url: str, status: str, record_id: str | None, error: str | None) -> None:
    entry = {
        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
        "site": site,
        "url": url,
        "status": status,
        "record_id": record_id,
        "error": error,
    }
    log_fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    log_fh.flush()


def run_pipeline(
    site: str,
    languages: list[str] | None,
    limit: int,
    enrich: bool,
) -> dict:
    """
    Full scrape → parse → enrich pipeline.
    Returns summary dict with counts.
    """
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    log_path = _run_log_path(site)
    scraper_config = load_scraper_config()
    parser_config = load_parser_config()
    session = make_session(scraper_config)

    print(f"[{site}] Run log: {log_path}", file=sys.stderr)
    print(f"[{site}] Languages: {languages or 'all'}  Limit: {limit}/lang  Enrich: {enrich}", file=sys.stderr)

    scraped = 0
    parsed = 0
    enriched_count = 0
    skipped = 0

    # Track per-language counts for the limit
    lang_counts: dict[str, int] = {}
    # Track which HTML files are new this run (need parsing)
    new_html_paths: list[Path] = []

    with open(log_path, "w", encoding="utf-8") as log_fh:
        # --- Phase 1: Scrape ---
        target_langs = languages or list(scraper_config.get("sitemaps", {}).keys())
        for lang in target_langs:
            lang_limit = limit
            lang_scraped = 0
            from src.crawl.vishvas_scraper import fetch_links_from_sitemap
            sitemap_url = scraper_config.get("sitemaps", {}).get(lang)
            if not sitemap_url:
                print(f"[WARN] No sitemap for lang={lang}", file=sys.stderr)
                continue

            print(f"\n[{site}/{lang}] Fetching sitemap...", file=sys.stderr)
            urls = fetch_links_from_sitemap(session, sitemap_url, scraper_config)
            print(f"[{site}/{lang}] {len(urls)} article URLs found", file=sys.stderr)

            for url in urls:
                if lang_scraped >= lang_limit:
                    break
                url_hash = __import__("hashlib").md5(url.encode()).hexdigest()[:12]
                html_path = RAW_DIR / f"{url_hash}.html"

                if html_path.exists():
                    _log_event(log_fh, site, url, "skip_exists", url_hash, None)
                    skipped += 1
                    continue

                saved = fetch_and_save_article(session, url, scraper_config)
                if saved:
                    _log_event(log_fh, site, url, "success", url_hash, None)
                    new_html_paths.append(saved)
                    lang_scraped += 1
                    scraped += 1
                else:
                    _log_event(log_fh, site, url, "fail", None, "fetch_failed")

            lang_counts[lang] = lang_scraped
            print(f"[{site}/{lang}] Scraped {lang_scraped} new articles", file=sys.stderr)

        # --- Phase 2: Parse new HTML files ---
        print(f"\n[{site}] Parsing {len(new_html_paths)} new HTML files...", file=sys.stderr)
        for html_path in new_html_paths:
            # Skip if interim record already exists
            claim_id_prefix = html_path.stem  # 12-char prefix
            # Find if an interim record starts with this prefix
            existing = list(INTERIM_DIR.glob(f"{claim_id_prefix}*.jsonl"))
            if existing:
                continue

            record = parse_html_file(html_path, parser_config)
            if record is None:
                _log_event(log_fh, site, str(html_path), "parse_fail", html_path.stem, "no_claim_text")
                continue

            interim_path = INTERIM_DIR / f"{record.claim_id}.jsonl"
            with open(interim_path, "w", encoding="utf-8") as f:
                f.write(record.model_dump_json() + "\n")
            parsed += 1
            _log_event(log_fh, site, record.fact_check_url, "parsed", record.claim_id, None)

        # --- Phase 3: Enrich (evidence + provenance) ---
        if enrich:
            print(f"\n[{site}] Enriching records...", file=sys.stderr)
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
                    _log_event(log_fh, site, record_dict.get("fact_check_url", ""), "enrich_fail", claim_id, str(e))
                    continue

                with open(processed_path, "w", encoding="utf-8") as f:
                    f.write(json.dumps(enriched, ensure_ascii=False) + "\n")
                enriched_count += 1

    total_processed = len(list(PROCESSED_DIR.glob("*.jsonl")))
    summary = {
        "run_log": str(log_path),
        "scraped_new": scraped,
        "skipped_existing": skipped,
        "parsed_new": parsed,
        "enriched_new": enriched_count,
        "total_processed": total_processed,
        "per_language": lang_counts,
    }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Vishvas News scraping pipeline")
    parser.add_argument("--site", default="vishvas", help="Site key (default: vishvas)")
    parser.add_argument(
        "--languages", nargs="+", default=None,
        help="ISO 639-1 language codes (e.g. hi bn te). Default: all.",
    )
    parser.add_argument("--limit", type=int, default=200, help="Max new articles per language (default: 200)")
    parser.add_argument("--no-enrich", action="store_true", help="Skip evidence enrichment")
    args = parser.parse_args()

    summary = run_pipeline(
        site=args.site,
        languages=args.languages,
        limit=args.limit,
        enrich=not args.no_enrich,
    )

    print("\n=== Run Summary ===")
    for k, v in summary.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
