"""
Verdict label taxonomy for the multilingual fact-checking benchmark.

9-label normalized taxonomy used across all scraping sites.
Raw (coarse) labels from each website are mapped to this Enum.
"""

from enum import Enum


class VerdictLabel(str, Enum):
    """Normalized verdict taxonomy for fact-check claims."""

    FALSE = "FALSE"
    MISLEADING = "MISLEADING"
    ALTERED = "ALTERED"
    OUT_OF_CONTEXT = "OUT_OF_CONTEXT"
    PARTIALLY_TRUE = "PARTIALLY_TRUE"
    TRUE = "TRUE"
    UNVERIFIABLE = "UNVERIFIABLE"
    AI_GENERATED = "AI_GENERATED"
    SATIRE = "SATIRE"
