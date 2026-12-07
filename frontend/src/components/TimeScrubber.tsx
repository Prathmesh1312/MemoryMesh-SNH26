import { useEffect, useRef, useState } from 'react';
import { Clock, Filter, Pause, Play, Radio } from 'lucide-react';
import { CONTEXT_SCOPE_PILLS, STATUS_META } from '../constants';
import type { ClaimStatus, TimelineTick } from '../types';

export type TimeMode = 'event' | 'ingest';

interface TimeScrubberProps {
  ticks: TimelineTick[];
  selectedIndex: number;
  onSelectIndex: (idx: number) => void;
  timeMode: TimeMode;
  onTimeModeChange: (mode: TimeMode) => void;
  selectedScopeId: string;
  onSelectScopeId: (scopeId: string) => void;
  visibleStatuses: Set<ClaimStatus>;
  onToggleStatus: (status: ClaimStatus) => void;
}

function formatShortDate(iso?: string): string {
  if (!iso) return 'LIVE (Now)';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return (
    d.toLocaleString('en-US', {
      month: 'short',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
      timeZone: 'UTC',
    }) + ' UTC'
  );
}

export function TimeScrubber({
  ticks,
  selectedIndex,
  onSelectIndex,
  timeMode,
  onTimeModeChange,
  selectedScopeId,
  onSelectScopeId,
  visibleStatuses,
  onToggleStatus,
}: TimeScrubberProps) {
  const [isPlaying, setIsPlaying] = useState(false);

  const maxIdx = Math.max(0, ticks.length - 1);
  const clampedIdx = Math.min(selectedIndex, maxIdx);
  const currentTick = ticks[clampedIdx];

  // Bug #24: Keep stable refs for playback interval so health polls never churn the timer
  const onSelectIndexRef = useRef(onSelectIndex);
  onSelectIndexRef.current = onSelectIndex;

  const currentIdxRef = useRef(clampedIdx);
  currentIdxRef.current = clampedIdx;

  useEffect(() => {
    if (!isPlaying || ticks.length <= 1) return;
    const timer = window.setInterval(() => {
      const next = currentIdxRef.current >= maxIdx ? 0 : currentIdxRef.current + 1;
      onSelectIndexRef.current(next);
    }, 1500);
    return () => window.clearInterval(timer);
  }, [isPlaying, maxIdx, ticks.length]);

  const activeTimestamp = currentTick
    ? timeMode === 'ingest'
      ? currentTick.t_created ?? currentTick.timestamp
      : currentTick.t_valid_from ?? currentTick.timestamp
    : undefined;

  return (
    <div className="shrink-0 z-20 bg-white border-t border-slate-200 px-4 py-2.5 flex flex-col gap-2">
      {/* Row 1: Play/Pause + Event/Ingest Toggle + Slider + Active Timestamp (wraps cleanly at 1280px) */}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <button
          type="button"
          onClick={() => setIsPlaying((p) => !p)}
          disabled={ticks.length <= 1}
          aria-label={isPlaying ? 'Pause timeline replay' : 'Play timeline replay'}
          className="w-7 h-7 rounded-lg bg-emerald-50 hover:bg-emerald-100 disabled:opacity-40 border border-emerald-300 text-emerald-700 flex items-center justify-center shrink-0 transition-colors cursor-pointer"
          title={isPlaying ? 'Pause timeline replay' : 'Play timeline replay'}
        >
          {isPlaying ? (
            <Pause className="w-3.5 h-3.5" aria-hidden="true" />
          ) : (
            <Play className="w-3.5 h-3.5 ml-0.5" aria-hidden="true" />
          )}
        </button>

        {/* Event Time vs Ingestion Time Toggle */}
        <div className="flex items-center bg-slate-100 border border-slate-200 rounded-lg p-0.5 shrink-0">
          <button
            type="button"
            onClick={() => onTimeModeChange('event')}
            className={`px-2 py-1 rounded-md text-[10px] font-mono font-medium transition-colors cursor-pointer ${
              timeMode === 'event'
                ? 'bg-white text-emerald-800 border border-emerald-300 shadow-2xs'
                : 'text-slate-600 hover:text-slate-900 border border-transparent'
            }`}
            title="Filter by Event Validity Time (t_valid_from / t_valid_to)"
          >
            Event Time
          </button>
          <button
            type="button"
            onClick={() => onTimeModeChange('ingest')}
            className={`px-2 py-1 rounded-md text-[10px] font-mono font-medium transition-colors cursor-pointer ${
              timeMode === 'ingest'
                ? 'bg-white text-blue-800 border border-blue-300 shadow-2xs'
                : 'text-slate-600 hover:text-slate-900 border border-transparent'
            }`}
            title="Filter by System Ingestion Time (t_created / t_expired)"
          >
            Ingestion Time
          </button>
        </div>

        {/* Timeline Range Slider (min-w-[140px] guarantees never squashed when both sidebars are open) */}
        <div className="flex-1 flex items-center gap-2.5 min-w-[200px]">
          <span className="text-[10px] font-mono text-slate-500 shrink-0">T1</span>
          <input
            type="range"
            aria-label="Bi-temporal timeline scrubber"
            min={0}
            max={maxIdx}
            value={clampedIdx}
            disabled={ticks.length <= 1}
            onChange={(e) => {
              setIsPlaying(false);
              onSelectIndex(Number(e.target.value));
            }}
            className="w-full min-w-[140px] h-1.5 bg-slate-200 rounded-lg cursor-pointer accent-emerald-600"
          />
          <span className="text-[10px] font-mono text-slate-500 shrink-0">
            T{Math.max(1, ticks.length)}
          </span>
        </div>

        {/* Current Tick Timestamp */}
        <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-50 border border-slate-200 text-[11px] font-mono shrink-0">
          {clampedIdx === maxIdx ? (
            <Radio className="w-3 h-3 text-emerald-600" aria-hidden="true" />
          ) : (
            <Clock className="w-3 h-3 text-amber-600" aria-hidden="true" />
          )}
          <span className="text-slate-800 font-medium">
            {currentTick ? formatShortDate(activeTimestamp) : 'LIVE'}
          </span>
          {currentTick?.label && (
            <span className="text-slate-500 hidden xl:inline max-w-[160px] truncate">
              · {currentTick.label}
            </span>
          )}
        </div>
      </div>

      {/* Row 2: Context Scope Pills + Status Filter Checkboxes */}
      <div className="flex flex-wrap items-center justify-between gap-2 pt-1.5 border-t border-slate-100">
        {/* Context Scope Pills */}
        <div className="flex items-center gap-1.5 flex-wrap">
          <span className="flex items-center gap-1 text-[10px] font-mono font-semibold text-slate-500 mr-0.5">
            <Filter className="w-3 h-3" aria-hidden="true" />
            SCOPE:
          </span>
          {CONTEXT_SCOPE_PILLS.map((pill) => {
            const active = selectedScopeId === pill.id;
            return (
              <button
                key={pill.id}
                type="button"
                onClick={() => onSelectScopeId(pill.id)}
                className={`px-2 py-0.5 rounded-md text-[10px] font-mono transition-colors cursor-pointer border ${
                  active
                    ? 'bg-blue-50 text-blue-800 border-blue-300 font-semibold'
                    : 'bg-white text-slate-600 border-slate-200 hover:text-slate-900 hover:border-slate-300'
                }`}
              >
                {pill.label}
              </button>
            );
          })}
        </div>

        {/* Status Checkboxes (Icon/Symbol + Text — never color alone) */}
        <div className="flex items-center gap-2.5 flex-wrap">
          {(Object.keys(STATUS_META) as ClaimStatus[]).map((status) => {
            const meta = STATUS_META[status];
            const checked = visibleStatuses.has(status);
            return (
              <label
                key={status}
                className="flex items-center gap-1 text-[10px] font-mono cursor-pointer select-none"
              >
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={() => onToggleStatus(status)}
                  className="rounded border-slate-300 accent-emerald-600 w-3 h-3 cursor-pointer"
                />
                <span style={{ color: meta.color }} aria-hidden="true">
                  {meta.symbol}
                </span>
                <span className={checked ? 'text-slate-800 font-medium' : 'text-slate-400'}>
                  {meta.shortLabel}
                </span>
              </label>
            );
          })}
        </div>
      </div>
    </div>
  );
}
