import { ArrowLeft, Award, Calendar, CheckCircle2, MapPin, Trophy } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { MatchDetail, MatchScorecard } from '../../types/api';
import { formatGenderLabel, formatMatchDate, formatTierLabel } from '../../utils/formatters';
import { PlayerAvatar } from '../common/PlayerAvatar';
import { TeamBadge } from '../common/TeamBadge';

interface MatchHeaderBannerProps {
  detail: MatchDetail;
  scorecard: MatchScorecard | null;
}

export function MatchHeaderBanner({ detail, scorecard }: MatchHeaderBannerProps) {
  const team1 = detail.teams[0];
  const team2 = detail.teams[1];

  const getTeamInnings = (teamId?: string) =>
    scorecard?.innings.filter(
      (inn) => !inn.is_super_over && inn.batting_team_id === teamId,
    ) ?? [];

  const team1Innings = getTeamInnings(team1?.team_id);
  const team2Innings = getTeamInnings(team2?.team_id);
  const superOverInnings = scorecard?.innings.filter((inn) => inn.is_super_over) ?? [];

  const formatInningsScores = (inningsList: typeof team1Innings) => {
    if (!inningsList.length) return 'Did not bat';
    return inningsList
      .map(
        (inn) =>
          `${inn.total_runs}/${inn.total_wickets}${inn.is_declared ? 'd' : ''}${
            inn.is_forfeited ? ' (forf.)' : ''
          } (${inn.overs} ov)`,
      )
      .join('  &  ');
  };

  const formatNote = (() => {
    if (detail.canonical_format === 'Hundred') {
      return `The Hundred · ${detail.balls_per_over}-ball overs`;
    }
    if (detail.format_group === 'Test_FC') {
      return `${detail.canonical_format} · Multi-Innings Red-Ball`;
    }
    if (detail.overs_limit) {
      return `${detail.canonical_format} · ${detail.overs_limit} overs/side`;
    }
    return detail.canonical_format || 'Cricket Match';
  })();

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
      return `Match tied — ${detail.super_over.canonical_eliminator_name} won Super Over`;
    }
    if (detail.outcome.result === 'draw') return 'Match drawn';
    if (detail.outcome.result) return `Result: ${detail.outcome.result}`;
    return 'Completed historical match';
  })();

  return (
    <section
      aria-label="Match Header"
      className="cric-card-glow p-5 sm:p-6 space-y-5"
    >
      {/* Top Breadcrumb + Status Badges */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/match-centre?tab=historical"
          className="inline-flex items-center gap-1.5 rounded-xl border border-sky-400/25 bg-navy-950 px-3 py-1.5 text-xs font-medium text-sky-300 hover:border-sky-400/50 transition"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Match Centre
        </Link>

        <div className="flex flex-wrap items-center gap-2">
          <span className="cric-pill border-sky-400/35 bg-sky-500/15 text-sky-200">
            <Trophy className="h-3.5 w-3.5 text-sky-400" />
            {formatNote}
          </span>
          <span className="cric-pill">{formatGenderLabel(detail.gender)}</span>
          {detail.competition_tier && (
            <span className="cric-pill">{formatTierLabel(detail.competition_tier)}</span>
          )}
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-400/35 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-semibold text-emerald-300">
            <CheckCircle2 className="h-3.5 w-3.5" />
            Historical · Completed
          </span>
        </div>
      </div>

      {/* Competition, Venue, Date & Toss */}
      <div className="space-y-1.5">
        <div className="text-sm font-semibold text-sky-300">
          {detail.competition} · Season {detail.season}
          {detail.stage ? ` · ${detail.stage}` : ''}
          {detail.match_number ? ` · Match #${detail.match_number}` : ''}
        </div>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-slate-400">
          <span className="inline-flex items-center gap-1.5">
            <MapPin className="h-3.5 w-3.5 text-sky-400" />
            {detail.venue.canonical_venue_name}
            {detail.venue.city ? `, ${detail.venue.city}` : ''}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <Calendar className="h-3.5 w-3.5 text-sky-400" />
            {formatMatchDate(detail.match_date)}
            {detail.end_date !== detail.match_date ? ` → ${formatMatchDate(detail.end_date)}` : ''}
          </span>
          {detail.toss?.canonical_winner_name && (
            <span>
              Toss: <strong className="text-slate-200">{detail.toss.canonical_winner_name}</strong>{' '}
              elected to {detail.toss.decision}
            </span>
          )}
        </div>
      </div>

      {/* Team Scoreboard Cards */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3.5">
        {[
          { team: team1, innings: team1Innings },
          { team: team2, innings: team2Innings },
        ].map(({ team, innings }) => {
          if (!team) return null;
          const isWinner = team.is_match_winner;
          return (
            <div
              key={team.team_id}
              className={`rounded-2xl border p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                isWinner
                  ? 'border-sky-400/45 bg-gradient-to-r from-electric-600/20 via-navy-900 to-navy-950'
                  : 'border-sky-400/15 bg-navy-950/80'
              }`}
            >
              <div className="flex items-center gap-3 min-w-0">
                <TeamBadge teamName={team.canonical_team_name} size="lg" />
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <h1 className="text-base sm:text-lg font-bold text-white truncate">
                      {team.canonical_team_name}
                    </h1>
                    {isWinner && (
                      <span className="rounded-full border border-emerald-400/35 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300 shrink-0">
                        Winner
                      </span>
                    )}
                  </div>
                  <div className="text-xs text-slate-400">
                    {team.is_toss_winner ? `Won toss (${detail.toss.decision})` : 'Match participant'}
                  </div>
                </div>
              </div>

              <div className="text-left sm:text-right text-base sm:text-lg font-extrabold text-sky-100 tabular-nums-mono">
                {formatInningsScores(innings)}
              </div>
            </div>
          );
        })}
      </div>

      {/* Super Over Strip if present */}
      {superOverInnings.length > 0 && (
        <div className="rounded-xl border border-amber-400/25 bg-amber-950/20 px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-amber-200">
          <span className="font-semibold">Super Over Innings:</span>
          <div className="flex flex-wrap gap-4 tabular-nums-mono">
            {superOverInnings.map((so) => (
              <span key={so.innings_number}>
                {so.batting_team_name}:{' '}
                <strong>
                  {so.total_runs}/{so.total_wickets}
                </strong>{' '}
                ({so.overs} ov)
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Result + Player of Match */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-sky-400/10">
        <div className="text-sm font-semibold text-sky-200">{outcomeSummary}</div>

        {detail.player_of_match && (
          <div className="flex items-center gap-2.5 rounded-xl border border-sky-400/20 bg-navy-950/85 px-3 py-2">
            <PlayerAvatar
              playerId={detail.player_of_match.player_id}
              name={detail.player_of_match.canonical_name || detail.player_of_match.raw_name}
              size="sm"
            />
            <div>
              <div className="text-[10px] uppercase tracking-wider text-slate-400 flex items-center gap-1">
                <Award className="h-3 w-3 text-sky-400" />
                Player of the Match
              </div>
              <div className="text-xs font-semibold text-white">
                {detail.player_of_match.canonical_name || detail.player_of_match.raw_name}
              </div>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
