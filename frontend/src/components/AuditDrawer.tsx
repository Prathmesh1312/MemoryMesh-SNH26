import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  FileText,
  GitCommitHorizontal,
  GitMerge,
  Loader2,
  Scale,
  ShieldAlert,
  X,
} from 'lucide-react';
import { getClaimAudit, resolveConflict } from '../api/client';
import { SOURCE_TIER_META, STATUS_META } from '../constants';
import type { ClaimAuditResponse, GraphEdgeData } from '../types';

interface AuditDrawerProps {
  selectedEdge: GraphEdgeData | null;
  onClose: () => void;
  onConflictResolved: () => void;
}

function formatIso(iso?: string | null): string {
  if (!iso) return 'OPEN (Current)';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toISOString().replace('T', ' ').slice(0, 16) + ' UTC';
}

export function AuditDrawer({
  selectedEdge,
  onClose,
  onConflictResolved,
}: AuditDrawerProps) {
  const [audit, setAudit] = useState<ClaimAuditResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [resolving, setResolving] = useState<string | null>(null);
  const [resolveMessage, setResolveMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedEdge) {
      setAudit(null);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setResolveMessage(null);

    getClaimAudit(selectedEdge.claim_id || selectedEdge.id)
      .then((data) => {
        if (!cancelled) setAudit(data);
      })
      .catch(() => {
        if (!cancelled) {
          const conf = selectedEdge.confidence ?? 0.8;
          const b = selectedEdge.belief ?? Math.max(0.1, conf - 0.15);
          const u = selectedEdge.uncertainty ?? 0.25;
          const d = selectedEdge.disbelief ?? Math.max(0, 1 - b - u);
          setAudit({
            claim_id: selectedEdge.claim_id || selectedEdge.id,
            subject_name: selectedEdge.source,
            predicate: selectedEdge.predicate,
            object_text: selectedEdge.object_text,
            claim_text: selectedEdge.claim_text,
            status: selectedEdge.status,
            context_scope: selectedEdge.context_scope,
            t_valid_from: selectedEdge.t_valid_from,
            t_valid_to: selectedEdge.t_valid_to,
            t_created: selectedEdge.t_created,
            t_expired: selectedEdge.t_expired,
            subjective_logic: {
              belief: b,
              disbelief: d,
              uncertainty: u,
              base_rate: 0.5,
              confidence: conf,
            },
            cascade_warning: selectedEdge.cascade_warning,
            superseded_by: selectedEdge.superseded_by,
            provenance: selectedEdge.source_name
              ? [
                  {
                    prov_id: 'edge-prov',
                    source_id: 'src',
                    source_name: selectedEdge.source_name,
                    source_tier: selectedEdge.source_tier ?? 'VERIFIED_SYSTEM',
                    raw_excerpt: selectedEdge.claim_text,
                    ingested_at: selectedEdge.t_created,
                    extraction_conf: 0.95,
                    stance: 'SUPPORTS',
                  },
                ]
              : [],
            revision_history: [],
            conflicts: selectedEdge.conflict_id
              ? [
                  {
                    conflict_id: selectedEdge.conflict_id,
                    claim_a_id: selectedEdge.claim_id || selectedEdge.id,
                    claim_b_id: 'conflicting-claim',
                    nli_contra: 0.93,
                    structural_clash: true,
                    resolution_action: 'FLAG_CONFLICT',
                    resolution_reason: 'Equal-authority contemporaneous claims conflict.',
                    is_resolved: false,
                  },
                ]
              : [],
            dependencies: [],
          });
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedEdge]);

  if (!selectedEdge) return null;

  const currentClaimId = audit?.claim_id ?? selectedEdge.claim_id ?? selectedEdge.id;
  const status = audit?.status ?? selectedEdge.status;
  const meta = STATUS_META[status] ?? STATUS_META.ACTIVE;
  const sl = audit?.subjective_logic ?? {
    belief: selectedEdge.belief ?? 0.65,
    disbelief: selectedEdge.disbelief ?? 0.05,
    uncertainty: selectedEdge.uncertainty ?? 0.3,
    base_rate: 0.5,
    confidence: selectedEdge.confidence ?? 0.8,
  };

  // Bug #13: Re-fetch getClaimAudit() and update drawer state immediately after resolveConflict() succeeds
  const handleResolve = async (
    conflictId: string,
    resolution: 'accept_a' | 'accept_b' | 'coexist'
  ) => {
    setResolving(resolution);
    setResolveMessage(null);
    try {
      await resolveConflict(conflictId, resolution);
      try {
        const refreshed = await getClaimAudit(selectedEdge.claim_id || selectedEdge.id);
        setAudit(refreshed);
      } catch {
        // Keep existing audit if immediate re-fetch fails
      }
      setResolveMessage(`Conflict resolved via ${resolution.toUpperCase()}.`);
      onConflictResolved();
    } catch (err) {
      setResolveMessage(err instanceof Error ? err.message : 'Failed to resolve conflict');
    } finally {
      setResolving(null);
    }
  };

  const unresolvedConflicts = (audit?.conflicts ?? []).filter((c) => !c.is_resolved);

  return (
    <aside
      aria-label="Claim Provenance and Audit"
      className="w-[360px] shrink-0 h-full border-l border-slate-200 bg-white flex flex-col overflow-hidden z-30 shadow-lg animate-drawer-slide"
    >
      {/* Header */}
      <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between gap-2 bg-slate-50/70">
        <div className="flex items-center gap-2 min-w-0">
          <Scale className="w-4 h-4 text-blue-600 shrink-0" aria-hidden="true" />
          <div className="min-w-0">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-900 truncate">
              Claim Audit &amp; Provenance
            </h2>
            <p className="text-[10px] font-mono text-slate-500 truncate">
              {currentClaimId}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close audit drawer"
          className="p-1.5 rounded-lg hover:bg-slate-200/70 text-slate-500 hover:text-slate-900 transition-colors cursor-pointer"
        >
          <X className="w-4 h-4" aria-hidden="true" />
        </button>
      </div>

      {/* Body */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {loading ? (
          <div className="flex items-center justify-center py-12 text-slate-500 gap-2 text-xs font-mono">
            <Loader2 className="w-4 h-4 animate-spin text-emerald-600" aria-hidden="true" />
            <span>Loading claim audit...</span>
          </div>
        ) : (
          <>
            {/* Claim Summary & Status */}
            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span
                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10px] font-mono font-bold border ${meta.bgClass} ${meta.borderClass} ${meta.textClass}`}
                >
                  <span aria-hidden="true">{meta.symbol}</span>
                  <span>{meta.shortLabel}</span>
                </span>
                <span className="text-[10px] font-mono text-slate-600">
                  {Object.entries(audit?.context_scope ?? selectedEdge.context_scope)
                    .map(([k, v]) => `${k}:${v}`)
                    .join(' · ') || 'scope:global'}
                </span>
              </div>
              <p className="text-xs text-slate-900 font-medium leading-relaxed">
                {audit?.claim_text ?? selectedEdge.claim_text}
              </p>
              {audit?.cascade_warning && (
                <div className="p-2 rounded-lg bg-amber-50 border border-amber-300 text-amber-950 text-[11px] flex items-start gap-2">
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0 mt-0.5" aria-hidden="true" />
                  <span>{audit.cascade_warning}</span>
                </div>
              )}
            </div>

            {resolveMessage && (
              <div className="p-2.5 rounded-xl bg-emerald-50 border border-emerald-200 text-xs font-medium text-emerald-900 flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" aria-hidden="true" />
                <span>{resolveMessage}</span>
              </div>
            )}

            {/* HITL Conflict Resolver */}
            {(status === 'CONFLICTED' || unresolvedConflicts.length > 0) && (
              <div className="p-3.5 rounded-xl bg-red-50 border border-red-200 space-y-2.5">
                <div className="flex items-center gap-2 text-red-900 text-xs font-semibold">
                  <ShieldAlert className="w-4 h-4 text-red-600" aria-hidden="true" />
                  <span>Unresolved Contradiction</span>
                </div>
                {unresolvedConflicts.map((c) => (
                  <div key={c.conflict_id} className="space-y-2 text-[11px]">
                    <p className="text-slate-700 leading-snug">{c.resolution_reason}</p>
                    <div className="flex items-center justify-between text-[10px] font-mono text-red-900 bg-white border border-red-200 px-2 py-1 rounded-md">
                      <span>DeBERTa p_contra: {(c.nli_contra * 100).toFixed(1)}%</span>
                      <span className="font-semibold">
                        {c.structural_clash ? 'STRUCTURAL CLASH' : 'SEMANTIC'}
                      </span>
                    </div>
                    {(c.claim_a_text || c.claim_b_text) && (
                      <div className="space-y-1.5 pt-0.5">
                        <div className="p-2 rounded-lg bg-white border border-emerald-200 space-y-0.5">
                          <div className="flex items-center justify-between text-[9px] font-mono font-bold text-emerald-800">
                            <span>CLAIM A</span>
                            {c.claim_a_source && (
                              <span className="text-slate-500 font-normal truncate max-w-[160px]">
                                {c.claim_a_source}
                              </span>
                            )}
                          </div>
                          <p className="text-[11px] text-slate-800 leading-snug">
                            {c.claim_a_text || c.claim_a_id}
                          </p>
                        </div>
                        <div className="p-2 rounded-lg bg-white border border-blue-200 space-y-0.5">
                          <div className="flex items-center justify-between text-[9px] font-mono font-bold text-blue-800">
                            <span>CLAIM B</span>
                            {c.claim_b_source && (
                              <span className="text-slate-500 font-normal truncate max-w-[160px]">
                                {c.claim_b_source}
                              </span>
                            )}
                          </div>
                          <p className="text-[11px] text-slate-800 leading-snug">
                            {c.claim_b_text || c.claim_b_id}
                          </p>
                        </div>
                      </div>
                    )}
                    <div className="grid grid-cols-1 gap-1.5 pt-1">
                      <button
                        type="button"
                        disabled={Boolean(resolving)}
                        onClick={() => handleResolve(c.conflict_id, 'accept_a')}
                        className="w-full py-1.5 px-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-[11px] font-semibold transition-colors cursor-pointer"
                      >
                        {resolving === 'accept_a' ? 'Resolving...' : 'Accept Claim A (Supersede B)'}
                      </button>
                      <button
                        type="button"
                        disabled={Boolean(resolving)}
                        onClick={() => handleResolve(c.conflict_id, 'accept_b')}
                        className="w-full py-1.5 px-2.5 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-[11px] font-semibold transition-colors cursor-pointer"
                      >
                        {resolving === 'accept_b' ? 'Resolving...' : 'Accept Claim B (Supersede A)'}
                      </button>
                      <button
                        type="button"
                        disabled={Boolean(resolving)}
                        onClick={() => handleResolve(c.conflict_id, 'coexist')}
                        className="w-full py-1.5 px-2.5 rounded-lg bg-white hover:bg-slate-50 disabled:opacity-50 text-slate-800 border border-slate-300 text-[11px] font-medium transition-colors cursor-pointer"
                      >
                        {resolving === 'coexist' ? 'Resolving...' : 'Allow Coexistence'}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Subjective Logic Opinion */}
            <section className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                  Subjective Logic ω = (b, d, u, E)
                </span>
                <span className="text-xs font-mono font-bold text-emerald-700">
                  E(ω) = {(sl.confidence * 100).toFixed(1)}%
                </span>
              </div>

              <div className="h-2.5 w-full rounded-full bg-slate-100 overflow-hidden flex border border-slate-200">
                <div
                  className="bg-emerald-600 h-full transition-all"
                  style={{ width: `${sl.belief * 100}%` }}
                  title={`Belief (b): ${(sl.belief * 100).toFixed(1)}%`}
                />
                <div
                  className="bg-red-500 h-full transition-all"
                  style={{ width: `${sl.disbelief * 100}%` }}
                  title={`Disbelief (d): ${(sl.disbelief * 100).toFixed(1)}%`}
                />
                <div
                  className="bg-slate-400 h-full transition-all"
                  style={{ width: `${sl.uncertainty * 100}%` }}
                  title={`Uncertainty (u): ${(sl.uncertainty * 100).toFixed(1)}%`}
                />
              </div>

              <div className="grid grid-cols-3 gap-2 font-mono text-[10px]">
                <div className="p-2 rounded-lg bg-slate-50 border border-slate-200 text-center">
                  <div className="text-slate-500">Belief (b)</div>
                  <div className="text-emerald-700 font-bold text-xs">{sl.belief.toFixed(3)}</div>
                </div>
                <div className="p-2 rounded-lg bg-slate-50 border border-slate-200 text-center">
                  <div className="text-slate-500">Disbelief (d)</div>
                  <div className="text-red-700 font-bold text-xs">{sl.disbelief.toFixed(3)}</div>
                </div>
                <div className="p-2 rounded-lg bg-slate-50 border border-slate-200 text-center">
                  <div className="text-slate-500">Uncert. (u)</div>
                  <div className="text-slate-700 font-bold text-xs">{sl.uncertainty.toFixed(3)}</div>
                </div>
              </div>
            </section>

            {/* Bi-Temporal Coordinates */}
            <section className="space-y-1.5">
              <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                <Clock className="w-3 h-3 text-blue-600" aria-hidden="true" />
                <span>Bi-Temporal Coordinates</span>
              </div>
              <div className="grid grid-cols-2 gap-2 text-[10px] font-mono">
                <div className="p-2 rounded-lg bg-slate-50 border border-slate-200">
                  <div className="text-slate-500">t_valid_from</div>
                  <div className="text-slate-900 font-medium mt-0.5">{formatIso(audit?.t_valid_from)}</div>
                </div>
                <div className="p-2 rounded-lg bg-slate-50 border border-slate-200">
                  <div className="text-slate-500">t_valid_to</div>
                  <div className="text-slate-900 font-medium mt-0.5">{formatIso(audit?.t_valid_to)}</div>
                </div>
                <div className="p-2 rounded-lg bg-slate-50 border border-slate-200">
                  <div className="text-slate-500">t_created (ingest)</div>
                  <div className="text-blue-800 font-medium mt-0.5">{formatIso(audit?.t_created)}</div>
                </div>
                <div className="p-2 rounded-lg bg-slate-50 border border-slate-200">
                  <div className="text-slate-500">t_expired</div>
                  <div className="text-blue-800 font-medium mt-0.5">{formatIso(audit?.t_expired)}</div>
                </div>
              </div>
            </section>

            {/* Source Provenance List */}
            <section className="space-y-1.5">
              <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                <FileText className="w-3 h-3 text-emerald-600" aria-hidden="true" />
                <span>Source Provenance ({audit?.provenance.length ?? 0})</span>
              </div>
              {(audit?.provenance ?? []).length === 0 ? (
                <div className="text-[11px] font-mono text-slate-500 p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                  No provenance records attached.
                </div>
              ) : (
                <div className="space-y-2">
                  {audit!.provenance.map((p) => {
                    const tierMeta = SOURCE_TIER_META[p.source_tier] ?? SOURCE_TIER_META.USER_CHAT;
                    return (
                      <div
                        key={p.prov_id}
                        className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 space-y-1.5"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-semibold text-slate-900 truncate">
                            {p.source_name}
                          </span>
                          <span
                            className={`text-[9px] font-mono font-semibold px-1.5 py-0.5 rounded border shrink-0 ${tierMeta.badgeClass}`}
                          >
                            {tierMeta.label} · τ={tierMeta.reliability}
                          </span>
                        </div>
                        <p className="text-[11px] text-slate-600 italic leading-snug">
                          &ldquo;{p.raw_excerpt}&rdquo;
                        </p>
                        <div className="flex items-center justify-between text-[10px] font-mono text-slate-500">
                          <span>{p.doc_ref || 'Direct Event'}</span>
                          <span>conf {(p.extraction_conf * 100).toFixed(0)}%</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>

            {/* Dependency Cascade Path — Bug #14: distinguish ↑ Upstream vs ↓ Downstream */}
            {(audit?.dependencies ?? []).length > 0 && (
              <section className="space-y-1.5">
                <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                  <GitMerge className="w-3 h-3 text-amber-600" aria-hidden="true" />
                  <span>ATMS Dependencies ({audit!.dependencies.length})</span>
                </div>
                <div className="space-y-1.5">
                  {audit!.dependencies.map((dep, i) => {
                    const isDownstream = dep.direction
                      ? dep.direction === 'downstream'
                      : dep.upstream_claim_id === currentClaimId;
                    const labelText = isDownstream
                      ? `↓ Downstream: ${dep.downstream_text || dep.downstream_claim_id}`
                      : `↑ Upstream: ${dep.upstream_text || dep.upstream_claim_id}`;

                    return (
                      <div
                        key={dep.dep_id ?? i}
                        className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 text-[11px] space-y-1"
                      >
                        <div className="flex items-center justify-between font-mono text-[10px]">
                          <span
                            className={`px-1.5 py-0.5 rounded border font-semibold ${
                              isDownstream
                                ? 'bg-amber-50 text-amber-900 border-amber-300'
                                : 'bg-blue-50 text-blue-800 border-blue-200'
                            }`}
                          >
                            {isDownstream ? '↓ DOWNSTREAM' : '↑ UPSTREAM'} · {dep.dep_type}
                          </span>
                          {dep.condition_expr && (
                            <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200 text-slate-700">
                              {dep.condition_expr}
                            </span>
                          )}
                        </div>
                        <div className="text-slate-800 leading-snug">{labelText}</div>
                      </div>
                    );
                  })}
                </div>
              </section>
            )}

            {/* Revision History */}
            {(audit?.revision_history ?? []).length > 0 && (
              <section className="space-y-1.5">
                <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                  <GitCommitHorizontal className="w-3 h-3 text-indigo-600" aria-hidden="true" />
                  <span>Revision Lineage ({audit!.revision_history.length})</span>
                </div>
                <div className="space-y-1.5">
                  {audit!.revision_history.map((rev) => (
                    <div
                      key={rev.audit_id}
                      className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 text-[10px] font-mono space-y-1"
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-blue-800 font-bold">{rev.action}</span>
                        <span className="text-slate-500">{formatIso(rev.timestamp)}</span>
                      </div>
                      {rev.scores && (
                        <div className="text-slate-600 flex flex-wrap gap-2">
                          {rev.scores.p_contra !== undefined && (
                            <span>p_c={(rev.scores.p_contra * 100).toFixed(0)}%</span>
                          )}
                          {rev.scores.ctx_rel && <span>ctx:{rev.scores.ctx_rel}</span>}
                          {rev.scores.time_rel && <span>time:{rev.scores.time_rel}</span>}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </section>
            )}
          </>
        )}
      </div>
    </aside>
  );
}
