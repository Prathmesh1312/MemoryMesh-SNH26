import type { ClaimStatus, SourceTier } from './types';

export const STATUS_META: Record<
  ClaimStatus,
  {
    label: string;
    shortLabel: string;
    symbol: string;
    color: string;
    bgClass: string;
    borderClass: string;
    textClass: string;
    strokeDasharray?: string;
    strokeWidth: number;
    opacity: number;
    strikethrough?: boolean;
  }
> = {
  ACTIVE: {
    label: 'Active',
    shortLabel: 'ACTIVE',
    symbol: '●',
    color: '#059669',
    bgClass: 'bg-emerald-50',
    borderClass: 'border-emerald-300',
    textClass: 'text-emerald-800',
    strokeWidth: 2.5,
    opacity: 1,
  },
  SUPERSEDED: {
    label: 'Superseded',
    shortLabel: 'HISTORICAL',
    symbol: '○',
    color: '#64748b',
    bgClass: 'bg-slate-100',
    borderClass: 'border-slate-300',
    textClass: 'text-slate-600',
    strokeDasharray: '6 5',
    strokeWidth: 1.7,
    opacity: 0.65,
  },
  MODIFIED: {
    label: 'Modified',
    shortLabel: 'MODIFIED',
    symbol: '◆',
    color: '#0284c7',
    bgClass: 'bg-sky-50',
    borderClass: 'border-sky-300',
    textClass: 'text-sky-800',
    strokeWidth: 2.2,
    opacity: 0.95,
  },
  CONFLICTED: {
    label: 'Conflicted',
    shortLabel: 'CONFLICTED',
    symbol: '▲',
    color: '#dc2626',
    bgClass: 'bg-red-50',
    borderClass: 'border-red-300',
    textClass: 'text-red-800',
    strokeDasharray: '8 4',
    strokeWidth: 3,
    opacity: 1,
  },
  CASCADE_IMPACTED: {
    label: 'Cascade Impacted',
    shortLabel: 'CASCADE',
    symbol: '⚡',
    color: '#d97706',
    bgClass: 'bg-amber-50',
    borderClass: 'border-amber-300',
    textClass: 'text-amber-900',
    strokeWidth: 2.6,
    opacity: 1,
  },
  QUARANTINED: {
    label: 'Quarantined',
    shortLabel: 'QUARANTINED',
    symbol: '✕',
    color: '#e11d48',
    bgClass: 'bg-rose-50',
    borderClass: 'border-rose-300',
    textClass: 'text-rose-800',
    strokeDasharray: '3 4',
    strokeWidth: 1.6,
    opacity: 0.55,
    strikethrough: true,
  },
};

export const SOURCE_TIER_META: Record<
  SourceTier,
  { label: string; reliability: number; badgeClass: string; example: string }
> = {
  VERIFIED_SYSTEM: {
    label: 'Verified System',
    reliability: 0.95,
    badgeClass: 'bg-emerald-50 text-emerald-800 border-emerald-300',
    example: 'CI/CD Deploy Hook, IaC, Audit Log',
  },
  AUTHORITATIVE_DOC: {
    label: 'Authoritative Doc',
    reliability: 0.875,
    badgeClass: 'bg-blue-50 text-blue-800 border-blue-300',
    example: 'PagerDuty Feed, Signed SRE Runbook',
  },
  HUMAN_EXPERT: {
    label: 'Human Expert',
    reliability: 0.8,
    badgeClass: 'bg-indigo-50 text-indigo-800 border-indigo-300',
    example: 'Staff SRE Slack (SRE A / SRE B)',
  },
  USER_CHAT: {
    label: 'User Chat',
    reliability: 0.6,
    badgeClass: 'bg-slate-100 text-slate-700 border-slate-300',
    example: 'General Eng Chat / Ticket',
  },
  UNVERIFIED_RUMOR: {
    label: 'Unverified Rumor',
    reliability: 0.25,
    badgeClass: 'bg-rose-50 text-rose-800 border-rose-300',
    example: 'Intern / Unverified Slack Rumor',
  },
};

export interface PresetScenario {
  id: string;
  code: string;
  title: string;
  subtitle: string;
  expectedAction: string;
  accent: string;
  sampleText: string;
  sourceName: string;
  sourceTier: SourceTier;
  scope: Record<string, string>;
  tValidFrom: string;
}

export const DEMO_PRESETS: PresetScenario[] = [
  {
    id: '1',
    code: 'P1',
    title: 'Baseline & Context Coexistence',
    subtitle: 'Seeds prod/staging runtimes, eu-west-1/us-east-1 DBs & dependency graph (E01–E08)',
    expectedAction: 'COEXIST',
    accent: 'text-emerald-800 border-emerald-300 bg-emerald-50',
    sampleText: 'CI/CD deployed Python 3.12-rc on server-a in staging while prod runs 3.10.',
    sourceName: 'CI/CD Deploy Hook',
    sourceTier: 'VERIFIED_SYSTEM',
    scope: { env: 'staging' },
    tValidFrom: '2026-11-02T10:00:00Z',
  },
  {
    id: '2',
    code: 'P2',
    title: 'Clean Upgrade 3.10 → 3.11',
    subtitle: 'CI/CD upgrades server-a to Python 3.11 (compatible) + Incident #402 anchor (E09–E10)',
    expectedAction: 'REPLACE',
    accent: 'text-blue-800 border-blue-300 bg-blue-50',
    sampleText: 'CI/CD Pipeline upgraded server-a in prod to Python 3.11.',
    sourceName: 'CI/CD Deploy Hook',
    sourceTier: 'VERIFIED_SYSTEM',
    scope: { env: 'prod' },
    tValidFrom: '2026-11-08T16:00:00Z',
  },
  {
    id: '3',
    code: 'P3',
    title: 'Equal-Trust SRE Conflict',
    subtitle: 'Staff SRE A (1200 req/s) vs Staff SRE B (800 req/s PCI cap) within 20m → FLAG_CONFLICT (E11–E12)',
    expectedAction: 'FLAG_CONFLICT',
    accent: 'text-red-800 border-red-300 bg-red-50',
    sampleText: 'payments-api rate limit must stay at 800 req/s due to PCI compliance cap.',
    sourceName: 'Staff SRE B',
    sourceTier: 'HUMAN_EXPERT',
    scope: { env: 'prod' },
    tValidFrom: '2026-11-12T10:20:00Z',
  },
  {
    id: '4',
    code: 'P4',
    title: 'Breaking 3.12 Upgrade + Cascade',
    subtitle: 'CI/CD upgrades server-a to Python 3.12; triggers 2-hop ATMS cascade to billing-worker & invoice-cron (E13)',
    expectedAction: 'REPLACE + CASCADE',
    accent: 'text-amber-900 border-amber-300 bg-amber-50',
    sampleText: 'CI/CD Pipeline upgraded server-a in prod to Python 3.12.',
    sourceName: 'CI/CD Deploy Hook',
    sourceTier: 'VERIFIED_SYSTEM',
    scope: { env: 'prod' },
    tValidFrom: '2026-11-15T09:00:00Z',
  },
  {
    id: '5',
    code: 'P5',
    title: 'Reject Intern Slack Rumor',
    subtitle: 'Unverified Slack claim (τ=0.25) tries to roll back server-a to Python 3.10 → Hansson R4 (E14)',
    expectedAction: 'REJECT / QUARANTINE',
    accent: 'text-rose-800 border-rose-300 bg-rose-50',
    sampleText: 'Heard from Slack that server-a in prod was rolled back to Python 3.10 overnight.',
    sourceName: 'Intern Slack',
    sourceTier: 'UNVERIFIED_RUMOR',
    scope: { env: 'prod' },
    tValidFrom: '2026-11-16T13:00:00Z',
  },
  {
    id: '6',
    code: 'P6',
    title: 'Clear Cascade, Backfill & Resolve',
    subtitle: 'SDK fix clears cascade, Oct 28 audit backfills cleanly, PR #881 resolves conflict (E15–E18)',
    expectedAction: 'BACKFILL + FIX',
    accent: 'text-indigo-800 border-indigo-300 bg-indigo-50',
    sampleText: 'billing-worker migrated to py-modern-sdk, Oct 28 audit backfilled, PR #881 locked rate limit.',
    sourceName: 'Signed Audit Log',
    sourceTier: 'VERIFIED_SYSTEM',
    scope: { env: 'prod' },
    tValidFrom: '2026-11-18T11:00:00Z',
  },
];

export interface ArenaQuickQuery {
  id: string;
  label: string;
  query: string;
  as_of_event: string | null;
  context_scope: Record<string, string> | null;
}

export const ARENA_QUICK_QUERIES: ArenaQuickQuery[] = [
  {
    id: 'q1',
    label: 'Current State + Rumor Resistance',
    query: 'What Python version is currently running on server-a in production?',
    as_of_event: null,
    context_scope: { env: 'prod' },
  },
  {
    id: 'q2',
    label: 'Time-Travel (as_of Nov 10)',
    query: 'During Incident #402 on Nov 10, what Python version was running on server-a in prod?',
    as_of_event: '2026-11-10T03:00:00Z',
    context_scope: { env: 'prod' },
  },
  {
    id: 'q3',
    label: 'Context-Scoped (staging vs prod)',
    query: 'What Python version is deployed on server-a in staging vs prod?',
    as_of_event: null,
    context_scope: null,
  },
  {
    id: 'q4',
    label: 'Cascade Impact (Nov 15)',
    query: 'Which downstream services are impacted if server-a is upgraded to Python 3.12?',
    as_of_event: '2026-11-15T12:00:00Z',
    context_scope: { env: 'prod' },
  },
  {
    id: 'q5',
    label: 'Equal-Trust SRE Conflict',
    query: 'What is the approved rate limit for payments-api in production on Nov 14?',
    as_of_event: '2026-11-14T12:00:00Z',
    context_scope: { env: 'prod' },
  },
];

export const CONTEXT_SCOPE_PILLS = [
  { id: 'all', label: 'All Scopes', env: undefined, region: undefined },
  { id: 'prod', label: 'env:prod', env: 'prod', region: undefined },
  { id: 'staging', label: 'env:staging', env: 'staging', region: undefined },
  { id: 'eu-west-1', label: 'eu-west-1', env: undefined, region: 'eu-west-1' },
  { id: 'us-east-1', label: 'us-east-1', env: undefined, region: 'us-east-1' },
];
