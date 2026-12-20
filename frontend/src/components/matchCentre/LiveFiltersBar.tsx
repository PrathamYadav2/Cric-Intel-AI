import { useMemo } from 'react';
import { Calendar, Filter, RefreshCw, RotateCcw, Search, X } from 'lucide-react';
import type { CanonicalFormat, CompetitionTier, LiveMatchSummary } from '../../types/api';
import { formatCompactNumber } from '../../utils/formatters';

export interface LiveFilterState {
  searchText: string;
  canonicalFormat?: CanonicalFormat;
  gender?: 'male' | 'female';
  competitionTier?: CompetitionTier;
  competition?: string;
  season?: string;
  venue?: string;
  date?: string;
}

interface LiveFiltersBarProps {
  filters: LiveFilterState;
  matches: LiveMatchSummary[];
  loading: boolean;
  onChange: (patch: Partial<LiveFilterState>) => void;
  onReset: () => void;
  onRefresh: () => void;
}

const FORMAT_ORDER: CanonicalFormat[] = [
  'T20',
  'T20I',
  'ODI',
  'Test',
  'Hundred',
  'List-A',
  'First-Class',
];

export function LiveFiltersBar({
  filters,
  matches,
  loading,
  onChange,
  onReset,
  onRefresh,
}: LiveFiltersBarProps) {
  const { formatCounts, competitions, venues, seasons } = useMemo(() => {
    const fMap = new Map<string, number>();
    const cMap = new Map<string, number>();
    const vMap = new Map<string, number>();
    const sSet = new Set<string>();

    for (const m of matches) {
      if (m.canonical_format && m.canonical_format !== 'Unknown') {
        fMap.set(m.canonical_format, (fMap.get(m.canonical_format) ?? 0) + 1);
      }
      if (m.competition) {
        cMap.set(m.competition, (cMap.get(m.competition) ?? 0) + 1);
      }
      if (m.venue_name) {
        vMap.set(m.venue_name, (vMap.get(m.venue_name) ?? 0) + 1);
      }
      if (m.season) {
        sSet.add(m.season);
      }
    }

    return {
      formatCounts: fMap,
      competitions: [...cMap.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])),
      venues: [...vMap.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])),
      seasons: [...sSet].sort((a, b) => b.localeCompare(a)),
    };
  }, [matches]);

  return (
    <section aria-label="Live Match Filters" className="cric-card p-4 sm:p-5 space-y-4">
      {/* Row 1: Search + Gender + Refresh + Reset */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="relative flex-1 max-w-xl">
          <Search
            className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-sky-400/80"
            aria-hidden="true"
          />
          <input
            type="search"
            value={filters.searchText}
            onChange={(e) => onChange({ searchText: e.target.value })}
            aria-label="Search live and upcoming matches"
            placeholder="Search team, competition, venue, or city (e.g. Australia, ILT20, Women)..."
            className="cric-input w-full pl-10 pr-9"
          />
          {filters.searchText && (
            <button
              type="button"
              aria-label="Clear search"
              onClick={() => onChange({ searchText: '' })}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div
            role="group"
            aria-label="Gender filter"
            className="inline-flex rounded-xl border border-sky-400/20 bg-navy-950/90 p-0.5"
          >
            {(
              [
                { label: 'All', val: undefined },
                { label: "Men's", val: 'male' },
                { label: "Women's", val: 'female' },
              ] as Array<{ label: string; val: 'male' | 'female' | undefined }>
            ).map((opt) => {
              const active = filters.gender === opt.val;
              return (
                <button
                  key={opt.label}
                  type="button"
                  onClick={() => onChange({ gender: opt.val })}
                  className={`rounded-lg px-2.5 py-1 text-xs font-medium transition ${
                    active
                      ? 'bg-electric-600/35 text-sky-200 border border-sky-400/35'
                      : 'text-slate-400 hover:text-slate-200 border border-transparent'
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            onClick={onRefresh}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-sky-400/30 bg-sky-500/10 px-3 py-1.5 text-xs font-semibold text-sky-200 hover:bg-sky-500/20 disabled:opacity-50 transition"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>

          <button
            type="button"
            onClick={onReset}
            className="inline-flex items-center gap-1.5 rounded-xl border border-sky-400/20 bg-navy-950 px-3 py-1.5 text-xs font-medium text-slate-300 hover:border-sky-400/45 hover:text-sky-200 transition"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset
          </button>
        </div>
      </div>

      {/* Row 2: Format Pills */}
      <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Format filter">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500 mr-1 flex items-center gap-1">
          <Filter className="h-3 w-3 text-sky-400" />
          Format
        </span>
        <button
          type="button"
          onClick={() => onChange({ canonicalFormat: undefined })}
          className={`rounded-lg px-2.5 py-1 text-xs font-medium border transition ${
            !filters.canonicalFormat
              ? 'border-sky-400/45 bg-electric-600/30 text-sky-100'
              : 'border-sky-400/15 bg-navy-950/75 text-slate-400 hover:text-slate-200'
          }`}
        >
          All Formats
        </button>
        {FORMAT_ORDER.map((fmt) => {
          const cnt = formatCounts.get(fmt);
          const active = filters.canonicalFormat === fmt;
          return (
            <button
              key={fmt}
              type="button"
              onClick={() => onChange({ canonicalFormat: active ? undefined : fmt })}
              className={`rounded-lg px-2.5 py-1 text-xs font-medium border transition ${
                active
                  ? 'border-sky-400/45 bg-electric-600/30 text-sky-100'
                  : 'border-sky-400/15 bg-navy-950/75 text-slate-400 hover:text-slate-200'
              }`}
            >
              {fmt}
              {cnt !== undefined && (
                <span className="ml-1 text-[10px] text-sky-300/80 tabular-nums-mono">
                  {formatCompactNumber(cnt)}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Row 3: Dynamic Tier, Competition, Season, Venue, Date */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5 pt-2 border-t border-sky-400/10">
        <select
          aria-label="Competition tier"
          value={filters.competitionTier ?? ''}
          onChange={(e) =>
            onChange({
              competitionTier: (e.target.value || undefined) as CompetitionTier | undefined,
            })
          }
          className="cric-select"
        >
          <option value="">All Tiers</option>
          <option value="international">International</option>
          <option value="major_franchise">Major Franchise</option>
          <option value="domestic">Domestic</option>
        </select>

        <select
          aria-label="Competition"
          value={filters.competition ?? ''}
          onChange={(e) => onChange({ competition: e.target.value || undefined })}
          className="cric-select"
        >
          <option value="">All Competitions ({competitions.length})</option>
          {competitions.map(([name, cnt]) => (
            <option key={name} value={name}>
              {name} ({cnt})
            </option>
          ))}
        </select>

        <select
          aria-label="Venue"
          value={filters.venue ?? ''}
          onChange={(e) => onChange({ venue: e.target.value || undefined })}
          className="cric-select"
        >
          <option value="">{venues.length ? `All Venues (${venues.length})` : 'Venues (if supplied)'}</option>
          {venues.map(([name, cnt]) => (
            <option key={name} value={name}>
              {name} ({cnt})
            </option>
          ))}
        </select>

        <select
          aria-label="Season"
          value={filters.season ?? ''}
          onChange={(e) => onChange({ season: e.target.value || undefined })}
          className="cric-select"
        >
          <option value="">{seasons.length ? 'All Seasons' : 'Current Season'}</option>
          {seasons.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>

        <label className="flex items-center gap-2 rounded-xl border border-sky-400/15 bg-navy-950/90 px-2.5 py-1.5 text-xs text-slate-300">
          <Calendar className="h-3.5 w-3.5 text-sky-400 shrink-0" />
          <input
            type="date"
            aria-label="Filter by date"
            value={filters.date ?? ''}
            onChange={(e) => onChange({ date: e.target.value || undefined })}
            className="bg-transparent text-xs text-slate-200 focus:outline-none w-full"
          />
        </label>
      </div>
    </section>
  );
}
