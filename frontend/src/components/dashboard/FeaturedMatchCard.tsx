import { Award, Calendar, MapPin, Trophy } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { MatchDetail, MatchScorecard, MatchSummary } from '../../types/api';
import { formatGenderLabel, formatMatchDate, oversStringToFloat } from '../../utils/formatters';
import { PlayerAvatar } from '../common/PlayerAvatar';
import { CardSkeleton, EmptyStateCard, ErrorStateCard } from '../common/StateCards';
import { TeamBadge } from '../common/TeamBadge';

interface FeaturedMatchCardProps {
  matches: MatchSummary[];
  selectedMatchId: string | null;
  onSelectMatch: (matchId: string) => void;
  detail: MatchDetail | null;
  scorecard: MatchScorecard | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}

export function FeaturedMatchCard({
  matches,
  selectedMatchId,
  onSelectMatch,
  detail,
  scorecard,
  loading,
  error,
  onRetry,
}: FeaturedMatchCardProps) {
  if (loading) {
    return <CardSkeleton rows={5} heightClass="min-h-[380px]" />;
  }

  if (error) {
    return (
      <div className="cric-card p-5 h-full">
        <ErrorStateCard title="Featured Match unavailable" message={error} onRetry={onRetry} />
      </div>
    );
  }

  if (!matches.length || !detail) {
    return (
      <div className="cric-card p-5 h-full">
        <EmptyStateCard
          title="No matches found for selected filters"
          message="Try switching format, gender, season, or enabling Domestic matches to view recorded fixtures."
        />
      </div>
    );
  }

  const team1 = detail.teams[0];
  const team2 = detail.teams[1];
  const bpo = detail.balls_per_over || scorecard?.balls_per_over || 6;

  const team1Innings =
    scorecard?.innings.filter(
      (inn) => !inn.is_super_over && inn.batting_team_id === team1?.team_id,
    ) ?? [];
  const team2Innings =
    scorecard?.innings.filter(
      (inn) => !inn.is_super_over && inn.batting_team_id === team2?.team_id,
    ) ?? [];

  const formatInningsLine = (inningsList: typeof team1Innings) => {
    if (!inningsList.length) return { scoreText: 'Did not bat', oversText: null, rrText: null };
    const lastInn = inningsList[inningsList.length - 1];
    const scoreText =
      inningsList.length === 1
        ? `${lastInn.total_runs}/${lastInn.total_wickets}${lastInn.is_declared ? 'd' : ''}`
        : inningsList
            .map((inn) => `${inn.total_runs}/${inn.total_wickets}${inn.is_declared ? 'd' : ''}`)
            .join(' & ');
    const oversText = `${lastInn.overs} ov`;
    const ovFloat = oversStringToFloat(lastInn.overs, bpo);
    const rr = ovFloat > 0 ? ((lastInn.total_runs * bpo) / lastInn.legal_balls).toFixed(2) : null;
    return { scoreText, oversText, rrText: rr ? `RR ${rr}` : null };
  };

  const allBatters =
    scorecard?.innings
      .filter((i) => !i.is_super_over)
      .flatMap((i) => i.batting)
      .sort((a, b) => b.runs - a.runs || a.balls_faced - b.balls_faced) ?? [];
  const topBatter = allBatters[0] ?? null;

  const allBowlers =
    scorecard?.innings
      .filter((i) => !i.is_super_over)
      .flatMap((i) => i.bowling)
      .sort((a, b) => b.wickets - a.wickets || a.runs_conceded - b.runs_conceded) ?? [];
  const topBowler = allBowlers[0] ?? null;

  const outcomeSummary = (() => {
    if (detail.outcome.canonical_winner_name) {
      if (detail.outcome.win_by_innings && detail.outcome.win_by_runs) {
        return `${detail.outcome.canonical_winner_name} won by an innings and ${detail.outcome.win_by_runs} runs`;
      }
      if (detail.outcome.win_by_runs) {
        return `${detail.outcome.canonical_winner_name} won by ${detail.outcome.win_by_runs} runs`;
      }
      if (detail.outcome.win_by_wickets) {
        return `${detail.outcome.canonical_winner_name} won by ${detail.outcome.win_by_wickets} wickets`;
      }
      return `${detail.outcome.canonical_winner_name} won${detail.outcome.method ? ` (${detail.outcome.method})` : ''}`;
    }
    if (detail.super_over.has_super_over && detail.super_over.canonical_eliminator_name) {
      return `Tied — ${detail.super_over.canonical_eliminator_name} won Super Over`;
    }
    return detail.outcome.result ? `Result: ${detail.outcome.result}` : 'Completed match';
  })();

  return (
    <section
      aria-label="Featured Match"
      className="cric-card-glow p-4 sm:p-5 flex flex-col justify-between gap-3 h-full"
    >
      {/* Header & recent match switcher */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="cric-pill border-sky-400/35 bg-sky-500/15 text-sky-200">
            <Trophy className="h-3.5 w-3.5 text-sky-400" />
            Featured Match
          </span>
          <span className="cric-pill text-[11px]">
            {detail.canonical_format || 'Match'} · {formatGenderLabel(detail.gender)}
          </span>
          {detail.super_over.has_super_over && (
            <span className="cric-pill border-amber-400/35 bg-amber-500/10 text-amber-200 text-[11px]">
              Super Over
            </span>
          )}
        </div>

        <label className="text-[11px] text-slate-400">
          <span className="sr-only">Select recent match</span>
          <select
            aria-label="Switch featured match"
            value={selectedMatchId ?? detail.match_id}
            onChange={(e) => onSelectMatch(e.target.value)}
            className="cric-select max-w-[185px]"
          >
            {matches.map((m) => (
              <option key={m.match_id} value={m.match_id}>
                {m.teams.map((t) => t.canonical_team_name).join(' vs ')} ({m.match_date})
              </option>
            ))}
          </select>
        </label>
      </div>

      {/* Competition & full venue metadata */}
      <div className="space-y-1">
        <div className="text-xs font-semibold text-sky-300 leading-snug">
          {detail.competition} · Season {detail.season}
          {detail.stage ? ` · ${detail.stage}` : ''}
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-slate-400 leading-snug">
          <span className="inline-flex items-start gap-1">
            <MapPin className="h-3.5 w-3.5 text-sky-400/80 shrink-0 mt-0.5" />
            <span>
              {detail.venue.canonical_venue_name}
              {detail.venue.city &&
              !detail.venue.canonical_venue_name
                .toLowerCase()
                .includes(detail.venue.city.toLowerCase())
                ? `, ${detail.venue.city}`
                : ''}
            </span>
          </span>
          <span className="inline-flex items-center gap-1 shrink-0">
            <Calendar className="h-3 w-3 text-sky-400/80" />
            {formatMatchDate(detail.match_date)}
          </span>
        </div>
      </div>

      {/* Stacked Broadcast Team Score Rows — full names & prominent scores without truncation */}
      <div className="space-y-2">
        {[
          { team: team1, innings: team1Innings },
          { team: team2, innings: team2Innings },
        ].map(({ team, innings }) => {
          if (!team) return null;
          const isWinner = team.is_match_winner;
          const { scoreText, oversText, rrText } = formatInningsLine(innings);

          return (
            <div
              key={team.team_id}
              className={`rounded-2xl border px-3.5 py-2.5 flex items-center justify-between gap-3 transition ${
                isWinner
                  ? 'border-sky-400/40 bg-gradient-to-r from-electric-600/20 via-navy-900 to-navy-950'
                  : 'border-sky-400/15 bg-navy-950/75'
              }`}
            >
              <div className="flex items-center gap-3 min-w-0">
                <TeamBadge teamName={team.canonical_team_name} size="md" />
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold text-white truncate">
                      {team.canonical_team_name}
                    </span>
                    {isWinner && (
                      <span className="rounded-full border border-emerald-400/35 bg-emerald-500/15 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide text-emerald-300 shrink-0">
                        Won
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    {team.is_toss_winner ? `Toss won (${detail.toss.decision})` : 'Opponent'}
                  </div>
                </div>
              </div>

              <div className="text-right shrink-0 tabular-nums-mono">
                <div className="text-lg font-extrabold text-white leading-none">{scoreText}</div>
                <div className="mt-1 text-[11px] font-mono text-sky-300/90">
                  {oversText}
                  {rrText ? ` · ${rrText}` : ''}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Top Batting & Bowling Performers — full-width rows so names & figures never clip */}
      {(topBatter || topBowler) && (
        <div className="space-y-1.5">
          {topBatter && (
            <div className="cric-panel px-3 py-2 flex items-center justify-between gap-3">
              <div className="flex items-center gap-2.5 min-w-0">
                <PlayerAvatar playerId={topBatter.player_id} name={topBatter.name} size="sm" />
                <div className="min-w-0">
                  <span className="text-[9px] uppercase tracking-wider text-sky-400 font-semibold block leading-none">
                    Top Batter
                  </span>
                  <span className="text-xs font-semibold text-slate-100 truncate block mt-0.5">
                    {topBatter.name}
                  </span>
                </div>
              </div>
              <div className="text-right shrink-0 tabular-nums-mono">
                <span className="text-xs font-bold text-white">
                  {topBatter.runs}
                  {topBatter.dismissal_status === 'not out' ? '*' : ''} ({topBatter.balls_faced})
                </span>
                <span className="block text-[10px] text-slate-400">
                  {topBatter.fours}×4 · {topBatter.sixes}×6
                </span>
              </div>
            </div>
          )}

          {topBowler && (
            <div className="cric-panel px-3 py-2 flex items-center justify-between gap-3">
              <div className="flex items-center gap-2.5 min-w-0">
                <PlayerAvatar playerId={topBowler.player_id} name={topBowler.name} size="sm" />
                <div className="min-w-0">
                  <span className="text-[9px] uppercase tracking-wider text-sky-400 font-semibold block leading-none">
                    Top Bowler
                  </span>
                  <span className="text-xs font-semibold text-slate-100 truncate block mt-0.5">
                    {topBowler.name}
                  </span>
                </div>
              </div>
              <div className="text-right shrink-0 tabular-nums-mono">
                <span className="text-xs font-bold text-white">
                  {topBowler.wickets}/{topBowler.runs_conceded} ({topBowler.overs})
                </span>
                <span className="block text-[10px] text-slate-400">
                  Econ {topBowler.economy?.toFixed(2) ?? '—'}
                </span>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Outcome + Player of the Match */}
      <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-sky-400/10">
        <div className="space-y-0.5 min-w-0">
          <div className="text-xs font-semibold text-sky-200">{outcomeSummary}</div>
          <Link
            to={`/match-centre?match=${encodeURIComponent(detail.match_id)}`}
            className="inline-block text-[11px] font-medium text-sky-400 hover:text-sky-300 underline underline-offset-2"
          >
            Full scorecard & ball-by-ball →
          </Link>
        </div>

        {detail.player_of_match && (
          <div className="flex items-center gap-2 rounded-xl border border-sky-400/20 bg-navy-950/85 px-2.5 py-1.5">
            <PlayerAvatar
              playerId={detail.player_of_match.player_id}
              name={detail.player_of_match.canonical_name || detail.player_of_match.raw_name}
              size="sm"
            />
            <div className="min-w-0">
              <div className="text-[9px] uppercase tracking-wider text-slate-400 flex items-center gap-1">
                <Award className="h-3 w-3 text-sky-400" />
                Player of Match
              </div>
              <div className="text-[11px] font-semibold text-slate-100">
                {detail.player_of_match.canonical_name || detail.player_of_match.raw_name}
              </div>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
