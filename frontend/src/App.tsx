import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  getGraph,
  getHealth,
  getTelemetrySummary,
  resetDemo,
  runDemoPreset,
  switchProvider,
} from './api/client';
import { CONTEXT_SCOPE_PILLS } from './constants';
import { ArenaTab } from './components/ArenaTab';
import { AuditDrawer } from './components/AuditDrawer';
import { BenchmarkTab } from './components/BenchmarkTab';
import { GraphCanvas } from './components/GraphCanvas';
import { IngestionConsole } from './components/IngestionConsole';
import { OverviewTab } from './components/OverviewTab';
import { TimeScrubber, type TimeMode } from './components/TimeScrubber';
import { TopBar, type ActiveTab } from './components/TopBar';
import type {
  ClaimStatus,
  GraphCounts,
  GraphEdgeData,
  GraphNodeData,
  HealthResponse,
  LLMProvider,
  TelemetrySummary,
  TimelineTick,
} from './types';

const ALL_STATUSES: ClaimStatus[] = [
  'ACTIVE',
  'SUPERSEDED',
  'MODIFIED',
  'CONFLICTED',
  'CASCADE_IMPACTED',
  'QUARANTINED',
];

const EMPTY_COUNTS: GraphCounts = {
  ACTIVE: 0,
  SUPERSEDED: 0,
  MODIFIED: 0,
  CONFLICTED: 0,
  CASCADE_IMPACTED: 0,
  QUARANTINED: 0,
};

function sortTicksByMode(rawTicks: TimelineTick[], mode: TimeMode): TimelineTick[] {
  return [...rawTicks].sort((a, b) => {
    const ta = mode === 'ingest' ? a.t_created ?? a.timestamp : a.t_valid_from ?? a.timestamp;
    const tb = mode === 'ingest' ? b.t_created ?? b.timestamp : b.t_valid_from ?? b.timestamp;
    return ta.localeCompare(tb);
  });
}

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('overview');
  const [health, setHealth] = useState<HealthResponse>({ status: 'offline' });
  const [llmProvider, setLlmProvider] = useState<LLMProvider>('ollama');
  const providerInitializedRef = useRef(false);
  const [telemetry, setTelemetry] = useState<TelemetrySummary | null>(null);

  // Graph State
  const [nodes, setNodes] = useState<GraphNodeData[]>([]);
  const [edges, setEdges] = useState<GraphEdgeData[]>([]);
  const [counts, setCounts] = useState<GraphCounts>(EMPTY_COUNTS);
  const [rawTicks, setRawTicks] = useState<TimelineTick[]>([]);
  const [selectedTickIndex, setSelectedTickIndex] = useState<number>(0);
  const [timeMode, setTimeMode] = useState<TimeMode>('event');
  const [selectedScopeId, setSelectedScopeId] = useState<string>('all');
  const [visibleStatuses, setVisibleStatuses] = useState<Set<ClaimStatus>>(
    () => new Set(ALL_STATUSES)
  );
  const [isLoadingGraph, setIsLoadingGraph] = useState(false);

  // Selection & Drawer
  const [selectedEdge, setSelectedEdge] = useState<GraphEdgeData | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [isConsoleCollapsed, setIsConsoleCollapsed] = useState(false);

  // Global Actions & Toast
  const [isSeeding, setIsSeeding] = useState(false);
  const [isResetting, setIsResetting] = useState(false);
  const [toast, setToast] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  // Bug #2: Sort ticks according to active timeMode (t_created for ingest, t_valid_from for event)
  const orderedTicks = useMemo(
    () => sortTicksByMode(rawTicks, timeMode),
    [rawTicks, timeMode]
  );

  const showToast = useCallback((type: 'ok' | 'err', text: string) => {
    setToast({ type, text });
    window.setTimeout(() => {
      setToast((cur) => (cur?.text === text ? null : cur));
    }, 3500);
  }, []);

  // Bug #1: Initialize llmProvider from health.llm_provider once on first load; never silently override
  const refreshHealthAndTelemetry = useCallback(async () => {
    const [h, t] = await Promise.all([
      getHealth(),
      getTelemetrySummary('json').catch(() => null),
    ]);
    setHealth(h);
    if (!providerInitializedRef.current && h.llm_provider) {
      providerInitializedRef.current = true;
      setLlmProvider(h.llm_provider);
    }
    if (t) setTelemetry(t);
  }, []);

  // Bug #1: Wire TopBar provider dropdown to POST /api/provider
  const handleProviderChange = useCallback(
    async (provider: LLMProvider) => {
      providerInitializedRef.current = true;
      setLlmProvider(provider);
      try {
        const res = await switchProvider(provider);
        await refreshHealthAndTelemetry();
        showToast('ok', `Switched LLM provider to ${res.provider} (${res.model}).`);
      } catch (err) {
        showToast(
          'err',
          err instanceof Error ? err.message : `Failed to switch provider to ${provider}.`
        );
      }
    },
    [refreshHealthAndTelemetry, showToast]
  );

  const fetchGraph = useCallback(
    async (opts?: {
      tickIndex?: number;
      mode?: TimeMode;
      scopeId?: string;
      ignoreTicks?: boolean;
    }) => {
      const mode = opts?.mode ?? timeMode;
      const scopeId = opts?.scopeId ?? selectedScopeId;
      const scopePill = CONTEXT_SCOPE_PILLS.find((p) => p.id === scopeId);
      const activeTicks = sortTicksByMode(rawTicks, mode);
      const tickIdx = opts?.tickIndex;
      const tick =
        !opts?.ignoreTicks &&
        tickIdx !== undefined &&
        activeTicks[tickIdx] &&
        tickIdx < activeTicks.length - 1
          ? activeTicks[tickIdx]
          : undefined;

      // Bug #2: Pass tick.t_created as as_of_ingest when timeMode === 'ingest'
      const asOfEvent =
        mode === 'event' && tick ? tick.t_valid_from ?? tick.timestamp : undefined;
      const asOfIngest =
        mode === 'ingest' && tick ? tick.t_created ?? tick.timestamp : undefined;

      setIsLoadingGraph(true);
      try {
        const res = await getGraph({
          as_of_event: asOfEvent,
          as_of_ingest: asOfIngest,
          scope_env: scopePill?.env,
          scope_region: scopePill?.region,
          include_inactive: true,
        });
        setNodes(res.nodes);
        setEdges(res.edges);
        setCounts(res.counts);
        setSelectedEdge((prev) => {
          if (!prev) return null;
          const updated = res.edges.find(
            (e) => e.id === prev.id || (prev.claim_id && e.claim_id === prev.claim_id && !e.is_dependency)
          );
          return updated ?? prev;
        });
        if (res.timeline_ticks && res.timeline_ticks.length > 0) {
          setRawTicks(res.timeline_ticks);
          if (tickIdx === undefined || opts?.ignoreTicks) {
            setSelectedTickIndex(res.timeline_ticks.length - 1);
          }
        } else if (opts?.ignoreTicks) {
          setRawTicks([]);
          setSelectedTickIndex(0);
        }
      } catch {
        // Backend may not be running yet; stay silent on initial load
      } finally {
        setIsLoadingGraph(false);
      }
    },
    [timeMode, selectedScopeId, rawTicks]
  );

  useEffect(() => {
    refreshHealthAndTelemetry();
    fetchGraph({ ignoreTicks: true });
    const interval = window.setInterval(refreshHealthAndTelemetry, 15000);
    return () => window.clearInterval(interval);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleToggleStatus = useCallback((status: ClaimStatus) => {
    setVisibleStatuses((prev) => {
      const next = new Set(prev);
      if (next.has(status)) {
        next.delete(status);
      } else {
        next.add(status);
      }
      return next;
    });
  }, []);

  const handleSeedDemo = useCallback(async () => {
    setIsSeeding(true);
    try {
      await runDemoPreset('all');
      await Promise.all([fetchGraph({ ignoreTicks: true }), refreshHealthAndTelemetry()]);
      showToast('ok', 'Seeded all 18 SpectoCloud InfraOps events into MemoryMesh.');
    } catch (err) {
      showToast(
        'err',
        err instanceof Error ? err.message : 'Could not reach backend to seed demo.'
      );
    } finally {
      setIsSeeding(false);
    }
  }, [fetchGraph, refreshHealthAndTelemetry, showToast]);

  const handleExploreGraph = useCallback(async () => {
    if (nodes.length === 0 && edges.length === 0 && health.status === 'ok') {
      await handleSeedDemo();
    }
    setActiveTab('graph');
  }, [nodes.length, edges.length, health.status, handleSeedDemo]);

  // Bug #19: Pass ignoreTicks: true so reset never reads stale ticks closure
  const handleResetGraph = async () => {
    setIsResetting(true);
    try {
      await resetDemo();
      setSelectedEdge(null);
      setSelectedNodeId(null);
      setRawTicks([]);
      setSelectedTickIndex(0);
      await Promise.all([fetchGraph({ ignoreTicks: true }), refreshHealthAndTelemetry()]);
      showToast('ok', 'Graph and vector indices reset.');
    } catch (err) {
      showToast('err', err instanceof Error ? err.message : 'Failed to reset graph.');
    } finally {
      setIsResetting(false);
    }
  };

  const handleGraphMutated = useCallback(() => {
    fetchGraph({ ignoreTicks: true });
    refreshHealthAndTelemetry();
  }, [fetchGraph, refreshHealthAndTelemetry]);

  return (
    <div className="h-screen w-screen flex flex-col bg-[#F8FAFC] text-[#0F172A] overflow-hidden">
      <TopBar
        activeTab={activeTab}
        onTabChange={setActiveTab}
        health={health}
        llmProvider={llmProvider}
        onProviderChange={handleProviderChange}
        onResetGraph={handleResetGraph}
        isResetting={isResetting}
      />

      {/* Main Content Area */}
      <main className="flex-1 flex min-h-0 relative overflow-hidden">
        {activeTab === 'overview' && (
          <div key="overview" className="flex-1 flex min-h-0 min-w-0 animate-tab-fade">
            <OverviewTab
              onNavigate={setActiveTab}
              onExploreGraph={handleExploreGraph}
              isSeeding={isSeeding}
              telemetry={telemetry}
            />
          </div>
        )}

        {activeTab === 'graph' && (
          <div key="graph" className="flex-1 flex min-h-0 min-w-0 animate-tab-fade">
            <IngestionConsole
              llmProvider={llmProvider}
              onGraphMutated={handleGraphMutated}
              isCollapsed={isConsoleCollapsed}
              onToggleCollapse={() => setIsConsoleCollapsed((c) => !c)}
            />

            <div className="flex-1 flex flex-col min-w-0 h-full overflow-hidden">
              <div className="flex-1 relative min-h-0">
                <GraphCanvas
                  rawNodes={nodes}
                  rawEdges={edges}
                  counts={counts}
                  visibleStatuses={visibleStatuses}
                  selectedEdgeId={selectedEdge?.id ?? null}
                  selectedNodeId={selectedNodeId}
                  onSelectEdge={(edge) => {
                    setSelectedEdge(edge);
                    setSelectedNodeId(null);
                  }}
                  onSelectNode={(nodeId, relatedEdges) => {
                    setSelectedNodeId(nodeId);
                    if (relatedEdges.length > 0) {
                      const statusPriority: Record<ClaimStatus, number> = {
                        CONFLICTED: 5,
                        CASCADE_IMPACTED: 4,
                        ACTIVE: 3,
                        MODIFIED: 2,
                        QUARANTINED: 1,
                        SUPERSEDED: 0,
                      };
                      const ranked = [...relatedEdges].sort((a, b) => {
                        const depDiff = Number(Boolean(a.is_dependency)) - Number(Boolean(b.is_dependency));
                        if (depDiff !== 0) return depDiff;
                        return (statusPriority[b.status] ?? 0) - (statusPriority[a.status] ?? 0);
                      });
                      setSelectedEdge(ranked[0]);
                    }
                  }}
                  onSeedDemo={handleSeedDemo}
                  isLoading={isLoadingGraph}
                />
              </div>

              <TimeScrubber
                ticks={orderedTicks}
                selectedIndex={selectedTickIndex}
                onSelectIndex={(idx) => {
                  setSelectedTickIndex(idx);
                  fetchGraph({ tickIndex: idx });
                }}
                timeMode={timeMode}
                onTimeModeChange={(mode) => {
                  setTimeMode(mode);
                  fetchGraph({ mode, tickIndex: selectedTickIndex });
                }}
                selectedScopeId={selectedScopeId}
                onSelectScopeId={(scopeId) => {
                  setSelectedScopeId(scopeId);
                  fetchGraph({ scopeId, tickIndex: selectedTickIndex });
                }}
                visibleStatuses={visibleStatuses}
                onToggleStatus={handleToggleStatus}
              />
            </div>

            {selectedEdge && (
              <AuditDrawer
                selectedEdge={selectedEdge}
                onClose={() => {
                  setSelectedEdge(null);
                  setSelectedNodeId(null);
                }}
                onConflictResolved={handleGraphMutated}
              />
            )}
          </div>
        )}

        {activeTab === 'arena' && (
          <div key="arena" className="flex-1 flex min-h-0 min-w-0 animate-tab-fade">
            <ArenaTab llmProvider={llmProvider} />
          </div>
        )}

        {activeTab === 'benchmarks' && (
          <div key="benchmarks" className="flex-1 flex min-h-0 min-w-0 animate-tab-fade">
            <BenchmarkTab
              telemetry={telemetry}
              onRefreshTelemetry={refreshHealthAndTelemetry}
            />
          </div>
        )}

        {/* Crisp Light-Mode Floating Toast */}
        {toast && (
          <div
            role="status"
            aria-live="polite"
            className={`fixed top-[72px] right-4 z-50 px-3.5 py-2.5 rounded-xl border text-xs font-medium shadow-md transition-all ${
              toast.type === 'ok'
                ? 'bg-emerald-50 border-emerald-300 text-emerald-900'
                : 'bg-red-50 border-red-300 text-red-900'
            }`}
          >
            {toast.text}
          </div>
        )}
      </main>
    </div>
  );
}
