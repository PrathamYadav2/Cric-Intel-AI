import { useState } from 'react';
import { TrendingUp } from 'lucide-react';
import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { VenuePhaseItem, WhatIfSimulationResponse } from '../../types/api';
import { formatScore } from '../../utils/formatters';
import { CardSkeleton, EmptyStateCard, EstimateBadge } from '../common/StateCards';

interface ScoreProjectionCardProps {
  inn1Simulation: WhatIfSimulationResponse | null;
  actualInn1Score: number | null;
  venuePhases: VenuePhaseItem[];
  venueName: string | null;
  loading: boolean;
  unsupportedReason: string | null;
}

export function ScoreProjectionCard({
  inn1Simulation,
  actualInn1Score,
  venuePhases,
  venueName,
  loading,
  unsupportedReason,
}: ScoreProjectionCardProps) {
  const [viewMode, setViewMode] = useState<'projection' | 'phases'>('projection');

  if (loading) {
    return <CardSkeleton rows={4} heightClass="min-h-[380px]" />;
  }

  const pred = inn1Simulation?.baseline_prediction;
  const venuePar =
    typeof pred?.diagnostics?.venue_par_score === 'number'
      ? pred.diagnostics.venue_par_score
      : null;

  const hasProjection =
    pred?.projected_score_mean !== null && pred?.projected_score_mean !== undefined;

  const projectionBandData = hasProjection
    ? [
        {
          stage: 'P25 Low',
          band: [pred?.projected_score_p25 ?? 0, pred?.projected_score_p75 ?? 0],
          estimate: pred?.projected_score_p25 ?? 0,
        },
        {
          stage: 'Mean Est.',
          band: [pred?.projected_score_p25 ?? 0, pred?.projected_score_p75 ?? 0],
          estimate: pred?.projected_score_mean ?? 0,
        },
        {
          stage: 'P75 High',
          band: [pred?.projected_score_p25 ?? 0, pred?.projected_score_p75 ?? 0],
          estimate: pred?.projected_score_p75 ?? 0,
        },
      ]
    : [];

  const allValues = [
    ...(hasProjection
      ? [
          pred?.projected_score_p25 ?? 0,
          pred?.projected_score_mean ?? 0,
          pred?.projected_score_p75 ?? 0,
        ]
      : []),
    ...(venuePar !== null ? [venuePar] : []),
    ...(actualInn1Score !== null ? [actualInn1Score] : []),
  ];
  const minDomain = allValues.length
    ? Math.max(0, Math.floor((Math.min(...allValues) - 18) / 10) * 10)
    : 0;
  const maxDomain = allValues.length
    ? Math.ceil((Math.max(...allValues) + 18) / 10) * 10
    : 220;

  const phaseChartData = venuePhases.map((p) => ({
    phase: p.phase.replace(/_/g, ' '),
    runRate: p.run_rate ?? 0,
  }));

  return (
    <section
      aria-label="Score Projection Chart"
      className="cric-card-glow p-4 sm:p-5 flex flex-col justify-between gap-3 h-full"
    >
      {/* Header + Estimate Badge */}
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <TrendingUp className="h-4 w-4 text-sky-400 shrink-0" />
            Score Projection
          </h2>
          <p className="text-[11px] text-slate-400 mt-0.5 truncate">
            {venueName || '1st-innings projection confidence band'}
          </p>
        </div>

        <EstimateBadge label="P25–P75 Est." />
      </div>

      {/* Inline View Switcher + Actual Recorded Pill */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div
          role="tablist"
          aria-label="Score projection view"
          className="inline-flex rounded-xl border border-sky-400/20 bg-navy-950/90 p-0.5"
        >
          <button
            type="button"
            role="tab"
            aria-selected={viewMode === 'projection'}
            onClick={() => setViewMode('projection')}
            className={`rounded-lg px-2.5 py-1 text-[11px] font-medium transition ${
              viewMode === 'projection'
                ? 'bg-electric-600/35 text-sky-200 border border-sky-400/35'
                : 'text-slate-400 hover:text-slate-200 border border-transparent'
            }`}
          >
            Projection
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={viewMode === 'phases'}
            onClick={() => setViewMode('phases')}
            className={`rounded-lg px-2.5 py-1 text-[11px] font-medium transition ${
              viewMode === 'phases'
                ? 'bg-electric-600/35 text-sky-200 border border-sky-400/35'
                : 'text-slate-400 hover:text-slate-200 border border-transparent'
            }`}
          >
            Venue Phases ({phaseChartData.length})
          </button>
        </div>

        {actualInn1Score !== null && (
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-400/35 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-300 tabular-nums-mono">
            Actual 1st Inn: {actualInn1Score}
          </span>
        )}
      </div>

      {unsupportedReason ? (
        <EmptyStateCard
          title="Projection unsupported for this cohort"
          message={unsupportedReason}
        />
      ) : viewMode === 'projection' ? (
        hasProjection ? (
          <>
            {/* Compact Metric Strip */}
            <div className="grid grid-cols-4 gap-1.5">
              <div className="rounded-xl border border-sky-400/10 bg-navy-950/80 px-2.5 py-1.5">
                <div className="text-[9px] uppercase tracking-wider text-slate-400">P25 Est.</div>
                <div className="text-sm font-bold text-slate-200 tabular-nums-mono">
                  {formatScore(pred?.projected_score_p25, 0)}
                </div>
              </div>
              <div className="rounded-xl border border-sky-400/40 bg-electric-600/20 px-2.5 py-1.5">
                <div className="text-[9px] uppercase tracking-wider text-sky-300">Mean Est.</div>
                <div className="text-sm font-extrabold text-white tabular-nums-mono">
                  {formatScore(pred?.projected_score_mean, 0)}
                </div>
              </div>
              <div className="rounded-xl border border-sky-400/10 bg-navy-950/80 px-2.5 py-1.5">
                <div className="text-[9px] uppercase tracking-wider text-slate-400">P75 Est.</div>
                <div className="text-sm font-bold text-slate-200 tabular-nums-mono">
                  {formatScore(pred?.projected_score_p75, 0)}
                </div>
              </div>
              <div className="rounded-xl border border-emerald-400/30 bg-emerald-950/35 px-2.5 py-1.5">
                <div className="text-[9px] uppercase tracking-wider text-emerald-300">Actual</div>
                <div className="text-sm font-bold text-emerald-200 tabular-nums-mono">
                  {actualInn1Score !== null ? actualInn1Score : '—'}
                </div>
              </div>
            </div>

            {/* Prominent Projection Chart */}
            <div className="h-52 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart
                  data={projectionBandData}
                  margin={{ top: 12, right: 16, left: -14, bottom: 2 }}
                >
                  <defs>
                    <linearGradient id="scoreBandFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#38BDF8" stopOpacity={0.42} />
                      <stop offset="95%" stopColor="#2563EB" stopOpacity={0.08} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(56,189,248,0.12)" />
                  <XAxis
                    dataKey="stage"
                    tick={{ fill: '#CBD5E1', fontSize: 11 }}
                    axisLine={{ stroke: 'rgba(56,189,248,0.2)' }}
                    tickLine={false}
                  />
                  <YAxis
                    domain={[minDomain, maxDomain]}
                    tick={{ fill: '#94A3B8', fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#070C1B',
                      borderColor: 'rgba(56,189,248,0.35)',
                      borderRadius: '12px',
                      fontSize: '12px',
                      color: '#F1F5F9',
                    }}
                  />
                  {venuePar !== null && (
                    <ReferenceLine
                      y={venuePar}
                      stroke="#38BDF8"
                      strokeDasharray="4 4"
                      label={{
                        value: `Par ${Math.round(venuePar)}`,
                        fill: '#38BDF8',
                        fontSize: 10,
                        position: 'insideTopRight',
                      }}
                    />
                  )}
                  {actualInn1Score !== null && (
                    <ReferenceLine
                      y={actualInn1Score}
                      stroke="#34D399"
                      strokeDasharray="3 3"
                      label={{
                        value: `Actual ${actualInn1Score}`,
                        fill: '#34D399',
                        fontSize: 10,
                        position: 'insideBottomRight',
                      }}
                    />
                  )}
                  <Area
                    type="monotone"
                    dataKey="band"
                    name="P25–P75 Confidence Band"
                    stroke="none"
                    fill="url(#scoreBandFill)"
                    isAnimationActive={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="estimate"
                    name="Model Estimate"
                    stroke="#38BDF8"
                    strokeWidth={3}
                    dot={{ r: 5, fill: '#38BDF8', stroke: '#050814', strokeWidth: 2 }}
                    isAnimationActive={false}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>

            <div className="pt-2 border-t border-sky-400/10 flex items-center justify-between text-[10px] text-slate-400">
              <span>
                Venue Par:{' '}
                <strong className="text-sky-300 font-mono">
                  {venuePar !== null ? formatScore(venuePar, 0) : '—'}
                </strong>
              </span>
              <span className="text-slate-500">Dashed green = actual · Blue band = P25–P75</span>
            </div>
          </>
        ) : (
          <EmptyStateCard
            title="No projection available"
            message="Select a match with 1st-innings data to inspect score projections."
          />
        )
      ) : phaseChartData.length > 0 ? (
        <div className="h-64 w-full my-auto">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart
              data={phaseChartData}
              margin={{ top: 10, right: 12, left: -14, bottom: 0 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(56,189,248,0.12)" />
              <XAxis
                dataKey="phase"
                tick={{ fill: '#CBD5E1', fontSize: 11 }}
                axisLine={{ stroke: 'rgba(56,189,248,0.2)' }}
                tickLine={false}
              />
              <YAxis
                tick={{ fill: '#94A3B8', fontSize: 11 }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#070C1B',
                  borderColor: 'rgba(56,189,248,0.35)',
                  borderRadius: '12px',
                  fontSize: '12px',
                  color: '#F1F5F9',
                }}
                formatter={(value: number) => [`${value.toFixed(2)} RPO`, 'Run Rate']}
              />
              <Bar
                dataKey="runRate"
                name="Run Rate"
                fill="#0EA5E9"
                radius={[6, 6, 0, 0]}
                barSize={34}
                isAnimationActive={false}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <EmptyStateCard
          title="No phase run rates available"
          message="No completed normal-match phase data at this venue for the selected filter."
        />
      )}
    </section>
  );
}
