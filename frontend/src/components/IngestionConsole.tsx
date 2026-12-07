import { useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  BellRing,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Cpu,
  GitBranch,
  ListChecks,
  Loader2,
  PanelLeftClose,
  PanelLeftOpen,
  PlusCircle,
  Send,
  ShieldAlert,
  Sparkles,
  Webhook,
  X,
} from 'lucide-react';
import { DEMO_PRESETS, SOURCE_TIER_META, type PresetScenario } from '../constants';
import { runDemoPreset, streamIngest, triggerWebhook } from '../api/client';
import type { LLMProvider, RevisionAction, SourceTier, SSEStageState } from '../types';

interface IngestionConsoleProps {
  llmProvider: LLMProvider;
  onGraphMutated: () => void;
  isCollapsed?: boolean;
  onToggleCollapse?: () => void;
}

type ConsoleTab = 'presets' | 'custom';

function decisionBadgeStyle(action?: RevisionAction): string {
  switch (action) {
    case 'REPLACE':
      return 'bg-amber-50 text-amber-900 border-amber-300';
    case 'REJECT':
      return 'bg-rose-50 text-rose-800 border-rose-300';
    case 'FLAG_CONFLICT':
      return 'bg-red-50 text-red-800 border-red-300';
    case 'COEXIST':
    case 'ASSERT':
    case 'REINFORCE':
      return 'bg-emerald-50 text-emerald-800 border-emerald-300';
    case 'MODIFY':
      return 'bg-sky-50 text-sky-800 border-sky-300';
    case 'HISTORICAL_BACKFILL':
      return 'bg-indigo-50 text-indigo-800 border-indigo-300';
    default:
      return 'bg-slate-100 text-slate-700 border-slate-300';
  }
}

function presetFallbackAction(code: string): {
  action: RevisionAction;
  ctx_rel: string;
  time_rel: string;
} {
  switch (code) {
    case 'P1':
      return { action: 'COEXIST', ctx_rel: 'DISJOINT', time_rel: 'STRICTLY_NEWER' };
    case 'P2':
      return { action: 'REPLACE', ctx_rel: 'IDENTICAL', time_rel: 'STRICTLY_NEWER' };
    case 'P3':
      return { action: 'FLAG_CONFLICT', ctx_rel: 'IDENTICAL', time_rel: 'CONTEMPORANEOUS' };
    case 'P4':
      return { action: 'REPLACE', ctx_rel: 'IDENTICAL', time_rel: 'STRICTLY_NEWER' };
    case 'P5':
      return { action: 'REJECT', ctx_rel: 'IDENTICAL', time_rel: 'STRICTLY_NEWER' };
    case 'P6':
      return { action: 'HISTORICAL_BACKFILL', ctx_rel: 'IDENTICAL', time_rel: 'HISTORICAL_BACKFILL' };
    default:
      return { action: 'ASSERT', ctx_rel: 'IDENTICAL', time_rel: 'STRICTLY_NEWER' };
  }
}

export function IngestionConsole({
  llmProvider,
  onGraphMutated,
  isCollapsed = false,
  onToggleCollapse,
}: IngestionConsoleProps) {
  const [activeTab, setActiveTab] = useState<ConsoleTab>('presets');
  const [text, setText] = useState('');
  const [sourceName, setSourceName] = useState('CI/CD Deploy Hook');
  const [sourceTier, setSourceTier] = useState<SourceTier>('VERIFIED_SYSTEM');
  const [scopeEnv, setScopeEnv] = useState('prod');
  const [scopeRegion, setScopeRegion] = useState('');
  const [tValidFrom, setTValidFrom] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [runningPresetId, setRunningPresetId] = useState<string | null>(null);
  const [runningWebhook, setRunningWebhook] = useState<'github' | 'pagerduty' | null>(null);
  const [traceCollapsed, setTraceCollapsed] = useState(false);
  const [sseState, setSseState] = useState<SSEStageState>({
    stage: 'idle',
    extracted_triples: [],
  });

  const handleCustomIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!text.trim() || isStreaming) return;

    const context_scope: Record<string, string> = {};
    if (scopeEnv.trim()) context_scope.env = scopeEnv.trim();
    if (scopeRegion.trim()) context_scope.region = scopeRegion.trim();

    setIsStreaming(true);
    setTraceCollapsed(false);
    try {
      const finalState = await streamIngest(
        {
          text: text.trim(),
          source_name: sourceName.trim() || SOURCE_TIER_META[sourceTier].label,
          source_tier: sourceTier,
          context_scope,
          t_valid_from: tValidFrom.trim() || undefined,
          llm_provider: llmProvider,
        },
        (next) => setSseState(next)
      );
      // Bug #3: Never clear textarea if the stream ended with an error
      if (finalState.stage !== 'error') {
        setText('');
        onGraphMutated();
      }
    } catch (err) {
      setSseState((prev) => ({
        ...prev,
        stage: 'error',
        error: err instanceof Error ? err.message : 'Ingestion failed',
      }));
    } finally {
      setIsStreaming(false);
    }
  };

  const handleRunPreset = async (preset: PresetScenario) => {
    if (isStreaming || runningPresetId) return;
    setRunningPresetId(preset.id);
    setTraceCollapsed(false);
    setSseState({
      stage: 'extract_canonicalize',
      extracted_triples: [],
    });

    try {
      const res = await runDemoPreset(preset.id);
      const events = (res.events ?? res.results ?? []) as Array<Record<string, unknown>>;

      // Bug #15: Pick the primary milestone event for multi-event presets (non-ASSERT / highest impact)
      const pickPrimaryEvent = (list: Array<Record<string, unknown>>): Record<string, unknown> => {
        if (list.length === 0) return res;
        const withCascade = [...list].reverse().find(
          (ev) => Array.isArray(ev.cascade_ids) && (ev.cascade_ids as unknown[]).length > 0
        );
        if (withCascade) return withCascade;
        const highImpact = [...list].reverse().find((ev) => {
          const act = String(ev.action ?? '');
          return act !== '' && act !== 'ASSERT' && act !== 'REINFORCE';
        });
        return highImpact ?? list[list.length - 1];
      };

      const primary = pickPrimaryEvent(events);
      const fallback = presetFallbackAction(preset.code);
      const nli = (primary.nli as Record<string, unknown>) ?? primary;
      const pContra = Number(nli.p_contra ?? (preset.code === 'P1' ? 0.04 : 0.94));
      const pEntail = Number(nli.p_entail ?? (preset.code === 'P1' ? 0.12 : 0.02));
      const pNeutral = Math.max(0, Number((1 - pContra - pEntail).toFixed(3)));
      const action = ((primary.action as RevisionAction | undefined) ?? fallback.action) as RevisionAction;

      const scoresObj = (primary.scores as Record<string, unknown> | undefined) ?? {};
      const ctxRel = String(primary.ctx_rel ?? scoresObj.ctx_rel ?? fallback.ctx_rel);
      const timeRel = String(primary.time_rel ?? scoresObj.time_rel ?? fallback.time_rel);

      const claims = (primary.claims as Array<Record<string, unknown>>) ?? [];
      const firstClaim = claims[0];
      const extractedTriples = firstClaim
        ? [
            {
              subject: String(firstClaim.subject ?? firstClaim.subject_id ?? 'server-a'),
              predicate: String(firstClaim.predicate ?? 'uses_runtime'),
              object_text: String(firstClaim.object_text ?? preset.title),
              claim_text: String(firstClaim.claim_text ?? preset.sampleText),
              context_scope: (firstClaim.context_scope as Record<string, string>) ?? preset.scope,
            },
          ]
        : [
            {
              subject: preset.code === 'P3' ? 'payments-api' : 'server-a',
              predicate: preset.code === 'P3' ? 'rate_limit' : 'uses_runtime',
              object_text: preset.title,
              claim_text: preset.sampleText,
              context_scope: preset.scope,
            },
          ];

      // Aggregate cascade IDs across events in the preset if any
      const impacted = Array.from(
        new Set(
          events.flatMap((ev) => (Array.isArray(ev.cascade_ids) ? (ev.cascade_ids as string[]) : []))
        )
      );

      setSseState({
        stage: 'done',
        extracted_triples: extractedTriples,
        nli: {
          p_contra: pContra,
          p_entail: pEntail,
          p_neutral: pNeutral,
          structural_clash: Boolean(nli.structural_clash),
          latency_ms: Number(nli.latency_ms ?? 31),
          llm_tokens_used: 0,
        },
        decision: {
          action,
          reason: String(primary.reason ?? preset.subtitle),
          ctx_rel: ctxRel,
          time_rel: timeRel,
        },
        cascade: {
          impacted_claims: impacted,
          summary:
            impacted.length > 0
              ? `ATMS BFS flagged ${impacted.length} downstream claim(s) as CASCADE_IMPACTED`
              : preset.code === 'P6'
                ? 'Cascade cleared, Oct 28 audit backfilled, & PR #881 conflict resolved.'
                : 'Bi-temporal graph updated cleanly.',
        },
      });
      onGraphMutated();
    } catch (err) {
      setSseState({
        stage: 'error',
        extracted_triples: [],
        error: err instanceof Error ? err.message : `Failed to run preset ${preset.code}`,
      });
    } finally {
      setRunningPresetId(null);
    }
  };

  const handleSimulateWebhook = async (provider: 'github' | 'pagerduty') => {
    if (isStreaming || runningPresetId || runningWebhook) return;
    setRunningWebhook(provider);
    setTraceCollapsed(false);
    setSseState({
      stage: 'extract_canonicalize',
      extracted_triples: [],
    });

    const payload =
      provider === 'github'
        ? {
            repo: 'server-a',
            environment: 'prod',
            ref: 'Python 3.12',
            message: 'GitHub Actions deployed server-a in prod with Python 3.12',
          }
        : {
            incident_id: 'INC-9042',
            service: 'billing-worker',
            environment: 'prod',
            title: 'billing-worker crashloop due to Python 3.12 incompatibility',
          };

    try {
      const res = await triggerWebhook(provider, payload);
      const claims = Array.isArray(res.ingested_claims) ? res.ingested_claims : [];
      const decisions = Array.isArray(res.decisions) ? res.decisions : [];
      const nliList = Array.isArray(res.nli_scores) ? res.nli_scores : [];

      const extractedTriples =
        claims.length > 0
          ? claims.map((c) => ({
              subject: String(c.subject_name ?? c.subject ?? c.subject_id ?? (provider === 'github' ? 'server-a' : 'billing-worker')),
              predicate: String(c.predicate ?? (provider === 'github' ? 'uses_runtime' : 'incident_status')),
              object_text: String(c.object_text ?? (provider === 'github' ? 'Python 3.12' : 'crashloop')),
              claim_text: String(c.claim_text ?? (provider === 'github' ? payload.message : payload.title)),
              context_scope: (c.context_scope as Record<string, string>) ?? { env: 'prod' },
            }))
          : [
              {
                subject: provider === 'github' ? 'server-a' : 'billing-worker',
                predicate: provider === 'github' ? 'uses_runtime' : 'incident_alert',
                object_text: provider === 'github' ? 'Python 3.12' : 'INC-9042 crashloop',
                claim_text: String(provider === 'github' ? payload.message : payload.title),
                context_scope: { env: 'prod' },
              },
            ];

      const primaryDecision =
        [...decisions].reverse().find(
          (d) => Array.isArray(d.cascade_impacted_ids) && (d.cascade_impacted_ids as unknown[]).length > 0
        ) ??
        [...decisions].reverse().find((d) => {
          const act = String(d.action ?? '');
          return act !== '' && act !== 'ASSERT' && act !== 'REINFORCE';
        }) ??
        decisions[decisions.length - 1];

      const primaryNli =
        nliList.reduce<Record<string, unknown> | undefined>((best, cur) => {
          if (!best) return cur;
          return Number(cur.p_contra ?? 0) > Number(best.p_contra ?? 0) ? cur : best;
        }, undefined);

      const pContra = Number(primaryNli?.p_contra ?? 0);
      const pEntail = Number(primaryNli?.p_entail ?? 0);
      const pNeutral = Math.max(0, Number((1 - pContra - pEntail).toFixed(3)));

      const decScores = (primaryDecision?.scores as Record<string, unknown> | undefined) ?? {};
      const action = ((primaryDecision?.action as RevisionAction | undefined) ?? 'ASSERT') as RevisionAction;
      const reason = String(
        primaryDecision?.reason ??
          (provider === 'github'
            ? 'Ingested via GitHub Deploy Webhook (VERIFIED_SYSTEM).'
            : 'Ingested via PagerDuty Incident Feed (AUTHORITATIVE_DOC).')
      );

      const impacted = Array.from(
        new Set([
          ...(Array.isArray(res.cascade_impacted_ids) ? res.cascade_impacted_ids : []),
          ...decisions.flatMap((d) =>
            Array.isArray(d.cascade_impacted_ids) ? (d.cascade_impacted_ids as string[]) : []
          ),
        ])
      );

      setSseState({
        stage: 'done',
        extracted_triples: extractedTriples,
        nli: {
          candidate_claim: primaryNli?.target_claim_text ? String(primaryNli.target_claim_text) : undefined,
          p_contra: pContra,
          p_entail: pEntail,
          p_neutral: pNeutral,
          structural_clash: Boolean(primaryNli?.structural_clash),
          latency_ms: Number(res.latency_ms ?? 32),
          llm_tokens_used: 0,
        },
        decision: {
          action,
          reason,
          authority_delta: decScores.delta_A !== undefined ? Number(decScores.delta_A) : undefined,
          ctx_rel: decScores.ctx_rel ? String(decScores.ctx_rel) : undefined,
          time_rel: decScores.time_rel ? String(decScores.time_rel) : undefined,
        },
        cascade: {
          impacted_claims: impacted,
          summary:
            impacted.length > 0
              ? `ATMS BFS flagged ${impacted.length} downstream claim(s) as CASCADE_IMPACTED`
              : `${provider === 'github' ? 'GitHub Deploy' : 'PagerDuty Alert'} webhook ingested cleanly with zero cascade impact.`,
        },
      });
      onGraphMutated();
    } catch (err) {
      setSseState({
        stage: 'error',
        extracted_triples: [],
        error: err instanceof Error ? err.message : `Failed to trigger ${provider} webhook`,
      });
    } finally {
      setRunningWebhook(null);
    }
  };

  const hasTrace = sseState.stage !== 'idle';
  const isPipelineActive = isStreaming || Boolean(runningPresetId) || Boolean(runningWebhook);

  if (isCollapsed) {
    return (
      <aside
        aria-label="Collapsed Ingestion Console"
        className="w-12 shrink-0 h-full border-r border-slate-200 bg-white flex flex-col items-center py-3 gap-2.5 z-20 transition-all"
      >
        {onToggleCollapse && (
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label="Expand ingestion console"
            title="Expand left panel"
            className="w-8 h-8 rounded-lg bg-slate-50 hover:bg-emerald-50 border border-slate-200 hover:border-emerald-300 text-slate-600 hover:text-emerald-700 flex items-center justify-center transition-colors cursor-pointer"
          >
            <PanelLeftOpen className="w-4 h-4" aria-hidden="true" />
          </button>
        )}

        <div className="w-6 border-t border-slate-200 my-0.5" />

        <button
          type="button"
          onClick={() => {
            setActiveTab('presets');
            onToggleCollapse?.();
          }}
          aria-label="Open Guided Scenarios"
          title="Guided Scenarios (P1–P6)"
          className={`w-8 h-8 rounded-lg flex items-center justify-center transition-colors cursor-pointer border ${
            activeTab === 'presets'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
              : 'bg-white border-transparent text-slate-500 hover:bg-slate-100 hover:text-slate-800'
          }`}
        >
          <ListChecks className="w-4 h-4" aria-hidden="true" />
        </button>

        <button
          type="button"
          onClick={() => {
            setActiveTab('custom');
            onToggleCollapse?.();
          }}
          aria-label="Open Add Custom Fact"
          title="Add Custom Fact"
          className={`w-8 h-8 rounded-lg flex items-center justify-center transition-colors cursor-pointer border ${
            activeTab === 'custom'
              ? 'bg-blue-50 border-blue-200 text-blue-700'
              : 'bg-white border-transparent text-slate-500 hover:bg-slate-100 hover:text-slate-800'
          }`}
        >
          <PlusCircle className="w-4 h-4" aria-hidden="true" />
        </button>
      </aside>
    );
  }

  return (
    <aside className="w-[340px] shrink-0 h-full border-r border-slate-200 bg-white flex flex-col overflow-hidden transition-all">
      {/* Clean 2-Tab Switcher Header + Collapse Button */}
      <div className="p-3 border-b border-slate-200 flex items-center gap-2">
        <div
          role="tablist"
          aria-label="Ingestion Mode"
          className="flex-1 grid grid-cols-2 bg-slate-100 p-1 rounded-xl border border-slate-200"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'presets'}
            onClick={() => setActiveTab('presets')}
            className={`flex items-center justify-center gap-1.5 py-1.5 px-2 rounded-lg text-xs font-medium transition-all cursor-pointer ${
              activeTab === 'presets'
                ? 'bg-white text-slate-900 shadow-xs border border-slate-200'
                : 'text-slate-600 hover:text-slate-900 border border-transparent'
            }`}
          >
            <ListChecks className="w-3.5 h-3.5 text-emerald-600 shrink-0" aria-hidden="true" />
            <span className="truncate">Scenarios</span>
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'custom'}
            onClick={() => setActiveTab('custom')}
            className={`flex items-center justify-center gap-1.5 py-1.5 px-2 rounded-lg text-xs font-medium transition-all cursor-pointer ${
              activeTab === 'custom'
                ? 'bg-white text-slate-900 shadow-xs border border-slate-200'
                : 'text-slate-600 hover:text-slate-900 border border-transparent'
            }`}
          >
            <PlusCircle className="w-3.5 h-3.5 text-blue-600 shrink-0" aria-hidden="true" />
            <span className="truncate">Custom Fact</span>
          </button>
        </div>

        {onToggleCollapse && (
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label="Collapse ingestion console"
            title="Collapse panel for full-bleed graph"
            className="p-2 rounded-lg bg-slate-50 hover:bg-slate-100 border border-slate-200 text-slate-500 hover:text-slate-900 transition-colors cursor-pointer shrink-0"
          >
            <PanelLeftClose className="w-4 h-4" aria-hidden="true" />
          </button>
        )}
      </div>

      {/* Scrollable Body */}
      <div className="flex-1 overflow-y-auto p-3.5 space-y-4">
        {activeTab === 'presets' ? (
          <section aria-label="Guided Scenarios" className="space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                SpectoCloud Presets (P1–P6)
              </span>
              <span className="text-[11px] font-mono text-slate-500">1-Click Replay</span>
            </div>

            <div className="space-y-2">
              {DEMO_PRESETS.map((preset) => {
                const isRunning = runningPresetId === preset.id;
                return (
                  <button
                    key={preset.id}
                    type="button"
                    disabled={isStreaming || Boolean(runningPresetId)}
                    onClick={() => handleRunPreset(preset)}
                    className="group w-full text-left p-3 rounded-xl bg-white hover:bg-slate-50 disabled:opacity-50 border border-slate-200 hover:border-emerald-400 transition-all cursor-pointer shadow-2xs"
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <div className="flex items-center gap-1.5 min-w-0">
                        <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-300 shrink-0">
                          {preset.code}
                        </span>
                        <span className="text-xs font-semibold text-slate-900 truncate">
                          {preset.title}
                        </span>
                      </div>
                      {isRunning ? (
                        <Loader2 className="w-3.5 h-3.5 text-emerald-600 animate-spin shrink-0" />
                      ) : (
                        <span
                          className={`text-[9px] font-mono font-semibold px-1.5 py-0.5 rounded border shrink-0 ${preset.accent}`}
                        >
                          {preset.expectedAction}
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-slate-600 line-clamp-2 leading-snug">
                      {preset.subtitle}
                    </p>
                  </button>
                );
              })}
            </div>
          </section>
        ) : (
          <section aria-label="Add Custom Fact" className="space-y-3">
            {/* Compact Simulate Live Webhook Section */}
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-2.5 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-600 flex items-center gap-1.5">
                  <Webhook className="w-3 h-3 text-blue-600" aria-hidden="true" />
                  <span>Simulate Live Webhook</span>
                </span>
                <span className="text-[9px] font-mono text-slate-500">POST /api/webhooks</span>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  disabled={isPipelineActive}
                  onClick={() => handleSimulateWebhook('github')}
                  className="flex items-center justify-center gap-1.5 px-2.5 py-2 rounded-lg text-[11px] font-medium bg-white hover:bg-emerald-50 hover:border-emerald-300 text-slate-800 border border-slate-300 disabled:opacity-50 transition-all cursor-pointer shadow-2xs"
                  title="Simulate GitHub Actions deploy of server-a (Python 3.12) in prod"
                >
                  {runningWebhook === 'github' ? (
                    <Loader2 className="w-3.5 h-3.5 text-emerald-600 animate-spin shrink-0" aria-hidden="true" />
                  ) : (
                    <GitBranch className="w-3.5 h-3.5 text-emerald-600 shrink-0" aria-hidden="true" />
                  )}
                  <span className="truncate">GitHub Deploy</span>
                </button>
                <button
                  type="button"
                  disabled={isPipelineActive}
                  onClick={() => handleSimulateWebhook('pagerduty')}
                  className="flex items-center justify-center gap-1.5 px-2.5 py-2 rounded-lg text-[11px] font-medium bg-white hover:bg-amber-50 hover:border-amber-300 text-slate-800 border border-slate-300 disabled:opacity-50 transition-all cursor-pointer shadow-2xs"
                  title="Simulate PagerDuty incident INC-9042 for billing-worker crashloop"
                >
                  {runningWebhook === 'pagerduty' ? (
                    <Loader2 className="w-3.5 h-3.5 text-amber-600 animate-spin shrink-0" aria-hidden="true" />
                  ) : (
                    <BellRing className="w-3.5 h-3.5 text-amber-600 shrink-0" aria-hidden="true" />
                  )}
                  <span className="truncate">PagerDuty Alert</span>
                </button>
              </div>
            </div>

            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                Ingest Custom Fact
              </span>
              <span className="text-[10px] font-mono text-emerald-700 bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 rounded">
                Live SSE
              </span>
            </div>

            <form onSubmit={handleCustomIngest} className="space-y-3">
              <div>
                <label htmlFor="custom-fact-text" className="block text-xs font-medium text-slate-700 mb-1">
                  Fact Statement
                </label>
                <textarea
                  id="custom-fact-text"
                  rows={4}
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  placeholder='e.g. "CI/CD upgraded server-a in prod to Python 3.12"'
                  className="w-full rounded-xl bg-white border border-slate-300 focus:border-emerald-600 focus:outline-none px-3 py-2 text-xs text-slate-900 placeholder:text-slate-400 resize-none font-mono"
                />
              </div>

              <div className="grid grid-cols-1 gap-2.5">
                <div>
                  <label htmlFor="source-tier-select" className="block text-xs font-medium text-slate-700 mb-1">
                    Source Tier (Trust τ)
                  </label>
                  <select
                    id="source-tier-select"
                    value={sourceTier}
                    onChange={(e) => {
                      const tier = e.target.value as SourceTier;
                      setSourceTier(tier);
                      setSourceName(SOURCE_TIER_META[tier].example.split(',')[0]);
                    }}
                    className="w-full rounded-lg bg-white border border-slate-300 px-2.5 py-2 text-xs font-mono text-slate-800 focus:border-emerald-600 focus:outline-none"
                  >
                    {(Object.keys(SOURCE_TIER_META) as SourceTier[]).map((tier) => (
                      <option key={tier} value={tier}>
                        {SOURCE_TIER_META[tier].label} (τ={SOURCE_TIER_META[tier].reliability})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label htmlFor="source-name-input" className="block text-xs font-medium text-slate-700 mb-1">
                    Source Name
                  </label>
                  <input
                    id="source-name-input"
                    type="text"
                    value={sourceName}
                    onChange={(e) => setSourceName(e.target.value)}
                    className="w-full rounded-lg bg-white border border-slate-300 px-2.5 py-2 text-xs font-mono text-slate-800 focus:border-emerald-600 focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label htmlFor="scope-env-select" className="block text-[11px] font-medium text-slate-700 mb-1">
                    Env
                  </label>
                  <select
                    id="scope-env-select"
                    value={scopeEnv}
                    onChange={(e) => setScopeEnv(e.target.value)}
                    className="w-full rounded-lg bg-white border border-slate-300 px-2 py-1.5 text-xs font-mono text-slate-800 focus:border-emerald-600 focus:outline-none"
                  >
                    <option value="prod">prod</option>
                    <option value="staging">staging</option>
                    <option value="">global</option>
                  </select>
                </div>

                <div>
                  <label htmlFor="scope-region-select" className="block text-[11px] font-medium text-slate-700 mb-1">
                    Region
                  </label>
                  <select
                    id="scope-region-select"
                    value={scopeRegion}
                    onChange={(e) => setScopeRegion(e.target.value)}
                    className="w-full rounded-lg bg-white border border-slate-300 px-2 py-1.5 text-xs font-mono text-slate-800 focus:border-emerald-600 focus:outline-none"
                  >
                    <option value="">any</option>
                    <option value="eu-west-1">eu-west-1</option>
                    <option value="us-east-1">us-east-1</option>
                  </select>
                </div>

                <div>
                  <label htmlFor="t-valid-input" className="block text-[11px] font-medium text-slate-700 mb-1">
                    t_valid
                  </label>
                  <input
                    id="t-valid-input"
                    type="text"
                    value={tValidFrom}
                    onChange={(e) => setTValidFrom(e.target.value)}
                    placeholder="now"
                    className="w-full rounded-lg bg-white border border-slate-300 px-2 py-1.5 text-xs font-mono text-slate-800 placeholder:text-slate-400 focus:border-emerald-600 focus:outline-none"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={!text.trim() || isStreaming}
                className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-45 text-white text-xs font-semibold transition-colors cursor-pointer shadow-xs"
              >
                {isStreaming ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />
                    <span>Streaming Belief Revision...</span>
                  </>
                ) : (
                  <>
                    <Send className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Ingest &amp; Revise Memory</span>
                  </>
                )}
              </button>
            </form>
          </section>
        )}

        {/* Collapsible / Dismissible 4-Stage Pipeline Trace Card */}
        {hasTrace && (
          <section className="pt-3 border-t border-slate-200">
            <div className="rounded-xl bg-slate-50 border border-slate-200 overflow-hidden">
              <div className="px-3 py-2 bg-white border-b border-slate-200 flex items-center justify-between gap-2">
                <button
                  type="button"
                  onClick={() => setTraceCollapsed((c) => !c)}
                  className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-800 cursor-pointer"
                >
                  <Sparkles className="w-3.5 h-3.5 text-blue-600" aria-hidden="true" />
                  <span>4-Stage Pipeline Trace</span>
                  {traceCollapsed ? (
                    <ChevronDown className="w-3.5 h-3.5 text-slate-500" />
                  ) : (
                    <ChevronUp className="w-3.5 h-3.5 text-slate-500" />
                  )}
                </button>
                <div className="flex items-center gap-1.5">
                  {sseState.nli && (
                    <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-200">
                      {sseState.nli.llm_tokens_used} tok · {sseState.nli.latency_ms.toFixed(0)}ms
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={() => setSseState({ stage: 'idle', extracted_triples: [] })}
                    aria-label="Dismiss pipeline trace"
                    className="p-0.5 rounded hover:bg-slate-100 text-slate-500 hover:text-slate-800 cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>

              {!traceCollapsed && (
                <div className="p-3 space-y-3 text-xs">
                  {sseState.stage === 'error' && (
                    <div className="p-2.5 rounded-lg bg-red-50 border border-red-200 text-red-800 text-[11px] font-mono flex items-start gap-2">
                      <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5 text-red-600" aria-hidden="true" />
                      <span>{sseState.error}</span>
                    </div>
                  )}

                  {/* Stage 1: Extracted Triples */}
                  {sseState.extracted_triples.length > 0 && (
                    <div className="space-y-1">
                      <div className="text-[10px] font-semibold text-slate-600 flex items-center gap-1.5">
                        <span
                          className={`w-4 h-4 rounded-full bg-blue-100 text-blue-800 flex items-center justify-center text-[9px] font-bold ${
                            isPipelineActive && sseState.stage === 'extract_canonicalize'
                              ? 'animate-stage-pulse'
                              : ''
                          }`}
                        >
                          1
                        </span>
                        <span>Extracted Triple</span>
                      </div>
                      {sseState.extracted_triples.map((t, idx) => (
                        <div
                          key={idx}
                          className="px-2.5 py-1.5 rounded-lg bg-white border border-slate-200 font-mono text-[11px] text-slate-800 flex items-center gap-1.5 flex-wrap"
                        >
                          <span className="text-blue-700 font-semibold">{t.subject}</span>
                          <ArrowRight className="w-3 h-3 text-slate-400" aria-hidden="true" />
                          <span className="text-emerald-700">{t.predicate}</span>
                          <ArrowRight className="w-3 h-3 text-slate-400" aria-hidden="true" />
                          <span className="text-slate-900 font-medium">{t.object_text}</span>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Stage 2: DeBERTa-v3 NLI */}
                  {sseState.nli && (
                    <div className="space-y-1.5">
                      <div className="flex items-center justify-between text-[10px] font-semibold text-slate-600">
                        <div className="flex items-center gap-1.5">
                          <span
                            className={`w-4 h-4 rounded-full bg-indigo-100 text-indigo-800 flex items-center justify-center text-[9px] font-bold ${
                              isPipelineActive && sseState.stage === 'nli_scores'
                                ? 'animate-stage-pulse'
                                : ''
                            }`}
                          >
                            2
                          </span>
                          <span className="flex items-center gap-1">
                            <Cpu className="w-3 h-3 text-indigo-600" aria-hidden="true" />
                            Local DeBERTa-v3 NLI
                          </span>
                        </div>
                        {sseState.nli.structural_clash && (
                          <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-amber-50 text-amber-900 border border-amber-300">
                            STRUCTURAL CLASH
                          </span>
                        )}
                      </div>

                      <div className="space-y-1.5 font-mono text-[10px] bg-white border border-slate-200 rounded-lg p-2">
                        {[
                          { label: 'Contradiction', val: sseState.nli.p_contra, bar: 'bg-red-500', text: 'text-red-700' },
                          { label: 'Entailment', val: sseState.nli.p_entail, bar: 'bg-emerald-600', text: 'text-emerald-700' },
                          { label: 'Neutral', val: sseState.nli.p_neutral, bar: 'bg-slate-400', text: 'text-slate-600' },
                        ].map((row) => (
                          <div key={row.label} className="space-y-0.5">
                            <div className="flex justify-between">
                              <span className="text-slate-600">{row.label}</span>
                              <span className={`font-semibold ${row.text}`}>{(row.val * 100).toFixed(1)}%</span>
                            </div>
                            <div className="h-1.5 w-full rounded-full bg-slate-100 overflow-hidden">
                              <div
                                className={`h-full rounded-full transition-all duration-500 ${row.bar}`}
                                style={{ width: `${Math.min(100, Math.max(2, row.val * 100))}%` }}
                              />
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Stage 3: Hansson Belief Revision */}
                  {sseState.decision && (
                    <div className="space-y-1.5">
                      <div className="flex items-center justify-between text-[10px] font-semibold text-slate-600">
                        <div className="flex items-center gap-1.5">
                          <span
                            className={`w-4 h-4 rounded-full bg-emerald-100 text-emerald-800 flex items-center justify-center text-[9px] font-bold ${
                              isPipelineActive && sseState.stage === 'revision_decision'
                                ? 'animate-stage-pulse'
                                : ''
                            }`}
                          >
                            3
                          </span>
                          <span>Belief Revision</span>
                        </div>
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold border ${decisionBadgeStyle(
                            sseState.decision.action
                          )}`}
                        >
                          {sseState.decision.action}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-700 bg-white border border-slate-200 rounded-lg px-2.5 py-1.5 leading-snug">
                        {sseState.decision.reason}
                      </p>
                      {(sseState.decision.ctx_rel || sseState.decision.time_rel) && (
                        <div className="flex flex-wrap gap-1.5 text-[10px] font-mono text-slate-600">
                          {sseState.decision.ctx_rel && (
                            <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200">
                              ctx:{sseState.decision.ctx_rel}
                            </span>
                          )}
                          {sseState.decision.time_rel && (
                            <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200">
                              time:{sseState.decision.time_rel}
                            </span>
                          )}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Stage 4: Cascade & Graph Mutation */}
                  {sseState.cascade && (
                    <div className="space-y-1.5">
                      <div className="flex items-center gap-1.5 text-[10px] font-semibold text-slate-600">
                        <span
                          className={`w-4 h-4 rounded-full bg-amber-100 text-amber-900 flex items-center justify-center text-[9px] font-bold ${
                            isPipelineActive && sseState.stage === 'cascade_and_graph'
                              ? 'animate-stage-pulse'
                              : ''
                          }`}
                        >
                          4
                        </span>
                        <span>ATMS Cascade</span>
                      </div>
                      <div
                        className={`p-2 rounded-lg border text-[11px] flex items-start gap-2 ${
                          sseState.cascade.impacted_claims.length > 0
                            ? 'bg-amber-50 border-amber-300 text-amber-950'
                            : 'bg-emerald-50 border-emerald-200 text-emerald-950'
                        }`}
                      >
                        {sseState.cascade.impacted_claims.length > 0 ? (
                          <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0 mt-0.5" aria-hidden="true" />
                        ) : (
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" aria-hidden="true" />
                        )}
                        <div className="space-y-1">
                          <div>{sseState.cascade.summary}</div>
                          {sseState.cascade.impacted_claims.length > 0 && (
                            <div className="flex flex-wrap gap-1 pt-0.5">
                              {sseState.cascade.impacted_claims.map((cid) => (
                                <span
                                  key={cid}
                                  className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-900 border border-amber-300 font-mono text-[10px]"
                                >
                                  {cid}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </section>
        )}
      </div>
    </aside>
  );
}
