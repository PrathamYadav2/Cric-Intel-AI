import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Cpu,
  Database,
  Eye,
  Info,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ApiClientError } from '../../api/client';
import type {
  CounterfactualExplanationResult,
  ExplainerUnsupportedGap,
  ModelExplanationResult,
  ProvenanceInfo,
} from '../../types/api';
import { ErrorStateCard } from '../common/StateCards';
import {
  HeuristicProxyBadge,
  SimulatorEstimateBadge,
  UnsupportedCohortCard,
} from '../simulator/SimulatorShared';

export function ObservedBadge({ label = 'Observed Historical Data' }: { label?: string }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-emerald-400/35 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-200">
      <Eye className="h-3 w-3 text-emerald-300" />
      {label}
    </span>
  );
}

export function ExactAttributionBadge() {
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-sky-400/35 bg-sky-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-sky-200">
      <Cpu className="h-3 w-3 text-sky-300" />
      Exact Linear / Logit Attribution · Not SHAP/LIME
    </span>
  );
}

export { HeuristicProxyBadge, SimulatorEstimateBadge };

export function ExplainerErrorCard({
  error,
  canonicalFormat,
  gender,
  onRetry,
}: {
  error: unknown;
  canonicalFormat?: string;
  gender?: string;
  onRetry?: () => void;
}) {
  if (error instanceof ApiClientError && error.code === 'UNSUPPORTED_MODEL_COHORT') {
    return (
      <UnsupportedCohortCard
        canonicalFormat={canonicalFormat || 'Test / First-Class'}
        gender={gender || 'female'}
        reason={error.message}
      />
    );
  }
  const msg =
    error instanceof ApiClientError
      ? `${error.code}: ${error.message}`
      : error instanceof Error
        ? error.message
        : 'Unexpected error while loading explanation.';
  return <ErrorStateCard title="Explanation request failed" message={msg} onRetry={onRetry} />;
}

export function ConfidenceProvenanceBar({
  confidence,
  isLowSample,
  provenance,
  sampleLabel,
}: {
  confidence?: { score?: number; strength?: string; status?: string } | null;
  isLowSample?: boolean;
  provenance?: ProvenanceInfo | null;
  sampleLabel?: string;
}) {
  const score = confidence?.score;
  const strength = confidence?.strength;

  return (
    <div className="cric-panel p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        {score !== undefined && score !== null && (
          <span
            data-testid="confidence-pill"
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-semibold ${
              score >= 70
                ? 'border-emerald-400/35 bg-emerald-500/15 text-emerald-200'
                : score >= 40
                  ? 'border-sky-400/35 bg-sky-500/15 text-sky-200'
                  : 'border-amber-400/35 bg-amber-500/15 text-amber-200'
            }`}
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            Confidence {score}/100{strength ? ` (${strength})` : ''}
          </span>
        )}
        {isLowSample && (
          <span className="inline-flex items-center gap-1 rounded-full border border-amber-400/35 bg-amber-500/15 px-2.5 py-0.5 font-semibold text-amber-200">
            <AlertTriangle className="h-3 w-3" />
            Low Sample Size · Directional Only
          </span>
        )}
        {sampleLabel && (
          <span className="rounded-full border border-sky-400/20 bg-navy-900 px-2.5 py-0.5 text-slate-300 tabular-nums-mono">
            {sampleLabel}
          </span>
        )}
      </div>

      {provenance && (
        <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
          <Database className="h-3.5 w-3.5 text-sky-400" />
          <span className="font-mono text-slate-300">{provenance.pipeline_version}</span>
          <span>·</span>
          <span className="truncate max-w-[200px]" title={provenance.dataset_version}>
            {provenance.dataset_version}
          </span>
          {provenance.generated_at_utc && (
            <>
              <span>·</span>
              <span>{provenance.generated_at_utc.slice(0, 10)}</span>
            </>
          )}
        </div>
      )}
    </div>
  );
}

export function BulletNarrativeCard({
  title,
  summary,
  bullets,
  badges,
}: {
  title: string;
  summary: string;
  bullets: string[];
  badges?: React.ReactNode;
}) {
  return (
    <div className="cric-card p-5 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-sky-400 shrink-0" />
          <h3 className="text-sm font-semibold text-white">{title}</h3>
        </div>
        {badges && <div className="flex flex-wrap items-center gap-1.5">{badges}</div>}
      </div>

      <p className="text-sm text-slate-100 leading-relaxed bg-navy-950/75 border border-sky-400/15 rounded-xl px-4 py-3">
        {summary}
      </p>

      {bullets.length > 0 && (
        <ul className="space-y-1.5 text-xs text-slate-300">
          {bullets.map((b, i) => (
            <li key={i} className="flex items-start gap-2">
              <span className="mt-1.5 h-1.5 w-1.5 rounded-full bg-sky-400 shrink-0" />
              <span className="leading-relaxed">{b}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function formatUnit(unit: string): string {
  if (unit === 'log_odds') return 'log-odds';
  if (unit === 'scaled_logit') return 'scaled logit';
  return 'runs';
}

export function ContributionWaterfallChart({
  explanation,
  title = 'Exact Feature Contribution Breakdown',
}: {
  explanation: ModelExplanationResult;
  title?: string;
}) {
  const unitTxt = formatUnit(explanation.contribution_unit);
  const topBars = [...explanation.attributions]
    .sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution))
    .slice(0, 10)
    .reverse()
    .map((item) => ({
      name: item.label.length > 26 ? `${item.label.slice(0, 24)}…` : item.label,
      fullLabel: item.label,
      contribution: Number(item.contribution.toFixed(4)),
      category: item.category,
      effective_value: item.effective_value,
      is_imputed: item.is_imputed,
    }));

  return (
    <div className="cric-card p-5 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-sky-400/10 pb-3">
        <div>
          <div className="flex items-center gap-2">
            <BarChart3 className="h-4 w-4 text-sky-400" />
            <h4 className="text-sm font-semibold text-white">
              {title}
              {explanation.target_class ? ` (${explanation.target_class})` : ''}
            </h4>
          </div>
          <p className="text-[11px] text-slate-400 mt-0.5">
            Model <span className="font-mono text-sky-300">{explanation.model_id}</span> ({explanation.model_class}) ·
            Baseline ref <span className="tabular-nums-mono text-slate-200">{explanation.baseline_reference_value.toFixed(3)}</span>{' '}
            → Raw pred <span className="tabular-nums-mono text-slate-200">{explanation.predicted_raw_value.toFixed(3)}</span> {unitTxt}{' '}
            (reconstruction err {explanation.reconstruction_abs_error.toExponential(1)})
          </p>
        </div>
        <ExactAttributionBadge />
      </div>

      {/* Category contribution pills */}
      {explanation.grouped_contributions.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {explanation.grouped_contributions.map((gc) => (
            <div
              key={gc.category}
              className="rounded-xl border border-sky-400/15 bg-navy-950/75 px-3 py-1.5 text-xs flex items-center gap-2"
            >
              <span className="text-slate-400">{gc.category}:</span>
              <span
                className={`tabular-nums-mono font-semibold ${
                  gc.net_contribution >= 0 ? 'text-sky-300' : 'text-rose-300'
                }`}
              >
                {gc.net_contribution >= 0 ? '+' : ''}
                {gc.net_contribution.toFixed(3)} {unitTxt}
              </span>
            </div>
          ))}
        </div>
      )}

      {/* Diverging horizontal bar chart */}
      {topBars.length > 0 && (
        <div className="h-[290px] w-full" data-testid="contribution-bar-chart">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={topBars} layout="vertical" margin={{ top: 6, right: 20, left: 10, bottom: 6 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" horizontal={false} />
              <XAxis
                type="number"
                tick={{ fill: '#94a3b8', fontSize: 11 }}
                axisLine={{ stroke: 'rgba(148,163,184,0.2)' }}
              />
              <YAxis
                type="category"
                dataKey="name"
                width={158}
                tick={{ fill: '#e2e8f0', fontSize: 11 }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                cursor={{ fill: 'rgba(56,189,248,0.08)' }}
                contentStyle={{
                  backgroundColor: '#070c1b',
                  borderColor: 'rgba(56,189,248,0.35)',
                  borderRadius: '0.75rem',
                  fontSize: '12px',
                  color: '#f1f5f9',
                }}
                formatter={(val: number) => [`${val >= 0 ? '+' : ''}${val.toFixed(4)} ${unitTxt}`, 'Contribution']}
              />
              <ReferenceLine x={0} stroke="#64748b" strokeWidth={1.2} />
              <Bar dataKey="contribution" radius={[4, 4, 4, 4]} barSize={16}>
                {topBars.map((entry, idx) => (
                  <Cell
                    key={idx}
                    fill={entry.contribution >= 0 ? '#38bdf8' : '#fb7185'}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* Imputed features notice */}
      {explanation.imputed_features.length > 0 && (
        <div className="rounded-xl border border-amber-400/20 bg-amber-950/15 px-3.5 py-2.5 text-[11px] text-amber-100/90 flex items-start gap-2">
          <Info className="h-3.5 w-3.5 text-amber-300 shrink-0 mt-0.5" />
          <span>
            Median-imputed runtime fields (not observed in payload):{' '}
            <span className="font-mono">{explanation.imputed_features.join(', ')}</span>
          </span>
        </div>
      )}
    </div>
  );
}

export function CounterfactualDeltaCard({
  counterfactual,
}: {
  counterfactual: CounterfactualExplanationResult;
}) {
  const unitTxt = formatUnit(counterfactual.contribution_unit);
  const changed = counterfactual.feature_deltas.filter((d) => Math.abs(d.delta_contribution) > 1e-6);

  return (
    <div className="cric-card p-5 space-y-3 border-electric-400/30">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h4 className="text-sm font-semibold text-white">
            Counterfactual Shift Breakdown ({counterfactual.model_id}
            {counterfactual.target_class ? ` · ${counterfactual.target_class}` : ''})
          </h4>
          <p className="text-[11px] text-slate-400 mt-0.5">
            Raw delta:{' '}
            <span className="tabular-nums-mono font-semibold text-sky-300">
              {counterfactual.raw_delta >= 0 ? '+' : ''}
              {counterfactual.raw_delta.toFixed(4)} {unitTxt}
            </span>
            {counterfactual.probability_delta !== null && counterfactual.probability_delta !== undefined && (
              <>
                {' '}
                · Probability shift:{' '}
                <span className="tabular-nums-mono font-semibold text-sky-300">
                  {counterfactual.probability_delta >= 0 ? '+' : ''}
                  {(counterfactual.probability_delta * 100).toFixed(2)} pp
                </span>
              </>
            )}
          </p>
        </div>
        <SimulatorEstimateBadge label="Counterfactual Estimate" />
      </div>

      {changed.length === 0 ? (
        <p className="text-xs text-slate-400">No feature contributions changed between baseline and scenario.</p>
      ) : (
        <div className="space-y-2">
          {changed.slice(0, 8).map((fd) => {
            const maxAbs = Math.max(...changed.map((c) => Math.abs(c.delta_contribution)), 0.001);
            const widthPct = Math.min(100, Math.round((Math.abs(fd.delta_contribution) / maxAbs) * 100));
            const isPos = fd.delta_contribution >= 0;
            return (
              <div key={fd.feature_name} className="cric-panel px-3 py-2 space-y-1">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-medium text-slate-200">{fd.label}</span>
                  <div className="flex items-center gap-3 tabular-nums-mono">
                    <span className="text-[11px] text-slate-400">
                      {fd.baseline_value?.toFixed(2) ?? '—'} → {fd.counterfactual_value?.toFixed(2) ?? '—'}
                    </span>
                    <span className={`font-semibold ${isPos ? 'text-sky-300' : 'text-rose-300'}`}>
                      {isPos ? '+' : ''}
                      {fd.delta_contribution.toFixed(4)} {unitTxt}
                    </span>
                  </div>
                </div>
                <div className="h-1.5 w-full rounded-full bg-navy-900 overflow-hidden">
                  <div
                    className={`h-full rounded-full ${isPos ? 'bg-sky-400' : 'bg-rose-400'}`}
                    style={{ width: `${widthPct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function LimitationsAndGapsPanel({
  limitations,
  unsupportedGaps,
  unavailableSignals,
}: {
  limitations: string[];
  unsupportedGaps?: ExplainerUnsupportedGap[];
  unavailableSignals?: string[];
}) {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <div className="cric-card p-5 space-y-2.5">
        <div className="flex items-center gap-2">
          <ShieldAlert className="h-4 w-4 text-amber-400" />
          <h4 className="text-sm font-semibold text-white">Analytical Limitations &amp; Causal Guardrails</h4>
        </div>
        <ul className="space-y-1.5 text-xs text-slate-300">
          {limitations.map((lim, i) => (
            <li key={i} className="flex items-start gap-2 leading-relaxed">
              <span className="mt-1.5 h-1.5 w-1.5 rounded-full bg-amber-400 shrink-0" />
              <span>{lim}</span>
            </li>
          ))}
        </ul>
      </div>

      <div className="cric-card p-5 space-y-2.5">
        <div className="flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 text-sky-400" />
          <h4 className="text-sm font-semibold text-white">Explicitly Unsupported Telemetry &amp; Data Gaps</h4>
        </div>
        {unavailableSignals && unavailableSignals.length > 0 && (
          <div className="flex flex-wrap gap-1.5 pb-1">
            {unavailableSignals.map((sig) => (
              <span
                key={sig}
                className="rounded-full border border-slate-600/40 bg-navy-950 px-2.5 py-0.5 text-[10px] font-mono text-slate-300"
              >
                {sig}
              </span>
            ))}
          </div>
        )}
        <div className="space-y-2">
          {(unsupportedGaps || []).map((gap) => (
            <div key={gap.metric_key} className="cric-panel px-3 py-2 text-xs space-y-0.5">
              <div className="font-semibold text-slate-200">{gap.title}</div>
              <p className="text-[11px] text-slate-400 leading-relaxed">{gap.reason}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
