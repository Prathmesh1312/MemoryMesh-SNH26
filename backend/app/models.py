"""Canonical enums, domain records, extraction schemas, and API contracts for MemoryMesh."""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


# =============================================================================
# 1. Canonical Enums (Reconciled Across SQLite, Core Engine, API, and UI)
# =============================================================================


class ClaimStatus(str, Enum):
    ACTIVE = "ACTIVE"
    SUPERSEDED = "SUPERSEDED"
    MODIFIED = "MODIFIED"
    CONFLICTED = "CONFLICTED"
    CASCADE_IMPACTED = "CASCADE_IMPACTED"
    QUARANTINED = "QUARANTINED"


class RevisionAction(str, Enum):
    ASSERT = "ASSERT"
    REPLACE = "REPLACE"
    MODIFY = "MODIFY"
    COEXIST = "COEXIST"
    REINFORCE = "REINFORCE"
    FLAG_CONFLICT = "FLAG_CONFLICT"
    REJECT = "REJECT"
    HISTORICAL_BACKFILL = "HISTORICAL_BACKFILL"


class SourceTier(str, Enum):
    VERIFIED_SYSTEM = "VERIFIED_SYSTEM"
    AUTHORITATIVE_DOC = "AUTHORITATIVE_DOC"
    HUMAN_EXPERT = "HUMAN_EXPERT"
    USER_CHAT = "USER_CHAT"
    UNVERIFIED_RUMOR = "UNVERIFIED_RUMOR"


class EntityType(str, Enum):
    SERVICE = "SERVICE"
    SERVER = "SERVER"
    RUNTIME = "RUNTIME"
    DATABASE = "DATABASE"
    POLICY = "POLICY"
    INCIDENT = "INCIDENT"
    OTHER = "OTHER"


class PredicateCardinality(str, Enum):
    SINGLE_VALUED = "SINGLE_VALUED"
    MULTI_VALUED = "MULTI_VALUED"


class DepType(str, Enum):
    REQUIRES = "REQUIRES"
    DEPENDS_ON = "DEPENDS_ON"
    DEPLOYED_ON = "DEPLOYED_ON"
    DERIVED_FROM = "DERIVED_FROM"
    COMPATIBLE_WITH = "COMPATIBLE_WITH"


class Stance(str, Enum):
    SUPPORTS = "SUPPORTS"
    CONTRADICTS = "CONTRADICTS"


class ContextRelation(str, Enum):
    DISJOINT = "DISJOINT"
    IDENTICAL = "IDENTICAL"
    NARROWING = "NARROWING"
    BROADENING = "BROADENING"


class TimeRelation(str, Enum):
    CONTEMPORANEOUS = "CONTEMPORANEOUS"
    STRICTLY_NEWER = "STRICTLY_NEWER"
    HISTORICAL_BACKFILL = "HISTORICAL_BACKFILL"


class ConflictResolutionChoice(str, Enum):
    ACCEPT_A = "accept_a"
    ACCEPT_B = "accept_b"
    COEXIST = "coexist"


# =============================================================================
# 2. Subjective Logic & Core Domain Records
# =============================================================================


class SubjectiveOpinion(BaseModel):
    """Jøsang Subjective Logic Binomial Opinion ω = (b, d, u, a)."""

    pos_evidence: float = Field(ge=0.0, description="Positive evidence r")
    neg_evidence: float = Field(ge=0.0, description="Negative evidence s")
    base_rate: float = Field(default=0.5, ge=0.0, le=1.0, description="Prior base rate a")
    belief: float = Field(ge=0.0, le=1.0, description="Belief mass b")
    disbelief: float = Field(ge=0.0, le=1.0, description="Disbelief mass d")
    uncertainty: float = Field(ge=0.0, le=1.0, description="Uncertainty mass u")
    confidence: float = Field(ge=0.0, le=1.0, description="Projected probability E(ω) = b + a*u")


class EntityRecord(BaseModel):
    entity_id: str
    canonical_name: str
    entity_type: str = EntityType.SERVICE.value
    created_at: str


class EntityAliasRecord(BaseModel):
    alias_norm: str
    raw_alias: str
    entity_id: str
    created_at: str


class SourceRecord(BaseModel):
    source_id: str
    name: str
    source_tier: SourceTier
    trust_alpha: float
    trust_beta: float
    created_at: str

    @property
    def reliability(self) -> float:
        denom = self.trust_alpha + self.trust_beta
        return self.trust_alpha / denom if denom > 0 else 0.5


class ClaimRecord(BaseModel):
    claim_id: str
    subject_id: str
    subject_name: Optional[str] = None
    predicate: str
    predicate_cardinality: PredicateCardinality = PredicateCardinality.SINGLE_VALUED
    object_text: str
    object_entity_id: Optional[str] = None
    object_entity_name: Optional[str] = None
    claim_text: str
    context_scope: dict[str, str] = Field(default_factory=dict)

    # Bi-Temporal Coordinates (ISO-8601 UTC)
    t_valid_from: str
    t_valid_to: Optional[str] = None
    t_created: str
    t_expired: Optional[str] = None

    # Subjective Logic Opinion
    pos_evidence: float
    neg_evidence: float
    base_rate: float = 0.5
    belief: float
    disbelief: float
    uncertainty: float
    confidence: float

    # Lifecycle
    status: ClaimStatus = ClaimStatus.ACTIVE
    superseded_by: Optional[str] = None
    cascade_warning: Optional[str] = None


class ProvenanceRecord(BaseModel):
    prov_id: str
    claim_id: str
    source_id: str
    source_name: Optional[str] = None
    source_tier: Optional[SourceTier] = None
    source_reliability: Optional[float] = None
    raw_excerpt: str
    doc_ref: Optional[str] = None
    ingested_at: str
    extraction_conf: float = 0.95
    stance: Stance = Stance.SUPPORTS


class ConflictRecord(BaseModel):
    conflict_id: str
    claim_a_id: str
    claim_b_id: str
    nli_contra: float
    structural_clash: int = 0
    resolution_action: str
    resolution_reason: str
    resolved_at: Optional[str] = None
    is_resolved: bool = False


class DependencyRecord(BaseModel):
    dep_id: str
    upstream_claim_id: str
    downstream_claim_id: str
    dep_type: DepType
    condition_expr: Optional[str] = None
    strength: float = 1.0
    created_at: str


class TelemetryEventRecord(BaseModel):
    event_id: str
    timestamp: str
    stage: str
    scenario_tag: Optional[str] = None
    model_id: Optional[str] = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    thoughts_tokens: int = 0
    total_tokens: int = 0
    nli_pairs_evaluated: int = 0
    llm_conflict_tokens_saved: int = 0
    latency_ms: float
    rss_mb: Optional[float] = None
    mps_mb: Optional[float] = None


class RevisionAuditRecord(BaseModel):
    audit_id: str
    timestamp: str
    incoming_claim_id: str
    target_claim_id: Optional[str] = None
    action: RevisionAction
    scores: dict[str, Any] = Field(default_factory=dict)
    cascade_ids: list[str] = Field(default_factory=list)


# =============================================================================
# 3. Structured LLM Claim Extraction Schemas (Pydantic v2 Strict JSON)
# =============================================================================


class ExtractedDependency(BaseModel):
    """Dependency relationship extracted from an incoming event/document."""

    upstream_subject: str = Field(description="Entity that is depended upon (e.g. 'server-a')")
    upstream_predicate: Optional[str] = Field(
        default=None,
        description="Optional predicate on upstream entity (e.g. 'uses_runtime')",
    )
    dep_type: DepType = Field(default=DepType.DEPENDS_ON)
    condition_expr: Optional[str] = Field(
        default=None,
        description="Optional version/constraint expression (e.g. 'python <= 3.11')",
    )
    strength: float = Field(default=1.0, ge=0.0, le=1.0)


class ExtractedClaim(BaseModel):
    """Single atomic claim extracted by the LLM."""

    subject: str = Field(description="Canonical-friendly subject entity name (e.g. 'server-a')")
    subject_type: EntityType = Field(default=EntityType.SERVICE)
    predicate: str = Field(description="Normalized snake_case predicate (e.g. 'uses_runtime', 'rate_limit')")
    predicate_cardinality: PredicateCardinality = Field(default=PredicateCardinality.SINGLE_VALUED)
    object_text: str = Field(description="Value or target object text (e.g. 'Python 3.12', '800 req/s')")
    object_entity: Optional[str] = Field(
        default=None,
        description="Target entity name if the object is itself a graph entity (e.g. 'server-a', 'billing-worker')",
    )
    object_entity_type: Optional[EntityType] = Field(default=None)
    claim_text: str = Field(description="Concise canonical natural-language sentence for NLI & embedding")
    context_scope: dict[str, str] = Field(
        default_factory=dict,
        description="Structured environment/region scope, e.g. {'env': 'prod', 'region': 'eu-west-1'}",
    )
    t_valid_from: Optional[str] = Field(
        default=None,
        description="Optional ISO-8601 UTC timestamp if explicitly stated in the text",
    )
    extraction_conf: float = Field(default=0.95, ge=0.0, le=1.0)
    dependencies: list[ExtractedDependency] = Field(default_factory=list)


class ClaimExtractionResult(BaseModel):
    """Top-level structured output returned by the LLM claim extractor."""

    claims: list[ExtractedClaim] = Field(default_factory=list)


# =============================================================================
# 4. FastAPI Request & Response Schemas
# =============================================================================


class IngestRequest(BaseModel):
    text: str = Field(min_length=1, description="Raw event text, log line, chat message, or document excerpt")
    source_id: Optional[str] = Field(default=None, description="Existing source_id (e.g. 'src_cicd')")
    source_name: Optional[str] = Field(default=None, description="Source display name if creating ad-hoc source")
    source_tier: SourceTier = Field(default=SourceTier.USER_CHAT)
    doc_ref: Optional[str] = Field(default=None, description="Reference such as 'PR #881' or 'Slack #ops'")
    t_valid_from: Optional[str] = Field(default=None, description="ISO-8601 UTC event timestamp T")
    t_created: Optional[str] = Field(default=None, description="ISO-8601 UTC ingestion timestamp T'")
    context_scope: Optional[dict[str, str]] = Field(default=None, description="Optional explicit scope override")
    scenario_tag: Optional[str] = Field(default=None, description="Telemetry scenario tag (e.g. 'demo_e13')")
    structured_claims: Optional[list[ExtractedClaim]] = Field(
        default=None,
        description="Optional pre-extracted claims (used for deterministic demo preset replay)",
    )


class NLIScoreDetail(BaseModel):
    target_claim_id: str
    target_claim_text: str
    p_contra_fwd: float
    p_contra_rev: float
    p_contra: float
    p_entail_fwd: float
    p_entail_rev: float
    p_entail: float
    structural_clash: bool = False
    p_contra_eff: float


class RevisionDecisionResult(BaseModel):
    incoming_claim_id: str
    target_claim_id: Optional[str] = None
    action: RevisionAction
    reason: str
    scores: dict[str, Any] = Field(default_factory=dict)
    cascade_impacted_ids: list[str] = Field(default_factory=list)
    conflict_id: Optional[str] = None


class IngestResponse(BaseModel):
    ingested_claims: list[ClaimRecord] = Field(default_factory=list)
    decisions: list[RevisionDecisionResult] = Field(default_factory=list)
    nli_scores: list[NLIScoreDetail] = Field(default_factory=list)
    cascade_impacted_ids: list[str] = Field(default_factory=list)
    latency_ms: float = 0.0
    nli_pairs_evaluated: int = 0
    llm_conflict_tokens_saved: int = 0


class QueryRequest(BaseModel):
    query: str = Field(min_length=1)
    as_of_event: Optional[str] = Field(default=None, description="ISO-8601 UTC event time T")
    as_of_ingest: Optional[str] = Field(default=None, description="ISO-8601 UTC ingestion time T'")
    context_filter: Optional[dict[str, str]] = Field(default=None)
    top_k: int = Field(default=8, ge=1, le=50)
    scenario_tag: Optional[str] = Field(default=None)


class RetrievedClaimItem(BaseModel):
    claim: ClaimRecord
    score: float
    provenance: list[ProvenanceRecord] = Field(default_factory=list)


class QueryResponse(BaseModel):
    answer: str
    active_facts: list[RetrievedClaimItem] = Field(default_factory=list)
    conflicts: list[RetrievedClaimItem] = Field(default_factory=list)
    cascade_warnings: list[RetrievedClaimItem] = Field(default_factory=list)
    filtered_counts: dict[str, int] = Field(default_factory=dict)
    latency_ms: float = 0.0
    model_id: Optional[str] = None
    tokens_used: int = 0


class NaiveRAGChunk(BaseModel):
    chunk_id: str
    text: str
    score: float
    source_name: Optional[str] = None
    timestamp: Optional[str] = None


class NaiveRAGResponse(BaseModel):
    answer: str
    retrieved_chunks: list[NaiveRAGChunk] = Field(default_factory=list)
    latency_ms: float = 0.0
    model_id: Optional[str] = None
    tokens_used: int = 0


class CompareQueryResponse(BaseModel):
    query: str
    as_of_event: Optional[str] = None
    memorymesh: QueryResponse
    naive_rag: NaiveRAGResponse


class GraphNode(BaseModel):
    id: str
    label: str
    entity_type: str
    claim_count: int = 0
    has_conflict: bool = False
    has_cascade: bool = False


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    claim_id: str
    predicate: str
    object_text: str
    claim_text: str
    status: ClaimStatus
    confidence: float
    context_scope: dict[str, str] = Field(default_factory=dict)
    t_valid_from: str
    t_valid_to: Optional[str] = None
    t_created: str
    t_expired: Optional[str] = None
    cascade_warning: Optional[str] = None
    is_dependency: bool = False
    dep_type: Optional[str] = None
    condition_expr: Optional[str] = None


class GraphResponse(BaseModel):
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)
    timeline_ticks: list[dict[str, Any]] = Field(default_factory=list)


class ClaimAuditResponse(BaseModel):
    claim: ClaimRecord
    opinion: SubjectiveOpinion
    provenance: list[ProvenanceRecord] = Field(default_factory=list)
    conflicts: list[ConflictRecord] = Field(default_factory=list)
    audit_trail: list[RevisionAuditRecord] = Field(default_factory=list)
    upstream_dependencies: list[DependencyRecord] = Field(default_factory=list)
    downstream_dependencies: list[DependencyRecord] = Field(default_factory=list)
    superseded_by_claim: Optional[ClaimRecord] = None
    supersedes_claims: list[ClaimRecord] = Field(default_factory=list)


class ResolveConflictRequest(BaseModel):
    resolution: ConflictResolutionChoice
    reason: Optional[str] = Field(default="Resolved via Human-in-the-Loop Audit Drawer")


class ResolveConflictResponse(BaseModel):
    conflict: ConflictRecord
    updated_claim_ids: list[str] = Field(default_factory=list)
    cascade_impacted_ids: list[str] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str = "ok"
    llm_provider: str
    llm_model: str
    ml_device: str
    nli_loaded: bool = False
    embeddings_loaded: bool = False
    rss_mb: float = 0.0
    claim_count: int = 0
    entity_count: int = 0
