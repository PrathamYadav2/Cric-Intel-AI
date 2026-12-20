import { Filter, RotateCcw } from 'lucide-react';
import { useGlobalFilters } from '../../context/FiltersContext';
import type {
  CanonicalFormat,
  CompetitionCoverageItem,
  FormatCoverageItem,
  GenderParam,
  SeasonCoverageItem,
} from '../../types/api';

interface FilterBarProps {
  formats: FormatCoverageItem[];
  competitions: CompetitionCoverageItem[];
  seasons: SeasonCoverageItem[];
}

export function FilterBar({ formats, competitions, seasons }: FilterBarProps) {
  const {
    filters,
    setScope,
    setCanonicalFormat,
    setGender,
    setCompetition,
    setSeason,
    setIncludeDomestic,
    resetFilters,
  } = useGlobalFilters();

  const recentSeasons = [...seasons].reverse().slice(0, 25);

  return (
    <section
      aria-label="Global Cricket Scope and Format Filters"
      className="cric-card px-4 py-3 flex flex-col xl:flex-row xl:items-center justify-between gap-2.5"
    >
      <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wider text-sky-300 shrink-0">
        <Filter className="h-3.5 w-3.5" />
        <span>Cohort Filters</span>
      </div>

      <div className="flex flex-wrap xl:flex-nowrap items-center gap-2 flex-1 xl:justify-end">
        {/* Scope */}
        <label className="flex items-center text-xs text-slate-400">
          <span className="sr-only">Dataset Scope</span>
          <select
            aria-label="Dataset scope"
            value={filters.scope}
            onChange={(e) => setScope(e.target.value as 'ipl' | 'universal')}
            className="cric-select"
          >
            <option value="universal">Universal (All)</option>
            <option value="ipl">IPL Baseline</option>
          </select>
        </label>

        {/* Format */}
        <label className="flex items-center text-xs text-slate-400">
          <span className="sr-only">Cricket Format</span>
          <select
            aria-label="Cricket format"
            value={filters.canonicalFormat ?? ''}
            onChange={(e) =>
              setCanonicalFormat((e.target.value || undefined) as CanonicalFormat | undefined)
            }
            className="cric-select"
          >
            <option value="">All Formats</option>
            {formats.map((f) => (
              <option key={f.canonical_format} value={f.canonical_format}>
                {f.canonical_format} ({f.matches_count.toLocaleString()})
              </option>
            ))}
          </select>
        </label>

        {/* Gender */}
        <div
          role="group"
          aria-label="Gender filter"
          className="inline-flex rounded-xl border border-sky-400/20 bg-navy-950/90 p-0.5 shrink-0"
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
                onClick={() => setGender(opt.val)}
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

        {/* Competition */}
        <label className="flex items-center text-xs text-slate-400">
          <span className="sr-only">Competition</span>
          <select
            aria-label="Competition filter"
            value={filters.competition ?? ''}
            onChange={(e) => setCompetition(e.target.value || undefined)}
            className="cric-select max-w-[165px]"
          >
            <option value="">All Competitions</option>
            {competitions.map((c) => (
              <option key={`${c.competition}-${c.competition_tier}`} value={c.competition}>
                {c.competition} ({c.matches_count})
              </option>
            ))}
          </select>
        </label>

        {/* Season */}
        <label className="flex items-center text-xs text-slate-400">
          <span className="sr-only">Season</span>
          <select
            aria-label="Season filter"
            value={filters.season ?? ''}
            onChange={(e) => setSeason(e.target.value || undefined)}
            className="cric-select max-w-[130px]"
          >
            <option value="">All Seasons</option>
            {recentSeasons.map((s) => (
              <option key={s.season} value={s.season}>
                {s.season} ({s.matches_count})
              </option>
            ))}
          </select>
        </label>

        {/* Include Domestic */}
        <label className="inline-flex items-center gap-1.5 rounded-xl border border-sky-400/15 bg-navy-950/90 px-2.5 py-1.5 text-xs text-slate-300 cursor-pointer select-none shrink-0">
          <input
            type="checkbox"
            checked={filters.includeDomestic}
            onChange={(e) => setIncludeDomestic(e.target.checked)}
            className="h-3.5 w-3.5 rounded border-sky-400/40 bg-navy-900 text-electric-500 focus:ring-sky-400/30"
          />
          <span>Domestic</span>
        </label>

        <button
          type="button"
          onClick={resetFilters}
          title="Reset filters"
          className="inline-flex items-center gap-1 rounded-xl border border-sky-400/15 bg-navy-950/80 px-2.5 py-1.5 text-xs text-slate-400 hover:border-sky-400/35 hover:text-sky-200 transition shrink-0"
        >
          <RotateCcw className="h-3.5 w-3.5" />
          <span>Reset</span>
        </button>
      </div>
    </section>
  );
}
