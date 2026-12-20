import { AlertTriangle, ArrowUpRight, Calendar, Clock, MapPin, Radio, ShieldCheck } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { LiveInningsScoreSummary, LiveMatchSummary, MatchCentreTab } from '../../types/api';
import {
  formatGenderLabel,
  formatLiveInningsCompact,
  formatMatchDate,
  formatTierLabel,
  formatUtcTimestamp,
} from '../../utils/formatters';
import { TeamBadge } from '../common/TeamBadge';

interface LiveMatchListCardProps {
  match: LiveMatchSummary;
  activeTab: MatchCentreTab;
  fetchedAtUtc?: string | null;
}

function teamMatchesName(team: LiveMatchSummary['team1'], battingName: string): boolean {
  const b = battingName.trim().toLowerCase();
  return (
    team.raw_team_name.trim().toLowerCase() === b ||
    team.canonical_team_name.trim().toLowerCase() === b
  );
}

function getTeamScores(
  inningsScores: LiveInningsScoreSummary[],
  team: LiveMatchSummary['team1'],
): LiveInningsScoreSummary[] {
  return inningsScores.filter((s) => teamMatchesName(team, s.batting_team_name));
}

export function LiveMatchListCard({ match, activeTab, fetchedAtUtc }: LiveMatchListCardProps) {
  const statusBadge = (() => {
    switch (match.status) {
      case 'live':
        return {
          label: 'LIVE',
          pulse: true,
          cls: 'border-emerald-400/50 bg-emerald-500/15 text-emerald-200 shadow-[0_0_12px_rgba(16,185,129,0.22)]',
        };
      case 'innings_break':
        return {
          label: 'INNINGS BREAK',
          pulse: false,
          cls: 'border-amber-400/45 bg-amber-500/15 text-amber-200',
        };
      case 'scheduled':
        return {
          label: 'UPCOMING',
          pulse: false,
          cls: 'border-sky-400/35 bg-sky-500/15 text-sky-200',
        };
      case 'abandoned':
        return {
          label: 'ABANDONED',
          pulse: false,
          cls: 'border-rose-400/35 bg-rose-500/10 text-rose-200',
        };
      case 'no_result':
        return {
          label: 'NO RESULT',
          pulse: false,
          cls: 'border-rose-400/35 bg-rose-500/10 text-rose-200',
        };
      default:
        return {
          label: 'COMPLETED',
          pulse: false,
          cls: 'border-emerald-400/30 bg-emerald-500/10 text-emerald-300',
        };
    }
  })();

  const formatLabel =
    match.canonical_format && match.canonical_format !== 'Unknown'
      ? match.canonical_format
      : match.raw_format || 'Cricket';

  const t1Scores = getTeamScores(match.innings_scores, match.team1);
  const t2Scores = getTeamScores(match.innings_scores, match.team2);

  const scheduleOrResultLine = (() => {
    if (match.result_text) return match.result_text;
    if (match.winner_team_name) return `${match.winner_team_name} won`;
    if (match.status_detail) return match.status_detail;
    const latestWithTarget = [...match.innings_scores].reverse().find((s) => s.target_runs != null);
    if (latestWithTarget) {
      return `Target ${latestWithTarget.target_runs} · ${latestWithTarget.batting_team_name} batting`;
    }
    if (match.status === 'scheduled') {
      return match.scheduled_start_utc
        ? `Scheduled · ${formatUtcTimestamp(match.scheduled_start_utc)}`
        : `Scheduled · ${formatMatchDate(match.match_date)}`;
    }
    if (match.status === 'live') return 'Live match in progress';
    return 'Final score recorded';
  })();

  const freshnessLabel = match.provider_updated_at_utc
    ? `Updated ${formatUtcTimestamp(match.provider_updated_at_utc)}`
    : fetchedAtUtc
      ? `Synced ${formatUtcTimestamp(fetchedAtUtc)}`
      : null;

  return (
    <Link
      to={`/match-centre/${encodeURIComponent(match.live_match_id)}?tab=${activeTab}`}
      className="group cric-card-glow p-4 sm:p-5 flex flex-col justify-between gap-3.5 transition-all duration-200"
    >
      {/* Top Badges */}
      <div className="flex items-start justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5 min-w-0">
          <span className="rounded-md border border-sky-400/35 bg-sky-500/15 px-2 py-0.5 text-[11px] font-semibold text-sky-200">
            {formatLabel}
            {match.balls_per_over === 5 ? ' · 5b' : ''}
          </span>
          {match.gender !== 'unknown' && (
            <span className="rounded-md border border-sky-400/15 bg-navy-950 px-2 py-0.5 text-[11px] text-slate-300">
              {formatGenderLabel(match.gender)}
            </span>
          )}
          {match.competition_tier &&
            formatTierLabel(match.competition_tier) !== formatLabel && (
              <span className="rounded-md border border-sky-400/15 bg-navy-950 px-2 py-0.5 text-[11px] text-slate-400">
                {formatTierLabel(match.competition_tier)}
              </span>
            )}
          {match.is_mock && (
            <span className="inline-flex items-center gap-1 rounded-md border border-amber-400/45 bg-amber-500/15 px-2 py-0.5 text-[10px] font-bold tracking-wide text-amber-200">
              <AlertTriangle className="h-3 w-3" />
              {match.mock_label || 'MOCK DATA'}
            </span>
          )}
        </div>

        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[10px] font-bold tracking-wide shrink-0 ${statusBadge.cls}`}
        >
          {statusBadge.pulse && (
            <Radio className="h-3 w-3 text-emerald-300 animate-pulse" aria-hidden="true" />
          )}
          {statusBadge.label}
        </span>
      </div>

      {/* Competition, Venue & Date/Time */}
      <div className="space-y-1">
        <div className="text-xs font-semibold text-sky-300 truncate">
          {match.competition}
          {match.season ? ` · ${match.season}` : ''}
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-slate-400">
          {match.venue_name && (
            <span className="inline-flex items-center gap-1 truncate max-w-[240px]">
              <MapPin className="h-3 w-3 text-sky-400/80 shrink-0" />
              <span className="truncate">
                {match.venue_name}
                {match.city && !match.venue_name.toLowerCase().includes(match.city.toLowerCase())
                  ? `, ${match.city}`
                  : ''}
              </span>
            </span>
          )}
          <span className="inline-flex items-center gap-1 shrink-0">
            <Calendar className="h-3 w-3 text-sky-400/80" />
            {match.status === 'scheduled' && match.scheduled_start_utc
              ? formatUtcTimestamp(match.scheduled_start_utc)
              : formatMatchDate(match.match_date)}
          </span>
        </div>
      </div>

      {/* Teams + Actual Scores */}
      <div className="space-y-2">
        {[
          { team: match.team1, scores: t1Scores },
          { team: match.team2, scores: t2Scores },
        ].map(({ team, scores }, idx) => {
          const isWinner =
            Boolean(match.winner_team_name) &&
            teamMatchesName(team, match.winner_team_name as string);
          const scoreString = scores.length
            ? scores.map((s) => formatLiveInningsCompact(s)).join(' & ')
            : null;
          return (
            <div
              key={`${team.raw_team_name}-${idx}`}
              className={`rounded-xl border px-3 py-2 flex items-center justify-between gap-2 ${
                isWinner
                  ? 'border-sky-400/35 bg-electric-600/15'
                  : 'border-sky-400/10 bg-navy-950/75'
              }`}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <TeamBadge teamName={team.canonical_team_name} size="sm" />
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <span className="text-xs sm:text-sm font-semibold text-white truncate">
                      {team.canonical_team_name}
                    </span>
                    {team.short_name && (
                      <span className="text-[10px] font-mono text-slate-400 shrink-0">
                        ({team.short_name})
                      </span>
                    )}
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                {isWinner && (
                  <ShieldCheck className="h-3.5 w-3.5 text-emerald-300" aria-label="Winner" />
                )}
                {scoreString ? (
                  <span className="text-xs sm:text-sm font-bold text-white tabular-nums-mono">
                    {scoreString}
                  </span>
                ) : (
                  <span className="text-[11px] font-mono text-slate-500">
                    {match.status === 'scheduled' ? 'Yet to play' : '—'}
                  </span>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Footer */}
      <div className="pt-2 border-t border-sky-400/10 flex items-center justify-between gap-2 text-[11px]">
        <div className="min-w-0">
          <div className="font-semibold text-sky-200 truncate">{scheduleOrResultLine}</div>
          <div className="flex items-center gap-2 text-slate-400 font-mono text-[10px]">
            <span>{match.provider === 'bigballs' ? 'Big Balls Feed' : 'Mock Provider'}</span>
            {freshnessLabel && (
              <span className="inline-flex items-center gap-1 text-slate-400">
                <Clock className="h-2.5 w-2.5 text-sky-400/75" />
                {freshnessLabel}
              </span>
            )}
          </div>
        </div>
        <span className="inline-flex items-center gap-1 text-xs font-medium text-sky-400 group-hover:text-sky-200 shrink-0">
          {match.status === 'scheduled' ? 'Preview' : 'Match Detail'}
          <ArrowUpRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
        </span>
      </div>
    </Link>
  );
}
