import type {
  BenchmarkResponse,
  ClaimAuditResponse,
  CompareQueryRequest,
  CompareQueryResponse,
  GraphResponse,
  HealthResponse,
  IngestRequest,
  LLMProvider,
  SSEStageState,
  TelemetrySummary,
} from '../types';

const API_BASE = '/api';

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new Error(`HTTP ${res.status}: ${body || res.statusText}`);
  }
  return (await res.json()) as T;
}

export async function getHealth(): Promise<HealthResponse> {
  try {
    return await apiFetch<HealthResponse>('/health');
  } catch {
    return { status: 'offline' };
  }
}

export async function switchProvider(
  provider: LLMProvider,
  model?: string
): Promise<{ status: string; provider: LLMProvider; model: string }> {
  return apiFetch('/provider', {
    method: 'POST',
    body: JSON.stringify(model ? { provider, model } : { provider }),
  });
}

export interface GraphQueryParams {
  as_of_event?: string | null;
  as_of_ingest?: string | null;
  scope_env?: string | null;
  scope_region?: string | null;
  include_inactive?: boolean;
}

export async function getGraph(params: GraphQueryParams = {}): Promise<GraphResponse> {
  const qs = new URLSearchParams();
  if (params.as_of_event) qs.set('as_of_event', params.as_of_event);
  if (params.as_of_ingest) qs.set('as_of_ingest', params.as_of_ingest);
  if (params.scope_env) qs.set('scope_env', params.scope_env);
  if (params.scope_region) qs.set('scope_region', params.scope_region);
  if (params.include_inactive !== undefined) {
    qs.set('include_inactive', String(params.include_inactive));
  }
  const query = qs.toString() ? `?${qs.toString()}` : '';
  const raw = await apiFetch<Record<string, unknown>>(`/graph${query}`);

  const rawNodes = (raw.nodes as Array<Record<string, unknown>>) ?? [];
  const rawEdges = (raw.edges as Array<Record<string, unknown>>) ?? [];

  const nodes = rawNodes.map((n) => ({
    id: String(n.id ?? n.entity_id ?? ''),
    label: String(n.label ?? n.canonical_name ?? n.id ?? ''),
    canonical_name: String(n.canonical_name ?? n.label ?? ''),
    entity_type: String(n.entity_type ?? 'SERVICE'),
    active_claims: Number(n.active_claims ?? 0),
    has_conflict: Boolean(n.has_conflict),
    has_cascade: Boolean(n.has_cascade),
  }));

  const edges = rawEdges.map((e) => {
    let scope: Record<string, string> = {};
    if (e.context_scope && typeof e.context_scope === 'object') {
      scope = e.context_scope as Record<string, string>;
    } else if (typeof e.context_scope_json === 'string') {
      try {
        scope = JSON.parse(e.context_scope_json);
      } catch {
        scope = {};
      }
    }

    return {
      id: String(e.id ?? e.claim_id ?? ''),
      claim_id: String(e.claim_id ?? e.id ?? ''),
      source: String(e.source ?? e.subject_id ?? ''),
      target: String(e.target ?? e.object_entity_id ?? e.subject_id ?? ''),
      predicate: String(e.predicate ?? 'relates_to'),
      object_text: String(e.object_text ?? ''),
      claim_text: String(e.claim_text ?? `${e.predicate ?? ''} ${e.object_text ?? ''}`),
      status: (e.status as GraphResponse['edges'][number]['status']) ?? 'ACTIVE',
      confidence: Number(e.confidence ?? 0.5),
      belief: e.belief !== undefined && e.belief !== null ? Number(e.belief) : undefined,
      disbelief: e.disbelief !== undefined && e.disbelief !== null ? Number(e.disbelief) : undefined,
      uncertainty: e.uncertainty !== undefined && e.uncertainty !== null ? Number(e.uncertainty) : undefined,
      context_scope: scope,
      t_valid_from: String(e.t_valid_from ?? new Date().toISOString()),
      t_valid_to: (e.t_valid_to as string | null) ?? null,
      t_created: String(e.t_created ?? e.t_valid_from ?? new Date().toISOString()),
      t_expired: (e.t_expired as string | null) ?? null,
      cascade_warning: (e.cascade_warning as string | null) ?? null,
      superseded_by: (e.superseded_by as string | null) ?? null,
      dep_type: (e.dep_type as string | null) ?? null,
      is_dependency: Boolean(e.is_dependency || e.dep_type),
      source_tier: e.source_tier as GraphResponse['edges'][number]['source_tier'],
      source_name: e.source_name ? String(e.source_name) : undefined,
      conflict_id: (e.conflict_id as string | null) ?? null,
    };
  });

  const defaultCounts = {
    ACTIVE: 0,
    SUPERSEDED: 0,
    MODIFIED: 0,
    CONFLICTED: 0,
    CASCADE_IMPACTED: 0,
    QUARANTINED: 0,
  };
  for (const edge of edges) {
    if (!edge.is_dependency && edge.status in defaultCounts) {
      defaultCounts[edge.status] += 1;
    }
  }

  return {
    nodes,
    edges,
    counts: (raw.counts as GraphResponse['counts']) ?? (raw.stats as GraphResponse['counts']) ?? defaultCounts,
    timeline_ticks:
      (raw.timeline_ticks as GraphResponse['timeline_ticks']) ??
      (raw.timeline_points as GraphResponse['timeline_ticks']) ??
      [],
  };
}

export async function getClaimAudit(claimId: string): Promise<ClaimAuditResponse> {
  return apiFetch<ClaimAuditResponse>(`/claims/${encodeURIComponent(claimId)}/audit`);
}

export async function resolveConflict(
  conflictId: string,
  resolution: 'accept_a' | 'accept_b' | 'coexist'
): Promise<{ status: string; conflict_id: string; resolution: string }> {
  return apiFetch(`/conflicts/${encodeURIComponent(conflictId)}/resolve`, {
    method: 'POST',
    body: JSON.stringify({ resolution }),
  });
}

export async function resetDemo(): Promise<{ status: string }> {
  return apiFetch('/demo/reset', { method: 'POST' });
}

export async function runDemoPreset(
  presetId: string
): Promise<Record<string, unknown>> {
  return apiFetch(`/demo/preset/${encodeURIComponent(presetId)}`, {
    method: 'POST',
  });
}

export async function compareQuery(
  payload: CompareQueryRequest
): Promise<CompareQueryResponse> {
  return apiFetch<CompareQueryResponse>('/query/compare', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function getTelemetrySummary(
  format: 'json' | 'markdown' = 'json'
): Promise<TelemetrySummary> {
  if (format === 'markdown') {
    const res = await fetch(`${API_BASE}/telemetry/summary?format=markdown`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const text = await res.text();
    return {
      total_events: 0,
      nli_p50_ms: 0,
      nli_p95_ms: 0,
      retrieval_p50_ms: 0,
      retrieval_p95_ms: 0,
      ingest_p50_ms: 0,
      total_llm_tokens: 0,
      nli_pairs_evaluated: 0,
      llm_conflict_tokens_saved: 0,
      token_savings_pct: 0,
      rss_mb: 0,
      markdown_checklist: text,
    };
  }
  const raw = await apiFetch<Record<string, unknown>>('/telemetry/summary?format=json');
  return {
    ...(raw as unknown as TelemetrySummary),
    markdown_checklist:
      (raw.markdown_checklist as string | undefined) ??
      (raw.checklist_markdown as string | undefined),
  };
}

export async function getBenchmarks(): Promise<BenchmarkResponse> {
  return apiFetch<BenchmarkResponse>('/benchmarks');
}

export async function runBenchmarks(): Promise<BenchmarkResponse> {
  try {
    return await apiFetch<BenchmarkResponse>('/benchmarks/run', { method: 'POST' });
  } catch {
    return await apiFetch<BenchmarkResponse>('/benchmarks');
  }
}

export interface WebhookResponse {
  status?: string;
  webhook?: 'github' | 'pagerduty' | string;
  ingested_claims?: Array<Record<string, unknown>>;
  decisions?: Array<Record<string, unknown>>;
  nli_scores?: Array<Record<string, unknown>>;
  cascade_impacted_ids?: string[];
  latency_ms?: number;
  nli_pairs_evaluated?: number;
  llm_conflict_tokens_saved?: number;
  [key: string]: unknown;
}

export async function triggerWebhook(
  provider: 'github' | 'pagerduty',
  payload: Record<string, unknown>
): Promise<WebhookResponse> {
  return apiFetch<WebhookResponse>(`/webhooks/${provider}`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function downloadAuditReport(): Promise<string> {
  const res = await fetch(`${API_BASE}/export/audit-report?format=markdown`, {
    method: 'GET',
    headers: {
      Accept: 'text/markdown, text/plain;q=0.9, */*;q=0.8',
    },
  });

  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new Error(`HTTP ${res.status}: ${body || res.statusText}`);
  }

  const markdown = await res.text();
  const blob = new Blob([markdown], { type: 'text/markdown;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = 'memorymesh_audit_report.md';
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
  return markdown;
}

export async function streamIngest(
  payload: IngestRequest,
  onUpdate: (state: SSEStageState) => void
): Promise<SSEStageState> {
  let state: SSEStageState = {
    stage: 'extract_canonicalize',
    extracted_triples: [],
  };
  onUpdate({ ...state });

  const response = await fetch(`${API_BASE}/ingest/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok || !response.body) {
    const errText = await response.text().catch(() => response.statusText);
    state = { ...state, stage: 'error', error: errText || `HTTP ${response.status}` };
    onUpdate({ ...state });
    throw new Error(state.error);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let currentEvent = '';

  const applyEvent = (eventType: string, dataStr: string) => {
    if (!dataStr.trim()) return;
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(dataStr);
    } catch {
      return;
    }

    const stageName = (eventType || String(parsed.stage ?? '')) as string;

    // Bug #3: Properly handle error events and never overwrite them with 'done'
    if (stageName === 'error' || parsed.stage === 'error' || parsed.error) {
      state = {
        ...state,
        stage: 'error',
        error: String(parsed.error ?? parsed.detail ?? 'Ingestion stream failed'),
      };
      onUpdate({ ...state });
      return;
    }

    if (
      stageName === 'extract_canonicalize' ||
      stageName === 'extracted' ||
      stageName === 'canonicalized' ||
      parsed.extracted_triples ||
      parsed.claims
    ) {
      const triples = (parsed.extracted_triples ?? parsed.claims ?? []) as SSEStageState['extracted_triples'];
      state = {
        ...state,
        stage: 'extract_canonicalize',
        extracted_triples: Array.isArray(triples) ? triples : state.extracted_triples,
      };
    }

    if (
      stageName === 'nli_scores' ||
      stageName === 'nli_scored' ||
      parsed.p_contra !== undefined ||
      parsed.nli
    ) {
      const nliObj = (parsed.nli as Record<string, unknown>) ?? parsed;
      const pContra = Number(nliObj.p_contra ?? 0);
      const pEntail = Number(nliObj.p_entail ?? 0);
      const pNeutral =
        nliObj.p_neutral !== undefined
          ? Number(nliObj.p_neutral)
          : Math.max(0, Number((1 - pContra - pEntail).toFixed(3)));
      state = {
        ...state,
        stage: 'nli_scores',
        nli: {
          candidate_claim: nliObj.candidate_claim ? String(nliObj.candidate_claim) : undefined,
          p_contra: pContra,
          p_entail: pEntail,
          p_neutral: pNeutral,
          structural_clash: Boolean(nliObj.structural_clash),
          latency_ms: Number(nliObj.latency_ms ?? 32),
          llm_tokens_used: Number(nliObj.llm_tokens_used ?? 0),
        },
      };
    }

    if (
      stageName === 'revision_decision' ||
      stageName === 'revised' ||
      parsed.action ||
      parsed.decision
    ) {
      const dec = (parsed.decision as Record<string, unknown>) ?? parsed;
      state = {
        ...state,
        stage: 'revision_decision',
        decision: {
          action: (dec.action as NonNullable<SSEStageState['decision']>['action']) ?? 'ASSERT',
          reason: String(dec.reason ?? dec.resolution_reason ?? 'Evaluated deterministic Hansson R0-R8 rules'),
          authority_delta:
            dec.authority_delta !== undefined
              ? Number(dec.authority_delta)
              : dec.delta_A !== undefined
                ? Number(dec.delta_A)
                : undefined,
          ctx_rel: dec.ctx_rel ? String(dec.ctx_rel) : undefined,
          time_rel: dec.time_rel ? String(dec.time_rel) : undefined,
        },
      };
    }

    if (stageName === 'cascade_and_graph' || stageName === 'cascaded') {
      const cas = (parsed.cascade as Record<string, unknown>) ?? parsed;
      const impacted = (cas.impacted_claims ?? cas.cascade_ids ?? []) as string[];
      const cleared = (cas.cleared_claims ?? []) as string[];
      state = {
        ...state,
        stage: 'cascade_and_graph',
        cascade: {
          impacted_claims: Array.isArray(impacted) ? impacted : [],
          cleared_claims: Array.isArray(cleared) ? cleared : [],
          summary: String(
            cas.summary ??
              (impacted.length > 0
                ? `${impacted.length} downstream claim(s) marked CASCADE_IMPACTED`
                : 'Graph updated cleanly with zero downstream cascade impact.')
          ),
        },
      };
    }

    if (stageName === 'complete' || stageName === 'done') {
      // Bug #3: Do NOT clobber state.cascade when complete arrives if cascade was already populated
      const cas = (parsed.cascade as Record<string, unknown>) ?? undefined;
      const incomingImpacted = Array.isArray(cas?.impacted_claims) ? (cas.impacted_claims as string[]) : [];
      const incomingCleared = Array.isArray(cas?.cleared_claims) ? (cas.cleared_claims as string[]) : [];
      const nextCascade = state.cascade
        ? {
            impacted_claims:
              state.cascade.impacted_claims.length > 0 ? state.cascade.impacted_claims : incomingImpacted,
            cleared_claims:
              (state.cascade.cleared_claims?.length ?? 0) > 0 ? state.cascade.cleared_claims : incomingCleared,
            summary: state.cascade.summary,
          }
        : cas
          ? {
              impacted_claims: incomingImpacted,
              cleared_claims: incomingCleared,
              summary: String(
                cas.summary ??
                  (incomingImpacted.length > 0
                    ? `${incomingImpacted.length} downstream claim(s) marked CASCADE_IMPACTED`
                    : 'Graph updated cleanly with zero downstream cascade impact.')
              ),
            }
          : undefined;

      state = {
        ...state,
        stage: 'done',
        cascade: nextCascade,
      };
    }

    onUpdate({ ...state });
  };

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const lines = buffer.split('\n');
    buffer = lines.pop() ?? '';

    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line) {
        currentEvent = '';
        continue;
      }
      if (line.startsWith('event:')) {
        currentEvent = line.slice(6).trim();
      } else if (line.startsWith('data:')) {
        const dataStr = line.slice(5).trim();
        applyEvent(currentEvent, dataStr);
      }
    }
  }

  if (state.stage === 'error') {
    throw new Error(state.error || 'Ingestion failed');
  }

  state = { ...state, stage: 'done' };
  onUpdate({ ...state });

  return state;
}
