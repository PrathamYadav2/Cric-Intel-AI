import { ChevronLeft, ChevronRight, Globe2, Trophy } from 'lucide-react';
import { useGlobalFilters } from '../../context/FiltersContext';
import type { CompetitionCoverageItem } from '../../types/api';
import { formatCompactNumber, formatTierLabel } from '../../utils/formatters';
import { CardSkeleton, EmptyStateCard } from '../common/StateCards';

interface TournamentExplorerCardProps {
  competitions: CompetitionCoverageItem[];
  total: number;
  page: number;
  pageSize: number;
  onPageChange: (nextPage: number) => void;
  loading: boolean;
}

function getCompetitionAbbrev(name: string): string {
  const known: Array<[RegExp, string]> = [
    [/women's premier league/i, 'WPL'],
    [/indian premier league/i, 'IPL'],
    [/women's big bash/i, 'WBBL'],
    [/big bash league/i, 'BBL'],
    [/pakistan super league/i, 'PSL'],
    [/caribbean premier league/i, 'CPL'],
    [/bangladesh premier league/i, 'BPL'],
    [/sa20/i, 'SA20'],
    [/ilt20|international league t20/i, 'ILT20'],
    [/major league cricket/i, 'MLC'],
    [/the hundred/i, '100'],
    [/world cup/i, 'WC'],
    [/champions trophy/i, 'CT'],
    [/nepal premier league/i, 'NPL'],
  ];
  const hit = known.find(([re]) => re.test(name));
  if (hit) return hit[1];
  const words = name
    .replace(/[^a-zA-Z0-9\s]/g, ' ')
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (words.length <= 1) return (words[0] || 'CR').slice(0, 3).toUpperCase();
  return words
    .slice(0, 3)
    .map((w) => w[0])
    .join('')
    .toUpperCase();
}

export function TournamentExplorerCard({
  competitions,
  total,
  page,
  pageSize,
  onPageChange,
  loading,
}: TournamentExplorerCardProps) {
  const { filters, setCompetition } = useGlobalFilters();
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  if (loading) {
    return <CardSkeleton rows={3} heightClass="min-h-[210px]" />;
  }

  return (
    <section
      aria-label="Tournament Explorer"
      className="cric-card p-5 space-y-4"
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <Globe2 className="h-4 w-4 text-sky-400" />
            Tournament Explorer
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            {formatCompactNumber(total)} discovered competitions for the active filter · click any
            competition to filter the dashboard
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => onPageChange(page - 1)}
            aria-label="Previous tournaments page"
            className="rounded-xl border border-sky-400/20 bg-navy-950 p-1.5 text-slate-300 disabled:opacity-40 hover:border-sky-400/45 transition"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <span className="text-xs font-mono text-slate-300 tabular-nums-mono px-1">
            {page} / {totalPages}
          </span>
          <button
            type="button"
            disabled={page >= totalPages}
            onClick={() => onPageChange(page + 1)}
            aria-label="Next tournaments page"
            className="rounded-xl border border-sky-400/20 bg-navy-950 p-1.5 text-slate-300 disabled:opacity-40 hover:border-sky-400/45 transition"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
      </div>

      {competitions.length === 0 ? (
        <EmptyStateCard
          title="No competitions matched"
          message="Adjust format, gender, or domestic filters to browse available tournaments and leagues."
        />
      ) : (
        <div
          role="list"
          aria-label="Tournament strip"
          className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3"
        >
          {competitions.map((comp) => {
            const isSelected = filters.competition === comp.competition;
            const abbr = getCompetitionAbbrev(comp.competition);
            return (
              <button
                key={`${comp.competition}-${comp.competition_tier}`}
                type="button"
                role="listitem"
                onClick={() => setCompetition(isSelected ? undefined : comp.competition)}
                className={`group text-left rounded-2xl border p-3.5 transition-all duration-200 flex flex-col justify-between gap-3 ${
                  isSelected
                    ? 'border-sky-400/60 bg-gradient-to-br from-electric-600/25 via-navy-900 to-navy-950 shadow-blue-glow'
                    : 'border-sky-400/15 bg-navy-950/80 hover:border-sky-400/40 hover:bg-navy-900/90'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="h-9 w-9 rounded-xl border border-sky-400/30 bg-gradient-to-br from-electric-600/25 to-navy-900 flex items-center justify-center text-[11px] font-bold tracking-tight text-sky-200 shrink-0">
                    {abbr}
                  </div>
                  <span className="rounded-full border border-sky-400/20 bg-navy-900 px-2 py-0.5 text-[10px] font-medium text-sky-300">
                    {formatTierLabel(comp.competition_tier)}
                  </span>
                </div>

                <div className="min-w-0">
                  <div className="text-xs font-semibold text-white line-clamp-2 group-hover:text-sky-200 leading-snug min-h-[2.25rem]">
                    {comp.competition}
                  </div>
                  <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-400">
                    <span className="font-mono text-sky-300/90">
                      {comp.formats.join('/')}
                    </span>
                    <span className="tabular-nums-mono">
                      {comp.genders
                        .map((g) => (g === 'male' ? "Men's" : g === 'female' ? "Women's" : g))
                        .join('·')}
                    </span>
                  </div>
                </div>

                <div className="pt-2 border-t border-sky-400/10 flex items-center justify-between text-[11px]">
                  <span className="inline-flex items-center gap-1 font-semibold text-sky-300 tabular-nums-mono">
                    <Trophy className="h-3 w-3 text-sky-400/80" />
                    {formatCompactNumber(comp.matches_count)}
                  </span>
                  <span className="text-slate-400 tabular-nums-mono">
                    {comp.seasons_count}s
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}
