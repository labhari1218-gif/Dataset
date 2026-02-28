# 🔍 MIFCB — Multilingual Indian Fact-Checking Benchmark

> A benchmark-quality multilingual fact-checking dataset for Indian languages, targeting **ACL 2026**.

[![Tests](https://img.shields.io/badge/tests-134%20passing-brightgreen)]()
[![Records](https://img.shields.io/badge/records-1%2C227-blue)]()
[![Languages](https://img.shields.io/badge/languages-7-orange)]()
[![Schema](https://img.shields.io/badge/schema-v2.0%20frozen-purple)]()

---

## What Is This?

This project scrapes fact-checking articles from Indian websites, extracts claims and verdicts, and produces a **standardized, machine-readable dataset** for training and evaluating multilingual fact-checking AI systems.

**Key stats:**
- **1,227 processed records** from 2 websites
- **7 languages**: Hindi, Bengali, Telugu, Tamil, Marathi, Malayalam, English
- **9-label verdict taxonomy**: FALSE, MISLEADING, ALTERED, OUT_OF_CONTEXT, PARTIALLY_TRUE, TRUE, UNVERIFIABLE, AI_GENERATED, SATIRE
- **134 tests passing** — all offline, zero network needed
- **$0 per claim** — no GPU, no LLMs, pure data engineering

---

## Pipeline Overview

```
 Website Article    →    Raw HTML     →    Parsed Record    →    Enriched Record    →    Benchmark
 (vishvasnews.com)       (data/raw/)       (data/interim/)       (data/processed/)       (data/manifests/)

 Step 1: CRAWL          Step 2: PARSE     Step 3: ENRICH        Step 4: VALIDATE
 Download HTML via      Extract claim,    Add evidence links    Schema check via
 XML sitemaps           verdict, language  (QAPairs) + SHA256   Pydantic (strict)
                        via CSS selectors  provenance hash

                                          Step 5: EVALUATE      Step 6: MANIFEST
                                          Label/language        Versioned release
                                          distributions,        with record hashes
                                          Gate 3 checks
```

---

## Quick Start

```bash
# 1. Clone
git clone https://github.com/labhari1218-gif/Dataset.git
cd Dataset

# 2. Setup
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

# 3. Run tests (all offline — no network needed)
python -m pytest tests/ -v

# 4. Scrape Vishvas News (Hindi, Bengali, Telugu — 200 each)
python scripts/run_scraper.py --site vishvas --languages hi bn te --limit 200

# 5. Scrape Fact Crescendo (Tamil, Marathi, Malayalam — 200 each)
python scripts/run_fc_scraper.py --languages ta mr ml --limit 200

# 6. Validate all records
python scripts/validate_batch.py data/processed/vishvas/ --strict
python scripts/validate_batch.py data/processed/fact_crescendo/ --strict

# 7. Run baseline evaluation
python scripts/run_eval.py --no-llm

# 8. Generate versioned manifest
python scripts/write_manifest.py data/processed/vishvas/ --version 0.1
```

---

## Dataset Schema

Each record is a JSON object validated by Pydantic:

| Field | Example | Description |
|-------|---------|-------------|
| `claim_id` | `"06f7fa9bafebf3ab"` | MD5 hash of fact_check_url (deterministic) |
| `claim_text` | `"फौज की गाड़ी में आग लगने से..."` | The viral claim being fact-checked |
| `claim_language` | `"hi"` | ISO 639-1 language code |
| `coarse_label` | `"भ्रामक"` | Raw verdict from website (preserved) |
| `normalized_label` | `"MISLEADING"` | Mapped to 9-label taxonomy |
| `source_url` | `"https://facebook.com/..."` | Where the viral claim originated |
| `fact_check_url` | `"https://vishvasnews.com/..."` | The fact-check article |
| `scraped_at` | `"2026-02-28T19:06:21Z"` | When we downloaded the page |
| `schema_version` | `"2.0"` | Schema version (frozen) |
| `evidence_qa_pairs` | `[{question, answer, source_url, evidence_type}]` | Evidence links (AVeriTeC-style QAPairs) |
| `provenance` | `{html_hash, parser_version, scraped_at}` | Reproducibility metadata (SHA256) |

---

## Current Data

| Language | Code | Records | Source |
|----------|------|---------|--------|
| Telugu | te | 215 | Vishvas News |
| Hindi | hi | 205 | Vishvas News |
| Bengali | bn | 202 | Vishvas News |
| Marathi | mr | 200 | Fact Crescendo |
| Malayalam | ml | 200 | Fact Crescendo |
| Tamil | ta | 200 | Fact Crescendo |
| English | en | 5 | Vishvas News |
| **Total** | | **1,227** | **2 websites** |

**Label distribution:**

| Label | Count | % |
|-------|-------|---|
| FALSE | 894 | 72.9% |
| MISLEADING | 173 | 14.1% |
| UNVERIFIABLE | 119 | 9.7% |
| ALTERED | 27 | 2.2% |
| PARTIALLY_TRUE | 10 | 0.8% |
| SATIRE | 2 | 0.2% |
| TRUE | 2 | 0.2% |

---

## Baseline Results

| Baseline | Accuracy | Macro F1 |
|----------|----------|----------|
| BM25 Nearest Neighbour | 64.5% | **0.212** |
| Majority (always FALSE) | 71.8% | 0.119 |
| Random | 57.3% | 0.152 |

**Comparison**: X-FACT (ACL 2021) reports macro F1 = 0.234 with fine-tuned mBERT on 7-class, 25-language task. Our BM25 baseline achieves 0.212 on a harder 9-class, 7-Indian-language task with zero fine-tuning.

---

## Project Structure

```
├── configs/                     # YAML configuration files
│   ├── vishvas_news.yaml        # Vishvas News scraper/parser settings
│   ├── fact_crescendo.yaml      # Fact Crescendo settings
│   └── evidence_config.yaml     # Evidence extraction rules
│
├── src/
│   ├── schema/                  # Data models
│   │   ├── labels.py            # 9-label VerdictLabel enum
│   │   └── models.py            # FactCheckClaim, QAPair, Provenance
│   ├── crawl/                   # Web scrapers
│   │   ├── vishvas_scraper.py   # Vishvas News (XML sitemaps)
│   │   └── fact_crescendo_scraper.py  # Fact Crescendo (subdomains)
│   ├── parse/                   # HTML parsers
│   │   ├── base_parser.py       # Shared: label normalization, lang detection
│   │   ├── vishvas_parser.py    # Vishvas: ul.claim-review extraction
│   │   └── fact_crescendo_parser.py   # FC: div.container extraction
│   ├── retrieve/
│   │   └── evidence_collector.py  # Evidence link extraction + provenance
│   ├── eval/
│   │   ├── metrics.py           # Dataset quality metrics + Gate 3 checks
│   │   └── baselines.py         # BM25 + LLM baseline evaluation
│   └── common/
│       ├── logger.py            # Structured decision logging
│       ├── rate_limiter.py      # Per-domain request throttling (2s delay)
│       └── deduplicator.py      # Cross-site duplicate detection
│
├── scripts/                     # Pipeline orchestrators
│   ├── run_scraper.py           # Vishvas: scrape → parse → enrich
│   ├── run_fc_scraper.py        # Fact Crescendo: scrape → parse → enrich
│   ├── run_eval.py              # Run baselines, save results
│   ├── enrich_m2.py             # Add evidence + provenance to records
│   ├── validate_batch.py        # Pydantic schema validation (--strict)
│   └── write_manifest.py        # Create versioned benchmark manifest
│
├── tests/                       # 134 tests (all offline)
│   ├── fixtures/                # Saved HTML for reproducible testing
│   └── test_*.py                # 6 test files
│
├── data/
│   ├── raw/                     # Downloaded HTML files (gitignored)
│   ├── interim/                 # M1 parsed records (gitignored)
│   ├── processed/               # M2 enriched records (gitignored)
│   ├── results/                 # Baseline evaluation output (gitignored)
│   └── manifests/               # Versioned release manifests ✓
│
├── docs/
│   ├── walkthrough.pdf          # Complete 50-page project walkthrough
│   ├── datasheet.md             # ACL-standard dataset documentation
│   └── paper/                   # ACL 2026 paper skeleton (LaTeX)
│
├── CITATION.cff                 # Citation metadata
├── CLAUDE.md                    # Development context
├── log.txt                      # 14+ architectural decisions
└── pyproject.toml               # Dependencies
```

---

## Target Websites

| # | Website | Languages | Priority | Status |
|---|---------|-----------|----------|--------|
| 1 | **Vishvas News** | hi, en, bn, te, ta, mr, ml | P1 | ✅ 627 records |
| 2 | **Fact Crescendo** | bn, ta, mr, ml, gu, or, en | P1 | ✅ 600 records |
| 3 | BOOM Live | en, hi, bn | P2 | ⏳ Planned |
| 4 | Factly | en, hi, te | P2 | ⏳ Planned |
| 5 | Alt News | en, hi | P3 | ⏳ Planned |
| 6 | Aaj Tak Fact Check | hi | P3 | ⏳ Planned |
| 7 | Youturn | ta | P4 | ⏳ Planned |
| 8 | Telugu Post | te | P4 | ⏳ Planned |

---

## Research Papers Referenced

| Paper | Venue | What We Use |
|-------|-------|-------------|
| **X-FACT** | ACL 2021 | Multilingual schema design, label taxonomy |
| **AVeriTeC** | NeurIPS 2023 | QA-pair evidence format |
| **RAV** | EMNLP 2025 | Agent architecture reference (future) |
| **ClaimVerAgents** | AICCSA 2025 | Multi-agent RAG baseline (future) |
| **UrduFactCheck** | 2025 | Low-resource methodology |
| **DEFAME** | 2024 | Multimodal verification (future) |

---

## Development Strategy

> **Decision D-0001**: Benchmark-first, not AI-first. Build the dataset before building AI agents.

We follow a phased approach:

```
Schema → Pilot scraper → Parser tests → Evidence layer → Validation
    → Small benchmark → Scale-up → Optional AI agents
```

All 14+ architectural decisions are logged in `log.txt` with rationale, alternatives considered, and paper references.

---

## Dependencies

```
pydantic >= 2.0       # Schema validation
requests >= 2.28      # HTTP downloads
beautifulsoup4 >= 4.12  # HTML parsing
lxml >= 4.9           # Fast XML/HTML parser
PyYAML >= 6.0         # Config files
pytest >= 7.0         # Testing
```

**No GPU. No LLMs. No AI. Pure data engineering.**

---

## Citation

```bibtex
@dataset{mifcb2026,
  title={Multilingual Indian Fact-Checking Benchmark (MIFCB)},
  author={Gaurav Kumar},
  year={2026},
  url={https://github.com/labhari1218-gif/Dataset}
}
```

---

## License

CC BY-SA 4.0 — Academic use with attribution.

---

*Target: ACL 2026 (Core A*) | ISL Lab, Data Science Department, IISER*
