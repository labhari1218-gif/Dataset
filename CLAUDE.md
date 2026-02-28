# CLAUDE.md - Multilingual Fact-Checking Pipeline Project

## Project Overview
Building a benchmark-quality multilingual fact-checking dataset for Indian languages targeting ACL/EMNLP/NAACL-level publication.

The project priority is:
1. benchmark schema
2. one-site pilot scraper
3. evidence and provenance storage
4. validation and tests
5. small benchmark release
6. scale to more sites and languages
7. optional advanced multi-agent orchestration later

This is NOT architecture-first. It is benchmark-first and reproducibility-first.

## Goals
1. Create a benchmark-quality multilingual fact-checking dataset for Indian languages
2. Define a rigorous schema for claims, verdicts, evidence, provenance, and metadata
3. Build one working pilot scraper/parser before scaling architecture
4. Support staged language expansion:
   - Stage 1: Hindi, Bengali, Telugu
   - Stage 2: Tamil, Marathi, Malayalam
   - Stage 3: Gujarati, Odia
   - Stage 4: Santali, Manipuri
5. Publish as a benchmark + evidence + evaluation paper at ACL/EMNLP/NAACL level

## Key Research Papers to Reference
- RAV (EMNLP 2025): Primary agent architecture reference
- AVeriTeC: QA-based evidence schema
- ClaimVerAgents: Multi-agent RAG baseline
- X-FACT: Multilingual schema design
- UrduFactCheck: Low-resource methodology

## Development Strategy

### Phase-first execution order
```text
Schema
  ->
Pilot scraper
  ->
Parser tests
  ->
Evidence/provenance layer
  ->
Validation
  ->
Small benchmark
  ->
Scale-up
  ->
Optional advanced agentization
```

### Optional future agent architecture

The 8-agent architecture is a future orchestration layer, not the first implementation milestone.

```
A1: Analyzer → A2: Resource → A3: Complexity → A4: Subclaim
      ↓
A5: Source → A6: Scraper → A7: Synthesizer → A8: Auditor
```

## Coding Standards
1. Use Python 3.10+ with type hints
2. Follow PEP 8 with Black formatting
3. During Milestone 1, do not create BaseAgent or any orchestration layer.
   Build modular pipeline components first under src/schema/, src/crawl/, src/parse/, and tests/.
   Agent classes are allowed only in later milestones after the pilot benchmark works.
4. Use Pydantic for data validation
5. Async/await for web scraping operations
6. Comprehensive logging to log.txt

## Directory Structure
```text
Hari_dataset/
├── .claude/
│   └── agents/
│       ├── code-generator.md
│       ├── decision-tracker.md
│       └── paper-analyzer.md
├── CLAUDE.md
├── README.md
├── log.txt
├── docs/
│   └── Multilingual_FactChecking_Implementation_Guide.docx
├── src/
│   ├── common/
│   ├── schema/
│   ├── crawl/
│   ├── parse/
│   ├── retrieve/
│   └── eval/
├── tests/
├── configs/
├── scripts/
├── data/
│   ├── raw/
│   ├── interim/
│   ├── processed/
│   └── manifests/
└── external/
    └── repos/
```

## Important Rules
1. ALWAYS log decisions to log.txt with timestamp, rationale, and paper references
2. Use opusplan mode for architecture decisions, sonnet for execution
3. Create checkpoints before major refactors
4. Reference research papers when making design decisions
5. Include error handling and retry logic in all scrapers
6. Test with 10 samples before full pipeline run

## Logging Format
```
[TIMESTAMP] [PHASE] [AGENT] [ACTION]
[DECISION] What was decided
[RATIONALE] Why this approach
[PAPER_REF] Research paper reference
```

## Model Usage
- Opus 4.6: Complex architecture, multi-file changes
- Sonnet 4.6: Daily coding, implementation
- Haiku 4.5: Subagents, exploration, file searches
- opusplan: Planning + execution hybrid

## Web Scraping Targets
1. Vishvas News (12 languages) - Priority 1
2. Fact Crescendo (10 languages) - Priority 1
3. BOOM Live (3 languages) - Priority 2
4. Factly (3 languages) - Priority 2
5. Alt News (2 languages) - Priority 3
6. Aaj Tak Fact Check (Hindi) - Priority 3
7. Youturn (Tamil) - Priority 4
8. Telugu Post (Telugu) - Priority 4

## Data Schema (AVeriTeC-style)
```python
class FactCheckClaim:
    claim_id: str
    claim_text: str
    claim_language: str  # ISO 639-1
    coarse_label: str    # From website
    fine_label: str      # LLM-derived
    evidence_qa_pairs: List[QAPair]
    source_url: str
    fact_check_url: str
    ...
```

## Commands Reference
- `/model opus` - Complex reasoning
- `/model sonnet` - Execution
- `/resume` - Restore context
- `/review` - Code review

## Current Phase
PHASE 1: Pilot benchmark implementation

## Next Tasks
1. Create project folders under src/, tests/, configs/, scripts/, and data/
2. Define benchmark schema in src/schema/
3. Create one pilot scraper for Vishvas News
4. Create one parser test and one schema validation test
5. Produce 20 schema-valid records with saved raw HTML
6. Log all decisions to log.txt

## Do Not Do Yet
- Do not implement the 8-agent system
- Do not add a second website
- Do not add multimodal support
- Do not download many repos unless needed for one implementation question
