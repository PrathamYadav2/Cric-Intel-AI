import { ArrowUpRight, Calendar, MapPin, ShieldCheck } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { MatchSummary } from '../../types/api';
import {
  formatGenderLabel,
  formatMatchDate,
  formatTierLabel,
} from '../../utils/formatters';
import { TeamBadge } from '../common/TeamBadge';

interface MatchListCardProps {
  match: MatchSummary;
  scope: 'ipl' | 'universal';
}

export function MatchListCard({ match, scope }: MatchListCardProps) {
  const team1 = match.teams[0];
  const team2 = match.teams[1];

  const statusBadge = (() => {
    if (match.has_super_over) {
      return {
        label: 'Super Over',
        cls: 'border-amber-400/35 bg-amber-500/10 text-amber-200',
      };
    }
    if (match.outcome_result === 'draw') {
      return {
        label: 'Completed · Draw',
        cls: 'border-slate-400/30 bg-slate-500/10 text-slate-200',
      };
    }
    if (match.outcome_result === 'no result') {
      return {
        label: 'No Result',
        cls: 'border-rose-400/30 bg-rose-500/10 text-rose-200',
      };
    }
    if (match.outcome_result === 'tie') {
      return {
        label: 'Completed · Tie',
        cls: 'border-amber-400/30 bg-amber-500/10 text-amber-200',
      };
    }
    return {
      label: 'Completed',
      cls: 'border-emerald-400/30 bg-emerald-500/10 text-emerald-300',
    };
  })();

  const formatStructureNote = (() => {
    if (match.canonical_format === 'Hundred') {
      return `${match.innings_count} inn · 5-ball overs`;
    }
    if (match.format_group === 'Test_FC') {
      return `${match.innings_count} innings · Red-ball`;
    }
    if (match.overs_limit) {
      return `${match.innings_count} inn · ${match.overs_limit} ov limit`;
    }
    return `${match.innings_count} innings`;
  })();

  const resultLine = (() => {
    if (match.raw_winner) {
      return `${match.raw_winner} won${match.outcome_method ? ` (${match.outcome_method})` : ''}`;
    }
    if (match.outcome_result) {
      return `Outcome: ${match.outcome_result}`;
    }
    return 'Recorded fixture';
  })();

  return (
    <Link
      to={`/match-centre/${encodeURIComponent(match.match_id)}?scope=${scope}`}
      className="group cric-card-glow p-4 sm:p-5 flex flex-col justify-between gap-3.5 transition-all duration-200"
    >
      {/* Top Badges */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5 min-w-0">
          <span className="rounded-md border border-sky-400/35 bg-sky-500/15 px-2 py-0.5 text-[11px] font-semibold text-sky-200">
            {match.canonical_format || 'Match'}
          </span>
          <span className="rounded-md border border-sky-400/15 bg-navy-950 px-2 py-0.5 text-[11px] text-slate-300">
            {formatGenderLabel(match.gender)}
          </span>
          {match.competition_tier && (
            <span className="rounded-md border border-sky-400/15 bg-navy-950 px-2 py-0.5 text-[11px] text-slate-400">
              {formatTierLabel(match.competition_tier)}
            </span>
          )}
        </div>

        <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold shrink-0 ${statusBadge.cls}`}>
          {statusBadge.label}
        </span>
      </div>

      {/* Competition & Date */}
      <div className="space-y-1">
        <div className="text-xs font-semibold text-sky-300 truncate">
          {match.competition || 'Cricket Fixture'} · Season {match.season}
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-slate-400">
          <span className="inline-flex items-center gap-1 truncate max-w-[260px]">
            <MapPin className="h-3 w-3 text-sky-400/80 shrink-0" />
            <span className="truncate">
              {match.canonical_venue_name}
              {match.city &&
              !match.canonical_venue_name.toLowerCase().includes(match.city.toLowerCase())
                ? `, ${match.city}`
                : ''}
            </span>
          </span>
          <span className="inline-flex items-center gap-1 shrink-0">
            <Calendar className="h-3 w-3 text-sky-400/80" />
            {formatMatchDate(match.match_date)}
          </span>
        </div>
      </div>

      {/* Teams */}
      <div className="space-y-2">
        {[team1, team2].map((team) => {
          if (!team) return null;
          const isWinner = Boolean(match.winner_team_id && match.winner_team_id === team.team_id);
          return (
            <div
              key={team.team_id}
              className={`rounded-xl border px-3 py-2 flex items-center justify-between gap-2 ${
                isWinner
                  ? 'border-sky-400/35 bg-electric-600/15'
                  : 'border-sky-400/10 bg-navy-950/75'
              }`}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <TeamBadge teamName={team.canonical_team_name} size="sm" />
                <span className="text-xs sm:text-sm font-semibold text-white truncate">
                  {team.canonical_team_name}
                </span>
              </div>
              {isWinner && (
                <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-emerald-300 shrink-0">
                  <ShieldCheck className="h-3 w-3" />
                  Winner
                </span>
              )}
            </div>
          );
        })}
      </div>

      {/* Footer */}
      <div className="pt-2 border-t border-sky-400/10 flex items-center justify-between gap-2 text-[11px]">
        <div className="min-w-0">
          <div className="font-semibold text-sky-200 truncate">{resultLine}</div>
          <div className="text-slate-400 font-mono text-[10px]">{formatStructureNote}</div>
        </div>
        <span className="inline-flex items-center gap-1 text-xs font-medium text-sky-400 group-hover:text-sky-200 shrink-0">
          Scorecard
          <ArrowUpRight className="h-3.5 w-3.5 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 transition" />
        </span>
      </div>
    </Link>
  );
}
