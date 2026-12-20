import { useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertTriangle,
  Calendar,
  ExternalLink,
  GitCompare,
  HelpCircle,
  Info,
  MapPin,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import type {
  ConfidenceBreakdown,
  DuelIntelligenceResponse,
  MatchupHistoryRow,
  MatchupRuleAssessment,
} from '../../types/api';
import { formatCompactNumber, formatMatchDate } from '../../utils/formatters';
import { PlayerAvatar } from '../common/PlayerAvatar';
import { EmptyStateCard } from '../common/StateCards';
import { formatPhaseLabel } from '../dna/DnaShared';
import {
  ExploitStatusBadge,
  UnsupportedNoticesPanel,
} from '../exploitation/ExploitationShared';

export function MatchupConfidenceBadge({
  score,
  breakdown,
}: {
  score: number;
  breakdown: ConfidenceBreakdown;
}) {
  const tooltip = `Confidence ${score.toFixed(1)}/100 · Sample (50%): ${breakdown.sample_sufficiency_component.toFixed(0)} · Effect (30%): ${breakdown.effect_magnitude_component.toFixed(0)} · Recency (20%): ${breakdown.temporal_recency_component.toFixed(0)} (${breakdown.observed_sample} / gate ${breakdown.minimum_gate})`;
  return (
    <span
      title={tooltip}
      className="inline-flex items-center gap-1 rounded-full border border-sky-400/25 bg-navy-950 px-2.5 py-0.5 text-[11px] font-semibold text-sky-100 tabular-nums cursor-help"
    >
      <span>{score.toFixed(0)}/100</span>
      <HelpCircle className="h-3 w-3 text-slate-400" />
    </span>
  );
}

function TacticalEdgeBadge({ edge }: { edge: DuelIntelligenceResponse['verdict']['tactical_edge'] }) {
  if (edge === 'bowler_advantage') {
    return (
      <span className="inline-flex items-center rounded-full border border-rose-400/35 bg-rose-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-rose-200">
        Bowler Edge
      </span>
    );
  }
  if (edge === 'batter_advantage') {
    return (
      <span className="inline-flex items-center rounded-full border border-emerald-400/35 bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-200">
        Batter Edge
      </span>
    );
  }
  if (edge === 'balanced') {
    return (
      <span className="inline-flex items-center rounded-full border border-sky-400/35 bg-sky-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-sky-200">
        Balanced Duel
      </span>
    );
  }
  return (
    <span className="inline-flex items-center rounded-full border border-amber-400/35 bg-amber-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-amber-200">
      Insufficient Direct Sample
    </span>
  );
}

function AssessmentRowCard({ item }: { item: MatchupRuleAssessment }) {
  const isSuppressed = item.status === 'suppressed' || item.status === 'insufficient_data';
  return (
    <div
      className={`rounded-xl border p-3.5 space-y-2 ${
        isSuppressed
          ? 'border-amber-400/25 bg-amber-950/15'
          : 'border-sky-400/20 bg-navy-900/75'
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="space-y-0.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="rounded bg-navy-950 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-sky-300">
              {item.category.replace('_', ' ')}
            </span>
            <h4 className="text-xs font-semibold text-slate-100">{item.title}</h4>
          </div>
          <p className="text-xs text-slate-300 leading-relaxed">{item.tactical_suggestion}</p>
        </div>
        <MatchupConfidenceBadge
          score={item.confidence_score}
          breakdown={item.confidence_breakdown}
        />
      </div>
      <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
        <span>
          Observed: <strong className="text-slate-100">{item.observed_value ?? '—'}</strong>{' '}
          {item.observed_unit}
        </span>
        <span>
          Baseline ({item.baseline_name}):{' '}
          <strong className="text-slate-200">{item.baseline_value ?? '—'}</strong>
        </span>
        <span>
          Sample: <strong className="text-slate-200">{item.sample_size}</strong>{' '}
          {item.denominator_label}
        </span>
      </div>
      <p className="text-[11px] text-slate-400">{item.rationale}</p>
    </div>
  );
}

export function MatchHistoryTimeline({
  history,
  batterName,
  bowlerName,
}: {
  history: MatchupHistoryRow[];
  batterName: string;
  bowlerName: string;
}) {
  return (
    <section
      id="match-history-timeline"
      aria-label="Match History Timeline"
      className="cric-card p-5 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
            <Calendar className="h-4 w-4 text-electric-400" />
            Match History Timeline
          </h3>
          <p className="text-xs text-slate-400 mt-0.5">
            Chronological encounters between {batterName} and {bowlerName} matching active cohort
            filters.
          </p>
        </div>
        <span className="rounded-full border border-sky-400/20 bg-navy-950 px-2.5 py-0.5 text-[11px] text-sky-200">
          {history.length} {history.length === 1 ? 'encounter' : 'encounters'}
        </span>
      </div>

      {history.length === 0 ? (
        <EmptyStateCard
          title="No recorded encounters in history"
          message="No individual match encounters matched the selected player pair and cohort filters."
        />
      ) : (
        <div className="space-y-2.5">
          {history.map((row) => (
            <div
              key={`${row.match_id}-${row.innings_number}`}
              className="rounded-xl border border-sky-400/15 bg-navy-950/75 p-3.5 flex flex-col md:flex-row md:items-center justify-between gap-3 hover:border-sky-400/35 transition"
            >
              <div className="space-y-1 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-semibold text-sky-200">
                    {formatMatchDate(row.match_date)}
                  </span>
                  {row.canonical_format && (
                    <span className="rounded bg-electric-500/15 border border-electric-400/25 px-1.5 py-0.5 text-[10px] font-semibold text-sky-200">
                      {row.canonical_format}
                    </span>
                  )}
                  <span className="text-[11px] text-slate-300 truncate">
                    {row.competition || 'Competition unavailable'}
                  </span>
                  <span className="text-[10px] font-mono text-slate-400">
                    Innings {row.innings_number}
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                  {row.venue_name && (
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="h-3 w-3 text-slate-500" />
                      {row.venue_name}
                    </span>
                  )}
                  {row.phases_faced.length > 0 && (
                    <span>
                      · Phases: {row.phases_faced.map((p) => formatPhaseLabel(p)).join(', ')}
                    </span>
                  )}
                  {row.dismissal_kinds.length > 0 && (
                    <span className="rounded border border-rose-400/30 bg-rose-500/15 px-1.5 py-0.5 text-[10px] text-rose-200 capitalize">
                      Out: {row.dismissal_kinds.join(', ')}
                    </span>
                  )}
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-3 shrink-0">
                <div className="text-right">
                  <div className="text-sm font-bold text-slate-100 tabular-nums">
                    {row.batter_runs} ({row.balls_faced}b)
                  </div>
                  <div className="text-[11px] text-slate-400 tabular-nums">
                    {row.overs} ov · {row.bowler_wickets} wkt
                    {row.strike_rate !== null && row.strike_rate !== undefined
                      ? ` · SR ${row.strike_rate.toFixed(1)}`
                      : ''}
                  </div>
                </div>
                <Link
                  to={`/match-centre/${encodeURIComponent(row.match_id)}`}
                  className="inline-flex items-center gap-1 rounded-lg border border-sky-400/25 bg-navy-900 px-2.5 py-1.5 text-[11px] font-medium text-sky-200 hover:border-electric-400 hover:text-white transition"
                >
                  Scorecard
                  <ExternalLink className="h-3 w-3" />
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

export function DirectDuelSection({
  duel,
  onOpenAlternatives,
}: {
  duel: DuelIntelligenceResponse;
  onOpenAlternatives: (role: 'find_bowlers_for_batter' | 'find_batters_vs_bowler') => void;
}) {
  const [showSuppressed, setShowSuppressed] = useState(false);

  const s = duel.summary;
  const v = duel.verdict;
  const eb = duel.shrinkage_estimate;

  const phaseChartData = duel.phase_splits.map((ph) => ({
    phaseLabel: formatPhaseLabel(ph.phase),
    strikeRate: ph.strike_rate ?? 0,
    economyRate: ph.economy_rate ?? 0,
    balls: ph.balls_faced,
    wickets: ph.bowler_wickets,
  }));

  return (
    <div className="space-y-5">
      {/* Banner & Verdict */}
      <div className="cric-card p-5 border-sky-400/25 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3 min-w-0">
            <div className="flex items-center gap-2.5">
              <PlayerAvatar name={duel.batter_name} size="md" />
              <div>
                <div className="text-[10px] uppercase tracking-wider text-sky-400 font-semibold">
                  Batter
                </div>
                <Link
                  to={`/player-intelligence/${encodeURIComponent(duel.batter_id)}`}
                  className="text-base font-bold text-slate-50 hover:text-sky-300 transition"
                >
                  {duel.batter_name}
                </Link>
              </div>
            </div>

            <span className="rounded-full border border-sky-400/25 bg-navy-950 px-2.5 py-1 text-[11px] font-bold text-slate-300">
              vs
            </span>

            <div className="flex items-center gap-2.5">
              <PlayerAvatar name={duel.bowler_name} size="md" />
              <div>
                <div className="text-[10px] uppercase tracking-wider text-rose-300 font-semibold">
                  Bowler
                </div>
                <Link
                  to={`/player-intelligence/${encodeURIComponent(duel.bowler_id)}`}
                  className="text-base font-bold text-slate-50 hover:text-sky-300 transition"
                >
                  {duel.bowler_name}
                </Link>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <TacticalEdgeBadge edge={v.tactical_edge} />
            <ExploitStatusBadge status={duel.data_status} />
            <MatchupConfidenceBadge
              score={v.confidence_score}
              breakdown={v.confidence_breakdown}
            />
            {duel.balls_per_over === 5 && (
              <span className="cric-pill text-[11px] py-0.5">5-ball Hundred overs</span>
            )}
            <button
              type="button"
              onClick={() => onOpenAlternatives('find_bowlers_for_batter')}
              className="inline-flex items-center gap-1.5 rounded-xl border border-electric-400/35 bg-electric-500/15 px-3 py-1.5 text-xs font-semibold text-sky-100 hover:bg-electric-500/25 transition"
            >
              <GitCompare className="h-3.5 w-3.5 text-sky-300" />
              Find Alternatives
            </button>
          </div>
        </div>

        <div className="rounded-xl border border-sky-400/15 bg-navy-950/80 p-3.5 space-y-1.5">
          <div className="text-sm font-semibold text-slate-100">{v.headline}</div>
          <p className="text-xs text-slate-300 leading-relaxed">{v.tactical_suggestion}</p>
          <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-400 pt-1">
            <span>
              Sample: <strong className="text-slate-200">{v.sample_size_balls}</strong>{' '}
              {v.denominator_label}
            </span>
            <span>· Window: {v.data_freshness}</span>
            <span>· Scope: {duel.scope}</span>
            {duel.canonical_format && <span>· Format: {duel.canonical_format}</span>}
          </div>
        </div>

        {duel.data_status === 'insufficient_data' && (
          <div
            role="status"
            className="rounded-xl border border-amber-400/30 bg-amber-950/20 p-3.5 flex items-start gap-2.5 text-xs text-amber-100"
          >
            <AlertTriangle className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
            <div>
              <strong>Insufficient Direct Head-to-Head History:</strong> Zero deliveries were
              found for this pairing under the active format, competition, and venue filters.
              Consult the prior baseline below or open the Alternative Matchups Drawer.
            </div>
          </div>
        )}
      </div>

      {/* Observed H2H KPIs vs Empirical Bayes Estimated SR (Strict Separation) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="xl:col-span-8 cric-card p-5 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-slate-100">Observed Historical Head-to-Head</h3>
            <span className="inline-flex items-center gap-1 rounded-full border border-emerald-400/35 bg-emerald-500/15 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-emerald-200">
              <ShieldCheck className="h-3 w-3" />
              Observed Data · Ground Truth
            </span>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5">
            <div className="cric-metric-box">
              <div className="cric-kpi-label">Batter Runs</div>
              <div className="text-lg font-bold text-slate-50 mt-1 tabular-nums">
                {formatCompactNumber(s.batter_runs)}
              </div>
              <div className="text-[10px] text-slate-400">
                {s.balls_faced} balls ({s.innings_faced} inn)
              </div>
            </div>
            <div className="cric-metric-box">
              <div className="cric-kpi-label">Observed SR</div>
              <div className="text-lg font-bold text-sky-200 mt-1 tabular-nums">
                {s.strike_rate !== null && s.strike_rate !== undefined
                  ? s.strike_rate.toFixed(2)
                  : '—'}
              </div>
              <div className="text-[10px] text-slate-400">Runs / 100 balls</div>
            </div>
            <div className="cric-metric-box">
              <div className="cric-kpi-label">Dismissals</div>
              <div className="text-lg font-bold text-rose-200 mt-1 tabular-nums">
                {s.bowler_credited_wickets}
              </div>
              <div className="text-[10px] text-slate-400">
                Non-bowler outs: {s.non_bowler_team_outs}
              </div>
            </div>
            <div className="cric-metric-box">
              <div className="cric-kpi-label">Bowler Economy</div>
              <div className="text-lg font-bold text-slate-50 mt-1 tabular-nums">
                {s.economy_rate !== null && s.economy_rate !== undefined
                  ? s.economy_rate.toFixed(2)
                  : '—'}
              </div>
              <div className="text-[10px] text-slate-400">
                {s.overs} ov ({s.bowler_runs_conceded} conceded)
              </div>
            </div>
            <div className="cric-metric-box">
              <div className="cric-kpi-label">Boundaries &amp; Dots</div>
              <div className="text-lg font-bold text-slate-50 mt-1 tabular-nums">
                {s.fours}×4 · {s.sixes}×6
              </div>
              <div className="text-[10px] text-slate-400">
                Bnd {s.boundary_pct !== null && s.boundary_pct !== undefined ? `${s.boundary_pct.toFixed(1)}%` : '—'} · Dot{' '}
                {s.dot_ball_pct_batting !== null && s.dot_ball_pct_batting !== undefined
                  ? `${s.dot_ball_pct_batting.toFixed(1)}%`
                  : '—'}
              </div>
            </div>
          </div>

          {s.sample_warning && (
            <p className="text-[11px] text-amber-200/90 flex items-center gap-1.5">
              <AlertTriangle className="h-3.5 w-3.5 text-amber-400 shrink-0" />
              {s.sample_warning}
            </p>
          )}
        </div>

        <div className="xl:col-span-4 cric-card p-5 space-y-3 border-violet-400/25">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-slate-100">Model / Shrinkage Layer</h3>
            <span className="inline-flex items-center gap-1 rounded-full border border-violet-400/35 bg-violet-500/15 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-violet-200">
              <Sparkles className="h-3 w-3" />
              Estimate · Model Prior
            </span>
          </div>

          <div className="grid grid-cols-2 gap-2.5">
            <div className="rounded-xl border border-violet-400/20 bg-navy-950/85 p-3">
              <div className="text-[10px] uppercase tracking-wider text-slate-400">
                Shrunk SR Estimate
              </div>
              <div className="text-lg font-bold text-violet-200 mt-1 tabular-nums">
                {v.shrunk_estimate_is_enabled &&
                v.shrunk_sr_estimate !== null &&
                v.shrunk_sr_estimate !== undefined
                  ? v.shrunk_sr_estimate.toFixed(2)
                  : 'Disabled'}
              </div>
              <div className="text-[10px] text-slate-400">
                {v.shrunk_estimate_is_enabled
                  ? `Weight k=${eb?.k_balls ?? '—'} balls`
                  : 'Disabled for ODI / List-A'}
              </div>
            </div>
            <div className="rounded-xl border border-sky-400/20 bg-navy-950/85 p-3">
              <div className="text-[10px] uppercase tracking-wider text-slate-400">
                Prior Baseline SR
              </div>
              <div className="text-lg font-bold text-slate-100 mt-1 tabular-nums">
                {v.prior_sr_estimate !== null && v.prior_sr_estimate !== undefined
                  ? v.prior_sr_estimate.toFixed(2)
                  : '—'}
              </div>
              <div className="text-[10px] text-slate-400">
                Cohort baseline: {v.cohort_sr_baseline.toFixed(2)}
              </div>
            </div>
          </div>

          <p className="text-[11px] text-slate-400 leading-relaxed">
            {eb?.validation_note ||
              'Empirical Bayes shrinkage estimates are strictly separated from observed historical H2H stats.'}
          </p>
          <div className="text-[10px] text-slate-500">
            Dismissal probability shrinkage: disabled across all formats (raw dismissal %{' '}
            {s.dismissal_rate_pct !== null && s.dismissal_rate_pct !== undefined
              ? `${s.dismissal_rate_pct.toFixed(2)}%`
              : '—'}
            ).
          </div>
        </div>
      </div>

      {/* Phase-wise Breakdown + Dismissal & Innings Splits */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7 cric-card p-5 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-slate-100">
                Phase-Wise Duel Breakdown ({duel.phase_framework === 'red_ball_overs' ? 'Red-Ball Phases' : 'Limited-Overs Phases'})
              </h3>
              <p className="text-xs text-slate-400 mt-0.5">
                Strike rate vs economy across format-specific match phases.
              </p>
            </div>
          </div>

          {phaseChartData.length > 0 ? (
            <>
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={phaseChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(56, 189, 248, 0.12)" />
                    <XAxis dataKey="phaseLabel" tick={{ fill: '#94A3B8', fontSize: 11 }} />
                    <YAxis tick={{ fill: '#94A3B8', fontSize: 11 }} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#0A1024',
                        borderColor: 'rgba(56, 189, 248, 0.35)',
                        borderRadius: '0.75rem',
                        fontSize: '12px',
                        color: '#E2E8F0',
                      }}
                    />
                    <Bar dataKey="strikeRate" name="Strike Rate" fill="#38BDF8" radius={[6, 6, 0, 0]} />
                    <Bar dataKey="wickets" name="Wickets" fill="#FB7185" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="text-[10px] uppercase text-slate-400 border-b border-sky-400/15">
                    <tr>
                      <th className="py-2 pr-3">Phase</th>
                      <th className="py-2 px-2 text-right">Balls</th>
                      <th className="py-2 px-2 text-right">Runs</th>
                      <th className="py-2 px-2 text-right">Wkts</th>
                      <th className="py-2 px-2 text-right">SR</th>
                      <th className="py-2 px-2 text-right">Econ</th>
                      <th className="py-2 pl-2 text-right">Boundary %</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/80">
                    {duel.phase_splits.map((ph) => (
                      <tr key={ph.phase}>
                        <td className="py-2 pr-3 font-medium text-slate-100">
                          {formatPhaseLabel(ph.phase)}
                          {ph.is_low_sample && (
                            <span className="ml-1.5 text-[10px] text-amber-300">(Low)</span>
                          )}
                        </td>
                        <td className="py-2 px-2 text-right tabular-nums">{ph.balls_faced}</td>
                        <td className="py-2 px-2 text-right tabular-nums">{ph.batter_runs}</td>
                        <td className="py-2 px-2 text-right tabular-nums text-rose-300">
                          {ph.bowler_wickets}
                        </td>
                        <td className="py-2 px-2 text-right tabular-nums">
                          {ph.strike_rate !== null && ph.strike_rate !== undefined
                            ? ph.strike_rate.toFixed(1)
                            : '—'}
                        </td>
                        <td className="py-2 px-2 text-right tabular-nums">
                          {ph.economy_rate !== null && ph.economy_rate !== undefined
                            ? ph.economy_rate.toFixed(2)
                            : '—'}
                        </td>
                        <td className="py-2 pl-2 text-right tabular-nums">
                          {ph.boundary_pct !== null && ph.boundary_pct !== undefined
                            ? `${ph.boundary_pct.toFixed(1)}%`
                            : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          ) : (
            <EmptyStateCard
              title="No phase breakdown available"
              message="No deliveries recorded across individual match phases for this filter."
            />
          )}
        </div>

        <div className="lg:col-span-5 space-y-4">
          {/* Innings / Chasing vs Setting */}
          <div className="cric-card p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-100">
              {duel.is_multi_innings_format
                ? '1st–4th Innings Matchup Splits'
                : 'Batting First vs Chasing Splits'}
            </h3>
            {duel.is_multi_innings_format && duel.innings_number_splits ? (
              <div className="grid grid-cols-2 gap-2.5">
                {duel.innings_number_splits.map((inn) => (
                  <div
                    key={inn.innings_number}
                    className="rounded-xl border border-sky-400/15 bg-navy-950/75 p-3"
                  >
                    <div className="text-[11px] font-semibold text-sky-200">{inn.label}</div>
                    <div className="text-sm font-bold text-slate-100 mt-1 tabular-nums">
                      {inn.runs} runs ({inn.balls_or_legal_balls}b)
                    </div>
                    <div className="text-[10px] text-slate-400 tabular-nums">
                      {inn.wickets_or_dismissals} wkts · SR{' '}
                      {inn.strike_rate_or_economy !== null &&
                      inn.strike_rate_or_economy !== undefined
                        ? inn.strike_rate_or_economy.toFixed(1)
                        : '—'}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="grid grid-cols-2 gap-2.5">
                {duel.chasing_vs_setting.map((cs) => (
                  <div
                    key={cs.split_key}
                    className="rounded-xl border border-sky-400/15 bg-navy-950/75 p-3"
                  >
                    <div className="text-[11px] font-semibold text-sky-200">{cs.label}</div>
                    <div className="text-sm font-bold text-slate-100 mt-1 tabular-nums">
                      {cs.batter_runs} ({cs.balls_faced}b)
                    </div>
                    <div className="text-[10px] text-slate-400 tabular-nums">
                      {cs.bowler_wickets} wkts · SR{' '}
                      {cs.strike_rate !== null && cs.strike_rate !== undefined
                        ? cs.strike_rate.toFixed(1)
                        : '—'}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Dismissal Modes */}
          <div className="cric-card p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-100">Dismissal Mode Breakdown</h3>
            {duel.dismissal_modes.modes.length > 0 ? (
              <div className="flex flex-wrap gap-2">
                {duel.dismissal_modes.modes.map((m) => (
                  <span
                    key={m.wicket_kind}
                    className="rounded-lg border border-rose-400/25 bg-rose-500/10 px-2.5 py-1 text-xs text-rose-100 capitalize"
                  >
                    {m.wicket_kind}: <strong>{m.count}</strong>{' '}
                    {m.pct_of_dismissals !== null && m.pct_of_dismissals !== undefined
                      ? `(${m.pct_of_dismissals.toFixed(0)}%)`
                      : ''}
                  </span>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-400">
                No bowler-credited dismissals recorded in this matchup slice.
              </p>
            )}
          </div>

          {/* Venue Comparison */}
          {duel.venue_comparison && (
            <div className="cric-card p-5 space-y-2 border-sky-400/25">
              <div className="flex items-center gap-2 text-xs font-semibold text-sky-200">
                <MapPin className="h-3.5 w-3.5 text-sky-400" />
                Venue Context: {duel.venue_comparison.venue_name}
              </div>
              <div className="text-xs text-slate-300">
                At venue: <strong>{duel.venue_comparison.duel_batter_runs}</strong> runs in{' '}
                <strong>{duel.venue_comparison.duel_balls_faced}</strong> balls (SR{' '}
                {duel.venue_comparison.duel_sr ?? '—'}) vs Overall Duel SR{' '}
                {duel.venue_comparison.overall_duel_sr ?? '—'}.
              </div>
              <div className="text-[11px] text-slate-400">
                Ground baseline: Avg 1st Inn{' '}
                {duel.venue_comparison.venue_avg_1st_innings_score ?? '—'} · Chase win %{' '}
                {duel.venue_comparison.venue_chase_win_pct !== null &&
                duel.venue_comparison.venue_chase_win_pct !== undefined
                  ? `${duel.venue_comparison.venue_chase_win_pct.toFixed(1)}%`
                  : '—'}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Tactical Rule Assessments + Suppressed Toggle */}
      {(duel.assessments.length > 0 || duel.suppressed_assessments.length > 0) && (
        <div className="cric-card p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-slate-100">
              Evidence-Backed Tactical Insights ({duel.assessments.length})
            </h3>
            {duel.suppressed_assessments.length > 0 && (
              <button
                type="button"
                onClick={() => setShowSuppressed((prev) => !prev)}
                className="text-xs text-amber-200 hover:text-amber-100 underline"
              >
                {showSuppressed ? 'Hide' : 'Show'} Low-Sample Suppressed Assessments (
                {duel.suppressed_assessments.length})
              </button>
            )}
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {duel.assessments.map((a) => (
              <AssessmentRowCard key={a.assessment_id} item={a} />
            ))}
          </div>
          {showSuppressed && duel.suppressed_assessments.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2 border-t border-amber-400/20">
              {duel.suppressed_assessments.map((a) => (
                <AssessmentRowCard key={a.assessment_id} item={a} />
              ))}
            </div>
          )}
        </div>
      )}

      {/* Section E: Match History Timeline */}
      <MatchHistoryTimeline
        history={duel.match_history}
        batterName={duel.batter_name}
        bowlerName={duel.bowler_name}
      />

      {/* Correlation Disclaimer & Unsupported Gaps */}
      <div className="rounded-xl border border-slate-700/60 bg-navy-950/80 px-4 py-3 text-[11px] text-slate-400 flex items-start gap-2">
        <Info className="h-4 w-4 text-sky-400 shrink-0 mt-0.5" />
        <span>{v.correlation_disclaimer}</span>
      </div>
      <UnsupportedNoticesPanel
        unsupportedGaps={duel.unsupported_gaps}
        unsupportedMetrics={duel.unsupported_metrics}
      />
    </div>
  );
}
