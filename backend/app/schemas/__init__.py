"""Request and response models."""
from datetime import date, datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class LoginIn(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=200)


class UserOut(ORM):
    id: str
    email: str
    name: str
    role: str
    active: bool
    workspace_id: str


class MeOut(UserOut):
    workspace: str
    organization: str


class UserIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=320)
    name: str = Field(min_length=1, max_length=200)
    role: Literal["viewer", "analyst", "admin"]
    password: str = Field(min_length=10, max_length=72)


class UserPatch(BaseModel):
    role: Literal["viewer", "analyst", "admin"] | None = None
    active: bool | None = None


class DocumentOut(ORM):
    id: str
    title: str
    filename: str
    file_type: str
    file_size: int
    file_hash: str
    origin: str
    source_url: str | None
    source_identifier: str | None
    retrieved_at: datetime | None
    agency: str | None
    jurisdiction: str | None
    publication_date: date | None
    document_type: str | None
    facility_name: str | None
    company_name: str | None
    permit_number: str | None
    language: str | None
    page_count: int
    parser: str | None
    ocr_pages: int
    status: str
    error: str | None
    duplicate_uploads: int
    near_duplicate_of: str | None
    created_at: datetime
    signal_count: int = 0


class UploadResult(BaseModel):
    filename: str
    document: DocumentOut | None = None
    duplicate: bool = False
    error: str | None = None


class UrlIn(BaseModel):
    url: str = Field(max_length=2000)


class NodeOut(ORM):
    id: str
    parent_id: str | None
    position: int
    level: int
    heading: str
    text: str
    summary: str
    section_path: list[str]
    page_start: int
    page_end: int
    node_type: str
    entities: dict
    child_ids: list[str]


class EvidenceOut(ORM):
    id: str
    document_id: str
    node_id: str | None
    page: int
    section_heading: str
    section_path: list[str]
    quote: str
    char_start: int | None
    char_end: int | None
    verified: bool


class SignalOut(ORM):
    id: str
    document_id: str
    signal_type: str
    title: str
    summary: str
    facility_name: str | None
    company_name: str | None
    permit_number: str | None
    agency: str | None
    jurisdiction: str | None
    process_unit: str | None
    product: str | None
    previous_value: str | None
    new_value: str | None
    unit: str | None
    effective_date: date | None
    deadline: date | None
    publication_date: date | None
    impact_score: int
    impact_original: int
    impact_band: str
    impact_provisional: bool
    confidence: float
    review_status: str
    superseded: bool
    assigned_to: str | None
    created_at: datetime


class ReviewOut(ORM):
    id: str
    action: str
    from_status: str
    to_status: str
    reason: str
    changes: dict
    created_at: datetime
    reviewer: str | None = None


class SignalDetail(SignalOut):
    explanation: str
    conditions: list
    commercial_implications: str | None
    compliance_implications: str | None
    impact_components: list
    impact_rationale: str
    confidence_factors: list
    original_output: dict
    extraction_model: str
    prompt_version: str
    taxonomy_version: int
    trace_id: str | None
    evidence: list[EvidenceOut]
    document: DocumentOut | None = None
    reviews: list[ReviewOut] = []
    category_label: str | None = None
    assignee: str | None = None


class ReviewIn(BaseModel):
    action: Literal["approve", "reject", "needs_evidence", "escalate", "reopen", "comment", "assign"]
    reason: str = Field("", max_length=4000)
    assign_to: str | None = None


class SignalPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=3, max_length=4000)
    signal_type: str | None = None
    title: str | None = Field(None, min_length=1, max_length=500)
    summary: str | None = Field(None, min_length=1)
    facility_name: str | None = Field(None, max_length=300)
    company_name: str | None = Field(None, max_length=300)
    process_unit: str | None = Field(None, max_length=300)
    product: str | None = Field(None, max_length=300)
    previous_value: str | None = Field(None, max_length=100)
    new_value: str | None = Field(None, max_length=100)
    unit: str | None = Field(None, max_length=100)
    effective_date: date | None = None
    deadline: date | None = None
    impact_score: int | None = Field(None, ge=0, le=100)


class ResearchIn(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    conversation_id: str | None = None
    document_ids: list[str] | None = None
    jurisdiction: str | None = None
    date_from: date | None = None
    date_to: date | None = None


class RetrievalIn(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    document_id: str | None = None
    category: str | None = None
    top_k: int = Field(6, ge=1, le=20)


class EvalIn(BaseModel):
    dataset_id: str
    k: int = Field(5, ge=1, le=10)
    note: str = Field("", max_length=200)


class SourcePatch(BaseModel):
    config: dict[str, Any]


class TaxonomyIn(BaseModel):
    content: dict[str, Any]
    note: str = Field(min_length=3, max_length=500)


class Weights(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scale: float = Field(ge=0, le=1)
    commercial: float = Field(ge=0, le=1)
    severity: float = Field(ge=0, le=1)
    time: float = Field(ge=0, le=1)


class Bands(BaseModel):
    model_config = ConfigDict(extra="forbid")
    critical: int = Field(ge=1, le=100)
    high: int = Field(ge=1, le=100)
    medium: int = Field(ge=1, le=100)


class ScoringIn(BaseModel):
    weights: Weights
    bands: Bands
    provisional_below_confidence: float = Field(ge=0, le=1)


class RetrievalConfigIn(BaseModel):
    top_k: int = Field(ge=1, le=20)
    candidates: int = Field(ge=5, le=100)
    rrf_k: int = Field(ge=1, le=200)
    rerank: bool
    min_relevance: float = Field(ge=-15, le=15)
    vectorless_min_score: float = Field(ge=0, le=50)
    vectorless_top_k: int = Field(ge=1, le=20)


class WorkspacePatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    scoring: ScoringIn | None = None
    retrieval: RetrievalConfigIn | None = None
