import { useState } from 'react';
import {
  Activity,
  BarChart3,
  Check,
  Compass,
  Download,
  GitBranch,
  Loader2,
  RotateCcw,
  Sparkles,
  Swords,
} from 'lucide-react';
import { downloadAuditReport } from '../api/client';
import type { HealthResponse, LLMProvider } from '../types';

export type ActiveTab = 'overview' | 'graph' | 'arena' | 'benchmarks';

interface TopBarProps {
  activeTab: ActiveTab;
  onTabChange: (tab: ActiveTab) => void;
  health: HealthResponse;
  llmProvider: LLMProvider;
  onProviderChange: (provider: LLMProvider) => void;
  onResetGraph: () => void;
  isResetting: boolean;
}

const NAV_ITEMS: Array<{
  id: ActiveTab;
  label: string;
  icon: typeof Compass;
}> = [
  { id: 'overview', label: 'Overview', icon: Compass },
  { id: 'graph', label: 'Memory Graph', icon: Activity },
  { id: 'arena', label: 'RAG vs Mesh', icon: Swords },
  { id: 'benchmarks', label: 'Benchmarks', icon: BarChart3 },
];

export function TopBar({
  activeTab,
  onTabChange,
  health,
  llmProvider,
  onProviderChange,
  onResetGraph,
  isResetting,
}: TopBarProps) {
  const isOnline = health.status === 'ok';
  const deviceLabel = (health.device ?? 'MPS').toUpperCase();
  const [exportState, setExportState] = useState<'idle' | 'loading' | 'done' | 'error'>('idle');

  const handleExportAudit = async () => {
    if (exportState === 'loading') return;
    setExportState('loading');
    try {
      await downloadAuditReport();
      setExportState('done');
      window.setTimeout(() => setExportState('idle'), 2000);
    } catch {
      setExportState('error');
      window.setTimeout(() => setExportState('idle'), 2500);
    }
  };

  return (
    <header className="h-[60px] shrink-0 border-b border-slate-200/90 bg-white/95 backdrop-blur-md shadow-[0_1px_2px_rgba(15,23,42,0.03)] px-4 lg:px-6 flex items-center justify-between gap-4 z-30">
      {/* Left: Brand Mark + Live Status Pill */}
      <div className="flex items-center gap-3 shrink-0">
        <button
          type="button"
          onClick={() => onTabChange('overview')}
          className="flex items-center gap-2.5 cursor-pointer group focus-visible:outline-2 focus-visible:outline-blue-600 rounded-lg"
        >
          <div className="w-8 h-8 shrink-0 rounded-lg bg-emerald-600 text-white flex items-center justify-center shadow-xs group-hover:bg-emerald-700 transition-colors">
            <GitBranch className="w-4 h-4" aria-hidden="true" />
          </div>
          <span className="font-semibold tracking-tight text-slate-900 text-[15px] whitespace-nowrap">
            MemoryMesh
          </span>
        </button>

        <div
          className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium border whitespace-nowrap shrink-0 ${
            isOnline
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-amber-50 border-amber-300 text-amber-900'
          }`}
          title={
            isOnline
              ? `Backend connected (${deviceLabel})`
              : 'Backend offline — start FastAPI on :8000'
          }
        >
          <span
            className={`w-1.5 h-1.5 rounded-full ${
              isOnline ? 'bg-emerald-600 animate-stage-pulse' : 'bg-amber-500'
            }`}
            aria-hidden="true"
          />
          <span>{isOnline ? `Live · ${deviceLabel}` : 'Offline'}</span>
        </div>
      </div>

      {/* Center: 4 Semantic Nav Items with Crisp Bottom Underline (zero layout shift) */}
      <nav aria-label="Primary" className="h-full flex items-center gap-1 sm:gap-2 shrink-0">
        {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
          const isActive = activeTab === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => onTabChange(id)}
              aria-current={isActive ? 'page' : undefined}
              className={`relative h-full flex items-center gap-1.5 px-3 text-[13px] font-medium transition-colors cursor-pointer whitespace-nowrap border-b-2 ${
                isActive
                  ? 'border-emerald-600 text-slate-900'
                  : 'border-transparent text-slate-600 hover:text-slate-900 hover:border-slate-300'
              }`}
            >
              <Icon
                className={`w-3.5 h-3.5 shrink-0 ${
                  isActive ? 'text-emerald-600' : 'text-slate-400'
                }`}
                aria-hidden="true"
              />
              <span>{label}</span>
            </button>
          );
        })}
      </nav>

      {/* Right: Compact LLM Provider Dropdown + Reset Button */}
      <div className="flex items-center gap-2 shrink-0">
        <div className="flex items-center gap-1.5 bg-slate-50 border border-slate-300 rounded-lg px-2.5 py-1.5 shrink-0 hover:border-slate-400 transition-colors">
          <Sparkles className="w-3.5 h-3.5 text-blue-600 shrink-0" aria-hidden="true" />
          <select
            aria-label="LLM Provider"
            value={llmProvider}
            onChange={(e) => onProviderChange(e.target.value as LLMProvider)}
            className="bg-transparent text-xs font-medium text-slate-800 focus:outline-none cursor-pointer pr-1 whitespace-nowrap"
          >
            <option value="ollama">
              {`Ollama (${health.llm_provider === 'ollama' && health.llm_model ? health.llm_model : 'qwen2.5:7b'})`}
            </option>
            <option value="groq">
              {`Groq (llama-3.3-70b)${health.available_providers?.groq?.configured === false ? ' · set key' : ''}`}
            </option>
            <option value="gemini">
              {`Gemini (2.5-flash)${health.available_providers?.gemini?.configured === false ? ' · set key' : ''}`}
            </option>
          </select>
        </div>

        <button
          type="button"
          onClick={handleExportAudit}
          disabled={exportState === 'loading'}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border shadow-2xs transition-all cursor-pointer whitespace-nowrap shrink-0 disabled:opacity-50 ${
            exportState === 'done'
              ? 'bg-emerald-50 border-emerald-300 text-emerald-800'
              : exportState === 'error'
                ? 'bg-red-50 border-red-300 text-red-800'
                : 'bg-white hover:bg-slate-50 hover:border-slate-400 text-slate-700 border-slate-300'
          }`}
          title="Download Markdown Incident Audit Report"
        >
          {exportState === 'loading' ? (
            <Loader2 className="w-3.5 h-3.5 shrink-0 text-slate-500 animate-spin" aria-hidden="true" />
          ) : exportState === 'done' ? (
            <Check className="w-3.5 h-3.5 shrink-0 text-emerald-600" aria-hidden="true" />
          ) : (
            <Download className="w-3.5 h-3.5 shrink-0 text-slate-500" aria-hidden="true" />
          )}
          <span>
            {exportState === 'loading'
              ? 'Exporting...'
              : exportState === 'done'
                ? 'Exported'
                : exportState === 'error'
                  ? 'Export Failed'
                  : 'Export Audit'}
          </span>
        </button>

        <button
          type="button"
          onClick={onResetGraph}
          disabled={isResetting}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-white hover:bg-slate-50 hover:border-slate-400 disabled:opacity-50 text-slate-700 border border-slate-300 shadow-2xs transition-all cursor-pointer whitespace-nowrap shrink-0"
          title="Reset graph & vector indices"
        >
          <RotateCcw
            className={`w-3.5 h-3.5 shrink-0 text-slate-500 ${isResetting ? 'animate-spin' : ''}`}
            aria-hidden="true"
          />
          <span>Reset</span>
        </button>
      </div>
    </header>
  );
}
