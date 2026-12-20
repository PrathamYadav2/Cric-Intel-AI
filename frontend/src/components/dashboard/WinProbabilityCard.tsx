import { AlertCircle, ShieldAlert } from 'lucide-react';
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import type { WhatIfSimulationResponse } from '../../types/api';
import { formatProbPct } from '../../utils/formatters';
import { CardSkeleton, EmptyStateCard, EstimateBadge } from '../common/StateCards';
import { TeamBadge } from '../common/TeamBadge';

interface WinProbabilityCardProps {
  simulation: WhatIfSimulationResponse | null;
  battingTeamName: string;
  bowlingTeamName: string;
  stateSummary: string | null;
  loading: boolean;
  error: string | null;
  unsupportedReason: string | null;
}

export function WinProbabilityCard({
  simulation,
  battingTeamName,
  bowlingTeamName,
  stateSummary,
  loading,
  error,
  unsupportedReason,
}: WinProbabilityCardProps) {
  if (loading) {
    return <CardSkeleton rows={4} heightClass="min-h-[380px]" />;
  }

  return (
    <section
      aria-label="Win Probability Visualization"
      className="cric-card-glow p-4 sm:p-5 flex flex-col justify-between gap-3 h-full"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 className="text-base font-semibold text-white">Win Probability Model</h2>
          <p className="text-[11px] text-slate-400 mt-0.5 leading-snug">
            {stateSummary || 'Calibrated match-state outcome probabilities'}
          </p>
        </div>
        <EstimateBadge label="ML Estimate" />
      </div>

      {unsupportedReason ? (
        <div className="rounded-xl border border-amber-400/25 bg-amber-950/20 p-4 text-xs text-amber-200 space-y-1.5 my-auto">
          <div className="flex items-center gap-2 font-semibold">
            <ShieldAlert className="h-4 w-4 text-amber-400 shrink-0" />
            <span>Model Unavailable for Cohort</span>
          </div>
          <p className="text-amber-100/80 leading-relaxed">{unsupportedReason}</p>
        </div>
      ) : error ? (
        <div className="rounded-xl border border-rose-400/25 bg-rose-950/20 p-4 text-xs text-rose-200 flex items-start gap-2 my-auto">
          <AlertCircle className="h-4 w-4 text-rose-400 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      ) : !simulation ? (
        <EmptyStateCard
          title="No probability state loaded"
          message="Select a match with recorded innings data to run the Phase 5 win-probability model."
        />
      ) : (
        <>
          {(() => {
            const base = simulation.baseline_prediction;
            const batProb = base.batting_team_win_probability ?? 0;
            const bowlProb = base.bowling_team_win_probability ?? 0;
            const drawProb = base.draw_probability ?? null;
            const hasDraw = drawProb !== null && drawProb !== undefined;

            const slices = [
              {
                name: battingTeamName,
                value: Number((batProb * 100).toFixed(1)),
                color: '#38BDF8',
              },
              {
                name: bowlingTeamName,
                value: Number((bowlProb * 100).toFixed(1)),
                color: '#2563EB',
              },
              ...(hasDraw
                ? [
                    {
                      name: 'Draw',
                      value: Number(((drawProb ?? 0) * 100).toFixed(1)),
                      color: '#64748B',
                    },
                  ]
                : []),
            ];

            const leader =
              batProb >= bowlProb
                ? { name: battingTeamName, pct: formatProbPct(batProb, 1) }
                : { name: bowlingTeamName, pct: formatProbPct(bowlProb, 1) };

            return (
              <>
                {/* Centered Circular Donut Ring */}
                <div className="relative h-44 w-full flex items-center justify-center my-1">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={slices}
                        dataKey="value"
                        nameKey="name"
                        cx="50%"
                        cy="50%"
                        innerRadius={56}
                        outerRadius={78}
                        paddingAngle={3}
                        startAngle={90}
                        endAngle={-270}
                        stroke="none"
                        isAnimationActive={false}
                      >
                        {slices.map((s) => (
                          <Cell key={s.name} fill={s.color} />
                        ))}
                      </Pie>
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#070C1B',
                          borderColor: 'rgba(56,189,248,0.35)',
                          borderRadius: '12px',
                          fontSize: '12px',
                          color: '#F1F5F9',
                        }}
                        formatter={(val: number) => [`${val}%`, 'Win Prob']}
                      />
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center px-4">
                    <span className="text-2xl font-extrabold text-white tabular-nums-mono leading-none">
                      {leader.pct}
                    </span>
                    <span className="mt-1 text-[10px] font-semibold text-sky-300 truncate max-w-[100px]">
                      {leader.name}
                    </span>
                  </div>
                </div>

                {/* Team Comparison Bars */}
                <div className="space-y-2">
                  {[
                    {
                      name: battingTeamName,
                      role: '1st Inn Batting',
                      prob: batProb,
                      barColor: 'bg-sky-400',
                      textColor: 'text-sky-300',
                    },
                    {
                      name: bowlingTeamName,
                      role: 'Bowling / Chasing',
                      prob: bowlProb,
                      barColor: 'bg-electric-600',
                      textColor: 'text-blue-300',
                    },
                  ].map((item) => (
                    <div key={item.name} className="cric-panel px-3 py-2 space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 min-w-0">
                          <TeamBadge teamName={item.name} size="sm" />
                          <div className="min-w-0">
                            <div className="text-xs font-semibold text-white truncate">
                              {item.name}
                            </div>
                            <div className="text-[10px] text-slate-400">{item.role}</div>
                          </div>
                        </div>
                        <span
                          className={`text-sm font-bold ${item.textColor} tabular-nums-mono shrink-0`}
                        >
                          {formatProbPct(item.prob, 1)}
                        </span>
                      </div>
                      <div className="h-1.5 w-full rounded-full bg-navy-900 overflow-hidden">
                        <div
                          className={`h-full rounded-full ${item.barColor}`}
                          style={{ width: `${Math.min(100, Math.max(2, item.prob * 100))}%` }}
                        />
                      </div>
                    </div>
                  ))}

                  {hasDraw && (
                    <div className="cric-panel px-3 py-1.5 flex items-center justify-between text-xs">
                      <span className="text-slate-400">Draw Probability</span>
                      <span className="font-bold text-slate-200 tabular-nums-mono">
                        {formatProbPct(drawProb, 1)}
                      </span>
                    </div>
                  )}
                </div>

                {/* Secondary Model & Provenance Footer */}
                <div className="pt-2 border-t border-sky-400/10 flex flex-wrap items-center justify-between gap-2 text-[10px] text-slate-500">
                  <span className="font-mono truncate max-w-[205px]">
                    {simulation.models_used
                      .map((m) => `${m.model_id} v${m.model_version}`)
                      .join(' · ') || 'heuristic'}
                  </span>
                  {simulation.scenario_comparison?.batting_team_win_prob_delta !== null &&
                    simulation.scenario_comparison?.batting_team_win_prob_delta !== undefined && (
                      <span className="text-sky-300/90 tabular-nums-mono">
                        Tempo Δ:{' '}
                        {(simulation.scenario_comparison.batting_team_win_prob_delta * 100 >= 0
                          ? '+'
                          : '') +
                          (simulation.scenario_comparison.batting_team_win_prob_delta * 100).toFixed(
                            1,
                          )}
                        %
                      </span>
                    )}
                </div>
              </>
            );
          })()}
        </>
      )}
    </section>
  );
}
