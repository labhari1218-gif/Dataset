# Datasheet for Dataset: Multilingual Indian Fact-Checking Benchmark (MIFCB)

> Following the *Datasheets for Datasets* framework (Gebru et al., 2021) and ACL dataset documentation guidelines.

---

## Motivation

**Q: For what purpose was the dataset created?**

MIFCB was created to address the absence of a benchmark-quality multilingual fact-checking resource for Indian languages. Existing benchmarks (X-FACT, AVeriTeC) cover only English or a small number of Indian languages and lack structured evidence (QA-pair provenance). MIFCB provides:

- Claim texts in 7 Indian languages (Hindi, Bengali, Telugu, Tamil, Marathi, Malayalam, English)
- Normalized verdict labels drawn from a 9-label taxonomy
- Structured QA-pair evidence with source URLs
- Provenance metadata (raw HTML hash, parser version, scrape timestamp)

The dataset supports research in multilingual claim verification, evidence-grounded fact-checking, and low-resource NLP for Indian languages.

**Q: Who created the dataset and on whose behalf?**

Created by Hari Gorantla as part of a benchmark research project targeting ACL/EMNLP/NAACL-level publication (2026). The pipeline is implemented in the `multilingual-factcheck` repository.

**Q: Who funded the creation?**

Independent research project. No external funding. Computational costs were minimal (no GPU training required for baseline evaluation).

---

## Composition

**Q: What do the instances represent?**

Each instance is one fact-check article scraped from an Indian-language fact-checking website. It contains:

| Field | Description |
|-------|-------------|
| `claim_id` | SHA256 hash of `source_url` (unique identifier) |
| `claim_text` | Extracted claim headline/text being fact-checked |
| `claim_language` | ISO 639-1 language code |
| `coarse_label` | Raw verdict string from the source website |
| `normalized_label` | Mapped to 9-label taxonomy (see below) |
| `source_url` | URL of the original fact-check article |
| `fact_check_url` | Same as source_url (fact-check articles contain both) |
| `scraped_at` | ISO 8601 timestamp of scrape |
| `schema_version` | Dataset schema version (`"2.0"`) |
| `evidence_qa_pairs` | List of QA pairs with `question`, `answer`, `source_url` |
| `provenance` | `{html_hash, parser_version, scraped_at}` |

**Q: How many instances are there?**

**1,227 records** (as of v0.2 manifest, scraped 2026-02-28 to 2026-03-01).

**Q: Language distribution:**

| Language | Code | Count | Site(s) |
|----------|------|-------|---------|
| Hindi | hi | 205 | Vishvas News |
| Bengali | bn | 202 | Vishvas News |
| Telugu | te | 215 | Vishvas News |
| Tamil | ta | 200 | Fact Crescendo |
| Marathi | mr | 200 | Fact Crescendo |
| Malayalam | ml | 200 | Fact Crescendo |
| English | en | 5 | Vishvas News |
| **Total** | | **1,227** | |

**Q: Verdict label distribution:**

| Label | Count | % | Meaning |
|-------|-------|---|---------|
| FALSE | 894 | 72.9% | Claim is false |
| MISLEADING | 173 | 14.1% | Claim is misleading but not entirely false |
| UNVERIFIABLE | 119 | 9.7% | Insufficient evidence to verify |
| ALTERED | 27 | 2.2% | Media has been digitally manipulated |
| PARTIALLY_TRUE | 10 | 0.8% | Partially accurate |
| SATIRE | 2 | 0.2% | Satirical content misidentified as news |
| TRUE | 2 | 0.2% | Claim is accurate |

> **Note on label skew:** The FALSE-dominance (72.9%) reflects the real-world distribution of fact-check article verdicts at Indian fact-checking organizations. This is consistent with X-FACT (2021), which reports similar skew across multilingual fact-checking datasets. We report both accuracy and macro-F1 to account for this skew.

**Q: Source distribution:**

| Site | Count | Languages |
|------|-------|-----------|
| Vishvas News | 627 | hi, bn, te, en |
| Fact Crescendo | 600 | ta, mr, ml |
| **Total** | **1,227** | 7 languages |

**Q: Is there any missing data?**

- English records (n=5) are underrepresented; intentionally included as supplementary.
- Evidence QA pairs: **100% coverage** (all 1,227 records have ≥1 QA pair).
- Average 4.71 QA pairs per record (median: 5.0).

**Q: Does the dataset contain data that might be considered confidential?**

No. All data is scraped from publicly available fact-check articles. Claim texts are viral rumors/claims that have already been publicly published and fact-checked.

**Q: Does the dataset contain offensive content?**

Claims in the dataset represent real viral misinformation (false news about politics, public health, natural disasters). Some claims involve sensitive topics (religious/communal misinformation, pandemic misinformation). They are presented for research purposes without endorsement.

---

## Collection Process

**Q: How was the data collected?**

Data was scraped from two fact-checking websites using custom Python scrapers:

1. **Vishvas News** (`vishvasnews.com`) — XML sitemaps → individual article HTML → BeautifulSoup parser extracting claim from `ul.claim-review` blocks.
2. **Fact Crescendo** (subdomain-based: `bangla.factcrescendo.com`, etc.) — XML sitemap pagination (`post-sitemap{n}.xml`) → article HTML → container div parser.

**Q: What scraping mechanisms were used?**

- Sitemap-based URL discovery (no crawling of article listings)
- Rate-limited HTTP requests (2.0 s delay between requests, randomized ±0.5 s)
- Raw HTML saved to `data/raw/{site}/` alongside every processed record
- Provenance: SHA256 hash of raw HTML stored in each record's `provenance.html_hash`

**Q: Over what time period was data collected?**

2026-02-28 to 2026-03-01 (initial collection). Articles span the publication history of both sites (approximately 2018–2026).

**Q: Was any ethical review performed?**

The scraping complies with the `robots.txt` of both sites (no disallow for research crawlers). Scraped content is publicly available. No personal data is collected. Rate limiting prevents server burden.

---

## Preprocessing / Cleaning / Labeling

**Q: What preprocessing was done?**

1. **Verdict normalization:** Raw verdict strings (e.g., "False", "Misleading", "Mixture") mapped to the 9-label `VerdictLabel` taxonomy using site-specific label maps in `src/parse/base_parser.py`.
2. **Language detection:** Primary: HTML `lang` attribute. Fallback: URL path segment or `FC_META` HTML comment (Fact Crescendo).
3. **Deduplication:** SHA256 hash of `(claim_text + fact_check_url)` — 0 duplicates found across 1,227 records.
4. **Schema validation:** All records validated against Pydantic `FactCheckClaim` v2.0 schema before writing to `data/processed/`.

**Q: Was the raw data saved?**

Yes. For every processed record, the raw HTML is preserved in `data/raw/{site}/{claim_id}.html`.

**Q: What is the 9-label taxonomy?**

| Label | Description |
|-------|-------------|
| FALSE | Claim is factually false |
| MISLEADING | Claim is misleading but not entirely false |
| PARTIALLY_TRUE | Claim is partially accurate |
| TRUE | Claim is accurate |
| ALTERED | Image/video has been digitally manipulated |
| OUT_OF_CONTEXT | Real media used in misleading context |
| AI_GENERATED | Content is AI-generated |
| SATIRE | Satire misidentified as genuine news |
| UNVERIFIABLE | Insufficient evidence to make a determination |

**Q: Were spot-checks performed?**

Yes. 50 records (stratified across hi/bn/te) were manually reviewed in Gate 3. Results: 0 issues found. All claim texts, language codes, and verdict labels confirmed accurate.

---

## Uses

**Q: What tasks can this dataset be used for?**

- Multilingual claim verification / fact-checking
- Cross-lingual transfer learning for low-resource Indian languages
- Evidence retrieval for claim verification (QA-pair evidence)
- Verdict label classification (multi-class, 7 labels active in v0.2)
- Benchmarking retrieval-augmented verification systems

**Q: Has the dataset been used for any tasks already?**

Baseline evaluation (v0.2 split, seed=42, 80/10/10 stratified by label):

| Baseline | Accuracy | Macro F1 | Notes |
|----------|----------|----------|-------|
| Majority (FALSE) | 71.77% | 0.1194 | Always predicts FALSE |
| Random (label-weighted) | 57.26% | 0.1524 | |
| BM25 Nearest-Neighbour | 64.52% | **0.2124** | Retrieval, no fine-tuning |
| Zero-shot LLM (Claude Haiku) | — | — | Infrastructure ready; API key required |

For comparison: X-FACT (ACL 2021) best supervised (mBERT fine-tuned): macro F1 = 0.234 on 25 languages. MIFCB BM25 achieves 0.2124 without any training, on 7 Indian languages.

**Q: Is there anything about the dataset composition that might impact future uses?**

- Label skew (72.9% FALSE) — use macro-F1 as primary metric, not accuracy.
- English records (n=5) are insufficient for English-only evaluation.
- Evidence QA pairs are extracted from citations in article body, not human-authored.

**Q: Are there tasks the dataset should not be used for?**

- Do not use verdict labels as ground truth for automated content moderation without human review.
- Do not use claim texts as a list of "confirmed false information" for automated blocking — context and provenance must be considered.

---

## Distribution

**Q: How will the dataset be distributed?**

- **HuggingFace Hub:** `gaurav2212345/multilingual-indian-factcheck` (public dataset repository)
- **GitHub:** Versioned manifests in `data/manifests/` with SHA256 hashes
- **License:** CC BY 4.0 (dataset). MIT (code).

**Q: Will the dataset be distributed under a copyright license?**

- Dataset: [Creative Commons Attribution 4.0 (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/)
- Source articles remain the intellectual property of Vishvas News and Fact Crescendo. This dataset is a structured derivative under fair use for research purposes.

**Q: When will the dataset be distributed?**

Targeting public release alongside ACL 2026 paper submission (submission deadline: ~February 2026).

---

## Maintenance

**Q: Who is maintaining the dataset?**

Hari Gorantla. Contact via GitHub Issues in the `multilingual-factcheck` repository.

**Q: How can users report errors or issues?**

File a GitHub Issue with: the `claim_id`, the observed error, and the correct value.

**Q: Will the dataset be updated?**

Planned updates:
- v0.3: Expand Vishvas News coverage for Gujarati, Odia (Stage 3 languages)
- v0.4: Add BOOM Live (English, Hindi, Bengali) + Factly (Telugu)
- v1.0: ≥5,000 records across ≥8 languages with inter-annotator agreement scores

**Q: If the dataset becomes unavailable from the original source, what happens?**

Raw HTML is preserved in `data/raw/`. The SHA256 hash in `provenance.html_hash` allows verification of data integrity. A snapshot of the raw HTML will be archived alongside the dataset.

---

## Version History

| Version | Records | Languages | Sites | Date |
|---------|---------|-----------|-------|------|
| v0.1 | 627 | 3 (hi, bn, te) | 1 (Vishvas) | 2026-02-28 |
| v0.2 | 1,227 | 7 (hi, bn, te, ta, mr, ml, en) | 2 (Vishvas + FC) | 2026-03-01 |

---

## References

- Gebru et al. (2021). *Datasheets for Datasets.* Communications of the ACM.
- Gupta et al. (2021). *X-FACT: A New Benchmark Dataset for Multilingual Fact Checking.* ACL 2021.
- Schlichtkrull et al. (2023). *AVeriTeC: A Dataset for Real-world Claim Verification with Evidence from the Web.* NeurIPS 2023.
