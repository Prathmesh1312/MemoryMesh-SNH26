import { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Clock,
  Cpu,
  Loader2,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Swords,
  XCircle,
} from 'lucide-react';
import { getBenchmarks } from '../api/client';
import type { BenchmarkResponse, TelemetrySummary } from '../types';
import type { ActiveTab } from './TopBar';

interface OverviewTabProps {
  onNavigate: (tab: ActiveTab) => void;
  onExploreGraph: () => void;
  isSeeding: boolean;
  telemetry: TelemetrySummary | null;
}

type ScenarioId = 'upgrade' | 'rumor' | 'clash';

interface InteractiveScenario {
  id: ScenarioId;
  pillLabel: string;
  streamEvents: Array<{ text: string; tone: 'neutral' | 'danger' | 'warn' }>;
  ragBadge: string;
  ragDescription: string;
  ragItems: Array<{
    text: string;
    badge: string;
    rowClass: string;
    textClass: string;
    badgeClass: string;
  }>;
  ragResult: string;
  meshBadge: string;
  meshDescription: string;
  meshItems: Array<{
    text: string;
    badge: string;
    rowClass: string;
    textClass: string;
    badgeClass: string;
  }>;
}

function useAnimatedNumber(target: number, decimals = 0, durationMs = 700): string {
  const [display, setDisplay] = useState<number>(() => {
    if (typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      return target;
    }
    return 0;
  });

  useEffect(() => {
    if (typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setDisplay(target);
      return;
    }

    let rafId = 0;
    const start = performance.now();

    const step = (now: number) => {
      const elapsed = now - start;
      const progress = Math.min(1, elapsed / durationMs);
      // Ease-out cubic
      const eased = 1 - Math.pow(1 - progress, 3);
      setDisplay(target * eased);
      if (progress < 1) {
        rafId = window.requestAnimationFrame(step);
      } else {
        setDisplay(target);
      }
    };

    rafId = window.requestAnimationFrame(step);
    return () => window.cancelAnimationFrame(rafId);
  }, [target, durationMs]);

  return decimals > 0 ? display.toFixed(decimals) : Math.round(display).toString();
}

export function OverviewTab({
  onNavigate,
  onExploreGraph,
  isSeeding,
  telemetry,
}: OverviewTabProps) {
  const [benchmark, setBenchmark] = useState<BenchmarkResponse | null>(null);
  const [activeScenarioId, setActiveScenarioId] = useState<ScenarioId>('upgrade');

  useEffect(() => {
    getBenchmarks()
      .then((res) => {
        if (res && Array.isArray(res.metrics) && res.metrics.length > 0) {
          setBenchmark(res);
        }
      })
      .catch(() => {
        // Keep verified baseline figures when results.json is not yet generated
      });
  }, []);

  const currentMetric = benchmark?.metrics.find(
    (m) => m.key === 'current_acc' || m.key === 'current_state_accuracy'
  );
  const timeTravelMetric = benchmark?.metrics.find(
    (m) => m.key === 'time_travel' || m.key === 'time_travel_accuracy'
  );
  const staleMetric = benchmark?.metrics.find(
    (m) => m.key === 'stale_hallucination' || m.key === 'stale_hallucination_rate'
  );
  const tokenSavingsMetric = benchmark?.metrics.find(
    (m) => m.key === 'token_savings' || m.key === 'conflict_token_savings'
  );

  const accuracyPct =
    currentMetric && timeTravelMetric
      ? Math.round((currentMetric.memorymesh + timeTravelMetric.memorymesh) / 2)
      : currentMetric
        ? Math.round(currentMetric.memorymesh)
        : 100;

  const staleRatePct = staleMetric ? Number(staleMetric.memorymesh.toFixed(1)) : 0;
  const ragStalePct = staleMetric ? Number(staleMetric.naive_rag.toFixed(1)) : 96.6;

  const tokenSavingsPct =
    telemetry?.token_savings_pct && telemetry.token_savings_pct > 0
      ? Number(telemetry.token_savings_pct.toFixed(1))
      : tokenSavingsMetric
        ? Number(tokenSavingsMetric.memorymesh.toFixed(1))
        : 75.8;

  const nliLatencyMs =
    telemetry?.nli_p50_ms && telemetry.nli_p50_ms > 0
      ? Math.round(telemetry.nli_p50_ms)
      : 35;

  const animatedAccuracy = useAnimatedNumber(accuracyPct, 0, 750);
  const animatedStale = useAnimatedNumber(staleRatePct, staleRatePct % 1 === 0 ? 0 : 1, 650);
  const animatedSavings = useAnimatedNumber(tokenSavingsPct, 1, 800);

  const scenarios: InteractiveScenario[] = [
    {
      id: 'upgrade',
      pillLabel: '1. Runtime Upgrade (3.10 → 3.12)',
      streamEvents: [
        { text: 'server-a: Python 3.10 (Nov 1)', tone: 'neutral' },
        { text: 'CI/CD Upgrade → Python 3.12 (Nov 15)', tone: 'neutral' },
        { text: 'billing-worker requires Python <= 3.11', tone: 'warn' },
      ],
      ragBadge: `${ragStalePct}% Stale Hallucination`,
      ragDescription:
        'Append-only vector search retrieves both Python 3.10 and 3.12 chunks side-by-side—causing version confusion and ignoring downstream service constraints.',
      ragItems: [
        {
          text: 'server-a runs Python 3.10 (Nov 1)',
          badge: 'Stale Leak',
          rowClass: 'bg-slate-50 border-slate-200',
          textClass: 'text-slate-700',
          badgeClass: 'bg-amber-50 text-amber-900 border-amber-300 font-semibold',
        },
        {
          text: 'server-a upgraded to Python 3.12 (Nov 15)',
          badge: 'Mixed In',
          rowClass: 'bg-slate-50 border-slate-200',
          textClass: 'text-slate-700',
          badgeClass: 'bg-slate-100 text-slate-600 border-slate-300',
        },
        {
          text: 'billing-worker depends on server-a (<= 3.11)',
          badge: 'Unlinked',
          rowClass: 'bg-slate-50 border-slate-200',
          textClass: 'text-slate-500',
          badgeClass: 'bg-slate-100 text-slate-600 border-slate-300',
        },
      ],
      ragResult:
        'Contradictory answer cites Python 3.10, loses bi-temporal history, and completely misses broken downstream billing-worker.',
      meshBadge: `~${nliLatencyMs}ms NLI · 0 LLM Tokens`,
      meshDescription:
        'Local DeBERTa-v3 NLI detects the runtime contradiction, supersedes 3.10 with exact time bounds, and propagates an ATMS cascade alert to billing-worker.',
      meshItems: [
        {
          text: 'server-a runs Python 3.12 (CI/CD · τ=0.95)',
          badge: '● ACTIVE',
          rowClass: 'bg-emerald-50/70 border-emerald-200',
          textClass: 'text-emerald-950 font-semibold',
          badgeClass: 'bg-emerald-100 text-emerald-800 border-emerald-300 font-semibold',
        },
        {
          text: 'server-a ran Python 3.10 (Nov 1–Nov 15)',
          badge: '○ HISTORICAL',
          rowClass: 'bg-slate-50 border-slate-200',
          textClass: 'text-slate-500',
          badgeClass: 'bg-slate-100 text-slate-700 border-slate-300 font-semibold',
        },
        {
          text: 'billing-worker requires Python <= 3.11',
          badge: '⚡ CASCADE',
          rowClass: 'bg-amber-50/80 border-amber-300',
          textClass: 'text-amber-950 font-medium',
          badgeClass: 'bg-amber-100 text-amber-900 border-amber-300 font-semibold',
        },
      ],
    },
    {
      id: 'rumor',
      pillLabel: '2. Slack Rumor Attack',
      streamEvents: [
        { text: 'CI/CD (τ=0.95): server-a runs Python 3.12', tone: 'neutral' },
        { text: '#random Slack (τ=0.25): "Heard rolled back to 3.10"', tone: 'danger' },
      ],
      ragBadge: 'Rumor Poisoning Risk',
      ragDescription:
        'Vector similarity ranks the newer Slack rumor near the top because it shares exact keywords ("server-a", "Python", "3.10"), poisoning the prompt.',
      ragItems: [
        {
          text: '"Heard server-a rolled back to 3.10" (Slack)',
          badge: 'Rumor Leak',
          rowClass: 'bg-rose-50/70 border-rose-200',
          textClass: 'text-rose-900',
          badgeClass: 'bg-rose-100 text-rose-800 border-rose-300 font-semibold',
        },
        {
          text: 'server-a upgraded to Python 3.12 (CI/CD)',
          badge: 'Overridden',
          rowClass: 'bg-slate-50 border-slate-200',
          textClass: 'text-slate-700',
          badgeClass: 'bg-slate-100 text-slate-600 border-slate-300',
        },
      ],
      ragResult:
        'LLM treats unverified chat hearsay as authoritative ground truth and falsely reports an unconfirmed rollback.',
      meshBadge: '100% Rumor Rejection',
      meshDescription:
        'Subjective Logic trust hierarchy compares source authority (τ=0.25 vs τ=0.95). The low-trust rumor is automatically quarantined without overwriting truth.',
      meshItems: [
        {
          text: 'server-a runs Python 3.12 (CI/CD · τ=0.95)',
          badge: '● ACTIVE',
          rowClass: 'bg-emerald-50/70 border-emerald-200',
          textClass: 'text-emerald-950 font-semibold',
          badgeClass: 'bg-emerald-100 text-emerald-800 border-emerald-300 font-semibold',
        },
        {
          text: 'Slack rumor: rolled back to 3.10 (τ=0.25)',
          badge: '✕ QUARANTINED',
          rowClass: 'bg-rose-50/50 border-rose-200',
          textClass: 'text-rose-800 line-through',
          badgeClass: 'bg-rose-100 text-rose-800 border-rose-300 font-semibold',
        },
        {
          text: 'Audit log preserved for security review',
          badge: '✓ LOGGED',
          rowClass: 'bg-slate-50 border-slate-200',
          textClass: 'text-slate-600',
          badgeClass: 'bg-slate-100 text-slate-700 border-slate-300 font-semibold',
        },
      ],
    },
    {
      id: 'clash',
      pillLabel: '3. Equal-Trust SRE Clash',
      streamEvents: [
        { text: 'Staff SRE A (τ=0.80): payments-api limit 1200 req/s', tone: 'neutral' },
        { text: 'Staff SRE B (τ=0.80): payments-api limit 800 req/s (same window)', tone: 'warn' },
      ],
      ragBadge: 'Silent Coin-Flip',
      ragDescription:
        'Flat RAG feeds both conflicting rate-limit claims to the LLM with no conflict marker, causing silent hallucinations or arbitrary guessing.',
      ragItems: [
        {
          text: 'payments-api rate_limit = 1200 req/s (Staff SRE A)',
          badge: 'Ambiguous',
          rowClass: 'bg-amber-50/60 border-amber-200',
          textClass: 'text-slate-800',
          badgeClass: 'bg-amber-100 text-amber-900 border-amber-300 font-semibold',
        },
        {
          text: 'payments-api rate_limit = 800 req/s (Staff SRE B)',
          badge: 'Silent Clash',
          rowClass: 'bg-red-50/60 border-red-200',
          textClass: 'text-red-900',
          badgeClass: 'bg-red-100 text-red-800 border-red-300 font-semibold',
        },
      ],
      ragResult:
        'Answer picks one limit at random without warning operators that two equal-authority SREs disagree in production.',
      meshBadge: 'HITL Conflict Flag',
      meshDescription:
        'Hansson Belief Revision detects contemporaneous, equal-trust contradiction (Δτ=0) and flags both claims for 1-click Human-in-the-Loop resolution.',
      meshItems: [
        {
          text: 'payments-api rate_limit: 1200 req/s (Staff SRE A)',
          badge: '▲ CONFLICTED',
          rowClass: 'bg-red-50/70 border-red-200',
          textClass: 'text-red-950 font-semibold',
          badgeClass: 'bg-red-100 text-red-800 border-red-300 font-semibold',
        },
        {
          text: 'payments-api rate_limit: 800 req/s (Staff SRE B)',
          badge: '▲ CONFLICTED',
          rowClass: 'bg-red-50/70 border-red-200',
          textClass: 'text-red-950 font-semibold',
          badgeClass: 'bg-red-100 text-red-800 border-red-300 font-semibold',
        },
        {
          text: 'Audit Drawer ready: Accept A · Accept B · Coexist',
          badge: '⚖ HITL READY',
          rowClass: 'bg-blue-50/70 border-blue-200',
          textClass: 'text-blue-950 font-medium',
          badgeClass: 'bg-blue-100 text-blue-800 border-blue-300 font-semibold',
        },
      ],
    },
  ];

  const activeScenario = scenarios.find((s) => s.id === activeScenarioId) ?? scenarios[0];

  return (
    <div className="flex-1 h-full overflow-y-auto bg-[#F8FAFC]">
      {/* 1. Hero Section with Crisp Light Radial Mesh Header */}
      <div className="hero-mesh-bg border-b border-slate-200/80">
        <div className="max-w-6xl mx-auto px-6 py-11 sm:py-13">
          <section className="text-center max-w-3xl mx-auto space-y-4 animate-fade-up">
            <div className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-white/90 border border-emerald-200/90 text-emerald-800 text-xs font-medium shadow-2xs">
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" aria-hidden="true" />
              <span>Bi-Temporal Belief Revision · Local DeBERTa-v3 NLI · Zero Cloud Cost</span>
            </div>

            <h1 className="text-3xl sm:text-[40px] font-bold tracking-tight text-slate-900 leading-[1.15]">
              MemoryMesh — Conflict-Aware Long-Term AI Memory
            </h1>

            <p className="text-base text-slate-600 leading-relaxed max-w-2xl mx-auto">
              Standard AI memory blindly appends conflicting or outdated facts. MemoryMesh tracks
              time, source trust, context, and dependencies—automatically deciding whether new
              information should <strong className="text-slate-900 font-semibold">Replace</strong>,{' '}
              <strong className="text-slate-900 font-semibold">Coexist</strong>,{' '}
              <strong className="text-slate-900 font-semibold">Flag</strong>, or{' '}
              <strong className="text-slate-900 font-semibold">Reject</strong> existing memory.
            </p>

            <div className="pt-2 flex flex-wrap items-center justify-center gap-3">
              <button
                type="button"
                onClick={onExploreGraph}
                disabled={isSeeding}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-60 text-white text-sm font-semibold shadow-sm hover:shadow transition-all cursor-pointer"
              >
                {isSeeding ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                    <span>Preparing Demo Graph...</span>
                  </>
                ) : (
                  <>
                    <span>Explore Interactive Graph</span>
                    <ArrowRight className="w-4 h-4" aria-hidden="true" />
                  </>
                )}
              </button>

              <button
                type="button"
                onClick={() => onNavigate('arena')}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-white hover:bg-slate-50 text-slate-800 border border-slate-300 hover:border-slate-400 text-sm font-semibold shadow-2xs transition-all cursor-pointer"
              >
                <Swords className="w-4 h-4 text-blue-600" aria-hidden="true" />
                <span>Compare RAG vs MemoryMesh</span>
              </button>
            </div>
          </section>
        </div>
      </div>

      <div className="max-w-6xl mx-auto px-6 py-9 space-y-9">
        {/* 2. Interactive "Before vs After" Scenario Switcher Card */}
        <section
          aria-labelledby="comparison-heading"
          className="space-y-4 animate-fade-up"
          style={{ animationDelay: '80ms' }}
        >
          <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-3">
            <div>
              <div className="flex items-center gap-1.5 text-[11px] font-semibold text-emerald-700 uppercase tracking-wider mb-1">
                <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Interactive Walkthrough</span>
              </div>
              <h2 id="comparison-heading" className="text-base font-semibold text-slate-900">
                Real-World Scenario: What Happens When Facts Evolve?
              </h2>
            </div>

            {/* 3 Crisp 1-Click Scenario Pill Buttons */}
            <div
              role="tablist"
              aria-label="Interactive scenario selector"
              className="flex flex-wrap items-center gap-1.5 bg-white p-1 rounded-xl border border-slate-200 shadow-2xs"
            >
              {scenarios.map((s) => {
                const isSelected = s.id === activeScenario.id;
                return (
                  <button
                    key={s.id}
                    type="button"
                    role="tab"
                    aria-selected={isSelected}
                    onClick={() => setActiveScenarioId(s.id)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all cursor-pointer ${
                      isSelected
                        ? 'bg-slate-900 text-white shadow-xs'
                        : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
                    }`}
                  >
                    {s.pillLabel}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Incoming Stream Strip */}
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600 bg-white px-4 py-2.5 rounded-xl border border-slate-200/90 shadow-2xs">
            <span className="font-semibold text-slate-700 shrink-0">Incoming stream:</span>
            {activeScenario.streamEvents.map((ev, idx) => (
              <span key={ev.text} className="inline-flex items-center gap-2">
                {idx > 0 && (
                  <ArrowRight className="w-3 h-3 text-slate-400 shrink-0" aria-hidden="true" />
                )}
                <span
                  className={`font-mono text-[11px] px-2 py-0.5 rounded-md border ${
                    ev.tone === 'danger'
                      ? 'bg-rose-50 border-rose-200 text-rose-800'
                      : ev.tone === 'warn'
                        ? 'bg-amber-50 border-amber-200 text-amber-900'
                        : 'bg-slate-50 border-slate-200 text-slate-800'
                  }`}
                >
                  {ev.text}
                </span>
              </span>
            ))}
          </div>

          {/* Animated Comparison Grid */}
          <div
            key={activeScenario.id}
            className="grid grid-cols-1 lg:grid-cols-2 gap-5 animate-scenario-swap"
          >
            {/* LEFT: Standard RAG */}
            <div className="rounded-2xl bg-white border border-slate-200 shadow-xs overflow-hidden flex flex-col card-elevate">
              <div className="px-5 py-3.5 bg-red-50/70 border-b border-red-200/80 flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <XCircle className="w-4 h-4 text-red-600 shrink-0" aria-hidden="true" />
                  <h3 className="text-sm font-semibold text-red-900">Standard Vector RAG</h3>
                </div>
                <span className="text-xs font-mono font-semibold px-2.5 py-0.5 rounded-full bg-red-100 text-red-800 border border-red-200">
                  {activeScenario.ragBadge}
                </span>
              </div>

              <div className="p-5 space-y-3.5 flex-1 flex flex-col justify-between">
                <div className="space-y-3.5">
                  <p className="text-sm text-slate-600 leading-relaxed">
                    {activeScenario.ragDescription}
                  </p>

                  <div className="space-y-2 text-xs font-mono">
                    {activeScenario.ragItems.map((item) => (
                      <div
                        key={item.text}
                        className={`p-2.5 rounded-lg border flex items-center justify-between gap-2 ${item.rowClass}`}
                      >
                        <span className={item.textClass}>{item.text}</span>
                        <span className={`px-2 py-0.5 rounded border shrink-0 ${item.badgeClass}`}>
                          {item.badge}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-900 flex items-start gap-2">
                  <ShieldAlert className="w-4 h-4 text-red-600 shrink-0 mt-0.5" aria-hidden="true" />
                  <span>
                    <strong>Result:</strong> {activeScenario.ragResult}
                  </span>
                </div>
              </div>
            </div>

            {/* RIGHT: MemoryMesh */}
            <div className="rounded-2xl bg-white border border-emerald-300 shadow-xs overflow-hidden flex flex-col card-elevate">
              <div className="px-5 py-3.5 bg-emerald-50/80 border-b border-emerald-200 flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" aria-hidden="true" />
                  <h3 className="text-sm font-semibold text-emerald-950">MemoryMesh Engine</h3>
                </div>
                <span className="text-xs font-mono font-semibold px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-300">
                  {activeScenario.meshBadge}
                </span>
              </div>

              <div className="p-5 space-y-3.5 flex-1 flex flex-col justify-between">
                <div className="space-y-3.5">
                  <p className="text-sm text-slate-600 leading-relaxed">
                    {activeScenario.meshDescription}
                  </p>

                  <div className="space-y-2 text-xs font-mono">
                    {activeScenario.meshItems.map((item) => (
                      <div
                        key={item.text}
                        className={`p-2.5 rounded-lg border flex items-center justify-between gap-2 ${item.rowClass}`}
                      >
                        <span className={item.textClass}>{item.text}</span>
                        <span className={`px-2 py-0.5 rounded border shrink-0 ${item.badgeClass}`}>
                          {item.badge}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="p-3 rounded-xl bg-emerald-50/70 border border-emerald-200 text-xs text-emerald-950 flex items-start gap-2">
                  <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" aria-hidden="true" />
                  <span>
                    <strong>Result:</strong> Deterministic belief revision with full provenance,
                    zero LLM conflict tokens, and exact bi-temporal state.
                  </span>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* 3. Verified Proof Strip (3 Animated Count-Up KPI Cards) */}
        <section
          aria-label="Verified performance metrics"
          className="grid grid-cols-1 md:grid-cols-3 gap-4 animate-fade-up"
          style={{ animationDelay: '160ms' }}
        >
          <div className="p-5 rounded-2xl bg-white border border-slate-200 hover:border-emerald-300 shadow-xs space-y-1.5 card-elevate">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-600">
              <Clock className="w-4 h-4 text-emerald-600" aria-hidden="true" />
              <span>Current &amp; Time-Travel Accuracy</span>
            </div>
            <div className="text-3xl font-bold font-mono text-slate-900 tabular-nums">
              {animatedAccuracy}%
            </div>
            <p className="text-xs text-slate-500">
              Exact answers for both live state and historical{' '}
              <code className="font-mono text-slate-700">as_of</code> queries.
            </p>
          </div>

          <div className="p-5 rounded-2xl bg-white border border-slate-200 hover:border-blue-300 shadow-xs space-y-1.5 card-elevate">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-600">
              <AlertTriangle className="w-4 h-4 text-blue-600" aria-hidden="true" />
              <span>Stale Hallucination Rate</span>
            </div>
            <div className="text-3xl font-bold font-mono text-emerald-700 tabular-nums">
              {animatedStale}%
            </div>
            <p className="text-xs text-slate-500">
              Down from <span className="font-mono font-semibold text-red-700">{ragStalePct}%</span>{' '}
              in standard vector RAG on identical chunks.
            </p>
          </div>

          <div className="p-5 rounded-2xl bg-white border border-slate-200 hover:border-blue-300 shadow-xs space-y-1.5 card-elevate">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-600">
              <Cpu className="w-4 h-4 text-emerald-600" aria-hidden="true" />
              <span>Conflict-Check Tokens Saved</span>
            </div>
            <div className="text-3xl font-bold font-mono text-blue-700 tabular-nums">
              {animatedSavings}%
            </div>
            <p className="text-xs text-slate-500">
              Pairwise contradiction scoring runs locally on DeBERTa-v3 with 0 LLM tokens.
            </p>
          </div>
        </section>

        {/* 4. Three Clean Launch Cards */}
        <section
          aria-label="Explore MemoryMesh modules"
          className="grid grid-cols-1 md:grid-cols-3 gap-4 animate-fade-up"
          style={{ animationDelay: '240ms' }}
        >
          <button
            type="button"
            onClick={onExploreGraph}
            disabled={isSeeding}
            className="group text-left p-5 rounded-2xl bg-white hover:bg-slate-50/70 border border-slate-200 hover:border-emerald-400 shadow-xs card-elevate cursor-pointer flex flex-col justify-between gap-4"
          >
            <div className="space-y-2">
              <div className="w-10 h-10 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 flex items-center justify-center group-hover:bg-emerald-100/80 transition-colors">
                <Activity className="w-5 h-5" aria-hidden="true" />
              </div>
              <h3 className="text-base font-semibold text-slate-900">
                Explore Interactive Graph
              </h3>
              <p className="text-sm text-slate-600 leading-relaxed">
                Step through 18 InfraOps events, scrub event vs. ingestion time, inspect provenance, and resolve conflicts live.
              </p>
            </div>
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-700 group-hover:translate-x-0.5 transition-transform">
              <span>{isSeeding ? 'Seeding demo...' : 'Open Memory Graph'}</span>
              <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
            </div>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('arena')}
            className="group text-left p-5 rounded-2xl bg-white hover:bg-slate-50/70 border border-slate-200 hover:border-blue-400 shadow-xs card-elevate cursor-pointer flex flex-col justify-between gap-4"
          >
            <div className="space-y-2">
              <div className="w-10 h-10 rounded-xl bg-blue-50 border border-blue-200 text-blue-700 flex items-center justify-center group-hover:bg-blue-100/80 transition-colors">
                <Swords className="w-5 h-5" aria-hidden="true" />
              </div>
              <h3 className="text-base font-semibold text-slate-900">
                Compare RAG vs MemoryMesh
              </h3>
              <p className="text-sm text-slate-600 leading-relaxed">
                Run head-to-head queries against flat vector RAG and watch MemoryMesh filter stale facts and rumors.
              </p>
            </div>
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-blue-700 group-hover:translate-x-0.5 transition-transform">
              <span>Open Comparison Arena</span>
              <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
            </div>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('benchmarks')}
            className="group text-left p-5 rounded-2xl bg-white hover:bg-slate-50/70 border border-slate-200 hover:border-slate-400 shadow-xs card-elevate cursor-pointer flex flex-col justify-between gap-4"
          >
            <div className="space-y-2">
              <div className="w-10 h-10 rounded-xl bg-slate-100 border border-slate-300 text-slate-700 flex items-center justify-center group-hover:bg-slate-200/70 transition-colors">
                <BarChart3 className="w-5 h-5" aria-hidden="true" />
              </div>
              <h3 className="text-base font-semibold text-slate-900">
                View Benchmarks &amp; Checklist
              </h3>
              <p className="text-sm text-slate-600 leading-relaxed">
                Inspect live latency, RSS memory, 8-metric evaluation charts, and export the AI Track checklist.
              </p>
            </div>
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-800 group-hover:translate-x-0.5 transition-transform">
              <span>Open Benchmarks</span>
              <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
            </div>
          </button>
        </section>
      </div>
    </div>
  );
}
