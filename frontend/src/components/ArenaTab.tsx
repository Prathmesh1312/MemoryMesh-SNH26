import { useState } from 'react';
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Clock,
  Cpu,
  Filter,
  Loader2,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Swords,
} from 'lucide-react';
import { compareQuery } from '../api/client';
import { ARENA_QUICK_QUERIES, SOURCE_TIER_META, STATUS_META, type ArenaQuickQuery } from '../constants';
import type { CompareQueryResponse, LLMProvider } from '../types';

interface ArenaTabProps {
  llmProvider: LLMProvider;
}

// Bug #10: Format datetime-local value as explicit UTC ISO string (never local-timezone Date.toISOString)
function formatAsOfUtc(asOfDate: string): string | null {
  const trimmed = asOfDate.trim();
  if (!trimmed) return null;
  if (trimmed.endsWith('Z')) return trimmed;
  return trimmed.length === 16 ? `${trimmed}:00Z` : `${trimmed}Z`;
}

export function ArenaTab({ llmProvider }: ArenaTabProps) {
  const [query, setQuery] = useState(ARENA_QUICK_QUERIES[0].query);
  const [asOfDate, setAsOfDate] = useState('');
  const [scopeEnv, setScopeEnv] = useState('prod');
  const [scopeRegion, setScopeRegion] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CompareQueryResponse | null>(null);

  const executeCompare = async (
    q: string,
    asOf: string | null,
    scope: Record<string, string> | null
  ) => {
    if (!q.trim()) return;
    setIsLoading(true);
    setError(null);
    try {
      const res = await compareQuery({
        query: q.trim(),
        as_of_event: asOf || null,
        context_scope: scope && Object.keys(scope).length > 0 ? scope : null,
        llm_provider: llmProvider,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to run comparison query');
    } finally {
      setIsLoading(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const scope: Record<string, string> = {};
    if (scopeEnv) scope.env = scopeEnv;
    if (scopeRegion) scope.region = scopeRegion;
    const iso = formatAsOfUtc(asOfDate);
    executeCompare(query, iso, Object.keys(scope).length > 0 ? scope : null);
  };

  const handleQuickQuery = (item: ArenaQuickQuery) => {
    setQuery(item.query);
    setAsOfDate(item.as_of_event ? item.as_of_event.slice(0, 16) : '');
    setScopeEnv(item.context_scope?.env ?? '');
    setScopeRegion(item.context_scope?.region ?? '');
    executeCompare(item.query, item.as_of_event, item.context_scope);
  };

  return (
    <div className="flex-1 h-full overflow-y-auto bg-[#F8FAFC] p-6">
      <div className="max-w-7xl mx-auto space-y-5">
        {/* Header + Query Controls */}
        <div className="rounded-2xl bg-white border border-slate-200 p-5 space-y-4 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-blue-50 border border-blue-200 flex items-center justify-center">
                <Swords className="w-5 h-5 text-blue-600" aria-hidden="true" />
              </div>
              <div>
                <h1 className="text-base font-semibold text-slate-900">
                  Standard Vector RAG vs MemoryMesh Arena
                </h1>
                <p className="text-xs text-slate-600">
                  Side-by-side live evaluation on identical chunks, embeddings (BGE-small-en-v1.5), and QA LLM.
                </p>
              </div>
            </div>
            <span className="text-[11px] font-mono px-2.5 py-1 rounded-lg bg-slate-50 border border-slate-200 text-slate-700">
              POST /api/query/compare
            </span>
          </div>

          {/* 5 Quick-Fire Scenario Chips */}
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 mr-1">
              Quick-Fire:
            </span>
            {ARENA_QUICK_QUERIES.map((item) => (
              <button
                key={item.id}
                type="button"
                disabled={isLoading}
                onClick={() => handleQuickQuery(item)}
                className="px-3 py-1.5 rounded-full bg-slate-50 hover:bg-blue-50 disabled:opacity-50 border border-slate-300 hover:border-blue-400 text-xs font-medium text-slate-700 hover:text-blue-800 shadow-2xs transition-all cursor-pointer flex items-center gap-1.5"
              >
                <Sparkles className="w-3 h-3 text-blue-600" aria-hidden="true" />
                <span>{item.label}</span>
              </button>
            ))}
          </div>

          {/* Custom Query Bar */}
          <form onSubmit={handleSubmit} className="grid grid-cols-1 lg:grid-cols-12 gap-2.5">
            <div className="lg:col-span-6 relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
              <input
                type="text"
                aria-label="Comparison question"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Ask a temporal, conflict-sensitive, or context-scoped InfraOps question..."
                className="w-full pl-9 pr-3 py-2.5 rounded-xl bg-white border border-slate-300 focus:border-blue-600 focus:outline-none text-xs text-slate-900 placeholder:text-slate-400"
              />
            </div>

            <div className="lg:col-span-2 relative">
              <Calendar
                className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none"
                aria-hidden="true"
              />
              <input
                type="datetime-local"
                aria-label="As-of UTC timestamp"
                value={asOfDate}
                onChange={(e) => setAsOfDate(e.target.value)}
                title="Optional bi-temporal as_of event timestamp (UTC)"
                className="w-full pl-8 pr-2 py-2.5 rounded-xl bg-white border border-slate-300 focus:border-blue-600 focus:outline-none text-[11px] font-mono text-slate-800"
              />
            </div>

            <div className="lg:col-span-2 flex gap-1.5">
              <select
                aria-label="Environment scope"
                value={scopeEnv}
                onChange={(e) => setScopeEnv(e.target.value)}
                className="w-1/2 px-2 py-2.5 rounded-xl bg-white border border-slate-300 text-[11px] font-mono text-slate-800 focus:border-blue-600 focus:outline-none"
              >
                <option value="">All env</option>
                <option value="prod">prod</option>
                <option value="staging">staging</option>
              </select>
              <select
                aria-label="Region scope"
                value={scopeRegion}
                onChange={(e) => setScopeRegion(e.target.value)}
                className="w-1/2 px-2 py-2.5 rounded-xl bg-white border border-slate-300 text-[11px] font-mono text-slate-800 focus:border-blue-600 focus:outline-none"
              >
                <option value="">Any reg</option>
                <option value="eu-west-1">eu-west-1</option>
                <option value="us-east-1">us-east-1</option>
              </select>
            </div>

            <div className="lg:col-span-2">
              <button
                type="submit"
                disabled={isLoading || !query.trim()}
                className="w-full h-full py-2.5 px-4 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold transition-colors flex items-center justify-center gap-2 cursor-pointer shadow-xs"
              >
                {isLoading ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />
                    <span>Running...</span>
                  </>
                ) : (
                  <>
                    <Swords className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Compare Live</span>
                  </>
                )}
              </button>
            </div>
          </form>

          {error && (
            <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-800 text-xs font-mono flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 shrink-0 text-red-600" aria-hidden="true" />
              <span>{error}</span>
            </div>
          )}
        </div>

        {/* Split-Screen Comparison Result */}
        {isLoading && !result ? (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 animate-fade-up" aria-busy="true">
            {[0, 1].map((idx) => (
              <div
                key={idx}
                className="rounded-2xl bg-white border border-slate-200 p-5 space-y-4 shadow-xs"
              >
                <div className="h-5 w-48 rounded-md bg-slate-200/80 animate-pulse" />
                <div className="h-24 w-full rounded-xl bg-slate-100 animate-pulse" />
                <div className="space-y-2">
                  <div className="h-14 w-full rounded-xl bg-slate-100 animate-pulse" />
                  <div className="h-14 w-full rounded-xl bg-slate-100 animate-pulse" />
                </div>
              </div>
            ))}
          </div>
        ) : !result && !isLoading ? (
          <div className="rounded-2xl bg-white border border-dashed border-slate-300 p-12 text-center">
            <Swords className="w-10 h-10 text-slate-400 mx-auto mb-3" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-slate-900 mb-1">
              Select a Quick-Fire Scenario to Run a Live Comparison
            </h2>
            <p className="text-xs text-slate-600 max-w-lg mx-auto leading-relaxed">
              Compare how Standard Vector RAG leaks stale facts and unverified Slack rumors while MemoryMesh enforces bi-temporal validity, Subjective Logic trust, and dependency cascades.
            </p>
          </div>
        ) : result ? (
          <div className="space-y-4 animate-fade-up">
            {/* Diff Highlight Banner */}
            {result.diff_highlights && result.diff_highlights.length > 0 && (
              <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-3 flex flex-wrap items-center gap-2 text-xs text-emerald-950">
                <span className="font-mono text-[10px] font-bold uppercase px-2 py-0.5 rounded bg-emerald-600 text-white">
                  Key Diff
                </span>
                {result.diff_highlights.map((h, i) => (
                  <span key={i} className="text-xs font-medium">
                    {h}
                  </span>
                ))}
              </div>
            )}

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              {/* LEFT CARD: Standard Vector RAG */}
              <div className="rounded-2xl bg-white border border-red-200 overflow-hidden flex flex-col shadow-xs card-elevate">
                <div className="px-5 py-3.5 bg-red-50/70 border-b border-red-200 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <ShieldAlert className="w-4 h-4 text-red-600 shrink-0" aria-hidden="true" />
                    <div>
                      <h2 className="text-sm font-semibold text-red-950">
                        Standard Vector RAG (Baseline)
                      </h2>
                      <p className="text-[11px] text-red-800/80">
                        Flat FAISS Top-K · Append-Only · No Temporal or Trust Filter
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 text-[10px] font-mono text-slate-700">
                    <span className="px-2 py-0.5 rounded bg-white border border-slate-200 flex items-center gap-1">
                      <Clock className="w-3 h-3 text-slate-500" aria-hidden="true" />
                      {result.naive_rag.latency_ms.toFixed(0)}ms
                    </span>
                    <span className="px-2 py-0.5 rounded bg-white border border-slate-200 flex items-center gap-1">
                      <Cpu className="w-3 h-3 text-slate-500" aria-hidden="true" />
                      {result.naive_rag.tokens_used} tok
                    </span>
                  </div>
                </div>

                <div className="p-5 space-y-4 flex-1">
                  {/* Contamination Warnings */}
                  {result.naive_rag.warnings.length > 0 && (
                    <div className="p-3 rounded-xl bg-red-50 border border-red-200 space-y-1.5">
                      {result.naive_rag.warnings.map((w, i) => (
                        <div key={i} className="flex items-start gap-2 text-xs text-red-900">
                          <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5 text-red-600" aria-hidden="true" />
                          <span>{w}</span>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Answer */}
                  <div className="space-y-1.5">
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      Generated Answer
                    </div>
                    <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-sm text-slate-800 leading-relaxed whitespace-pre-wrap">
                      {result.naive_rag.answer}
                    </div>
                  </div>

                  {/* Retrieved Raw Chunks */}
                  <div className="space-y-2">
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      Retrieved Raw Vector Chunks ({result.naive_rag.retrieved_chunks.length})
                    </div>
                    <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                      {result.naive_rag.retrieved_chunks.map((ch, idx) => (
                        <div
                          key={idx}
                          className={`p-3 rounded-xl border text-xs space-y-1 ${
                            ch.is_rumor
                              ? 'bg-rose-50 border-rose-200'
                              : ch.is_stale
                                ? 'bg-amber-50 border-amber-200'
                                : 'bg-slate-50 border-slate-200'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2 text-[10px] font-mono">
                            <div className="flex items-center gap-1.5">
                              <span className="text-slate-600">cos={ch.score.toFixed(3)}</span>
                              {ch.is_rumor && (
                                <span className="px-1.5 py-0.5 rounded bg-rose-100 text-rose-800 border border-rose-300 font-bold">
                                  ✕ RUMOR LEAK
                                </span>
                              )}
                              {ch.is_stale && (
                                <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-900 border border-amber-300 font-bold">
                                  ○ STALE FACT
                                </span>
                              )}
                            </div>
                            <span className="text-slate-500">{ch.source ?? 'raw_chunk'}</span>
                          </div>
                          <p className="text-slate-800 leading-snug">{ch.text}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>

              {/* RIGHT CARD: MemoryMesh */}
              <div className="rounded-2xl bg-white border border-emerald-300 overflow-hidden flex flex-col shadow-xs card-elevate">
                <div className="px-5 py-3.5 bg-emerald-50/80 border-b border-emerald-200 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0" aria-hidden="true" />
                    <div>
                      <h2 className="text-sm font-semibold text-emerald-950">
                        MemoryMesh (Conflict-Aware Bi-Temporal)
                      </h2>
                      <p className="text-[11px] text-emerald-800/80">
                        as_of SQLite + RRF + Subjective Logic + ATMS Cascade
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 text-[10px] font-mono text-slate-700">
                    <span className="px-2 py-0.5 rounded bg-white border border-emerald-200 flex items-center gap-1">
                      <Clock className="w-3 h-3 text-emerald-600" aria-hidden="true" />
                      {result.memorymesh.latency_ms.toFixed(0)}ms
                    </span>
                    <span className="px-2 py-0.5 rounded bg-white border border-emerald-200 flex items-center gap-1">
                      <Cpu className="w-3 h-3 text-emerald-600" aria-hidden="true" />
                      {result.memorymesh.tokens_used} tok
                    </span>
                  </div>
                </div>

                <div className="p-5 space-y-4 flex-1">
                  {/* Filtered Out Summary */}
                  <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-mono">
                    <span className="flex items-center gap-1 px-2 py-1 rounded-lg bg-slate-100 border border-slate-200 text-slate-700 font-semibold">
                      <Filter className="w-3 h-3 text-emerald-600" aria-hidden="true" />
                      Filtered Out:
                    </span>
                    <span className="px-2 py-1 rounded-lg bg-slate-50 border border-slate-200 text-slate-700">
                      {result.memorymesh.filtered_out.superseded} Historical
                    </span>
                    <span className="px-2 py-1 rounded-lg bg-rose-50 border border-rose-200 text-rose-800">
                      {result.memorymesh.filtered_out.quarantined} Quarantined
                    </span>
                    <span className="px-2 py-1 rounded-lg bg-blue-50 border border-blue-200 text-blue-800">
                      {result.memorymesh.filtered_out.out_of_scope} Out-of-Scope
                    </span>
                  </div>

                  {/* Conflict & Cascade Alerts */}
                  {(result.memorymesh.conflict_alerts.length > 0 ||
                    result.memorymesh.cascade_alerts.length > 0) && (
                    <div className="space-y-2">
                      {result.memorymesh.conflict_alerts.map((alert, i) => (
                        <div
                          key={`c-${i}`}
                          className="p-2.5 rounded-xl bg-red-50 border border-red-200 text-xs text-red-900 flex items-start gap-2"
                        >
                          <ShieldAlert className="w-3.5 h-3.5 text-red-600 shrink-0 mt-0.5" aria-hidden="true" />
                          <span>{alert}</span>
                        </div>
                      ))}
                      {result.memorymesh.cascade_alerts.map((alert, i) => (
                        <div
                          key={`k-${i}`}
                          className="p-2.5 rounded-xl bg-amber-50 border border-amber-300 text-xs text-amber-950 flex items-start gap-2"
                        >
                          <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0 mt-0.5" aria-hidden="true" />
                          <span>{alert}</span>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Answer */}
                  <div className="space-y-1.5">
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-emerald-800 flex items-center gap-1.5">
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" aria-hidden="true" />
                      <span>Provenance-Verified Answer</span>
                    </div>
                    <div className="p-3.5 rounded-xl bg-emerald-50/40 border border-emerald-200 text-sm text-slate-900 leading-relaxed whitespace-pre-wrap">
                      {result.memorymesh.answer}
                    </div>
                  </div>

                  {/* Provenance-Cited Claims */}
                  <div className="space-y-2">
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      Cited Bi-Temporal Claims ({result.memorymesh.active_claims.length})
                    </div>
                    <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                      {result.memorymesh.active_claims.map((claim) => {
                        const statusMeta = STATUS_META[claim.status] ?? STATUS_META.ACTIVE;
                        const tierMeta =
                          SOURCE_TIER_META[claim.source_tier] ?? SOURCE_TIER_META.VERIFIED_SYSTEM;
                        return (
                          <div
                            key={claim.claim_id}
                            className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs space-y-1.5"
                          >
                            <div className="flex items-center justify-between gap-2 flex-wrap">
                              <div className="flex items-center gap-1.5">
                                <span
                                  className={`px-1.5 py-0.5 rounded text-[9px] font-mono font-bold border ${statusMeta.bgClass} ${statusMeta.borderClass} ${statusMeta.textClass}`}
                                >
                                  {statusMeta.symbol} {statusMeta.shortLabel}
                                </span>
                                <span
                                  className={`px-1.5 py-0.5 rounded text-[9px] font-mono border ${tierMeta.badgeClass}`}
                                >
                                  {claim.source_name}
                                </span>
                              </div>
                              <span className="text-[10px] font-mono text-emerald-700 font-bold">
                                E(ω) {(claim.confidence * 100).toFixed(0)}%
                              </span>
                            </div>
                            <p className="text-slate-900 leading-snug">{claim.claim_text}</p>
                            <div className="text-[10px] font-mono text-slate-500 flex items-center justify-between">
                              <span>
                                {Object.entries(claim.context_scope)
                                  .map(([k, v]) => `${k}:${v}`)
                                  .join(' · ') || 'global'}
                              </span>
                              <span>valid from {claim.t_valid_from.slice(0, 10)}</span>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
