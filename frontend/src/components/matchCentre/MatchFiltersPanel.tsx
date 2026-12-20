import { useMemo, useState } from 'react';
import { Calendar, Filter, RotateCcw, Search, X } from 'lucide-react';
import type {
  CanonicalFormat,
  CompetitionCoverageItem,
  CompetitionTier,
  FormatCoverageItem,
  GenderParam,
  SeasonCoverageItem,
  TeamRecordItem,
  VenueStatsItem,
} from '../../types/api';
import { formatCompactNumber } from '../../utils/formatters';

export interface MatchCentreFilterState {
  canonicalFormat?: CanonicalFormat;
  gender?: GenderParam;
  competitionTier?: CompetitionTier;
  includeDomestic: boolean;
  competition?: string;
  season?: string;
  teamId?: string;
  venueId?: string;
  outcomeMethod?: string;
  dateFrom?: string;
  dateTo?: string;
  sortOrder: 'newest' | 'oldest';
  searchText: string;
}

interface MatchFiltersPanelProps {
  filters: MatchCentreFilterState;
  formats: FormatCoverageItem[];
  competitions: CompetitionCoverageItem[];
  seasons: SeasonCoverageItem[];
  teams: TeamRecordItem[];
  venues: VenueStatsItem[];
  onChange: (patch: Partial<MatchCentreFilterState>) => void;
  onReset: () => void;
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

export function MatchFiltersPanel({
  filters,
  formats,
  competitions,
  seasons,
  teams,
  venues,
  onChange,
  onReset,
}: MatchFiltersPanelProps) {
  const [showSuggestions, setShowSuggestions] = useState(false);

  const formatCounts = useMemo(() => {
    const map = new Map<string, number>();
    for (const f of formats) {
      map.set(f.canonical_format, f.matches_count);
    }
    return map;
  }, [formats]);

  const sortedSeasons = useMemo(() => [...seasons].reverse().slice(0, 40), [seasons]);

  const quickSuggestions = useMemo(() => {
    const needle = filters.searchText.trim().toLowerCase();
    if (needle.length < 2) return { teams: [], venues: [], competitions: [] };
    return {
      teams: teams
        .filter((t) => t.canonical_team_name.toLowerCase().includes(needle))
        .slice(0, 4),
      venues: venues
        .filter((v) => v.canonical_venue_name.toLowerCase().includes(needle))
        .slice(0, 4),
      competitions: competitions
        .filter((c) => c.competition.toLowerCase().includes(needle))
        .slice(0, 4),
    };
  }, [filters.searchText, teams, venues, competitions]);

  const hasQuickSuggestions =
    quickSuggestions.teams.length > 0 ||
    quickSuggestions.venues.length > 0 ||
    quickSuggestions.competitions.length > 0;

  return (
    <section
      aria-label="Match Centre Filters"
      className="cric-card p-4 sm:p-5 space-y-4"
    >
      {/* Row 1: Search + Format Pills */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="relative flex-1 max-w-xl">
          <Search
            className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-sky-400/80"
            aria-hidden="true"
          />
          <input
            type="search"
            value={filters.searchText}
            onFocus={() => setShowSuggestions(true)}
            onBlur={() => window.setTimeout(() => setShowSuggestions(false), 180)}
            onChange={(e) => {
              onChange({ searchText: e.target.value });
              setShowSuggestions(true);
            }}
            aria-label="Search matches by team, competition, or venue"
            placeholder="Search team, competition, or venue (e.g. India, IPL, Wankhede)..."
            className="cric-input w-full pl-10 pr-9"
          />
          {filters.searchText && (
            <button
              type="button"
              aria-label="Clear match search"
              onClick={() => onChange({ searchText: '' })}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}

          {showSuggestions && hasQuickSuggestions && (
            <div className="absolute left-0 right-0 mt-1.5 rounded-2xl border border-sky-400/25 bg-[#091126] p-3 shadow-2xl z-30 space-y-2.5 max-h-72 overflow-y-auto">
              {quickSuggestions.teams.length > 0 && (
                <div>
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500 px-2 pb-1">
                    Apply Team Filter
                  </div>
                  {quickSuggestions.teams.map((t) => (
                    <button
                      key={t.team_id}
                      type="button"
                      onMouseDown={(e) => {
                        e.preventDefault();
                        onChange({ teamId: t.team_id, searchText: t.canonical_team_name });
                        setShowSuggestions(false);
                      }}
                      className="w-full text-left rounded-lg px-2.5 py-1.5 text-xs text-slate-200 hover:bg-navy-800 flex items-center justify-between"
                    >
                      <span>{t.canonical_team_name}</span>
                      <span className="text-[10px] text-sky-400 font-mono">
                        {t.matches_played}m
                      </span>
                    </button>
                  ))}
                </div>
              )}
              {quickSuggestions.competitions.length > 0 && (
                <div>
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500 px-2 pb-1">
                    Apply Competition Filter
                  </div>
                  {quickSuggestions.competitions.map((c) => (
                    <button
                      key={`${c.competition}-${c.competition_tier}`}
                      type="button"
                      onMouseDown={(e) => {
                        e.preventDefault();
                        onChange({
                          competition: c.competition,
                          includeDomestic: c.is_domestic || filters.includeDomestic,
                          searchText: c.competition,
                        });
                        setShowSuggestions(false);
                      }}
                      className="w-full text-left rounded-lg px-2.5 py-1.5 text-xs text-slate-200 hover:bg-navy-800 flex items-center justify-between"
                    >
                      <span>{c.competition}</span>
                      <span className="text-[10px] text-sky-400 font-mono">
                        {c.matches_count}m
                      </span>
                    </button>
                  ))}
                </div>
              )}
              {quickSuggestions.venues.length > 0 && (
                <div>
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500 px-2 pb-1">
                    Apply Venue Filter
                  </div>
                  {quickSuggestions.venues.map((v) => (
                    <button
                      key={v.venue_id}
                      type="button"
                      onMouseDown={(e) => {
                        e.preventDefault();
                        onChange({ venueId: v.venue_id, searchText: v.canonical_venue_name });
                        setShowSuggestions(false);
                      }}
                      className="w-full text-left rounded-lg px-2.5 py-1.5 text-xs text-slate-200 hover:bg-navy-800 flex items-center justify-between"
                    >
                      <span className="truncate">{v.canonical_venue_name}</span>
                      <span className="text-[10px] text-sky-400 font-mono shrink-0 ml-2">
                        {v.total_matches}m
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Gender + Sort + Reset */}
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
              ] as Array<{ label: string; val: GenderParam | undefined }>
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

          <select
            aria-label="Sort matches"
            value={filters.sortOrder}
            onChange={(e) => onChange({ sortOrder: e.target.value as 'newest' | 'oldest' })}
            className="cric-select"
          >
            <option value="newest">Newest First</option>
            <option value="oldest">Oldest First</option>
          </select>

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
                <span className="ml-1 text-[10px] text-sky-300/75 tabular-nums-mono">
                  {formatCompactNumber(cnt)}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Row 3: Tier, Competition, Season, Team, Venue, Date & Method */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7 gap-2.5 pt-2 border-t border-sky-400/10">
        <select
          aria-label="Competition tier"
          value={filters.competitionTier ?? ''}
          onChange={(e) => {
            const tier = (e.target.value || undefined) as CompetitionTier | undefined;
            onChange({
              competitionTier: tier,
              includeDomestic: tier === 'domestic' ? true : filters.includeDomestic,
              competition: undefined,
            });
          }}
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
          <option value="">All Competitions</option>
          {competitions.map((c) => (
            <option key={`${c.competition}-${c.competition_tier}`} value={c.competition}>
              {c.competition} ({c.matches_count})
            </option>
          ))}
        </select>

        <select
          aria-label="Season"
          value={filters.season ?? ''}
          onChange={(e) => onChange({ season: e.target.value || undefined })}
          className="cric-select"
        >
          <option value="">All Seasons</option>
          {sortedSeasons.map((s) => (
            <option key={s.season} value={s.season}>
              {s.season} ({s.matches_count})
            </option>
          ))}
        </select>

        <select
          aria-label="Team"
          value={filters.teamId ?? ''}
          onChange={(e) => onChange({ teamId: e.target.value || undefined })}
          className="cric-select"
        >
          <option value="">All Teams</option>
          {teams.map((t) => (
            <option key={t.team_id} value={t.team_id}>
              {t.canonical_team_name}
            </option>
          ))}
        </select>

        <select
          aria-label="Venue"
          value={filters.venueId ?? ''}
          onChange={(e) => onChange({ venueId: e.target.value || undefined })}
          className="cric-select"
        >
          <option value="">All Venues</option>
          {venues.map((v) => (
            <option key={v.venue_id} value={v.venue_id}>
              {v.canonical_venue_name}
            </option>
          ))}
        </select>

        <select
          aria-label="Outcome method"
          value={filters.outcomeMethod ?? ''}
          onChange={(e) => onChange({ outcomeMethod: e.target.value || undefined })}
          className="cric-select"
        >
          <option value="">All Methods</option>
          <option value="D/L">D/L (Duckworth-Lewis)</option>
        </select>

        <div className="flex items-center gap-1.5">
          <label className="flex items-center gap-1.5 rounded-xl border border-sky-400/15 bg-navy-950/90 px-2.5 py-1.5 text-xs text-slate-300 cursor-pointer select-none w-full justify-center">
            <input
              type="checkbox"
              checked={filters.includeDomestic}
              onChange={(e) =>
                onChange({
                  includeDomestic: e.target.checked,
                  competitionTier:
                    !e.target.checked && filters.competitionTier === 'domestic'
                      ? undefined
                      : filters.competitionTier,
                })
              }
              className="h-3.5 w-3.5 rounded border-sky-400/40 bg-navy-900 text-electric-500"
            />
            <span>Include Domestic</span>
          </label>
        </div>
      </div>

      {/* Row 4: Date Range */}
      <div className="flex flex-wrap items-center gap-3 text-xs text-slate-400">
        <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-slate-400">
          <Calendar className="h-3.5 w-3.5 text-sky-400" />
          Date Range
        </span>
        <label className="flex items-center gap-1.5">
          <span className="text-[11px]">From</span>
          <input
            type="date"
            aria-label="Date from"
            value={filters.dateFrom ?? ''}
            onChange={(e) => onChange({ dateFrom: e.target.value || undefined })}
            className="cric-select"
          />
        </label>
        <label className="flex items-center gap-1.5">
          <span className="text-[11px]">To</span>
          <input
            type="date"
            aria-label="Date to"
            value={filters.dateTo ?? ''}
            onChange={(e) => onChange({ dateTo: e.target.value || undefined })}
            className="cric-select"
          />
        </label>
      </div>
    </section>
  );
}
