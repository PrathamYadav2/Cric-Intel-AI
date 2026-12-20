import { Link } from 'react-router-dom';
import { Globe2, Layers, MapPin, Shield, Trophy, Users } from 'lucide-react';
import type {
  FormatCoverageItem,
  PlayerSummary,
  TeamRecordItem,
  VenueStatsItem,
} from '../../types/api';
import { formatCompactNumber, formatPct, formatScore } from '../../utils/formatters';
import { PlayerAvatar } from '../common/PlayerAvatar';
import { CardSkeleton, EmptyStateCard } from '../common/StateCards';
import { TeamBadge } from '../common/TeamBadge';

interface KeyCricketOverviewProps {
  formats: FormatCoverageItem[];
  totalCompetitionsCount: number | null;
  totalPlayersCount: number | null;
  teams: TeamRecordItem[];
  venues: VenueStatsItem[];
  players: PlayerSummary[];
  loading: boolean;
}

export function KeyCricketOverview({
  formats,
  totalCompetitionsCount,
  totalPlayersCount,
  teams,
  venues,
  players,
  loading,
}: KeyCricketOverviewProps) {
  const totalMatches = formats.reduce((sum, f) => sum + f.matches_count, 0);

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <CardSkeleton rows={2} heightClass="h-24" />
          <CardSkeleton rows={2} heightClass="h-24" />
          <CardSkeleton rows={2} heightClass="h-24" />
          <CardSkeleton rows={2} heightClass="h-24" />
        </div>
        <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
          <CardSkeleton rows={4} heightClass="min-h-[260px]" />
          <CardSkeleton rows={4} heightClass="min-h-[260px]" />
          <CardSkeleton rows={4} heightClass="min-h-[260px]" />
        </div>
      </div>
    );
  }

  const statCards = [
    {
      label: 'Indexed Matches',
      value: formatCompactNumber(totalMatches),
      sub: 'Validated Parquet records',
      icon: Trophy,
    },
    {
      label: 'Competitions',
      value: formatCompactNumber(totalCompetitionsCount),
      sub: 'International, franchise & domestic',
      icon: Globe2,
    },
    {
      label: 'Players',
      value: formatCompactNumber(totalPlayersCount),
      sub: 'Canonical Cricket DNA profiles',
      icon: Users,
    },
    {
      label: 'Supported Formats',
      value: String(formats.length),
      sub: formats.map((f) => f.canonical_format).slice(0, 4).join(' · ') || 'All formats',
      icon: Layers,
    },
  ];

  return (
    <section aria-label="Key Cricket Overview" className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-white">Key Cricket Overview</h2>
          <p className="text-xs text-slate-400">
            Universal dataset footprint, team win/draw leaders, venue scoring & player directory
          </p>
        </div>
      </div>

      {/* 4 Compact KPI Stat Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        {statCards.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <div
              key={kpi.label}
              className="relative overflow-hidden cric-card-glow px-4 py-3.5 flex items-center justify-between gap-3"
            >
              <div
                aria-hidden="true"
                className="absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r from-transparent via-sky-400/50 to-transparent"
              />
              <div className="min-w-0">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  {kpi.label}
                </div>
                <div className="mt-1 text-2xl font-extrabold text-white tabular-nums-mono tracking-tight">
                  {kpi.value}
                </div>
                <div className="mt-0.5 text-[11px] text-sky-300/85 truncate">{kpi.sub}</div>
              </div>
              <div className="h-10 w-10 rounded-xl border border-sky-400/30 bg-gradient-to-br from-electric-600/25 to-navy-900 flex items-center justify-center text-sky-300 shrink-0">
                <Icon className="h-4.5 w-4.5" />
              </div>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
        {/* Teams Panel */}
        <div className="cric-card p-5 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <Shield className="h-4 w-4 text-sky-400" />
              Team Intelligence
            </h3>
            <Link
              to="/team-intelligence"
              className="text-xs font-medium text-sky-400 hover:text-sky-300"
            >
              All teams →
            </Link>
          </div>

          {teams.length === 0 ? (
            <EmptyStateCard
              title="No team records"
              message="No team records matched the current format or season filter."
            />
          ) : (
            <ul className="space-y-2">
              {teams.slice(0, 5).map((t) => (
                <li
                  key={`${t.team_id}-${t.season ?? 'all'}`}
                  className="cric-panel px-3 py-2 flex items-center justify-between gap-2.5 hover:border-sky-400/30 transition"
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <TeamBadge teamName={t.canonical_team_name} size="sm" />
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-slate-100 truncate">
                        {t.canonical_team_name}
                      </div>
                      <div className="text-[11px] text-slate-400 tabular-nums-mono">
                        {formatCompactNumber(t.matches_played)} matches · {t.wins}W / {t.losses}L
                        {t.draws > 0 ? ` / ${t.draws}D` : ''}
                      </div>
                    </div>
                  </div>
                  <div className="text-right shrink-0">
                    <div className="text-xs font-bold text-sky-300 tabular-nums-mono">
                      {formatPct(t.normal_win_pct)}
                    </div>
                    <div className="text-[10px] text-slate-500">Win %</div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Venues Panel */}
        <div className="cric-card p-5 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <MapPin className="h-4 w-4 text-sky-400" />
              Venue Benchmarks
            </h3>
            <span className="text-[11px] text-slate-400">Normal matches</span>
          </div>

          {venues.length === 0 ? (
            <EmptyStateCard
              title="No venue records"
              message="No completed venue statistics matched the current filter."
            />
          ) : (
            <ul className="space-y-2">
              {venues.slice(0, 5).map((v) => (
                <li
                  key={v.venue_id}
                  className="cric-panel px-3 py-2.5 flex items-center justify-between gap-2 hover:border-sky-400/30 transition"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-slate-100 truncate">
                      {v.canonical_venue_name}
                    </div>
                    <div className="text-[11px] text-slate-400 tabular-nums-mono">
                      {formatCompactNumber(v.total_matches)} matches · Chase win{' '}
                      {formatPct(v.chase_win_pct, 0)}
                    </div>
                  </div>
                  <div className="text-right shrink-0">
                    <div className="text-xs font-bold text-sky-300 tabular-nums-mono">
                      {formatScore(v.avg_1st_innings_score, 0)}
                    </div>
                    <div className="text-[10px] text-slate-500">Avg 1st</div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Player Profiles Panel */}
        <div className="cric-card p-5 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <Users className="h-4 w-4 text-sky-400" />
              Player Directory
            </h3>
            <Link
              to="/player-intelligence"
              className="text-xs font-medium text-sky-400 hover:text-sky-300"
            >
              Cricket DNA →
            </Link>
          </div>

          {players.length === 0 ? (
            <EmptyStateCard
              title="No players loaded"
              message="No player identities matched the active gender filter."
            />
          ) : (
            <ul className="space-y-2">
              {players.slice(0, 5).map((p) => (
                <li key={p.player_id}>
                  <Link
                    to={`/player-intelligence?player=${encodeURIComponent(p.player_id)}`}
                    className="cric-panel px-3 py-2 flex items-center justify-between gap-2.5 hover:border-sky-400/35 transition"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <PlayerAvatar playerId={p.player_id} name={p.name} size="sm" />
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-slate-100 truncate">
                          {p.name}
                        </div>
                        <div className="text-[11px] text-slate-400 truncate">
                          {p.is_ipl_player ? 'IPL' : 'Global'}
                          {p.has_international_matches ? ' · International' : ''}
                          {p.has_female_matches && !p.has_male_matches ? " · Women's" : ''}
                        </div>
                      </div>
                    </div>
                    <span className="text-[10px] font-mono text-sky-400 shrink-0">DNA →</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
  );
}
