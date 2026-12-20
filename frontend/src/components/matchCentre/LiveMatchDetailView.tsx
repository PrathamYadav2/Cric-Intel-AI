import { useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  Calendar,
  CheckCircle2,
  Clock,
  Info,
  MapPin,
  Radio,
  RefreshCw,
  Trophy,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import type {
  LiveMatchDetail,
  LiveScorecardData,
  LiveScorecardInnings,
  MatchCentreTab,
} from '../../types/api';
import {
  formatGenderLabel,
  formatLiveInningsCompact,
  formatMatchDate,
  formatTierLabel,
  formatUtcTimestamp,
} from '../../utils/formatters';
import { EmptyStateCard } from '../common/StateCards';
import { TeamBadge } from '../common/TeamBadge';

interface LiveMatchDetailViewProps {
  detail: LiveMatchDetail;
  scorecard: LiveScorecardData | null;
  returnTab: MatchCentreTab;
  refreshing: boolean;
  onRefresh: () => void;
}

export function LiveMatchDetailView({
  detail,
  scorecard,
  returnTab,
  refreshing,
  onRefresh,
}: LiveMatchDetailViewProps) {
  const inningsList = scorecard?.innings ?? [];
  const [selectedInningsNum, setSelectedInningsNum] = useState<number>(
    () => inningsList[0]?.innings_number ?? 1,
  );

  const activeInnings: LiveScorecardInnings | null =
    inningsList.find((inn) => inn.innings_number === selectedInningsNum) ?? inningsList[0] ?? null;

  const isStale = Boolean(detail.freshness.is_stale || scorecard?.freshness.is_stale);
  const staleWarning = detail.freshness.warning || scorecard?.freshness.warning;
  const latestFetchedAt =
    scorecard?.freshness.fetched_at_utc || detail.freshness.fetched_at_utc || detail.provider_updated_at_utc;

  const formatLabel =
    detail.canonical_format && detail.canonical_format !== 'Unknown'
      ? detail.canonical_format
      : detail.raw_format || 'Cricket';

  const statusPill = (() => {
    if (detail.status === 'live') {
      return {
        label: 'LIVE',
        cls: 'border-emerald-400/50 bg-emerald-500/15 text-emerald-200',
        pulse: true,
      };
    }
    if (detail.status === 'innings_break') {
      return {
        label: 'INNINGS BREAK',
        cls: 'border-amber-400/45 bg-amber-500/15 text-amber-200',
        pulse: false,
      };
    }
    if (detail.status === 'scheduled') {
      return {
        label: 'UPCOMING',
        cls: 'border-sky-400/35 bg-sky-500/15 text-sky-200',
        pulse: false,
      };
    }
    if (detail.status === 'abandoned' || detail.status === 'no_result') {
      return {
        label: detail.status === 'abandoned' ? 'ABANDONED' : 'NO RESULT',
        cls: 'border-rose-400/35 bg-rose-500/10 text-rose-200',
        pulse: false,
      };
    }
    return {
      label: 'COMPLETED',
      cls: 'border-emerald-400/35 bg-emerald-500/10 text-emerald-300',
      pulse: false,
    };
  })();

  const teamScoresFor = (team: LiveMatchDetail['team1']) =>
    detail.innings_scores.filter((s) => {
      const b = s.batting_team_name.trim().toLowerCase();
      return (
        b === team.raw_team_name.trim().toLowerCase() ||
        b === team.canonical_team_name.trim().toLowerCase()
      );
    });

  const crease = detail.crease_state;
  const hasIndividualCrease = Boolean(crease?.striker_name || crease?.bowler_name);
  const recentDeliveries = scorecard?.recent_deliveries ?? [];

  return (
    <div className="space-y-5">
      {/* Unmistakable Mock Data Alert when mock active */}
      {detail.is_mock && (
        <div
          role="alert"
          className="rounded-2xl border border-amber-400/45 bg-amber-500/10 px-4 py-3 flex items-start gap-3 text-xs text-amber-100"
        >
          <AlertTriangle className="h-4 w-4 text-amber-300 shrink-0 mt-0.5" />
          <div>
            <strong className="font-bold tracking-wide">MOCK DATA:</strong>{' '}
            {detail.mock_notice ||
              'Synthetic development fixture from MockFixtureProvider — not live cricket telemetry.'}
          </div>
        </div>
      )}

      {/* Stale Cache Warning Banner */}
      {isStale && (
        <div
          role="status"
          className="rounded-2xl border border-amber-400/35 bg-amber-500/10 px-4 py-3 flex items-start gap-3 text-xs text-amber-100"
        >
          <AlertTriangle className="h-4 w-4 text-amber-300 shrink-0 mt-0.5" />
          <div>
            <strong className="font-semibold">Serving Stale Cached Snapshot:</strong>{' '}
            {staleWarning || 'Upstream provider could not be refreshed; showing last verified cache.'}
          </div>
        </div>
      )}

      {/* Match Header */}
      <section aria-label="Live Match Header" className="cric-card-glow p-5 sm:p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link
            to={`/match-centre?tab=${returnTab}`}
            className="inline-flex items-center gap-1.5 rounded-xl border border-sky-400/25 bg-navy-950 px-3 py-1.5 text-xs font-medium text-sky-300 hover:border-sky-400/50 transition"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Match Centre
          </Link>

          <div className="flex flex-wrap items-center gap-2">
            <span className="cric-pill border-sky-400/35 bg-sky-500/15 text-sky-200">
              <Trophy className="h-3.5 w-3.5 text-sky-400" />
              {formatLabel}
              {detail.balls_per_over === 5 ? ' · 5-ball overs' : ''}
            </span>
            {detail.gender !== 'unknown' && (
              <span className="cric-pill">{formatGenderLabel(detail.gender)}</span>
            )}
            {detail.competition_tier &&
              formatTierLabel(detail.competition_tier) !== formatLabel && (
                <span className="cric-pill">{formatTierLabel(detail.competition_tier)}</span>
              )}
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-bold ${statusPill.cls}`}
            >
              {statusPill.pulse ? (
                <Radio className="h-3.5 w-3.5 text-emerald-300 animate-pulse" />
              ) : (
                <CheckCircle2 className="h-3.5 w-3.5" />
              )}
              {statusPill.label}
            </span>
            <button
              type="button"
              onClick={onRefresh}
              disabled={refreshing}
              className="inline-flex items-center gap-1.5 rounded-xl border border-sky-400/30 bg-sky-500/10 px-3 py-1 text-xs font-semibold text-sky-200 hover:bg-sky-500/20 disabled:opacity-50 transition"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? 'animate-spin' : ''}`} />
              Refresh
            </button>
          </div>
        </div>

        {/* Competition, Venue, Date & Toss */}
        <div className="space-y-1.5">
          <div className="text-sm font-semibold text-sky-300">
            {detail.competition}
            {detail.season ? ` · ${detail.season}` : ''}
          </div>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-slate-400">
            {detail.venue_name && (
              <span className="inline-flex items-center gap-1.5">
                <MapPin className="h-3.5 w-3.5 text-sky-400" />
                {detail.venue_name}
                {detail.city && !detail.venue_name.toLowerCase().includes(detail.city.toLowerCase())
                  ? `, ${detail.city}`
                  : ''}
              </span>
            )}
            <span className="inline-flex items-center gap-1.5">
              <Calendar className="h-3.5 w-3.5 text-sky-400" />
              {detail.scheduled_start_utc
                ? formatUtcTimestamp(detail.scheduled_start_utc)
                : formatMatchDate(detail.match_date)}
            </span>
            {detail.toss_winner_name && (
              <span>
                Toss: <strong className="text-slate-200">{detail.toss_winner_name}</strong>
                {detail.toss_decision ? ` elected to ${detail.toss_decision}` : ''}
              </span>
            )}
            <span className="inline-flex items-center gap-1.5 text-slate-300">
              <Clock className="h-3.5 w-3.5 text-sky-400" />
              Synced {formatUtcTimestamp(latestFetchedAt)} ·{' '}
              {detail.provider === 'bigballs' ? 'Big Balls Free Tier' : 'Mock Provider'}
            </span>
          </div>
        </div>

        {/* Team Cards */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3.5">
          {[detail.team1, detail.team2].map((team, idx) => {
            const teamInns = teamScoresFor(team);
            const isWinner =
              Boolean(detail.winner_team_name) &&
              (detail.winner_team_name?.toLowerCase() === team.raw_team_name.toLowerCase() ||
                detail.winner_team_name?.toLowerCase() === team.canonical_team_name.toLowerCase());

            return (
              <div
                key={`${team.raw_team_name}-${idx}`}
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
                      {team.short_name && (
                        <span className="text-xs font-mono text-slate-400 shrink-0">
                          {team.short_name}
                        </span>
                      )}
                      {isWinner && (
                        <span className="rounded-full border border-emerald-400/35 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300 shrink-0">
                          Winner
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-400">
                      {team.mapping_source === 'unmapped'
                        ? 'Provider team identity'
                        : `Mapped: ${team.mapping_source}`}
                    </div>
                  </div>
                </div>

                <div className="text-left sm:text-right font-mono text-sm sm:text-base font-bold text-sky-200 tabular-nums-mono">
                  {teamInns.length > 0
                    ? teamInns.map((s) => formatLiveInningsCompact(s)).join(' & ')
                    : detail.status === 'scheduled'
                      ? 'Yet to bat'
                      : detail.innings_scores.some((s) => s.innings_number > 1 || s.target_runs != null)
                        ? `Target ${detail.innings_scores.find((s) => s.target_runs != null)?.target_runs ?? ''} set`
                        : 'Awaiting score'}
                </div>
              </div>
            );
          })}
        </div>

        {/* Status / Result + Live Run-Rate Telemetry */}
        <div className="rounded-xl border border-sky-400/20 bg-navy-950/90 px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="text-xs sm:text-sm font-semibold text-white">
            {detail.result_text ||
              detail.status_detail ||
              (detail.status === 'scheduled'
                ? 'Scheduled fixture — scorecard and live state update once play starts.'
                : 'Innings summary synced from provider')}
          </div>

          {crease && (
            <div className="flex flex-wrap items-center gap-3 text-xs font-mono text-sky-200">
              {crease.current_run_rate !== null && crease.current_run_rate !== undefined && (
                <span>CRR {crease.current_run_rate.toFixed(2)}</span>
              )}
              {crease.required_run_rate !== null && crease.required_run_rate !== undefined && (
                <span className="text-amber-300">RRR {crease.required_run_rate.toFixed(2)}</span>
              )}
              {crease.runs_needed !== null && crease.runs_needed !== undefined && (
                <span className="text-emerald-300">
                  Need {crease.runs_needed}
                  {crease.balls_remaining != null ? ` off ${crease.balls_remaining}b` : ''}
                </span>
              )}
            </div>
          )}
        </div>

        {crease && hasIndividualCrease ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            <div className="cric-panel p-3.5 space-y-1">
              <div className="text-[10px] uppercase tracking-wider text-slate-400">Batters at Crease</div>
              {crease.striker_name && (
                <div className="text-white font-semibold">
                  {crease.striker_name}* — {crease.striker_runs ?? '—'} ({crease.striker_balls ?? '—'})
                </div>
              )}
              {crease.non_striker_name && (
                <div className="text-slate-300">
                  {crease.non_striker_name} — {crease.non_striker_runs ?? '—'} (
                  {crease.non_striker_balls ?? '—'})
                </div>
              )}
            </div>
            {crease.bowler_name && (
              <div className="cric-panel p-3.5 space-y-1">
                <div className="text-[10px] uppercase tracking-wider text-slate-400">Current Bowler</div>
                <div className="text-white font-semibold">
                  {crease.bowler_name} — {crease.bowler_wickets ?? 0}/{crease.bowler_runs_conceded ?? 0}{' '}
                  ({crease.bowler_overs ?? '—'} ov)
                </div>
              </div>
            )}
          </div>
        ) : (
          detail.status === 'live' && (
            <div className="rounded-xl border border-sky-400/15 bg-navy-950/60 px-3.5 py-2.5 text-[11px] text-slate-400 flex items-center gap-2">
              <Info className="h-3.5 w-3.5 text-sky-400 shrink-0" />
              Individual striker/bowler crease lines are unavailable on the Free-tier live feed
              (5-minute innings state updates only).
            </div>
          )
        )}
      </section>

      {/* Innings Scorecard Section */}
      {!scorecard || !scorecard.available || !activeInnings ? (
        <EmptyStateCard
          title={
            detail.status === 'scheduled'
              ? 'Scheduled Fixture — Scorecard Pending'
              : 'Detailed Scorecard Unavailable'
          }
          message={
            scorecard?.unavailable_reason ||
            'Detailed innings batting and bowling tables were not published by the provider for this fixture.'
          }
        />
      ) : (
        <div className="space-y-4">
          {/* Multi-innings switcher */}
          <div className="cric-card p-3 sm:px-5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-1.5" role="tablist" aria-label="Innings navigation">
              {inningsList.map((inn) => {
                const active = activeInnings.innings_number === inn.innings_number;
                return (
                  <button
                    key={inn.innings_number}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    onClick={() => setSelectedInningsNum(inn.innings_number)}
                    className={`rounded-xl px-3 py-1.5 text-xs font-semibold border transition ${
                      active
                        ? 'border-sky-400/50 bg-electric-600/30 text-sky-100'
                        : 'border-sky-400/15 bg-navy-950 text-slate-400 hover:text-white'
                    }`}
                  >
                    {inn.is_super_over ? 'Super Over' : `Inn ${inn.innings_number}`} ·{' '}
                    {inn.batting_team_name} ({inn.total_runs}/{inn.total_wickets})
                  </button>
                );
              })}
            </div>
            <span className="text-[11px] font-mono text-sky-300">
              {scorecard.over_notation_note}
            </span>
          </div>

          {/* Batting & Bowling Tables */}
          <div className="cric-card p-4 sm:p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-sky-400/15">
              <div>
                <h2 className="text-sm font-semibold text-white">
                  {activeInnings.batting_team_name} Batting Scorecard
                </h2>
                <p className="text-xs text-slate-400">
                  vs {activeInnings.bowling_team_name}
                  {activeInnings.target_runs ? ` · Target ${activeInnings.target_runs}` : ''}
                </p>
              </div>
              <div className="text-right font-mono text-base font-bold text-white tabular-nums-mono">
                {activeInnings.total_runs}/{activeInnings.total_wickets} ({activeInnings.overs} ov)
              </div>
            </div>

            {activeInnings.batting.length === 0 ? (
              <EmptyStateCard
                title="No batting entries supplied"
                message="Provider returned no batting rows for this innings."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-sky-400/15 text-[11px] uppercase tracking-wider text-slate-400">
                      <th className="py-2 pr-4">Batter</th>
                      <th className="py-2 px-3">Dismissal</th>
                      <th className="py-2 px-3 text-right">R</th>
                      <th className="py-2 px-3 text-right">B</th>
                      <th className="py-2 px-3 text-right">4s</th>
                      <th className="py-2 px-3 text-right">6s</th>
                      <th className="py-2 pl-3 text-right">SR</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-sky-400/10 text-xs">
                    {activeInnings.batting.map((b, idx) => {
                      const isNotOut = b.dismissal_status === 'not out';
                      return (
                        <tr key={`${b.external_player_id ?? b.name}-${idx}`} className="hover:bg-navy-850/50">
                          <td className="py-2.5 pr-4 font-semibold text-slate-100 whitespace-nowrap">
                            {b.name}
                            {isNotOut ? '*' : ''}
                          </td>
                          <td
                            className={`py-2.5 px-3 ${
                              isNotOut ? 'text-emerald-300 font-medium' : 'text-slate-400'
                            }`}
                          >
                            {b.dismissal_text}
                          </td>
                          <td className="py-2.5 px-3 text-right font-bold text-white tabular-nums-mono">
                            {b.runs}
                          </td>
                          <td className="py-2.5 px-3 text-right text-slate-300 tabular-nums-mono">
                            {b.balls_faced}
                          </td>
                          <td className="py-2.5 px-3 text-right text-slate-300 tabular-nums-mono">
                            {b.fours}
                          </td>
                          <td className="py-2.5 px-3 text-right text-slate-300 tabular-nums-mono">
                            {b.sixes}
                          </td>
                          <td className="py-2.5 pl-3 text-right font-mono text-sky-300 tabular-nums-mono">
                            {b.strike_rate !== null && b.strike_rate !== undefined
                              ? b.strike_rate.toFixed(1)
                              : '—'}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {/* Extras (only if supplied) */}
            {activeInnings.extras ? (
              <div className="pt-3 border-t border-sky-400/10 text-xs text-slate-300">
                <strong className="text-white">Extras: {activeInnings.extras.total}</strong>{' '}
                <span className="text-slate-400 font-mono">
                  (wd {activeInnings.extras.wides}, nb {activeInnings.extras.noballs}, b{' '}
                  {activeInnings.extras.byes}, lb {activeInnings.extras.legbyes})
                </span>
              </div>
            ) : (
              <div className="pt-3 border-t border-sky-400/10 text-[11px] text-slate-500">
                Extras breakdown and fall of wickets were not supplied in this provider scorecard.
              </div>
            )}
          </div>

          {/* Fall of Wickets (only if supplied) */}
          {activeInnings.fall_of_wickets && activeInnings.fall_of_wickets.length > 0 && (
            <div className="cric-card p-4 sm:p-5 space-y-2.5">
              <h3 className="text-sm font-semibold text-white">Fall of Wickets</h3>
              <div className="flex flex-wrap gap-2">
                {activeInnings.fall_of_wickets.map((w) => (
                  <div
                    key={`${w.wicket_number}-${w.over_ball}`}
                    className="rounded-xl border border-sky-400/15 bg-navy-950/85 px-3 py-1.5 text-xs"
                  >
                    <span className="font-bold text-sky-300 tabular-nums-mono">
                      {w.wicket_number}-{w.score_at_fall}
                    </span>{' '}
                    <span className="text-slate-200">{w.player_out_name}</span>{' '}
                    <span className="text-slate-400 font-mono text-[11px]">({w.over_ball} ov)</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Bowling Table */}
          <div className="cric-card p-4 sm:p-5 space-y-3">
            <h3 className="text-sm font-semibold text-white">Bowling Scorecard</h3>
            {activeInnings.bowling.length === 0 ? (
              <EmptyStateCard
                title="No bowling entries supplied"
                message="Provider returned no bowling rows for this innings."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-sky-400/15 text-[11px] uppercase tracking-wider text-slate-400">
                      <th className="py-2 pr-4">Bowler</th>
                      <th className="py-2 px-3 text-right">O</th>
                      <th className="py-2 px-3 text-right">M</th>
                      <th className="py-2 px-3 text-right">R</th>
                      <th className="py-2 px-3 text-right">W</th>
                      <th className="py-2 px-3 text-right">Econ</th>
                      <th className="py-2 px-3 text-right">WD</th>
                      <th className="py-2 pl-3 text-right">NB</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-sky-400/10 text-xs">
                    {activeInnings.bowling.map((bw, idx) => (
                      <tr key={`${bw.external_player_id ?? bw.name}-${idx}`} className="hover:bg-navy-850/50">
                        <td className="py-2.5 pr-4 font-semibold text-slate-100 whitespace-nowrap">
                          {bw.name}
                        </td>
                        <td className="py-2.5 px-3 text-right font-mono text-slate-200 tabular-nums-mono">
                          {bw.overs}
                        </td>
                        <td className="py-2.5 px-3 text-right text-slate-300 tabular-nums-mono">
                          {bw.maidens}
                        </td>
                        <td className="py-2.5 px-3 text-right text-slate-200 tabular-nums-mono">
                          {bw.runs_conceded}
                        </td>
                        <td className="py-2.5 px-3 text-right font-bold text-sky-300 tabular-nums-mono">
                          {bw.wickets}
                        </td>
                        <td className="py-2.5 px-3 text-right font-mono text-sky-300 tabular-nums-mono">
                          {bw.economy !== null && bw.economy !== undefined
                            ? bw.economy.toFixed(2)
                            : '—'}
                        </td>
                        <td className="py-2.5 px-3 text-right text-slate-400 tabular-nums-mono">
                          {bw.wides}
                        </td>
                        <td className="py-2.5 pl-3 text-right text-slate-400 tabular-nums-mono">
                          {bw.noballs}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Transparent Ball-by-Ball Notice */}
          {recentDeliveries.length > 0 ? (
            <div className="cric-card p-4 sm:p-5 space-y-2.5">
              <h3 className="text-sm font-semibold text-white">Recent Deliveries</h3>
              <div className="space-y-1.5 text-xs">
                {recentDeliveries.map((d, idx) => (
                  <div
                    key={idx}
                    className="rounded-lg border border-sky-400/15 bg-navy-950/75 px-3 py-2 flex items-center justify-between gap-3"
                  >
                    <span className="font-mono text-sky-300 shrink-0">
                      Ov {String(d.over_ball ?? '—')}
                    </span>
                    <span className="text-slate-200 truncate">
                      {String(d.bowler_name ?? '')} to {String(d.batter_name ?? '')}{' '}
                      {d.summary_text ? `· ${String(d.summary_text)}` : ''}
                    </span>
                    <span className="font-bold text-white font-mono shrink-0">
                      {String(d.runs_total ?? 0)}r
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="rounded-2xl border border-sky-400/20 bg-navy-900/75 p-4 flex items-start gap-3 text-xs">
              <Info className="h-4 w-4 text-sky-400 shrink-0 mt-0.5" />
              <div className="text-slate-300 leading-relaxed">
                <strong className="text-sky-200">Ball-by-Ball Delivery Commentary Unavailable:</strong>{' '}
                The Big Balls Free tier does not include the Pro{' '}
                <code className="text-sky-300">/deliveries</code> stream, so ball-by-ball commentary
                is intentionally omitted rather than fabricated.
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
