"""
Pydantic schema for the multilingual fact-checking benchmark.

Schema versions:
  1.0 — Milestone 1 pilot fields (claim_id, claim_text, claim_language,
          coarse_label, normalized_label, source_url, fact_check_url, scraped_at)
  2.0 — Milestone 2 additions: QAPair, Provenance, evidence_qa_pairs (optional)
"""

from datetime import datetime
from hashlib import md5
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from src.schema.labels import VerdictLabel

SCHEMA_VERSION = "2.0"


# ---------------------------------------------------------------------------
# Milestone 2 additions
# ---------------------------------------------------------------------------

class QAPair(BaseModel):
    """
    A single evidence item in AVeriTeC-style QA format.

    question: the information need being addressed (e.g. "What is the original source?")
    answer:   what was found at source_url
    source_url: URL of the evidence page
    link_text: anchor text from the article (if available)
    evidence_type: classification of the evidence link
    """

    question: str = Field(description="The evidence question being answered")
    answer: str = Field(description="The answer found at source_url")
    source_url: str = Field(description="URL of the evidence source")
    link_text: str = Field(default="", description="Anchor text from the article")
    evidence_type: str = Field(
        default="reference",
        description="Type: original_claim | archive | social_media | reference | other",
    )

    @field_validator("source_url")
    @classmethod
    def validate_source_url(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("source_url must not be empty")
        return v.strip()


class Provenance(BaseModel):
    """
    Provenance metadata for reproducibility.

    html_hash:      SHA256 of the raw HTML file content
    parser_version: name of the parser module used
    scraped_at:     timestamp of the HTTP fetch
    """

    html_hash: str = Field(description="SHA256 hex digest of the raw saved HTML")
    parser_version: str = Field(description="Parser module identifier (e.g. 'vishvas_parser_v2')")
    scraped_at: datetime = Field(description="Timestamp of the HTTP fetch")


# ---------------------------------------------------------------------------
# Core claim model (M1 + M2 fields)
# ---------------------------------------------------------------------------

class FactCheckClaim(BaseModel):
    """A single fact-check record."""

    # M1 pilot fields
    claim_id: str = Field(description="Unique identifier derived from fact_check_url")
    claim_text: str = Field(description="Extracted headline or claim text")
    claim_language: str = Field(description="ISO 639-1 language code (e.g. 'hi', 'bn', 'te')")
    coarse_label: str = Field(description="Raw verdict label from the source website")
    normalized_label: VerdictLabel = Field(description="Normalized verdict from 9-label taxonomy")
    source_url: str = Field(description="URL of the original claim being fact-checked")
    fact_check_url: str = Field(description="URL of the fact-check article")
    scraped_at: datetime = Field(description="Timestamp when the article was scraped")
    schema_version: str = Field(default=SCHEMA_VERSION, description="Schema version")

    # M2 optional additions
    evidence_qa_pairs: list[QAPair] = Field(
        default_factory=list,
        description="AVeriTeC-style QA evidence pairs extracted from article body",
    )
    provenance: Optional[Provenance] = Field(
        default=None,
        description="Reproducibility provenance: HTML hash, parser version, scrape time",
    )

    @field_validator("claim_language")
    @classmethod
    def validate_language_code(cls, v: str) -> str:
        if len(v) != 2 or not v.isalpha():
            raise ValueError(f"claim_language must be a 2-letter ISO 639-1 code, got: {v!r}")
        return v.lower()

    @field_validator("claim_text")
    @classmethod
    def validate_claim_text_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("claim_text must not be empty")
        return v.strip()

    @field_validator("fact_check_url", "source_url")
    @classmethod
    def validate_url_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("URL field must not be empty")
        return v.strip()

    @classmethod
    def make_claim_id(cls, fact_check_url: str) -> str:
        """Generate a stable claim_id from the fact-check URL."""
        return md5(fact_check_url.encode()).hexdigest()[:16]
