from typing import Literal

from pydantic import BaseModel, Field

PROMPT_VERSION = "extract-1.0"
RULES_VERSION = "rules-1.0"


class Quote(BaseModel):
    node_id: str
    page: int
    quote: str


class Candidate(BaseModel):
    """What an extractor may assert. Unknown facts stay null."""

    signal_type: str
    title: str
    summary: str
    explanation: str = ""
    process_unit: str | None = None
    product: str | None = None
    previous_value: str | None = None
    new_value: str | None = None
    unit: str | None = None
    effective_date: str | None = None
    deadline: str | None = None
    conditions: list[str] = Field(default_factory=list)
    commercial_implications: str | None = None
    compliance_implications: str | None = None
    status: Literal["final", "proposed"] = "final"
    quotes: list[Quote] = Field(default_factory=list)
    trigger_count: int = 1


class CandidateList(BaseModel):
    signals: list[Candidate]
