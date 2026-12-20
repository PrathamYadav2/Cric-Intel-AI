import { ArrowLeft, CheckCircle2, Layers } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { NavRouteItem } from '../config/navigation';
import { useGlobalFilters } from '../context/FiltersContext';

export function ModulePlaceholderPage({ route }: { route: NavRouteItem }) {
  const { filters, health } = useGlobalFilters();
  const Icon = route.icon;

  return (
    <div className="space-y-6">
      <div className="cric-card-glow p-6 sm:p-8 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="cric-pill border-sky-400/35 bg-sky-500/15 text-sky-200">
            <Layers className="h-3.5 w-3.5 text-sky-400" />
            Phase 6 Navigation Shell · Scheduled in Next Task
          </span>
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 rounded-xl border border-sky-400/25 bg-navy-950 px-3 py-1.5 text-xs font-medium text-sky-300 hover:border-sky-400/50 transition"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Main Dashboard
          </Link>
        </div>

        <div className="flex items-start gap-4">
          <div className="h-12 w-12 rounded-2xl border border-sky-400/30 bg-electric-600/20 flex items-center justify-center text-sky-300 shrink-0">
            <Icon className="h-6 w-6" />
          </div>
          <div className="space-y-1.5">
            <h1 className="text-2xl font-bold text-white">{route.label}</h1>
            <p className="text-sm text-slate-300 max-w-2xl leading-relaxed">{route.summary}</p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
          <div className="cric-panel p-4 space-y-2">
            <div className="text-xs font-semibold uppercase tracking-wider text-sky-300">
              Active Global Context Preserved
            </div>
            <div className="text-xs text-slate-300 space-y-1 font-mono">
              <div>scope: {filters.scope}</div>
              <div>format: {filters.canonicalFormat || 'all'}</div>
              <div>gender: {filters.gender || 'all'}</div>
              <div>competition: {filters.competition || 'all'}</div>
              <div>season: {filters.season || 'all'}</div>
            </div>
          </div>

          <div className="cric-panel p-4 space-y-2">
            <div className="text-xs font-semibold uppercase tracking-wider text-sky-300">
              Backend Module Readiness
            </div>
            <div className="flex items-center gap-2 text-xs text-slate-200">
              <CheckCircle2
                className={`h-4 w-4 ${
                  health?.status === 'ok' ? 'text-emerald-400' : 'text-amber-400'
                }`}
              />
              <span>
                {health?.status === 'ok'
                  ? 'FastAPI `/api/v1` endpoints & Parquet/SQLite stores are live and ready for this module view.'
                  : 'Connect FastAPI backend on port 8000 to power this module.'}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
