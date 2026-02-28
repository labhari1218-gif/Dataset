# Multilingual Fact-Checking Pipeline - Quick Start Guide

## Overview
This project builds a benchmark-quality multilingual fact-checking dataset for Indian languages.

The development strategy is benchmark-first:
1. schema
2. one-site pilot
3. parser + validation tests
4. evidence/provenance
5. small benchmark release
6. scale-up
7. optional advanced agent orchestration

## Files Included

### 📄 Multilingual_FactChecking_Implementation_Guide.docx
Comprehensive 15-page guide containing:
- 50+ research paper summaries
- Agent architecture design
- Claude Code automation strategies
- Implementation timeline
- Publication strategy

### 📝 log.txt
Decision tracking template for Claude Code sessions:
- Structured log format
- Project context
- Label taxonomy
- Agent definitions

### 📋 CLAUDE.md
Project context file for Claude Code:
- Goals and objectives
- Coding standards
- Directory structure
- Model usage guide

### 🤖 .claude/agents/
Custom agent definitions:
- `paper-analyzer.md` - Research paper analysis
- `code-generator.md` - Code generation with logging
- `decision-tracker.md` - Decision tracking

## How to Use with Claude Code

### 1. Setup Project
```bash
# Clone/copy this directory to your workspace
cd multilingual_factcheck_project

# Claude Code will automatically read CLAUDE.md for context
```

### 2. Start Claude Code
```bash
# In terminal, start Claude Code
claude

# Claude will load CLAUDE.md and understand project context
```

### 3. Model Selection
```
/model opusplan    # For planning (recommended for architecture)
/model sonnet      # For daily coding
/model opus        # For complex reasoning
```

### 4. Use Custom Agents
```
# Ask Claude to use specific agents
"Use the paper-analyzer agent to analyze AVeriTeC paper"
"Use the code-generator to create the A1 Analyzer agent"
"Use the decision-tracker to log today's progress"
```

### 5. Approval Mode
During Milestone 1:
- Do NOT use full auto-accept
- Approve schema changes manually
- Approve scraper logic manually
- Approve any folder restructuring manually

Auto-accept should only be considered after the pilot pipeline is stable.

## First Tasks to Complete

### Milestone 1: Pilot benchmark pipeline
- [ ] Create `src/`, `tests/`, `configs/`, `scripts/`, and `data/` folders
- [ ] Create schema models under `src/schema/`
- [ ] Create one Vishvas News pilot scraper under `src/crawl/`
- [ ] Create one parser under `src/parse/`
- [ ] Add one schema validation test
- [ ] Add one parser extraction test
- [ ] Save raw HTML in `data/raw/`
- [ ] Output 20 schema-valid records to `data/interim/`

### Postpone until Milestone 1 works
- [ ] 8-agent architecture
- [ ] second website
- [ ] multimodal support
- [ ] bulk paper downloading

## Master Planning Rule

Before any implementation beyond Milestone 1, create and approve a full project roadmap that includes:
- site prioritization
- milestone dependencies
- approval gates
- logging strategy
- repo-intake policy
- publication-oriented evaluation plan

Do not start coding Phase 2+ from an implicit plan.

## Research Papers to Read First

Read first, do not bulk-download everything:

1. AVeriTeC - evidence structure inspiration
2. X-FACT - multilingual schema inspiration
3. UrduFactCheck - low-resource implementation inspiration
4. one retrieval baseline paper
5. one multimodal paper

Only download a repo or paper if it answers a current implementation question.

## Key Commands

| Command | Purpose |
|---------|---------|
| `/model opus` | Complex reasoning |
| `/model sonnet` | Code execution |
| `/resume` | Restore context |
| `/review` | Code review |
| `!python script.py` | Run Python script |

## Support
- Project target: ACL 2026 (Core A*)
- Languages: Hindi, Bengali, Telugu, Tamil, Marathi, Malayalam, Gujarati, Odia, Santali, Manipuri
- Websites: Vishvas News, Fact Crescendo, BOOM Live, Factly, Alt News, Aaj Tak, Youturn, Telugu Post

---
Created: 2026-02-28 | Version: 2.0
