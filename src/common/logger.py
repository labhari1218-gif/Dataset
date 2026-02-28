"""
Decision logger for the multilingual fact-checking pipeline.

Appends human-readable structured entries to log.txt.
Runtime scraper/parser output goes to console only.

Usage:
    from src.common.logger import log_decision

    log_decision(
        phase="PHASE1",
        component="SCHEMA",
        action="CREATE",
        decision_id="D-0002",
        decision="Created pilot schema",
        rationale="Schema-first ensures downstream contract",
        code_file="src/schema/models.py",
        status="implemented",
        next_steps="Build scraper",
        rollback_plan="Revert models.py",
    )
"""

import sys
from datetime import datetime
from pathlib import Path

LOG_FILE = Path(__file__).parents[2] / "log.txt"


def log_decision(
    *,
    phase: str,
    component: str,
    action: str,
    decision_id: str,
    decision: str,
    rationale: str,
    code_file: str = "",
    paper_ref: str = "",
    alternatives: str = "",
    logic: str = "",
    status: str = "implemented",
    next_steps: str = "",
    rollback_plan: str = "",
) -> None:
    """Append a structured decision entry to log.txt."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        f"\n[{timestamp}] [{phase}] [{component}] [{action}]",
        f"[DECISION_ID] {decision_id}",
        f"[DECISION] {decision}",
        f"[RATIONALE] {rationale}",
    ]
    if alternatives:
        lines.append(f"[ALTERNATIVES] {alternatives}")
    if paper_ref:
        lines.append(f"[PAPER_REF] {paper_ref}")
    if code_file:
        lines.append(f"[CODE_FILE] {code_file}")
    if logic:
        lines.append(f"[LOGIC] {logic}")
    lines.append(f"[STATUS] {status}")
    if next_steps:
        lines.append(f"[NEXT_STEPS] {next_steps}")
    if rollback_plan:
        lines.append(f"[ROLLBACK_PLAN] {rollback_plan}")
    lines.append("---")

    entry = "\n".join(lines) + "\n"

    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(entry)

    print(f"[LOG] {decision_id}: {decision}", file=sys.stderr)
