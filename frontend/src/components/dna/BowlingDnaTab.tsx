import { Activity, AlertTriangle, BarChart3, Layers, ShieldCheck } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { BowlingDNAProfile, CanonicalFormat, GenderParam } from '../../types/api';
import {
  DataStatusBadge,
  DnaMetricCard,
  DnaSectionFrame,
  UnsupportedNoticesPanel,
  formatPhaseLabel,
} from './DnaShared';

export function BowlingDnaTab({
  data,
  loading,
  error,
  onRetry,
  onSelectFormat,
  onSelectGender,
}: {
  data: BowlingDNAProfile | null;
  loading: boolean;
  error: unknown;
  onRetry: () => void;
  onSelectFormat: (fmt: CanonicalFormat) => void;
  onSelectGender: (gender: GenderParam) => void;
}) {
  const bp = data?.bowling_profile;
  const cons = data?.consistency_profile;
  const isEmpty =
    !data || (data.data_status === 'insufficient_data' && (bp?.legal_balls.value ?? 0) === 0);

  return (
    <DnaSectionFrame
      loading={loading}
      error={error}
      onRetry={onRetry}
      onSelectFormat={onSelectFormat}
      onSelectGender={onSelectGender}
      isEmpty={isEmpty}
      emptyTitle="Insufficient Bowling Data"
      emptyMessage={
        data?.status_reason ||
        'No sufficient bowling deliveries are recorded for this player under the selected cohort.'
      }
    >
      {data && bp && cons && (
        <div className="space-y-5">
          {/* Cohort & Hundred 5-Ball Over Banner */}
          <div className="cric-panel px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold text-sky-300">
                Formats: {data.formats_included.join(', ') || data.canonical_format || data.scope}
              </span>
              {data.balls_per_over === 5 && (
                <span className="rounded-full border border-electric-400/40 bg-electric-500/20 px-2.5 py-0.5 text-[11px] font-semibold text-sky-200">
                  Five-Ball Overs (The Hundred)
                </span>
              )}
              <span className="text-slate-400">
                Phase Model:{' '}
                {data.phase_framework === 'red_ball_overs'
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

          {/* Core Bowling KPIs */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3.5">
            <DnaMetricCard label="Wickets" metric={bp.wickets} accentClass="text-sky-300" />
            <DnaMetricCard
              label={data.balls_per_over === 5 ? '5-Ball Overs' : 'Overs Bowled'}
              metric={bp.overs}
            />
            <DnaMetricCard label="Economy Rate" metric={bp.economy_rate} accentClass="text-electric-300" />
            <DnaMetricCard label="Bowling Average" metric={bp.bowling_average} />
            <DnaMetricCard label="Bowling Strike Rate" metric={bp.bowling_strike_rate} />
            <DnaMetricCard label="Dot-Ball %" metric={bp.dot_ball_pct} />
            <DnaMetricCard label="Boundary Conceded %" metric={bp.boundary_conceded_pct} />
            <DnaMetricCard label="Wicket Frequency %" metric={bp.wicket_frequency_pct} />
          </div>

          {/* Extras & Boundary Concession Discipline */}
          <div className="cric-card p-5 space-y-3">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-sky-400" />
              <h2 className="text-sm font-semibold text-slate-100">
                Extras &amp; Boundary Control Breakdown
              </h2>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs">
              <MiniBox
                label="Wides (Runs)"
                value={`${bp.extras_breakdown.wides} (${bp.extras_breakdown.wide_runs})`}
              />
              <MiniBox
                label="No-Balls (Runs)"
                value={`${bp.extras_breakdown.noballs} (${bp.extras_breakdown.noball_runs})`}
              />
              <MiniBox label="Fours Conceded" value={String(bp.extras_breakdown.fours_conceded)} />
              <MiniBox label="Sixes Conceded" value={String(bp.extras_breakdown.sixes_conceded)} />
              <MiniBox label="Byes (In Overs)" value={String(bp.extras_breakdown.byes_in_overs)} />
              <MiniBox label="Leg-Byes" value={String(bp.extras_breakdown.legbyes_in_overs)} />
            </div>
          </div>

          {/* Phase-Wise Bowling Performance Chart + Table */}
          {data.phase_analysis.length > 0 && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="cric-card p-5 space-y-3 min-w-0">
                <div className="flex items-center gap-2">
                  <BarChart3 className="h-4 w-4 text-sky-400" />
                  <h3 className="text-sm font-semibold text-slate-100">
                    Phase-Wise Economy Rate
                  </h3>
                </div>
                <div className="h-64 min-h-[256px] w-full min-w-0">
                  <ResponsiveContainer width="100%" height="100%" debounce={50}>
                    <BarChart
                      data={data.phase_analysis.map((p) => ({
                        phase: formatPhaseLabel(p.phase),
                        economy: p.economy ?? 0,
                        wickets: p.wickets,
                        overs: p.overs,
                      }))}
                      margin={{ top: 8, right: 12, left: -6, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(56,189,248,0.12)" />
                      <XAxis dataKey="phase" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                      <YAxis width={36} tick={{ fill: '#94a3b8', fontSize: 11 }} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#070f24',
                          border: '1px solid rgba(56,189,248,0.3)',
                          borderRadius: '0.75rem',
                          fontSize: '12px',
                        }}
                        formatter={(val: number, _name, props) => [
                          `${val.toFixed(2)} econ (${props.payload.wickets} wkts in ${props.payload.overs} ov)`,
                          'Economy',
                        ]}
                      />
                      <Bar
                        dataKey="economy"
                        fill="#38bdf8"
                        radius={[6, 6, 0, 0]}
                        maxBarSize={36}
                        isAnimationActive={false}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="cric-card p-5 space-y-3">
                <div className="flex items-center gap-2">
                  <Layers className="h-4 w-4 text-sky-400" />
                  <h3 className="text-sm font-semibold text-slate-100">Phase-Wise Bowling Table</h3>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-sky-400/15 text-[11px] uppercase tracking-wider text-slate-400">
                      <tr>
                        <th className="py-2 pr-2">Phase</th>
                        <th className="py-2 px-2">Overs</th>
                        <th className="py-2 px-2">Wkts</th>
                        <th className="py-2 px-2">Econ</th>
                        <th className="py-2 px-2">Dot %</th>
                        <th className="py-2 pl-2">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-sky-400/10">
                      {data.phase_analysis.map((p) => (
                        <tr key={p.phase} className="hover:bg-sky-500/5">
                          <td className="py-2.5 pr-2 font-medium text-sky-200">
                            {formatPhaseLabel(p.phase)}
                          </td>
                          <td className="py-2.5 px-2 tabular-nums-mono text-slate-300">{p.overs}</td>
                          <td className="py-2.5 px-2 tabular-nums-mono text-slate-100 font-semibold">
                            {p.wickets}
                          </td>
                          <td className="py-2.5 px-2 tabular-nums-mono text-sky-300">
                            {p.economy !== null && p.economy !== undefined
                              ? p.economy.toFixed(2)
                              : '—'}
                          </td>
                          <td className="py-2.5 px-2 tabular-nums-mono text-slate-300">
                            {p.dot_pct !== null && p.dot_pct !== undefined
                              ? `${p.dot_pct.toFixed(1)}%`
                              : '—'}
                          </td>
                          <td className="py-2.5 pl-2">
                            <DataStatusBadge status={p.data_status} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* Consistency & Milestones */}
          <div className="space-y-3">
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-sky-400" />
              <h3 className="text-sm font-semibold text-slate-100">
                Bowling Consistency &amp; Haul Frequency
              </h3>
            </div>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3.5">
              <DnaMetricCard
                label="Best Figures"
                metric={cons.best_bowling_figures}
                accentClass="text-sky-300"
              />
              <DnaMetricCard label="Median Economy" metric={cons.median_economy} />
              <DnaMetricCard label="Economy Std Dev" metric={cons.economy_std_dev} />
              <DnaMetricCard
                label="Wicket-Taking Inns %"
                metric={cons.wicket_taking_innings_pct}
              />
              <DnaMetricCard label="Maiden Overs %" metric={cons.maiden_overs_pct} />
              <DnaMetricCard label="3W+ Haul Freq" metric={cons.three_wicket_innings_pct} />
              <DnaMetricCard label="5W+ Haul Freq" metric={cons.five_wicket_innings_pct} />
              <div className="cric-panel p-4 flex flex-col justify-between gap-2">
                <span className="text-xs font-medium text-slate-400">Recent 5 / 10 Spells</span>
                <div className="text-sm font-bold text-slate-100 tabular-nums-mono">
                  L5: {cons.last_5_innings_wickets ?? '—'} wkts (Econ{' '}
                  {cons.last_5_innings_economy?.toFixed(2) ?? '—'})
                </div>
                <div className="text-[11px] text-slate-400">
                  L10: {cons.last_10_innings_wickets ?? '—'} wkts · Full overs spells:{' '}
                  {cons.full_over_spells}
                </div>
              </div>
            </div>
          </div>

          {/* Multi-innings splits if present */}
          {data.innings_number_splits && data.innings_number_splits.length > 0 && (
            <div className="cric-card p-5 space-y-3">
              <h3 className="text-sm font-semibold text-slate-100">
                Multi-Innings Bowling Splits (1st–4th Innings)
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                {data.innings_number_splits.map((s) => (
                  <div
                    key={s.innings_number}
                    className="rounded-xl border border-sky-400/15 bg-navy-950/80 p-3.5"
                  >
                    <div className="text-xs font-semibold text-sky-300">{s.label}</div>
                    <div className="text-lg font-bold text-slate-100 tabular-nums-mono mt-1">
                      {s.wickets_or_dismissals} wickets
                    </div>
                    <div className="text-[11px] text-slate-400 mt-1">
                      {s.overs ?? '—'} ov · Avg{' '}
                      {s.average !== null && s.average !== undefined ? s.average.toFixed(2) : '—'} ·
                      Econ{' '}
                      {s.strike_rate_or_economy !== null && s.strike_rate_or_economy !== undefined
                        ? s.strike_rate_or_economy.toFixed(2)
                        : '—'}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <UnsupportedNoticesPanel notices={data.unsupported_metrics} />
        </div>
      )}
    </DnaSectionFrame>
  );
}

function MiniBox({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-sky-400/10 bg-navy-950/75 px-3 py-2">
      <div className="text-[11px] text-slate-400">{label}</div>
      <div className="text-sm font-semibold text-slate-100 tabular-nums-mono mt-0.5">{value}</div>
    </div>
  );
}
