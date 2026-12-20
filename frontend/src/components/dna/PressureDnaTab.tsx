import { AlertCircle, Info, Shield, Sparkles, TrendingUp } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type {
  CanonicalFormat,
  GenderParam,
  PressureDNAProfile,
  PressureSituationSplit,
} from '../../types/api';
import { EstimateBadge } from '../common/StateCards';
import { DataStatusBadge, DnaSectionFrame } from './DnaShared';

export function PressureDnaTab({
  data,
  loading,
  error,
  onRetry,
  onSelectFormat,
  onSelectGender,
}: {
  data: PressureDNAProfile | null;
  loading: boolean;
  error: unknown;
  onRetry: () => void;
  onSelectFormat: (fmt: CanonicalFormat) => void;
  onSelectGender: (gender: GenderParam) => void;
}) {
  const hasAny =
    Boolean(data?.batting_situations.length) ||
    Boolean(data?.bowling_situations.length) ||
    Boolean(data?.pressure_classifications.length);

  return (
    <DnaSectionFrame
      loading={loading}
      error={error}
      onRetry={onRetry}
      onSelectFormat={onSelectFormat}
      onSelectGender={onSelectGender}
      isEmpty={!hasAny}
      emptyTitle="Insufficient Pressure Context Data"
      emptyMessage="No situational or chase/defense splits are available for this player under the active cohort."
    >
      {data && (
        <div className="space-y-5">
          {/* Methodological Transparency Notice */}
          <div className="cric-panel border-sky-400/25 bg-sky-500/5 px-4 py-3 text-xs text-slate-300 flex items-start gap-2.5">
            <Info className="h-4 w-4 text-sky-400 shrink-0 mt-0.5" />
            <div>
              <span className="font-semibold text-sky-200">
                Retrospective Match Context vs Pre-Match Prediction:
              </span>{' '}
              Outcome-grouped rows (e.g., successful vs unsuccessful chases, close matches) are{' '}
              <strong className="text-slate-100">retrospective historical splits</strong> using
              completed match outcomes for descriptive evaluation only — not pre-match predictive
              features.
            </div>
          </div>

          {/* Heuristic Pressure Classification Tags */}
          {data.pressure_classifications.length > 0 && (
            <div className="cric-card p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-sky-400" />
                  <h2 className="text-sm font-semibold text-slate-100">
                    Situational Pressure Indicators (Rule-Based Heuristics)
                  </h2>
                </div>
                <EstimateBadge label="Heuristic Tags" />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                {data.pressure_classifications.map((tag) => (
                  <div
                    key={tag.tag_key}
                    className={`rounded-xl border p-4 space-y-2 ${
                      tag.label_granted
                        ? 'border-electric-400/35 bg-electric-500/10'
                        : 'border-slate-700/60 bg-navy-950/75'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="text-xs font-semibold text-slate-100">{tag.label}</div>
                        <div className="text-[10px] uppercase tracking-wider text-slate-400 mt-0.5">
                          {tag.role} · Confidence: {tag.confidence.replace('_', ' ')}
                        </div>
                      </div>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-medium border ${
                          tag.label_granted
                            ? 'border-emerald-400/30 bg-emerald-500/15 text-emerald-300'
                            : 'border-slate-600/40 bg-slate-800/80 text-slate-300'
                        }`}
                      >
                        {tag.label_granted ? 'Qualified' : 'Not Triggered'}
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-300 leading-relaxed">{tag.rule_summary}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Batting Situations Comparison */}
          {data.batting_situations.length > 0 && (
            <SituationSection
              title="Batting Pressure Splits"
              icon={<TrendingUp className="h-4 w-4 text-sky-400" />}
              rows={data.batting_situations}
              rateLabel="Strike Rate"
              role="batting"
            />
          )}

          {/* Bowling Situations Comparison */}
          {data.bowling_situations.length > 0 && (
            <SituationSection
              title="Bowling Pressure Splits"
              icon={<Shield className="h-4 w-4 text-sky-400" />}
              rows={data.bowling_situations}
              rateLabel="Economy"
              role="bowling"
            />
          )}
        </div>
      )}
    </DnaSectionFrame>
  );
}

function SituationSection({
  title,
  icon,
  rows,
  rateLabel,
  role,
}: {
  title: string;
  icon: React.ReactNode;
  rows: PressureSituationSplit[];
  rateLabel: string;
  role: 'batting' | 'bowling';
}) {
  const chartData = rows
    .filter((r) => r.strike_rate_or_economy !== null && r.strike_rate_or_economy !== undefined)
    .map((r) => ({
      name: r.label.length > 22 ? `${r.label.slice(0, 20)}…` : r.label,
      fullLabel: r.label,
      rate: r.strike_rate_or_economy ?? 0,
      avg: r.average ?? 0,
      inns: r.innings_count,
    }));

  return (
    <div className="cric-card p-5 space-y-4 min-w-0">
      <div className="flex items-center gap-2">
        {icon}
        <h3 className="text-sm font-semibold text-slate-100">{title}</h3>
      </div>

      {chartData.length > 0 && (
        <div className="h-56 min-h-[224px] w-full min-w-0">
          <ResponsiveContainer width="100%" height="100%" debounce={50}>
            <BarChart data={chartData} margin={{ top: 8, right: 12, left: -6, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(56,189,248,0.12)" />
              <XAxis dataKey="name" tick={{ fill: '#94a3b8', fontSize: 10 }} />
              <YAxis width={36} tick={{ fill: '#94a3b8', fontSize: 11 }} />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#070f24',
                  border: '1px solid rgba(56,189,248,0.3)',
                  borderRadius: '0.75rem',
                  fontSize: '12px',
                }}
                formatter={(val: number, _name, props) => [
                  `${val.toFixed(2)} (${props.payload.inns} inns)`,
                  rateLabel,
                ]}
              />
              <Bar
                dataKey="rate"
                fill={role === 'batting' ? '#38bdf8' : '#60a5fa'}
                radius={[6, 6, 0, 0]}
                maxBarSize={36}
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-sky-400/15 text-[11px] uppercase tracking-wider text-slate-400">
            <tr>
              <th className="py-2 pr-3">Situation</th>
              <th className="py-2 px-3">Type</th>
              <th className="py-2 px-3">Matches / Inns</th>
              <th className="py-2 px-3">
                {role === 'batting' ? 'Runs (Balls)' : 'Overs / Wkts'}
              </th>
              <th className="py-2 px-3">Avg</th>
              <th className="py-2 px-3">{rateLabel}</th>
              <th className="py-2 pl-3">Sample</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-sky-400/10">
            {rows.map((r) => (
              <tr key={r.situation_key} className="hover:bg-sky-500/5 align-top">
                <td className="py-2.5 pr-3">
                  <div className="font-medium text-slate-100">{r.label}</div>
                  <div className="text-[11px] text-slate-400 mt-0.5">{r.rule_definition}</div>
                  {r.sample_warning && (
                    <div className="inline-flex items-center gap-1 text-[10px] text-amber-300 mt-1">
                      <AlertCircle className="h-3 w-3" />
                      {r.sample_warning}
                    </div>
                  )}
                </td>
                <td className="py-2.5 px-3">
                  {r.is_retrospective_outcome ? (
                    <span className="rounded-full border border-purple-400/30 bg-purple-500/10 px-2 py-0.5 text-[10px] text-purple-200 whitespace-nowrap">
                      Retrospective Outcome
                    </span>
                  ) : (
                    <span className="rounded-full border border-sky-400/25 bg-sky-500/10 px-2 py-0.5 text-[10px] text-sky-200 whitespace-nowrap">
                      Situational Split
                    </span>
                  )}
                </td>
                <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                  {r.matches_count} / {r.innings_count}
                </td>
                <td className="py-2.5 px-3 tabular-nums-mono text-slate-100 font-medium">
                  {role === 'batting'
                    ? `${r.runs} (${r.balls_or_legal_balls})`
                    : `${r.overs ?? '—'} / ${r.wickets_or_dismissals}`}
                </td>
                <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                  {r.average !== null && r.average !== undefined ? r.average.toFixed(2) : '—'}
                </td>
                <td className="py-2.5 px-3 tabular-nums-mono text-sky-300 font-medium">
                  {r.strike_rate_or_economy !== null && r.strike_rate_or_economy !== undefined
                    ? r.strike_rate_or_economy.toFixed(2)
                    : '—'}
                </td>
                <td className="py-2.5 pl-3">
                  <DataStatusBadge status={r.data_status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
