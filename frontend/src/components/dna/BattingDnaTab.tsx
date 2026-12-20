import { AlertTriangle, BarChart3, Flame, Layers, TrendingUp } from 'lucide-react';
import {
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
import type { BattingDNAProfile, CanonicalFormat, GenderParam } from '../../types/api';
import {
  DataStatusBadge,
  DnaMetricCard,
  DnaSectionFrame,
  UnsupportedNoticesPanel,
  formatPhaseLabel,
} from './DnaShared';

const OUTCOME_LABELS: Record<string, string> = {
  dot: 'Dots (0)',
  '0': 'Dots (0)',
  single: 'Singles (1)',
  '1': 'Singles (1)',
  two: 'Twos (2)',
  '2': 'Twos (2)',
  three: 'Threes (3)',
  '3': 'Threes (3)',
  four: 'Fours (4)',
  '4': 'Fours (4)',
  six: 'Sixes (6)',
  '6': 'Sixes (6)',
  other: 'Other',
};

export function BattingDnaTab({
  data,
  loading,
  error,
  onRetry,
  onSelectFormat,
  onSelectGender,
}: {
  data: BattingDNAProfile | null;
  loading: boolean;
  error: unknown;
  onRetry: () => void;
  onSelectFormat: (fmt: CanonicalFormat) => void;
  onSelectGender: (gender: GenderParam) => void;
}) {
  const sp = data?.scoring_profile;
  const prog = data?.scoring_progression;
  const cons = data?.consistency_profile;

  const isEmpty = !data || data.data_status === 'insufficient_data' && (sp?.balls_faced.value ?? 0) === 0;

  const boundaryPctVal =
    typeof sp?.boundary_runs_pct.value === 'number' ? sp.boundary_runs_pct.value : 0;
  const runningPctVal =
    typeof sp?.running_runs_pct.value === 'number' ? sp.running_runs_pct.value : 0;

  return (
    <DnaSectionFrame
      loading={loading}
      error={error}
      onRetry={onRetry}
      onSelectFormat={onSelectFormat}
      onSelectGender={onSelectGender}
      isEmpty={isEmpty}
      emptyTitle="Insufficient Batting Data"
      emptyMessage={
        data?.status_reason ||
        'No sufficient batting deliveries are recorded for this player under the selected cohort.'
      }
    >
      {data && sp && prog && cons && (
        <div className="space-y-5">
          {/* Cohort & Status Bar */}
          <div className="cric-panel px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold text-sky-300">
                Formats: {data.formats_included.join(', ') || data.canonical_format || data.scope}
              </span>
              {data.balls_per_over === 5 && (
                <span className="rounded-full border border-electric-400/35 bg-electric-500/15 px-2.5 py-0.5 text-[11px] font-medium text-sky-200">
                  Five-Ball Overs (The Hundred)
                </span>
              )}
              <span className="text-slate-400">
                Phase Model:{' '}
                {prog.phase_framework === 'red_ball_overs'
                  ? 'Red-Ball Over Phases'
                  : 'White-Ball Limited-Overs Phases'}
              </span>
            </div>
            <DataStatusBadge status={data.data_status} />
          </div>

          {(data.sample_warning || data.status_reason) && (
            <div className="cric-panel border-amber-400/25 bg-amber-500/5 px-4 py-3 text-xs text-amber-200 flex items-start gap-2">
              <AlertTriangle className="h-4 w-4 text-amber-300 shrink-0 mt-0.5" />
              <span>{data.sample_warning || data.status_reason}</span>
            </div>
          )}

          {/* Core KPI Cards */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3.5">
            <DnaMetricCard label="Total Runs" metric={sp.total_runs} accentClass="text-sky-300" />
            <DnaMetricCard label="Batting Average" metric={sp.batting_average} />
            <DnaMetricCard label="Strike Rate" metric={sp.strike_rate} accentClass="text-electric-300" />
            <DnaMetricCard label="Highest Score" metric={sp.highest_score} />
            <DnaMetricCard label="Boundary Ball %" metric={sp.boundary_pct} />
            <DnaMetricCard label="Dot-Ball %" metric={sp.dot_ball_pct} />
            <DnaMetricCard label="Strike Rotation %" metric={sp.strike_rotation_pct} />
            <DnaMetricCard label="Balls Faced" metric={sp.balls_faced} />
          </div>

          {/* Boundary Runs vs Running Between Wickets */}
          <div className="cric-card p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Flame className="h-4 w-4 text-sky-400" />
                <h2 className="text-sm font-semibold text-slate-100">
                  Boundary Runs vs Running Between Wickets
                </h2>
              </div>
              <span className="text-xs text-slate-400 tabular-nums-mono">
                {sp.boundary_runs.value ?? 0} boundary runs ({boundaryPctVal.toFixed(1)}%) ·{' '}
                {sp.running_runs.value ?? 0} running runs ({runningPctVal.toFixed(1)}%)
              </span>
            </div>

            <div className="h-3.5 w-full rounded-full bg-navy-950 border border-sky-400/15 overflow-hidden flex">
              <div
                style={{ width: `${Math.min(100, Math.max(0, boundaryPctVal))}%` }}
                className="bg-gradient-to-r from-electric-500 to-sky-400 h-full transition-all"
                title={`Boundary Runs: ${boundaryPctVal.toFixed(1)}%`}
              />
              <div
                style={{ width: `${Math.min(100, Math.max(0, runningPctVal))}%` }}
                className="bg-emerald-400/75 h-full transition-all"
                title={`Running Runs: ${runningPctVal.toFixed(1)}%`}
              />
            </div>

            <div className="flex flex-wrap items-center gap-5 text-[11px] text-slate-400">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-sky-400" />
                Fours &amp; Sixes Share
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-emerald-400/80" />
                1s / 2s / 3s Running Share
              </span>
            </div>
          </div>

          {/* Charts: Scoring Outcome Distribution & Innings Entry Progression */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="cric-card p-5 space-y-3 min-w-0">
              <div className="flex items-center gap-2">
                <BarChart3 className="h-4 w-4 text-sky-400" />
                <h3 className="text-sm font-semibold text-slate-100">Scoring Shot Distribution</h3>
              </div>
              <div className="h-64 min-h-[256px] w-full min-w-0">
                <ResponsiveContainer width="100%" height="100%" debounce={50}>
                  <BarChart
                    data={sp.run_distribution.map((item) => ({
                      label: OUTCOME_LABELS[item.outcome] || item.outcome,
                      pct: item.pct_of_balls_faced ?? 0,
                      count: item.count,
                      runs: item.runs_contributed,
                    }))}
                    margin={{ top: 8, right: 12, left: -6, bottom: 4 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(56,189,248,0.12)" />
                    <XAxis dataKey="label" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                    <YAxis width={38} tick={{ fill: '#94a3b8', fontSize: 11 }} unit="%" />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#070f24',
                        border: '1px solid rgba(56,189,248,0.3)',
                        borderRadius: '0.75rem',
                        fontSize: '12px',
                      }}
                      formatter={(value: number, _name, props) => [
                        `${value.toFixed(1)}% (${props.payload.count} balls · ${props.payload.runs} runs)`,
                        'Share of Balls',
                      ]}
                    />
                    <Bar
                      dataKey="pct"
                      fill="#38bdf8"
                      radius={[6, 6, 0, 0]}
                      maxBarSize={34}
                      isAnimationActive={false}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="cric-card p-5 space-y-3 min-w-0">
              <div className="flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-sky-400" />
                <h3 className="text-sm font-semibold text-slate-100">
                  Start-to-Finish Innings Pacing
                </h3>
              </div>
              {prog.innings_entry_progression.length > 0 ? (
                <div className="h-64 min-h-[256px] w-full min-w-0">
                  <ResponsiveContainer width="100%" height="100%" debounce={50}>
                    <ComposedChart
                      data={prog.innings_entry_progression.map((b) => ({
                        label: b.label,
                        sr: b.strike_rate ?? 0,
                        runs: b.runs,
                        balls: b.balls_faced,
                      }))}
                      margin={{ top: 8, right: 4, left: -6, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(56,189,248,0.12)" />
                      <XAxis dataKey="label" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                      <YAxis width={38} yAxisId="left" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                      <YAxis
                        width={38}
                        yAxisId="right"
                        orientation="right"
                        tick={{ fill: '#94a3b8', fontSize: 11 }}
                      />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#070f24',
                          border: '1px solid rgba(56,189,248,0.3)',
                          borderRadius: '0.75rem',
                          fontSize: '12px',
                        }}
                      />
                      <Bar
                        yAxisId="left"
                        dataKey="runs"
                        name="Runs Scored"
                        fill="rgba(37,99,235,0.65)"
                        radius={[6, 6, 0, 0]}
                        maxBarSize={32}
                        isAnimationActive={false}
                      />
                      <Line
                        yAxisId="right"
                        type="monotone"
                        dataKey="sr"
                        name="Strike Rate"
                        stroke="#38bdf8"
                        strokeWidth={2.5}
                        dot={{ r: 4, fill: '#38bdf8' }}
                        isAnimationActive={false}
                      />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="text-xs text-slate-400 py-8 text-center">
                  No innings pacing buckets available.
                </p>
              )}
            </div>
          </div>

          {/* Phase-Wise Scoring Table */}
          {prog.phases.length > 0 && (
            <div className="cric-card p-5 space-y-3">
              <div className="flex items-center gap-2">
                <Layers className="h-4 w-4 text-sky-400" />
                <h3 className="text-sm font-semibold text-slate-100">Format-Aware Phase Scoring</h3>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-sky-400/15 text-[11px] uppercase tracking-wider text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Phase</th>
                      <th className="py-2 px-3">Inns</th>
                      <th className="py-2 px-3">Runs (Balls)</th>
                      <th className="py-2 px-3">Avg</th>
                      <th className="py-2 px-3">Strike Rate</th>
                      <th className="py-2 px-3">Boundary %</th>
                      <th className="py-2 px-3">Dot %</th>
                      <th className="py-2 pl-3">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-sky-400/10">
                    {prog.phases.map((ph) => (
                      <tr key={ph.phase} className="hover:bg-sky-500/5">
                        <td className="py-2.5 pr-3 font-medium text-sky-200">
                          {formatPhaseLabel(ph.phase)}
                        </td>
                        <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                          {ph.innings_batted}
                        </td>
                        <td className="py-2.5 px-3 tabular-nums-mono text-slate-100 font-semibold">
                          {ph.runs} ({ph.balls_faced})
                        </td>
                        <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                          {ph.average !== null && ph.average !== undefined
                            ? ph.average.toFixed(2)
                            : '—'}
                        </td>
                        <td className="py-2.5 px-3 tabular-nums-mono text-sky-300 font-medium">
                          {ph.strike_rate !== null && ph.strike_rate !== undefined
                            ? ph.strike_rate.toFixed(1)
                            : '—'}
                        </td>
                        <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                          {ph.boundary_pct !== null && ph.boundary_pct !== undefined
                            ? `${ph.boundary_pct.toFixed(1)}%`
                            : '—'}
                        </td>
                        <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                          {ph.dot_pct !== null && ph.dot_pct !== undefined
                            ? `${ph.dot_pct.toFixed(1)}%`
                            : '—'}
                        </td>
                        <td className="py-2.5 pl-3">
                          <DataStatusBadge status={ph.data_status} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Multi-innings Red-ball splits when applicable */}
          {prog.innings_number_splits && prog.innings_number_splits.length > 0 && (
            <div className="cric-card p-5 space-y-3">
              <h3 className="text-sm font-semibold text-slate-100">
                Multi-Innings Match Breakdown (1st–4th Innings)
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                {prog.innings_number_splits.map((s) => (
                  <div
                    key={s.innings_number}
                    className="rounded-xl border border-sky-400/15 bg-navy-950/80 p-3.5"
                  >
                    <div className="text-xs font-semibold text-sky-300">{s.label}</div>
                    <div className="text-lg font-bold text-slate-100 tabular-nums-mono mt-1">
                      {s.runs} runs
                    </div>
                    <div className="text-[11px] text-slate-400 mt-1">
                      {s.innings_count} inns · Avg{' '}
                      {s.average !== null && s.average !== undefined ? s.average.toFixed(2) : '—'} ·
                      SR{' '}
                      {s.strike_rate_or_economy !== null && s.strike_rate_or_economy !== undefined
                        ? s.strike_rate_or_economy.toFixed(1)
                        : '—'}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Consistency Profile & Recent Form Streaks */}
          <div className="space-y-3">
            <h3 className="text-sm font-semibold text-slate-100">
              Innings Consistency &amp; Recent Scoring Trends
            </h3>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3.5">
              <DnaMetricCard label="Median Score" metric={cons.median_runs_per_innings} />
              <DnaMetricCard label="Score Std Dev" metric={cons.std_dev_runs_per_innings} />
              <DnaMetricCard label="30+ Score Freq" metric={cons.thirty_plus_frequency_pct} />
              <DnaMetricCard label="50+ Score Freq" metric={cons.fifty_plus_frequency_pct} />
              <DnaMetricCard label="100+ Score Freq" metric={cons.hundred_plus_frequency_pct} />
              <DnaMetricCard label="Duck Freq" metric={cons.duck_frequency_pct} />
              <DnaMetricCard label="Not-Out Freq" metric={cons.not_out_frequency_pct} />
              <div className="cric-panel p-4 flex flex-col justify-between gap-2">
                <span className="text-xs font-medium text-slate-400">Recent 5 / 10 Inns</span>
                <div className="text-sm font-bold text-slate-100 tabular-nums-mono">
                  L5: {cons.consecutive_scoring_trends.last_5_innings_runs ?? '—'} (SR{' '}
                  {cons.consecutive_scoring_trends.last_5_innings_sr?.toFixed(1) ?? '—'})
                </div>
                <div className="text-[11px] text-slate-400">
                  L10: {cons.consecutive_scoring_trends.last_10_innings_runs ?? '—'} runs · Max 30+
                  streak: {cons.consecutive_scoring_trends.max_consecutive_30_plus}
                </div>
              </div>
            </div>
          </div>

          <UnsupportedNoticesPanel notices={data.unsupported_metrics} />
        </div>
      )}
    </DnaSectionFrame>
  );
}
