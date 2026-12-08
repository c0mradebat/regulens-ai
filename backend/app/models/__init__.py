"""SQLAlchemy models. Tenant-owned rows carry workspace_id."""
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, Entity, UTCDateTime, utcnow


def fk(target: str, *, nullable=False, ondelete="CASCADE"):
    return mapped_column(String(32), ForeignKey(target, ondelete=ondelete), nullable=nullable, index=True)


# ---------------------------------------------------------------- tenancy
class Organization(Entity, Base):
    __tablename__ = "organizations"
    name: Mapped[str] = mapped_column(String(200), unique=True)


class Workspace(Entity, Base):
    __tablename__ = "workspaces"
    organization_id: Mapped[str] = fk("organizations.id")
    name: Mapped[str] = mapped_column(String(200))
    settings: Mapped[dict] = mapped_column(JSON, default=dict)  # retrieval + scoring overrides


class User(Entity, Base):
    __tablename__ = "users"
    workspace_id: Mapped[str] = fk("workspaces.id")
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20), default="analyst")  # admin|analyst|viewer
    password_hash: Mapped[str] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


# ---------------------------------------------------------------- documents
class Document(Entity, Base):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("workspace_id", "file_hash", name="uq_document_hash"),)
    workspace_id: Mapped[str] = fk("workspaces.id")
    title: Mapped[str] = mapped_column(String(500))
    filename: Mapped[str] = mapped_column(String(300))
    file_type: Mapped[str] = mapped_column(String(10))
    file_hash: Mapped[str] = mapped_column(String(64), index=True)
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    storage_key: Mapped[str] = mapped_column(String(300))
    origin: Mapped[str] = mapped_column(String(20), default="imported")  # official|imported|synthetic
    source_url: Mapped[str | None] = mapped_column(Text)
    source_identifier: Mapped[str | None] = mapped_column(String(200))
    retrieved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    agency: Mapped[str | None] = mapped_column(String(300), index=True)
    jurisdiction: Mapped[str | None] = mapped_column(String(200), index=True)
    publication_date: Mapped[date | None] = mapped_column(Date)
    document_type: Mapped[str | None] = mapped_column(String(80))
    facility_name: Mapped[str | None] = mapped_column(String(300))
    company_name: Mapped[str | None] = mapped_column(String(300))
    permit_number: Mapped[str | None] = mapped_column(String(100), index=True)
    language: Mapped[str | None] = mapped_column(String(10))
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    parser: Mapped[str | None] = mapped_column(String(40))
    ocr_pages: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(30), default="uploaded", index=True)
    error: Mapped[str | None] = mapped_column(Text)
    duplicate_uploads: Mapped[int] = mapped_column(Integer, default=0)
    near_duplicate_of: Mapped[str | None] = mapped_column(String(32))
    meta: Mapped[dict] = mapped_column(JSON, default=dict)


class DocumentVersion(Entity, Base):
    """One parse of a document. Intermediate artifacts live in storage under artifact_prefix."""

    __tablename__ = "document_versions"
    document_id: Mapped[str] = fk("documents.id")
    version: Mapped[int] = mapped_column(Integer, default=1)
    file_hash: Mapped[str] = mapped_column(String(64))
    parser: Mapped[str] = mapped_column(String(40))
    markdown_key: Mapped[str | None] = mapped_column(String(300))
    tree_key: Mapped[str | None] = mapped_column(String(300))


class DocumentPage(Entity, Base):
    __tablename__ = "document_pages"
    __table_args__ = (UniqueConstraint("document_id", "number", name="uq_page"),)
    document_id: Mapped[str] = fk("documents.id")
    number: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text, default="")
    ocr: Mapped[bool] = mapped_column(Boolean, default=False)


class DocumentNode(Entity, Base):
    __tablename__ = "document_nodes"
    document_id: Mapped[str] = fk("documents.id")
    parent_id: Mapped[str | None] = fk("document_nodes.id", nullable=True)
    position: Mapped[int] = mapped_column(Integer)  # preorder
    level: Mapped[int] = mapped_column(Integer)
    heading: Mapped[str] = mapped_column(String(500))
    text: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    section_path: Mapped[list] = mapped_column(JSON, default=list)
    page_start: Mapped[int] = mapped_column(Integer)
    page_end: Mapped[int] = mapped_column(Integer)
    node_type: Mapped[str] = mapped_column(String(40), default="section")
    entities: Mapped[dict] = mapped_column(JSON, default=dict)
    child_ids: Mapped[list] = mapped_column(JSON, default=list)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)  # segments: [{page, text, kind}], tables


class DocumentChunk(Entity, Base):
    __tablename__ = "document_chunks"
    workspace_id: Mapped[str] = fk("workspaces.id")
    document_id: Mapped[str] = fk("documents.id")
    node_id: Mapped[str] = fk("document_nodes.id")
    position: Mapped[int] = mapped_column(Integer)
    page: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)


# ---------------------------------------------------------------- taxonomy
class SignalTaxonomy(Entity, Base):
    __tablename__ = "signal_taxonomies"
    workspace_id: Mapped[str] = fk("workspaces.id")
    name: Mapped[str] = mapped_column(String(200))
    active_version_id: Mapped[str | None] = mapped_column(String(32))


class TaxonomyVersion(Entity, Base):
    __tablename__ = "taxonomy_versions"
    __table_args__ = (UniqueConstraint("taxonomy_id", "version", name="uq_taxonomy_version"),)
    taxonomy_id: Mapped[str] = fk("signal_taxonomies.id")
    version: Mapped[int] = mapped_column(Integer)
    content: Mapped[dict] = mapped_column(JSON)
    note: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str | None] = mapped_column(String(32))


# ---------------------------------------------------------------- reference entities
class Agency(Entity, Base):
    __tablename__ = "agencies"
    workspace_id: Mapped[str] = fk("workspaces.id")
    name: Mapped[str] = mapped_column(String(300))
    normalized: Mapped[str] = mapped_column(String(300), index=True)
    aliases: Mapped[list] = mapped_column(JSON, default=list)


class Company(Entity, Base):
    __tablename__ = "companies"
    workspace_id: Mapped[str] = fk("workspaces.id")
    name: Mapped[str] = mapped_column(String(300))
    normalized: Mapped[str] = mapped_column(String(300), index=True)
    aliases: Mapped[list] = mapped_column(JSON, default=list)


class Facility(Entity, Base):
    __tablename__ = "facilities"
    workspace_id: Mapped[str] = fk("workspaces.id")
    company_id: Mapped[str | None] = fk("companies.id", nullable=True, ondelete="SET NULL")
    name: Mapped[str] = mapped_column(String(300))
    normalized: Mapped[str] = mapped_column(String(300), index=True)
    aliases: Mapped[list] = mapped_column(JSON, default=list)
    jurisdiction: Mapped[str | None] = mapped_column(String(200))


class Permit(Entity, Base):
    __tablename__ = "permits"
    __table_args__ = (UniqueConstraint("workspace_id", "number", name="uq_permit"),)
    workspace_id: Mapped[str] = fk("workspaces.id")
    facility_id: Mapped[str | None] = fk("facilities.id", nullable=True, ondelete="SET NULL")
    agency_id: Mapped[str | None] = fk("agencies.id", nullable=True, ondelete="SET NULL")
    number: Mapped[str] = mapped_column(String(100))


# ---------------------------------------------------------------- signals
class RegulatorySignal(Entity, Base):
    __tablename__ = "regulatory_signals"
    __table_args__ = (UniqueConstraint("document_id", "fingerprint", name="uq_signal_fingerprint"),)
    workspace_id: Mapped[str] = fk("workspaces.id")
    document_id: Mapped[str] = fk("documents.id")
    facility_id: Mapped[str | None] = fk("facilities.id", nullable=True, ondelete="SET NULL")
    company_id: Mapped[str | None] = fk("companies.id", nullable=True, ondelete="SET NULL")
    trace_id: Mapped[str | None] = mapped_column(String(32))
    fingerprint: Mapped[str] = mapped_column(String(64))
    signal_type: Mapped[str] = mapped_column(String(50), index=True)
    title: Mapped[str] = mapped_column(String(500))
    # facts
    summary: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str] = mapped_column(Text, default="")
    facility_name: Mapped[str | None] = mapped_column(String(300), index=True)
    company_name: Mapped[str | None] = mapped_column(String(300))
    permit_number: Mapped[str | None] = mapped_column(String(100))
    agency: Mapped[str | None] = mapped_column(String(300))
    jurisdiction: Mapped[str | None] = mapped_column(String(200), index=True)
    process_unit: Mapped[str | None] = mapped_column(String(300))
    product: Mapped[str | None] = mapped_column(String(300))
    previous_value: Mapped[str | None] = mapped_column(String(100))
    new_value: Mapped[str | None] = mapped_column(String(100))
    unit: Mapped[str | None] = mapped_column(String(100))
    effective_date: Mapped[date | None] = mapped_column(Date)
    deadline: Mapped[date | None] = mapped_column(Date)
    publication_date: Mapped[date | None] = mapped_column(Date, index=True)
    conditions: Mapped[list] = mapped_column(JSON, default=list)
    # interpretation, always labelled as such
    commercial_implications: Mapped[str | None] = mapped_column(Text)
    compliance_implications: Mapped[str | None] = mapped_column(Text)
    # scores
    impact_score: Mapped[int] = mapped_column(Integer, default=0, index=True)
    impact_original: Mapped[int] = mapped_column(Integer, default=0)
    impact_band: Mapped[str] = mapped_column(String(10), default="low", index=True)
    impact_provisional: Mapped[bool] = mapped_column(Boolean, default=False)
    impact_components: Mapped[list] = mapped_column(JSON, default=list)
    impact_rationale: Mapped[str] = mapped_column(Text, default="")
    confidence: Mapped[float] = mapped_column(Float, default=0)
    confidence_factors: Mapped[list] = mapped_column(JSON, default=list)
    # provenance
    original_output: Mapped[dict] = mapped_column(JSON, default=dict)  # immutable AI output
    extraction_model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(50))
    taxonomy_version: Mapped[int] = mapped_column(Integer)
    review_status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    assigned_to: Mapped[str | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    superseded: Mapped[bool] = mapped_column(Boolean, default=False)

    evidence: Mapped[list["EvidenceReference"]] = relationship(
        order_by="EvidenceReference.position", cascade="all, delete-orphan", passive_deletes=True
    )


class EvidenceReference(Entity, Base):
    __tablename__ = "evidence_references"
    signal_id: Mapped[str] = fk("regulatory_signals.id")
    document_id: Mapped[str] = fk("documents.id")
    node_id: Mapped[str | None] = fk("document_nodes.id", nullable=True, ondelete="SET NULL")
    position: Mapped[int] = mapped_column(Integer, default=0)
    page: Mapped[int] = mapped_column(Integer)
    section_heading: Mapped[str] = mapped_column(String(500))
    section_path: Mapped[list] = mapped_column(JSON, default=list)
    quote: Mapped[str] = mapped_column(Text)
    char_start: Mapped[int | None] = mapped_column(Integer)
    char_end: Mapped[int | None] = mapped_column(Integer)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)


class RegulatoryObligation(Entity, Base):
    __tablename__ = "regulatory_obligations"
    workspace_id: Mapped[str] = fk("workspaces.id")
    document_id: Mapped[str] = fk("documents.id")
    node_id: Mapped[str | None] = fk("document_nodes.id", nullable=True, ondelete="SET NULL")
    facility_name: Mapped[str | None] = mapped_column(String(300))
    text: Mapped[str] = mapped_column(Text)
    page: Mapped[int] = mapped_column(Integer)
    deadline: Mapped[date | None] = mapped_column(Date)


class Review(Entity, Base):
    __tablename__ = "reviews"
    signal_id: Mapped[str] = fk("regulatory_signals.id")
    reviewer_id: Mapped[str | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    action: Mapped[str] = mapped_column(String(40))
    from_status: Mapped[str] = mapped_column(String(30))
    to_status: Mapped[str] = mapped_column(String(30))
    reason: Mapped[str] = mapped_column(Text, default="")
    changes: Mapped[dict] = mapped_column(JSON, default=dict)  # {field: {from, to}}


class AnalystFeedback(Entity, Base):
    """Corrections kept for offline prompt/taxonomy work. Never applied automatically."""

    __tablename__ = "analyst_feedback"
    workspace_id: Mapped[str] = fk("workspaces.id")
    signal_id: Mapped[str] = fk("regulatory_signals.id")
    user_id: Mapped[str | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    kind: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    taxonomy_version: Mapped[int] = mapped_column(Integer)
    prompt_version: Mapped[str] = mapped_column(String(50))


# ---------------------------------------------------------------- graph
class GraphEntity(Entity, Base):
    __tablename__ = "graph_entities"
    __table_args__ = (UniqueConstraint("workspace_id", "label", "key", name="uq_graph_entity"),)
    workspace_id: Mapped[str] = fk("workspaces.id")
    label: Mapped[str] = mapped_column(String(40), index=True)
    key: Mapped[str] = mapped_column(String(300))
    name: Mapped[str] = mapped_column(String(500))
    props: Mapped[dict] = mapped_column(JSON, default=dict)


class GraphRelation(Entity, Base):
    __tablename__ = "graph_relations"
    __table_args__ = (UniqueConstraint("source_id", "target_id", "type", name="uq_graph_relation"),)
    workspace_id: Mapped[str] = fk("workspaces.id")
    source_id: Mapped[str] = fk("graph_entities.id")
    target_id: Mapped[str] = fk("graph_entities.id")
    type: Mapped[str] = mapped_column(String(40), index=True)
    evidence: Mapped[list] = mapped_column(JSON, default=list)  # [{document_id, page, quote}]


# ---------------------------------------------------------------- research
class Conversation(Entity, Base):
    __tablename__ = "conversations"
    workspace_id: Mapped[str] = fk("workspaces.id")
    user_id: Mapped[str] = fk("users.id")
    title: Mapped[str] = mapped_column(String(300))


class Message(Entity, Base):
    __tablename__ = "messages"
    conversation_id: Mapped[str] = fk("conversations.id")
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)


# ---------------------------------------------------------------- evaluation
class EvaluationDataset(Entity, Base):
    __tablename__ = "evaluation_datasets"
    workspace_id: Mapped[str] = fk("workspaces.id")
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    items: Mapped[list] = mapped_column(JSON)


class EvaluationRun(Entity, Base):
    __tablename__ = "evaluation_runs"
    workspace_id: Mapped[str] = fk("workspaces.id")
    dataset_id: Mapped[str] = fk("evaluation_datasets.id")
    status: Mapped[str] = mapped_column(String(20), default="queued")
    config: Mapped[dict] = mapped_column(JSON, default=dict)  # versions + parameters
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    regressions: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[float | None] = mapped_column(Float)


class EvaluationResult(Entity, Base):
    __tablename__ = "evaluation_results"
    run_id: Mapped[str] = fk("evaluation_runs.id")
    item_id: Mapped[str] = mapped_column(String(60))
    strategy: Mapped[str] = mapped_column(String(30))
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)


# ---------------------------------------------------------------- operations
class ProcessingJob(Entity, Base):
    __tablename__ = "processing_jobs"
    workspace_id: Mapped[str] = fk("workspaces.id")
    document_id: Mapped[str | None] = fk("documents.id", nullable=True)
    kind: Mapped[str] = mapped_column(String(30))
    args: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class ExecutionTrace(Entity, Base):
    __tablename__ = "execution_traces"
    workspace_id: Mapped[str] = fk("workspaces.id")
    document_id: Mapped[str | None] = fk("documents.id", nullable=True)
    kind: Mapped[str] = mapped_column(String(30), index=True)  # document|research|review|retrieval
    name: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20), default="running", index=True)
    duration_ms: Mapped[float | None] = mapped_column(Float)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    stages: Mapped[list["TraceStage"]] = relationship(order_by="TraceStage.position", passive_deletes=True)


class TraceStage(Entity, Base):
    __tablename__ = "trace_stages"
    trace_id: Mapped[str] = fk("execution_traces.id")
    position: Mapped[int] = mapped_column(Integer)
    stage: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(20))
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    duration_ms: Mapped[float | None] = mapped_column(Float)
    provider: Mapped[str | None] = mapped_column(String(120))
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0)
    inputs: Mapped[dict] = mapped_column(JSON, default=dict)
    outputs: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text)


class DataSource(Entity, Base):
    __tablename__ = "data_sources"
    workspace_id: Mapped[str] = fk("workspaces.id")
    kind: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="never_synced")
    last_synced_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_error: Mapped[str | None] = mapped_column(Text)
    records_retrieved: Mapped[int] = mapped_column(Integer, default=0)


class SourceRecord(Entity, Base):
    """A structured record returned by an official API, kept with its provenance."""

    __tablename__ = "source_records"
    __table_args__ = (UniqueConstraint("source_id", "identifier", name="uq_source_record"),)
    workspace_id: Mapped[str] = fk("workspaces.id")
    source_id: Mapped[str] = fk("data_sources.id")
    identifier: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    authority: Mapped[str] = mapped_column(String(300))
    url: Mapped[str | None] = mapped_column(Text)
    publication_date: Mapped[date | None] = mapped_column(Date)
    retrieved_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    attribution: Mapped[str] = mapped_column(Text, default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    document_id: Mapped[str | None] = fk("documents.id", nullable=True, ondelete="SET NULL")


class AuditEvent(Entity, Base):
    __tablename__ = "audit_events"
    workspace_id: Mapped[str] = fk("workspaces.id")
    user_id: Mapped[str | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(32), index=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
