import { useMemo, useState } from 'react';
import { CalendarRange, TrendingUp } from 'lucide-react';
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { CanonicalFormat, CareerEvolutionProfile, GenderParam } from '../../types/api';
import { formatCompactNumber } from '../../utils/formatters';
import { DataStatusBadge, DnaSectionFrame } from './DnaShared';

export function EvolutionTab({
  data,
  loading,
  error,
  onRetry,
  onSelectFormat,
  onSelectGender,
}: {
  data: CareerEvolutionProfile | null;
  loading: boolean;
  error: unknown;
  onRetry: () => void;
  onSelectFormat: (fmt: CanonicalFormat) => void;
  onSelectGender: (gender: GenderParam) => void;
}) {
  const [periodMode, setPeriodMode] = useState<'year' | 'season'>('year');
  const [chartRole, setChartRole] = useState<'batting' | 'bowling'>('batting');
  const [selectedFormat, setSelectedFormat] = useState<string>('ALL');

  const rawPoints =
    periodMode === 'year' ? data?.yearly_progression ?? [] : data?.season_progression ?? [];

  const availableFormats = useMemo(() => {
    const set = new Set<string>();
    for (const pt of rawPoints) set.add(pt.canonical_format);
    return Array.from(set);
  }, [rawPoints]);

  const effectiveFormat =
    selectedFormat !== 'ALL' && availableFormats.includes(selectedFormat)
      ? selectedFormat
      : availableFormats[0] ?? 'ALL';

  const displayPoints = useMemo(() => {
    if (effectiveFormat === 'ALL') return rawPoints;
    return rawPoints.filter((p) => p.canonical_format === effectiveFormat);
  }, [rawPoints, effectiveFormat]);

  const isEmpty =
    !data ||
    ((data.yearly_progression?.length ?? 0) === 0 && (data.season_progression?.length ?? 0) === 0);

  return (
    <DnaSectionFrame
      loading={loading}
      error={error}
      onRetry={onRetry}
      onSelectFormat={onSelectFormat}
      onSelectGender={onSelectGender}
      isEmpty={isEmpty}
      emptyTitle="No Chronological Progression Data"
      emptyMessage="No dated match deliveries are available to build year-wise or season-wise career progression."
    >
      {data && (
        <div className="space-y-5">
          {/* Controls bar */}
          <div className="cric-panel p-3.5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setPeriodMode('year')}
                className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold border transition ${
                  periodMode === 'year'
                    ? 'border-electric-400/50 bg-electric-500/20 text-white'
                    : 'border-sky-400/15 bg-navy-950/70 text-slate-300'
                }`}
              >
                <CalendarRange className="h-3.5 w-3.5 text-sky-400" />
                Year-wise ({data.yearly_progression.length})
              </button>
              <button
                type="button"
                onClick={() => setPeriodMode('season')}
                className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold border transition ${
                  periodMode === 'season'
                    ? 'border-electric-400/50 bg-electric-500/20 text-white'
                    : 'border-sky-400/15 bg-navy-950/70 text-slate-300'
                }`}
              >
                <CalendarRange className="h-3.5 w-3.5 text-sky-400" />
                Season-wise ({data.season_progression.length})
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {availableFormats.length > 1 && (
                <select
                  aria-label="Filter Progression Format"
                  value={effectiveFormat}
                  onChange={(e) => setSelectedFormat(e.target.value)}
                  className="cric-select text-xs"
                >
                  {availableFormats.map((fmt) => (
                    <option key={fmt} value={fmt}>
                      {fmt} Timeline
                    </option>
                  ))}
                </select>
              )}

              <div className="inline-flex rounded-xl border border-sky-400/15 bg-navy-950/80 p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setChartRole('batting')}
                  className={`rounded-lg px-3 py-1 font-medium transition ${
                    chartRole === 'batting' ? 'bg-electric-500/25 text-white' : 'text-slate-400'
                  }`}
                >
                  Batting Trend
                </button>
                <button
                  type="button"
                  onClick={() => setChartRole('bowling')}
                  className={`rounded-lg px-3 py-1 font-medium transition ${
                    chartRole === 'bowling' ? 'bg-electric-500/25 text-white' : 'text-slate-400'
                  }`}
                >
                  Bowling Trend
                </button>
              </div>
            </div>
          </div>

          {/* Recent vs Career Delta Cards */}
          {data.recent_vs_career.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
              {data.recent_vs_career.map((delta) => (
                <div
                  key={delta.canonical_format}
                  className="cric-card p-4 space-y-2.5 border-sky-400/20"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-sky-300">
                      {delta.canonical_format} · Recent ({delta.recent_period}) vs Career
                    </span>
                    <DataStatusBadge status={delta.data_status} />
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-xs">
                    <div className="rounded-lg bg-navy-950/80 p-2.5 border border-sky-400/10">
                      <div className="text-[10px] text-slate-400">Recent / Career Bat Avg</div>
                      <div className="font-bold text-slate-100 tabular-nums-mono mt-0.5">
                        {delta.recent_batting_avg?.toFixed(2) ?? '—'} vs{' '}
                        {delta.career_batting_avg?.toFixed(2) ?? '—'}
                      </div>
                      <div className="text-[10px] text-slate-400 mt-0.5">
                        SR {delta.recent_strike_rate?.toFixed(1) ?? '—'} vs{' '}
                        {delta.career_strike_rate?.toFixed(1) ?? '—'}
                      </div>
                    </div>
                    <div className="rounded-lg bg-navy-950/80 p-2.5 border border-sky-400/10">
                      <div className="text-[10px] text-slate-400">Recent / Career Econ</div>
                      <div className="font-bold text-slate-100 tabular-nums-mono mt-0.5">
                        {delta.recent_bowling_economy?.toFixed(2) ?? '—'} vs{' '}
                        {delta.career_bowling_economy?.toFixed(2) ?? '—'}
                      </div>
                      <div className="text-[10px] text-slate-400 mt-0.5">
                        SR {delta.recent_bowling_sr?.toFixed(1) ?? '—'} vs{' '}
                        {delta.career_bowling_sr?.toFixed(1) ?? '—'}
                      </div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Timeline Chart */}
          {displayPoints.length > 0 && (
            <div className="cric-card p-5 space-y-3 min-w-0">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <TrendingUp className="h-4 w-4 text-sky-400" />
                  <h3 className="text-sm font-semibold text-slate-100">
                    {effectiveFormat !== 'ALL' ? `${effectiveFormat} ` : ''}Chronological{' '}
                    {chartRole === 'batting' ? 'Runs & Strike Rate' : 'Wickets & Economy'}
                  </h3>
                </div>
                <span className="text-[11px] text-slate-400">Format-isolated progression</span>
              </div>

              <div className="h-64 min-h-[256px] w-full min-w-0">
                <ResponsiveContainer width="100%" height="100%" debounce={50}>
                  <ComposedChart
                    data={displayPoints.map((p) => ({
                      period: p.period,
                      primary: chartRole === 'batting' ? p.runs : p.wickets,
                      rate:
                        chartRole === 'batting'
                          ? p.strike_rate ?? 0
                          : p.bowling_economy ?? 0,
                    }))}
                    margin={{ top: 8, right: 4, left: -6, bottom: 4 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(56,189,248,0.12)" />
                    <XAxis dataKey="period" tick={{ fill: '#94a3b8', fontSize: 10 }} />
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
                      dataKey="primary"
                      name={chartRole === 'batting' ? 'Runs' : 'Wickets'}
                      fill="rgba(37,99,235,0.7)"
                      radius={[5, 5, 0, 0]}
                      maxBarSize={28}
                      isAnimationActive={false}
                    />
                    <Line
                      yAxisId="right"
                      type="monotone"
                      dataKey="rate"
                      name={chartRole === 'batting' ? 'Strike Rate' : 'Economy'}
                      stroke="#38bdf8"
                      strokeWidth={2.5}
                      dot={{ r: 3.5, fill: '#38bdf8' }}
                      isAnimationActive={false}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* Chronological table */}
          <div className="cric-card p-5 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-sky-400/15 text-[11px] uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Period</th>
                  <th className="py-2 px-3">Format</th>
                  <th className="py-2 px-3">Matches</th>
                  <th className="py-2 px-3">Bat Inns / Runs</th>
                  <th className="py-2 px-3">Bat Avg / SR</th>
                  <th className="py-2 px-3">50 / 100</th>
                  <th className="py-2 px-3">Overs / Wkts</th>
                  <th className="py-2 px-3">Bowl Econ</th>
                  <th className="py-2 pl-3">Sample</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-sky-400/10">
                {displayPoints.map((p) => (
                  <tr
                    key={`${p.period}-${p.canonical_format}-${p.period_type}`}
                    className="hover:bg-sky-500/5"
                  >
                    <td className="py-2.5 pr-3 font-semibold text-slate-100">{p.period}</td>
                    <td className="py-2.5 px-3 text-sky-300">{p.canonical_format}</td>
                    <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                      {p.matches_count}
                    </td>
                    <td className="py-2.5 px-3 tabular-nums-mono text-slate-100 font-medium">
                      {p.innings_batted} / {formatCompactNumber(p.runs)}
                    </td>
                    <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                      {p.batting_average?.toFixed(2) ?? '—'} / {p.strike_rate?.toFixed(1) ?? '—'}
                    </td>
                    <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                      {p.fifties} / {p.hundreds}
                    </td>
                    <td className="py-2.5 px-3 tabular-nums-mono text-slate-100">
                      {p.overs ?? '—'} / {p.wickets}
                    </td>
                    <td className="py-2.5 px-3 tabular-nums-mono text-sky-300">
                      {p.bowling_economy?.toFixed(2) ?? '—'}
                    </td>
                    <td className="py-2.5 pl-3">
                      <DataStatusBadge status={p.data_status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </DnaSectionFrame>
  );
}
