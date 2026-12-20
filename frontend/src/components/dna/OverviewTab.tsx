import { Activity, AlertTriangle, ArrowUpRight, Layers, Shield, TrendingUp } from 'lucide-react';
import type { CanonicalFormat, PlayerDNAProfile } from '../../types/api';
import { formatCompactNumber, formatScore } from '../../utils/formatters';
import { DnaSectionFrame } from './DnaShared';

export function OverviewTab({
  overview,
  loading,
  error,
  onRetry,
  onSelectFormat,
  onSelectGender,
}: {
  overview: PlayerDNAProfile | null;
  loading: boolean;
  error: unknown;
  onRetry: () => void;
  onSelectFormat: (fmt: CanonicalFormat) => void;
  onSelectGender: (gender: 'male' | 'female') => void;
}) {
  const bat = overview?.career_batting ?? null;
  const bowl = overview?.career_bowling ?? null;
  const isEmpty = !overview || (!bat && !bowl && !(overview.format_breakdown?.length));

  return (
    <DnaSectionFrame
      loading={loading}
      error={error}
      onRetry={onRetry}
      onSelectFormat={onSelectFormat}
      onSelectGender={onSelectGender}
      isEmpty={isEmpty}
      emptyTitle="No Recorded Career Deliveries"
      emptyMessage="No batting or bowling records match this player under the active cohort filters."
    >
      {overview && (
        <div className="space-y-5">
          {/* Low sample notices if applicable */}
          {(bat?.sample_warning || bowl?.sample_warning) && (
            <div className="cric-panel border-amber-400/25 bg-amber-500/5 px-4 py-3 text-xs text-amber-200 flex items-start gap-2.5">
              <AlertTriangle className="h-4 w-4 text-amber-300 shrink-0 mt-0.5" />
              <div className="space-y-1">
                {bat?.sample_warning && <p>Batting sample note: {bat.sample_warning}</p>}
                {bowl?.sample_warning && <p>Bowling sample note: {bowl.sample_warning}</p>}
              </div>
            </div>
          )}

          {/* Career Summary Grid */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
            {/* Batting Career Card */}
            <div className="cric-card p-5 space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <TrendingUp className="h-4 w-4 text-sky-400" />
                  <h2 className="text-sm font-semibold text-slate-100">Career Batting Summary</h2>
                </div>
                {bat?.is_low_sample && (
                  <span className="rounded-full border border-amber-400/30 bg-amber-500/10 px-2 py-0.5 text-[10px] text-amber-200">
                    Low Sample
                  </span>
                )}
              </div>

              {bat ? (
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                  <StatBox label="Runs" value={formatCompactNumber(bat.runs)} />
                  <StatBox label="Innings (NO)" value={`${bat.innings_batted} (${bat.not_outs})`} />
                  <StatBox
                    label="Average"
                    value={bat.average !== null && bat.average !== undefined ? bat.average.toFixed(2) : '—'}
                  />
                  <StatBox
                    label="Strike Rate"
                    value={
                      bat.strike_rate !== null && bat.strike_rate !== undefined
                        ? bat.strike_rate.toFixed(2)
                        : '—'
                    }
                  />
                  <StatBox
                    label="High Score"
                    value={
                      bat.highest_score !== null && bat.highest_score !== undefined
                        ? String(bat.highest_score)
                        : '—'
                    }
                  />
                  <StatBox
                    label="50s / 100s"
                    value={`${bat.fifties ?? 0} / ${bat.hundreds ?? 0}`}
                  />
                  <StatBox label="4s / 6s" value={`${bat.fours} / ${bat.sixes}`} />
                  <StatBox
                    label="Boundary Run %"
                    value={
                      bat.boundary_runs_pct !== null && bat.boundary_runs_pct !== undefined
                        ? `${bat.boundary_runs_pct.toFixed(1)}%`
                        : '—'
                    }
                  />
                  <StatBox
                    label="Dot Ball %"
                    value={
                      bat.dot_pct !== null && bat.dot_pct !== undefined
                        ? `${bat.dot_pct.toFixed(1)}%`
                        : '—'
                    }
                  />
                </div>
              ) : (
                <p className="text-xs text-slate-400 py-4">
                  No batting deliveries recorded for the current filter selection.
                </p>
              )}
            </div>

            {/* Bowling Career Card */}
            <div className="cric-card p-5 space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Activity className="h-4 w-4 text-sky-400" />
                  <h2 className="text-sm font-semibold text-slate-100">Career Bowling Summary</h2>
                </div>
                {bowl?.is_low_sample && (
                  <span className="rounded-full border border-amber-400/30 bg-amber-500/10 px-2 py-0.5 text-[10px] text-amber-200">
                    Low Sample
                  </span>
                )}
              </div>

              {bowl ? (
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                  <StatBox label="Wickets" value={formatCompactNumber(bowl.wickets)} />
                  <StatBox label="Overs (Inns)" value={`${bowl.overs} (${bowl.innings_bowled})`} />
                  <StatBox
                    label="Economy"
                    value={bowl.economy !== null && bowl.economy !== undefined ? bowl.economy.toFixed(2) : '—'}
                  />
                  <StatBox
                    label="Bowling Avg"
                    value={
                      bowl.bowling_average !== null && bowl.bowling_average !== undefined
                        ? bowl.bowling_average.toFixed(2)
                        : '—'
                    }
                  />
                  <StatBox
                    label="Strike Rate"
                    value={
                      bowl.bowling_strike_rate !== null && bowl.bowling_strike_rate !== undefined
                        ? bowl.bowling_strike_rate.toFixed(1)
                        : '—'
                    }
                  />
                  <StatBox
                    label="Dot Ball %"
                    value={bowl.dot_pct !== null && bowl.dot_pct !== undefined ? `${bowl.dot_pct.toFixed(1)}%` : '—'}
                  />
                  <StatBox label="Maidens / 5W" value={`${bowl.maidens ?? 0} / ${bowl.five_wicket_hauls ?? 0}`} />
                  <StatBox label="Runs Conceded" value={formatCompactNumber(bowl.runs_conceded)} />
                  <StatBox label="Wides / No-Balls" value={`${bowl.wides} / ${bowl.noballs}`} />
                </div>
              ) : (
                <p className="text-xs text-slate-400 py-4">
                  No bowling deliveries recorded for the current filter selection.
                </p>
              )}
            </div>
          </div>

          {/* Multi-format breakdown matrix */}
          {overview.format_breakdown && overview.format_breakdown.length > 0 && (
            <div className="cric-card p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Layers className="h-4 w-4 text-sky-400" />
                  <h2 className="text-sm font-semibold text-slate-100">Format Breakdown Matrix</h2>
                </div>
                <span className="text-[11px] text-slate-400">
                  Red-ball and white-ball formats remain isolated per cohort
                </span>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-sky-400/15 text-[11px] uppercase tracking-wider text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Format</th>
                      <th className="py-2 px-3">Bat Inns</th>
                      <th className="py-2 px-3">Runs (HS)</th>
                      <th className="py-2 px-3">Bat Avg / SR</th>
                      <th className="py-2 px-3">50 / 100</th>
                      <th className="py-2 px-3">Bowl Inns</th>
                      <th className="py-2 px-3">Overs / Wkts</th>
                      <th className="py-2 px-3">Econ / Bowl Avg</th>
                      <th className="py-2 pl-3 text-right">Inspect</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-sky-400/10">
                    {overview.format_breakdown.map((row) => {
                      const b = row.batting;
                      const bw = row.bowling;
                      return (
                        <tr key={row.canonical_format} className="hover:bg-sky-500/5 transition">
                          <td className="py-2.5 pr-3 font-semibold text-sky-300">
                            {row.canonical_format}
                          </td>
                          <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                            {b ? b.innings_batted : '—'}
                          </td>
                          <td className="py-2.5 px-3 tabular-nums-mono text-slate-100 font-medium">
                            {b
                              ? `${formatCompactNumber(b.runs)} (${b.highest_score ?? '—'})`
                              : '—'}
                          </td>
                          <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                            {b
                              ? `${b.average !== null && b.average !== undefined ? b.average.toFixed(2) : '—'} / ${b.strike_rate !== null && b.strike_rate !== undefined ? b.strike_rate.toFixed(1) : '—'}`
                              : '—'}
                          </td>
                          <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                            {b ? `${b.fifties ?? 0} / ${b.hundreds ?? 0}` : '—'}
                          </td>
                          <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                            {bw ? bw.innings_bowled : '—'}
                          </td>
                          <td className="py-2.5 px-3 tabular-nums-mono text-slate-100 font-medium">
                            {bw ? `${bw.overs} / ${formatScore(bw.wickets)}` : '—'}
                          </td>
                          <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                            {bw
                              ? `${bw.economy !== null && bw.economy !== undefined ? bw.economy.toFixed(2) : '—'} / ${bw.bowling_average !== null && bw.bowling_average !== undefined ? bw.bowling_average.toFixed(2) : '—'}`
                              : '—'}
                          </td>
                          <td className="py-2.5 pl-3 text-right">
                            <button
                              type="button"
                              onClick={() => onSelectFormat(row.canonical_format as CanonicalFormat)}
                              className="inline-flex items-center gap-1 rounded-lg border border-sky-400/25 bg-navy-950 px-2.5 py-1 text-[11px] font-medium text-sky-300 hover:border-sky-400/50 hover:text-white transition"
                            >
                              Isolate
                              <ArrowUpRight className="h-3 w-3" />
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Phase snapshot when available */}
          {(overview.phase_batting.length > 0 || overview.phase_bowling.length > 0) && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {overview.phase_batting.length > 0 && (
                <div className="cric-panel p-4 space-y-2.5">
                  <div className="flex items-center gap-2 text-xs font-semibold text-slate-200">
                    <Shield className="h-3.5 w-3.5 text-sky-400" />
                    Overview Batting Phase Splits
                  </div>
                  <div className="space-y-2">
                    {overview.phase_batting.map((p) => (
                      <div
                        key={p.phase}
                        className="flex items-center justify-between rounded-lg bg-navy-950/70 px-3 py-2 text-xs border border-sky-400/10"
                      >
                        <span className="font-medium text-slate-200 capitalize">{p.phase}</span>
                        <span className="tabular-nums-mono text-slate-300">
                          {p.runs} runs ({p.balls_faced}b) · SR{' '}
                          {p.strike_rate !== null && p.strike_rate !== undefined
                            ? p.strike_rate.toFixed(1)
                            : '—'}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {overview.phase_bowling.length > 0 && (
                <div className="cric-panel p-4 space-y-2.5">
                  <div className="flex items-center gap-2 text-xs font-semibold text-slate-200">
                    <Shield className="h-3.5 w-3.5 text-sky-400" />
                    Overview Bowling Phase Splits
                  </div>
                  <div className="space-y-2">
                    {overview.phase_bowling.map((p) => (
                      <div
                        key={p.phase}
                        className="flex items-center justify-between rounded-lg bg-navy-950/70 px-3 py-2 text-xs border border-sky-400/10"
                      >
                        <span className="font-medium text-slate-200 capitalize">{p.phase}</span>
                        <span className="tabular-nums-mono text-slate-300">
                          {p.overs} ov · {p.wickets} wkts · Econ{' '}
                          {p.economy !== null && p.economy !== undefined
                            ? p.economy.toFixed(2)
                            : '—'}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </DnaSectionFrame>
  );
}

function StatBox({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-sky-400/10 bg-navy-950/75 px-3 py-2.5">
      <div className="text-[11px] text-slate-400">{label}</div>
      <div className="text-base font-bold text-slate-100 tabular-nums-mono mt-0.5">{value}</div>
    </div>
  );
}
