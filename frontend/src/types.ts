export type ClaimStatus =
  | 'ACTIVE'
  | 'SUPERSEDED'
  | 'MODIFIED'
  | 'CONFLICTED'
  | 'CASCADE_IMPACTED'
  | 'QUARANTINED';

export type RevisionAction =
  | 'ASSERT'
  | 'REPLACE'
  | 'MODIFY'
  | 'COEXIST'
  | 'REINFORCE'
  | 'FLAG_CONFLICT'
  | 'REJECT'
  | 'HISTORICAL_BACKFILL';

export type SourceTier =
  | 'VERIFIED_SYSTEM'
  | 'AUTHORITATIVE_DOC'
  | 'HUMAN_EXPERT'
  | 'USER_CHAT'
  | 'UNVERIFIED_RUMOR';

export type LLMProvider = 'ollama' | 'groq' | 'gemini';

export type EntityType =
  | 'SERVICE'
  | 'SERVER'
  | 'RUNTIME'
  | 'DATABASE'
  | 'POLICY'
  | 'INCIDENT'
  | string;

export interface HealthResponse {
  status: 'ok' | 'degraded' | 'offline';
  device?: string;
  rss_mb?: number;
  mps_mb?: number;
  llm_provider?: LLMProvider;
  llm_model?: string;
  available_providers?: Record<
    LLMProvider,
    {
      configured: boolean;
      model?: string;
      base_url?: string;
    }
  >;
  models_loaded?: boolean;
  nli_model?: string;
  embed_model?: string;
  claim_count?: number;
  entity_count?: number;
}

export interface GraphNodeData {
  id: string;
  label: string;
  canonical_name?: string;
  entity_type: EntityType;
  active_claims?: number;
  has_conflict?: boolean;
  has_cascade?: boolean;
}

export interface GraphEdgeData {
  id: string;
  claim_id?: string;
  source: string;
  target: string;
  predicate: string;
  object_text: string;
  claim_text: string;
  status: ClaimStatus;
  confidence: number;
  belief?: number;
  disbelief?: number;
  uncertainty?: number;
  context_scope: Record<string, string>;
  t_valid_from: string;
  t_valid_to?: string | null;
  t_created: string;
  t_expired?: string | null;
  cascade_warning?: string | null;
  superseded_by?: string | null;
  dep_type?: string | null;
  is_dependency?: boolean;
  source_tier?: SourceTier;
  source_name?: string;
  conflict_id?: string | null;
}

export interface TimelineTick {
  timestamp: string;
  t_valid_from?: string;
  t_created?: string;
  label: string;
  event_id?: string;
  description?: string;
  kind?: 'event' | 'ingest';
  status?: ClaimStatus;
}

export interface GraphCounts {
  ACTIVE: number;
  SUPERSEDED: number;
  MODIFIED: number;
  CONFLICTED: number;
  CASCADE_IMPACTED: number;
  QUARANTINED: number;
}

export interface GraphResponse {
  nodes: GraphNodeData[];
  edges: GraphEdgeData[];
  counts: GraphCounts;
  timeline_ticks: TimelineTick[];
}

export interface ProvenanceRecord {
  prov_id: string;
  source_id: string;
  source_name: string;
  source_tier: SourceTier;
  trust_reliability?: number;
  raw_excerpt: string;
  doc_ref?: string | null;
  ingested_at: string;
  extraction_conf: number;
  stance: 'SUPPORTS' | 'CONTRADICTS';
}

export interface RevisionAuditEntry {
  audit_id: string;
  timestamp: string;
  incoming_claim_id: string;
  target_claim_id?: string | null;
  action: RevisionAction;
  scores: {
    p_contra?: number;
    p_entail?: number;
    p_neutral?: number;
    structural_clash?: number;
    ctx_rel?: string;
    time_rel?: string;
    delta_A?: number;
  };
  cascade_ids: string[];
}

export interface ConflictDetail {
  conflict_id: string;
  claim_a_id: string;
  claim_b_id: string;
  claim_a_text?: string;
  claim_b_text?: string;
  claim_a_source?: string;
  claim_b_source?: string;
  nli_contra: number;
  structural_clash: boolean;
  resolution_action: RevisionAction;
  resolution_reason: string;
  is_resolved: boolean;
  resolved_at?: string | null;
}

export interface DependencyPathItem {
  dep_id?: string;
  upstream_claim_id: string;
  downstream_claim_id: string;
  upstream_text?: string;
  downstream_text?: string;
  direction?: 'upstream' | 'downstream';
  dep_type: string;
  condition_expr?: string | null;
  status?: ClaimStatus;
}

export interface ClaimAuditResponse {
  claim_id: string;
  subject_name: string;
  predicate: string;
  object_text: string;
  claim_text: string;
  status: ClaimStatus;
  context_scope: Record<string, string>;
  t_valid_from: string;
  t_valid_to?: string | null;
  t_created: string;
  t_expired?: string | null;
  subjective_logic: {
    belief: number;
    disbelief: number;
    uncertainty: number;
    base_rate: number;
    confidence: number;
    pos_evidence?: number;
    neg_evidence?: number;
  };
  cascade_warning?: string | null;
  superseded_by?: string | null;
  provenance: ProvenanceRecord[];
  revision_history: RevisionAuditEntry[];
  conflicts: ConflictDetail[];
  dependencies: DependencyPathItem[];
}

export interface IngestRequest {
  text: string;
  source_name: string;
  source_tier: SourceTier;
  context_scope: Record<string, string>;
  t_valid_from?: string;
  doc_ref?: string;
  llm_provider?: LLMProvider;
}

export interface SSEStageState {
  stage: 'idle' | 'extract_canonicalize' | 'nli_scores' | 'revision_decision' | 'cascade_and_graph' | 'done' | 'error';
  extracted_triples: Array<{
    subject: string;
    predicate: string;
    object_text: string;
    claim_text: string;
    context_scope?: Record<string, string>;
  }>;
  nli?: {
    candidate_claim?: string;
    p_contra: number;
    p_entail: number;
    p_neutral: number;
    structural_clash: boolean;
    latency_ms: number;
    llm_tokens_used: number;
  };
  decision?: {
    action: RevisionAction;
    reason: string;
    authority_delta?: number;
    ctx_rel?: string;
    time_rel?: string;
  };
  cascade?: {
    impacted_claims: string[];
    cleared_claims?: string[];
    summary: string;
  };
  error?: string;
}

export interface CompareQueryRequest {
  query: string;
  as_of_event?: string | null;
  as_of_ingest?: string | null;
  context_scope?: Record<string, string> | null;
  llm_provider?: LLMProvider;
}

export interface NaiveRagResult {
  answer: string;
  retrieved_chunks: Array<{
    text: string;
    score: number;
    source?: string;
    timestamp?: string;
    is_stale?: boolean;
    is_rumor?: boolean;
  }>;
  warnings: string[];
  latency_ms: number;
  tokens_used: number;
}

export interface MemoryMeshResult {
  answer: string;
  active_claims: Array<{
    claim_id: string;
    claim_text: string;
    status: ClaimStatus;
    confidence: number;
    source_name: string;
    source_tier: SourceTier;
    context_scope: Record<string, string>;
    t_valid_from: string;
    t_valid_to?: string | null;
  }>;
  conflict_alerts: string[];
  cascade_alerts: string[];
  filtered_out: {
    superseded: number;
    quarantined: number;
    out_of_scope: number;
  };
  latency_ms: number;
  tokens_used: number;
}

export interface CompareQueryResponse {
  query: string;
  as_of_event?: string | null;
  context_scope?: Record<string, string> | null;
  naive_rag: NaiveRagResult;
  memorymesh: MemoryMeshResult;
  diff_highlights?: string[];
}

export interface TelemetrySummary {
  total_events: number;
  nli_p50_ms: number;
  nli_p95_ms: number;
  retrieval_p50_ms: number;
  retrieval_p95_ms: number;
  ingest_p50_ms: number;
  total_llm_tokens: number;
  nli_pairs_evaluated: number;
  llm_conflict_tokens_saved: number;
  token_savings_pct: number;
  rss_mb: number;
  mps_mb?: number;
  device?: string;
  models?: {
    llm: string;
    nli: string;
    embeddings: string;
  };
  stages?: Array<{
    stage: string;
    calls: number;
    p50_ms: number;
    p95_ms: number;
    tokens: number;
  }>;
  markdown_checklist?: string;
}

export interface BenchmarkMetric {
  key: string;
  label: string;
  naive_rag: number;
  memorymesh: number;
  unit: '%' | 'F1';
  lower_is_better?: boolean;
}

export interface BenchmarkResponse {
  suite_name: string;
  timestamp: string;
  total_cases: number;
  metrics: BenchmarkMetric[];
  category_breakdown?: Array<{
    category: string;
    naive_rag: number;
    memorymesh: number;
  }>;
}
