import { ArrowLeft, Filter, RotateCcw, Shield, Sparkles } from 'lucide-react';
import type { PlayerDnaFilterState } from '../../api/playerDnaApi';
import type {
  CanonicalFormat,
  CompetitionCoverageItem,
  FormatCoverageItem,
  GenderParam,
  PlayerDNAProfile,
  SeasonCoverageItem,
  TeamRecordItem,
  VenueStatsItem,
} from '../../types/api';
import { PlayerAvatar } from '../common/PlayerAvatar';

const FORMAT_OPTIONS: CanonicalFormat[] = [
  'Test',
  'ODI',
  'T20I',
  'T20',
  'Hundred',
  'First-Class',
  'List-A',
];

function inferObservedRoleLabel(overview: PlayerDNAProfile): string {
  const ballsFaced = overview.career_batting?.balls_faced ?? 0;
  const ballsBowled = overview.career_bowling?.legal_balls ?? 0;
  if (ballsFaced >= 30 && ballsBowled >= 24) return 'All-Round Contributor (Observed)';
  if (ballsBowled > ballsFaced && ballsBowled > 0) return 'Bowler (Observed)';
  if (ballsFaced > 0) return 'Batter (Observed)';
  if (ballsBowled > 0) return 'Bowler (Observed)';
  return 'Limited Match Data';
}

export function PlayerDnaHeaderAndFilters({
  overview,
  playerId,
  filters,
  competitions,
  seasons,
  venues,
  teams,
  availableFormats,
  onChangeFilters,
  onResetFilters,
  onClearPlayer,
}: {
  overview: PlayerDNAProfile | null;
  playerId: string;
  filters: PlayerDnaFilterState;
  formats?: FormatCoverageItem[];
  competitions: CompetitionCoverageItem[];
  seasons: SeasonCoverageItem[];
  venues: VenueStatsItem[];
  teams: TeamRecordItem[];
  availableFormats: string[];
  onChangeFilters: (updater: (prev: PlayerDnaFilterState) => PlayerDnaFilterState) => void;
  onResetFilters: () => void;
  onClearPlayer: () => void;
}) {
  const playerName = overview?.name || playerId;
  const genderLabels: string[] = [];
  if (overview?.has_male_matches) genderLabels.push("Men's Cricket");
  if (overview?.has_female_matches) genderLabels.push("Women's Cricket");
  if (!genderLabels.length && overview) genderLabels.push('No Ball-by-Ball Cohort');

  const formatChoices = Array.from(
    new Set<CanonicalFormat>([
      ...(availableFormats as CanonicalFormat[]),
      ...FORMAT_OPTIONS,
    ]),
  );

  return (
    <div className="space-y-4">
      <div className="cric-card p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4 border-sky-400/25">
        <div className="flex items-start sm:items-center gap-4 min-w-0">
          <PlayerAvatar playerId={playerId} name={playerName} size="lg" />
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-xl sm:text-2xl font-bold text-slate-50 tracking-tight truncate">
                {playerName}
              </h1>
              <span className="rounded-md border border-sky-400/20 bg-navy-950 px-2 py-0.5 text-[11px] font-mono text-sky-300">
                {playerId}
              </span>
              {overview && (
                <span className="inline-flex items-center gap-1 rounded-full border border-electric-400/30 bg-electric-500/15 px-2.5 py-0.5 text-[11px] font-medium text-sky-200">
                  <Sparkles className="h-3 w-3 text-sky-400" />
                  {inferObservedRoleLabel(overview)}
                </span>
              )}
            </div>

            {overview?.aliases && overview.aliases.length > 0 && (
              <p className="text-xs text-slate-400 mt-1 truncate">
                Also recorded as: {overview.aliases.join(' · ')}
              </p>
            )}

            <div className="flex flex-wrap items-center gap-1.5 mt-2.5">
              {genderLabels.map((lbl) => (
                <span key={lbl} className="cric-pill text-[11px] py-0.5">
                  <Shield className="h-3 w-3 text-sky-400" />
                  {lbl}
                </span>
              ))}
              {overview?.has_international_matches && (
                <span className="cric-pill text-[11px] py-0.5">International</span>
              )}
              {overview?.is_ipl_player && (
                <span className="cric-pill text-[11px] py-0.5">IPL Indexed</span>
              )}
              {availableFormats.map((fmt) => (
                <button
                  key={fmt}
                  type="button"
                  onClick={() =>
                    onChangeFilters((prev) => ({
                      ...prev,
                      scope: 'universal',
                      canonicalFormat: fmt as CanonicalFormat,
                    }))
                  }
                  className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium border transition ${
                    filters.canonicalFormat === fmt
                      ? 'border-electric-400 bg-electric-500/25 text-white'
                      : 'border-sky-400/20 bg-navy-950 text-sky-200 hover:border-sky-400/45'
                  }`}
                >
                  {fmt}
                </button>
              ))}
            </div>
          </div>
        </div>

        <button
          type="button"
          onClick={onClearPlayer}
          className="inline-flex items-center gap-1.5 rounded-xl border border-sky-400/25 bg-navy-950/90 px-3.5 py-2 text-xs font-medium text-slate-200 hover:border-sky-400/50 hover:text-white transition shrink-0 self-start lg:self-center"
        >
          <ArrowLeft className="h-3.5 w-3.5 text-sky-400" />
          Switch / Clear Player
        </button>
      </div>

      {/* Persistent multi-format & context filter bar */}
      <div className="cric-panel p-3.5">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-sky-300 mr-1">
            <Filter className="h-3.5 w-3.5" />
            Cohort Filters
          </span>

          <select
            aria-label="Dataset Scope"
            value={filters.scope}
            onChange={(e) => {
              const nextScope = e.target.value as 'universal' | 'ipl';
              onChangeFilters((prev) => ({
                ...prev,
                scope: nextScope,
                canonicalFormat: nextScope === 'ipl' ? 'T20' : prev.canonicalFormat,
                gender: nextScope === 'ipl' ? 'male' : prev.gender,
                competition: nextScope === 'ipl' ? 'Indian Premier League' : undefined,
              }));
            }}
            className="cric-select"
          >
            <option value="universal">Universal Archive</option>
            <option value="ipl">IPL Only</option>
          </select>

          <select
            aria-label="Filter by Format"
            value={filters.canonicalFormat || ''}
            onChange={(e) => {
              const fmt = (e.target.value || undefined) as CanonicalFormat | undefined;
              onChangeFilters((prev) => ({
                ...prev,
                scope: fmt && fmt !== 'T20' ? 'universal' : prev.scope,
                canonicalFormat: fmt,
                formatGroup: undefined,
                competition: fmt ? prev.competition : undefined,
              }));
            }}
            className="cric-select"
          >
            <option value="">All Formats (Auto Breakdown)</option>
            {formatChoices.map((fmt) => (
              <option key={fmt} value={fmt}>
                {fmt}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by Gender"
            value={filters.gender || ''}
            onChange={(e) => {
              const g = (e.target.value || undefined) as GenderParam | undefined;
              onChangeFilters((prev) => ({
                ...prev,
                scope: g === 'female' ? 'universal' : prev.scope,
                gender: g,
              }));
            }}
            className="cric-select"
          >
            <option value="">Auto Gender</option>
            <option value="male">Men&apos;s</option>
            <option value="female">Women&apos;s</option>
          </select>

          <select
            aria-label="Filter by Competition"
            value={filters.competition || ''}
            onChange={(e) => {
              const comp = e.target.value || undefined;
              onChangeFilters((prev) => ({
                ...prev,
                scope: comp && comp !== 'Indian Premier League' ? 'universal' : prev.scope,
                competition: comp,
              }));
            }}
            className="cric-select max-w-[200px]"
          >
            <option value="">All Competitions</option>
            {competitions.map((c) => (
              <option key={`${c.competition}-${c.competition_tier}`} value={c.competition}>
                {c.competition}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by Season"
            value={filters.season || ''}
            onChange={(e) =>
              onChangeFilters((prev) => ({
                ...prev,
                season: e.target.value || undefined,
              }))
            }
            className="cric-select"
          >
            <option value="">All Seasons</option>
            {seasons.map((s) => (
              <option key={s.season} value={s.season}>
                {s.season}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by Venue"
            value={filters.venueId || ''}
            onChange={(e) =>
              onChangeFilters((prev) => ({
                ...prev,
                venueId: e.target.value || undefined,
              }))
            }
            className="cric-select max-w-[200px]"
          >
            <option value="">All Venues</option>
            {venues.map((v) => (
              <option key={v.venue_id} value={v.venue_id}>
                {v.canonical_venue_name}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by Opponent"
            value={filters.opponentTeamId || ''}
            onChange={(e) =>
              onChangeFilters((prev) => ({
                ...prev,
                opponentTeamId: e.target.value || undefined,
              }))
            }
            className="cric-select max-w-[200px]"
          >
            <option value="">All Opponents</option>
            {teams.map((t) => (
              <option key={t.team_id} value={t.team_id}>
                {t.canonical_team_name}
              </option>
            ))}
          </select>

          <label className="inline-flex items-center gap-1.5 text-xs text-slate-300 cursor-pointer ml-1">
            <input
              type="checkbox"
              checked={filters.includeSuperOver}
              onChange={(e) =>
                onChangeFilters((prev) => ({ ...prev, includeSuperOver: e.target.checked }))
              }
              className="rounded border-sky-400/30 bg-navy-950 text-electric-500"
            />
            Super Overs
          </label>

          <button
            type="button"
            onClick={onResetFilters}
            className="ml-auto inline-flex items-center gap-1 rounded-lg border border-sky-400/20 bg-navy-900 px-2.5 py-1.5 text-xs font-medium text-slate-300 hover:border-sky-400/45 hover:text-white transition"
          >
            <RotateCcw className="h-3 w-3" />
            Reset
          </button>
        </div>
      </div>
    </div>
  );
}
