import { useEffect, useMemo, useState } from 'react';
import { AlertCircle, Info, ShieldAlert, TrendingUp } from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ApiClientError } from '../../api/client';
import { runWhatIfSimulation } from '../../api/dashboardApi';
import type {
  CanonicalFormat,
  CompetitionTier,
  GenderParam,
  InningsScorecard,
  MatchDetail,
  WhatIfSimulationResponse,
} from '../../types/api';
import { formatProbPct, formatScore, oversStringToFloat } from '../../utils/formatters';
import { CardSkeleton, EmptyStateCard, EstimateBadge } from '../common/StateCards';

interface MatchAnalyticsPanelProps {
  detail: MatchDetail;
  innings: InningsScorecard;
  allInnings: InningsScorecard[];
}

interface CheckpointSim {
  label: string;
  overs: number;
  score: number;
  wickets: number;
  batWinProb: number;
  projMean: number | null;
}

function overBallToLegalBalls(overBall: string, ballsPerOver: number): number {
  const [oStr, bStr] = overBall.split('.');
  const o = Number.parseInt(oStr || '0', 10) || 0;
  const b = Number.parseInt(bStr || '0', 10) || 0;
  return o * ballsPerOver + Math.min(Math.max(b, 0), ballsPerOver - 1);
}

export function MatchAnalyticsPanel({
  detail,
  innings,
  allInnings,
}: MatchAnalyticsPanelProps) {
  const bpo = detail.balls_per_over || 6;
  const fow = innings.fall_of_wickets ?? [];

  const [simLoading, setSimLoading] = useState(false);
  const [simUnsupported, setSimUnsupported] = useState<string | null>(null);
  const [simError, setSimError] = useState<string | null>(null);
  const [checkpointSims, setCheckpointSims] = useState<CheckpointSim[]>([]);
  const [latestSim, setLatestSim] = useState<WhatIfSimulationResponse | null>(null);

  // Build actual recorded progression points from FOW checkpoints + innings completion
  const progressionData = useMemo(() => {
    const pts: Array<{
      label: string;
      runs: number;
      runRate: number;
      wickets: number;
    }> = [];

    for (const w of fow) {
      const lb = overBallToLegalBalls(w.over_ball, bpo);
      const rr = lb > 0 ? Number(((w.score_at_fall * bpo) / lb).toFixed(2)) : 0;
      pts.push({
        label: `${w.over_ball} (W${w.wicket_number})`,
        runs: w.score_at_fall,
        runRate: rr,
        wickets: w.wicket_number,
      });
    }

    const finalRR =
      innings.legal_balls > 0
        ? Number(((innings.total_runs * bpo) / innings.legal_balls).toFixed(2))
        : 0;
    pts.push({
      label: `${innings.overs} (End)`,
      runs: innings.total_runs,
      runRate: finalRR,
      wickets: innings.total_wickets,
    });

    return pts;
  }, [fow, bpo, innings.legal_balls, innings.overs, innings.total_runs, innings.total_wickets]);

  // Wicket-to-wicket scoring intervals derived strictly from FOW
  const wicketIntervals = useMemo(() => {
    if (fow.length === 0) return [];
    const intervals = fow.map((w, idx) => {
      const prevScore = idx === 0 ? 0 : fow[idx - 1].score_at_fall;
      return {
        label: `W${idx + 1} (${w.player_out_name.split(' ').slice(-1)[0]})`,
        runs: Math.max(0, w.score_at_fall - prevScore),
      };
    });
    const lastFall = fow[fow.length - 1].score_at_fall;
    if (innings.total_runs > lastFall) {
      intervals.push({
        label: 'Unbroken End',
        runs: innings.total_runs - lastFall,
      });
    }
    return intervals;
  }, [fow, innings.total_runs]);

  // Query Phase 5 What-If simulator at real historical checkpoints inside this innings
  useEffect(() => {
    if (
      innings.is_super_over ||
      !detail.canonical_format ||
      !detail.gender ||
      innings.legal_balls <= bpo
    ) {
      setCheckpointSims([]);
      setLatestSim(null);
      setSimUnsupported(null);
      setSimError(null);
      return;
    }

    const maxOversLimit =
      detail.overs_limit ??
      (detail.canonical_format === 'ODI' || detail.canonical_format === 'List-A'
        ? 50
        : detail.canonical_format === 'Hundred'
          ? 20
          : detail.format_group === 'T20'
            ? 20
            : null);

    // Build up to 3 valid historical checkpoints from actual FOW / fractional innings state
    const totalOvers = oversStringToFloat(innings.overs, bpo);
    const fractions = [0.25, 0.55, 0.8];
    const checkpoints = fractions
      .map((frac) => {
        const wholeOv = Math.max(1, Math.floor(totalOvers * frac));
        const cappedOv =
          maxOversLimit !== null ? Math.min(wholeOv, Math.max(1, maxOversLimit - 1)) : wholeOv;
        // Find matching FOW wicket count at or before cappedOv
        const targetBalls = cappedOv * bpo;
        const wktsAtPoint = Math.min(
          9,
          fow.filter((w) => overBallToLegalBalls(w.over_ball, bpo) <= targetBalls).length,
        );
        const approxScore = Math.max(0, Math.round(innings.total_runs * frac));
        return {
          label: `${cappedOv}.0 ov`,
          overs: cappedOv,
          score: approxScore,
          wickets: wktsAtPoint,
        };
      })
      .filter((cp, idx, arr) => idx === 0 || cp.overs > arr[idx - 1].overs);

    // For Test/FC 2nd/3rd/4th innings compute prior totals
    let priorT1 = 0;
    let priorT2 = 0;
    const t1Id = detail.teams[0]?.team_id;
    let priorMatchOvers = 0;
    for (const prev of allInnings) {
      if (prev.innings_number < innings.innings_number && !prev.is_super_over) {
        if (prev.batting_team_id === t1Id) priorT1 += prev.total_runs;
        else priorT2 += prev.total_runs;
        priorMatchOvers += oversStringToFloat(prev.overs, bpo);
      }
    }

    const controller = new AbortController();
    setSimLoading(true);
    setSimUnsupported(null);
    setSimError(null);

    Promise.all(
      checkpoints.map((cp) =>
        runWhatIfSimulation(
          {
            canonical_format: detail.canonical_format as CanonicalFormat,
            gender: detail.gender as GenderParam,
            innings_number: innings.innings_number,
            current_score: cp.score,
            overs_completed: cp.overs,
            wickets_lost: cp.wickets,
            target_runs:
              detail.format_group !== 'Test_FC' && innings.innings_number === 2
                ? innings.target_runs ?? (allInnings[0] ? allInnings[0].total_runs + 1 : 150)
                : undefined,
            is_team1_batting: innings.batting_team_id === t1Id,
            prior_team1_runs: priorT1,
            prior_team2_runs: priorT2,
            prior_match_overs: Math.floor(priorMatchOvers),
            batting_team_id: innings.batting_team_id,
            bowling_team_id: innings.bowling_team_id,
            venue_id: detail.venue.venue_id,
            competition_tier: (detail.competition_tier as CompetitionTier) || 'major_franchise',
            toss_decision: (detail.toss.decision as 'bat' | 'field') || 'field',
          },
          controller.signal,
        ).then((res) => ({ cp, res: res.data })),
      ),
    )
      .then((results) => {
        if (controller.signal.aborted) return;
        setCheckpointSims(
          results.map(({ cp, res }) => ({
            label: cp.label,
            overs: cp.overs,
            score: cp.score,
            wickets: cp.wickets,
            batWinProb: Number(
              ((res.baseline_prediction.batting_team_win_probability ?? 0) * 100).toFixed(1),
            ),
            projMean: res.baseline_prediction.projected_score_mean ?? null,
          })),
        );
        setLatestSim(results[results.length - 1]?.res ?? null);
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        if (
          err instanceof ApiClientError &&
          (err.code === 'UNSUPPORTED_MODEL_COHORT' || err.code === 'MODEL_NOT_AVAILABLE')
        ) {
          setSimUnsupported(err.message);
        } else {
          setSimError(err instanceof Error ? err.message : 'Unable to compute simulation');
        }
        setCheckpointSims([]);
        setLatestSim(null);
      })
      .finally(() => {
        if (!controller.signal.aborted) setSimLoading(false);
      });

    return () => controller.abort();
  }, [detail, innings, allInnings, bpo, fow]);

  return (
    <div className="space-y-5">
      {/* Row 1: Actual Scoring & Run-Rate Progression + Wicket Intervals */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="cric-card p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-sky-400" />
                Innings Scoring & Run-Rate Progression
              </h3>
              <p className="text-[11px] text-slate-400">
                Plotted from recorded fall-of-wickets checkpoints & innings total
              </p>
            </div>
            <span className="rounded-full border border-emerald-400/35 bg-emerald-500/10 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-300">
              Actual Recorded
            </span>
          </div>

          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={progressionData} margin={{ top: 10, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(56,189,248,0.12)" />
                <XAxis dataKey="label" tick={{ fill: '#94A3B8', fontSize: 10 }} />
                <YAxis yAxisId="runs" tick={{ fill: '#94A3B8', fontSize: 10 }} />
                <YAxis yAxisId="rr" orientation="right" tick={{ fill: '#38BDF8', fontSize: 10 }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#070C1B',
                    borderColor: 'rgba(56,189,248,0.35)',
                    borderRadius: '12px',
                    fontSize: '12px',
                    color: '#F1F5F9',
                  }}
                />
                <Bar
                  yAxisId="runs"
                  dataKey="runs"
                  name="Cumulative Runs"
                  fill="#2563EB"
                  radius={[5, 5, 0, 0]}
                  barSize={24}
                  isAnimationActive={false}
                />
                <Line
                  yAxisId="rr"
                  type="monotone"
                  dataKey="runRate"
                  name="Run Rate (RPO)"
                  stroke="#38BDF8"
                  strokeWidth={2.5}
                  dot={{ r: 3.5, fill: '#38BDF8' }}
                  isAnimationActive={false}
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="cric-card p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-white">Wicket-to-Wicket Scoring Intervals</h3>
              <p className="text-[11px] text-slate-400">
                Runs added between consecutive wickets (batter-pair partnership splits unavailable in API)
              </p>
            </div>
            <span className="rounded-full border border-emerald-400/35 bg-emerald-500/10 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-300">
              FOW Derived
            </span>
          </div>

          {wicketIntervals.length === 0 ? (
            <EmptyStateCard
              title="No wicket intervals"
              message="No wickets fell in this innings; total score was compiled unbroken."
            />
          ) : (
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={wicketIntervals} margin={{ top: 10, right: 12, left: -12, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(56,189,248,0.12)" />
                  <XAxis dataKey="label" tick={{ fill: '#94A3B8', fontSize: 10 }} />
                  <YAxis tick={{ fill: '#94A3B8', fontSize: 10 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#070C1B',
                      borderColor: 'rgba(56,189,248,0.35)',
                      borderRadius: '12px',
                      fontSize: '12px',
                      color: '#F1F5F9',
                    }}
                  />
                  <Bar
                    dataKey="runs"
                    name="Runs in Interval"
                    fill="#0EA5E9"
                    radius={[6, 6, 0, 0]}
                    barSize={26}
                    isAnimationActive={false}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Row 2: Checkpoint Win-Probability & Score Projection (Model Estimates) */}
      <div className="cric-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-white">
              Historical Checkpoint Win-Probability & Score Projection
            </h3>
            <p className="text-[11px] text-slate-400">
              Evaluated across {innings.batting_team_name} historical checkpoints using Phase 5 calibrated models
            </p>
          </div>
          <EstimateBadge label="Model Estimate" />
        </div>

        {simLoading ? (
          <CardSkeleton rows={3} heightClass="h-48" />
        ) : simUnsupported ? (
          <div className="rounded-xl border border-amber-400/25 bg-amber-950/20 p-4 text-xs text-amber-200 flex items-start gap-2.5">
            <ShieldAlert className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
            <div>
              <div className="font-semibold">Predictive Model Unavailable for Cohort</div>
              <p className="text-amber-100/80 mt-0.5">{simUnsupported}</p>
            </div>
          </div>
        ) : simError ? (
          <div className="rounded-xl border border-rose-400/25 bg-rose-950/20 p-4 text-xs text-rose-200 flex items-start gap-2">
            <AlertCircle className="h-4 w-4 text-rose-400 shrink-0 mt-0.5" />
            <span>{simError}</span>
          </div>
        ) : checkpointSims.length === 0 ? (
          <EmptyStateCard
            title="Checkpoint simulation unavailable"
            message="Simulation checkpoints are unavailable for Super Overs or ultra-short innings."
          />
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-center">
            <div className="lg:col-span-7 h-52">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={checkpointSims} margin={{ top: 10, right: 16, left: -12, bottom: 0 }}>
                  <defs>
                    <linearGradient id="winProbFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#38BDF8" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#2563EB" stopOpacity={0.05} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(56,189,248,0.12)" />
                  <XAxis dataKey="label" tick={{ fill: '#CBD5E1', fontSize: 11 }} />
                  <YAxis domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fill: '#94A3B8', fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#070C1B',
                      borderColor: 'rgba(56,189,248,0.35)',
                      borderRadius: '12px',
                      fontSize: '12px',
                      color: '#F1F5F9',
                    }}
                    formatter={(val: number) => [`${val}%`, `${innings.batting_team_name} Win Prob`]}
                  />
                  <Area
                    type="monotone"
                    dataKey="batWinProb"
                    stroke="#38BDF8"
                    strokeWidth={2.5}
                    fill="url(#winProbFill)"
                    dot={{ r: 4, fill: '#38BDF8' }}
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>

            <div className="lg:col-span-5 space-y-2">
              {checkpointSims.map((cp) => (
                <div
                  key={cp.label}
                  className="cric-panel px-3.5 py-2.5 flex items-center justify-between gap-2 text-xs"
                >
                  <div>
                    <div className="font-semibold text-white font-mono">
                      {cp.label} ({cp.score}/{cp.wickets})
                    </div>
                    <div className="text-[11px] text-slate-400">
                      Proj Total: {cp.projMean !== null ? formatScore(cp.projMean, 0) : 'Chase mode'}
                    </div>
                  </div>
                  <div className="text-right tabular-nums-mono">
                    <div className="font-bold text-sky-300">{formatProbPct(cp.batWinProb / 100, 1)}</div>
                    <div className="text-[10px] text-slate-500">Bat Win Est.</div>
                  </div>
                </div>
              ))}

              {latestSim && (
                <div className="flex items-start gap-2 text-[11px] text-slate-400 pt-1">
                  <Info className="h-3.5 w-3.5 text-sky-400 shrink-0 mt-0.5" />
                  <span>
                    Models: {latestSim.models_used.map((m) => m.model_id).join(', ')} ·{' '}
                    {latestSim.disclaimer}
                  </span>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
