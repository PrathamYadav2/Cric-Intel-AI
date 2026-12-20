import { AlertTriangle, Cpu, FlaskConical, Info, RefreshCw, ShieldAlert } from 'lucide-react';
import type { ApiClientError } from '../../api/client';
import { CardSkeleton, EstimateBadge } from '../common/StateCards';

export function formatProbPct(prob?: number | null): string {
  if (prob === undefined || prob === null || Number.isNaN(prob)) return '—';
  return `${(prob * 100).toFixed(1)}%`;
}

export function formatProbDeltaPts(delta?: number | null): string {
  if (delta === undefined || delta === null || Number.isNaN(delta)) return '—';
  const pts = delta * 100;
  const sign = pts > 0 ? '+' : '';
  return `${sign}${pts.toFixed(1)} pts`;
}

export function formatScoreDelta(delta?: number | null): string {
  if (delta === undefined || delta === null || Number.isNaN(delta)) return '—';
  const sign = delta > 0 ? '+' : '';
  return `${sign}${delta.toFixed(1)}`;
}

export function SimulatorEstimateBadge({ label = 'Statistical Estimate' }: { label?: string }) {
  return <EstimateBadge label={label} />;
}

export function HeuristicProxyBadge() {
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-amber-400/35 bg-amber-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-amber-200">
      <FlaskConical className="h-3 w-3 text-amber-300" />
      Heuristic Proxy · Not Native Player ML
    </span>
  );
}

export function CohortModelPill({
  modelId,
  tier,
  bpo,
}: {
  modelId?: string;
  tier?: string;
  bpo?: number;
}) {
  return (
    <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
      {modelId && (
        <span className="inline-flex items-center gap-1 rounded-full border border-sky-400/20 bg-navy-800/80 px-2.5 py-0.5 text-sky-200 font-mono">
          <Cpu className="h-3 w-3 text-sky-400" />
          {modelId}
        </span>
      )}
      {tier && (
        <span className="rounded-full border border-slate-600/40 bg-navy-900 px-2 py-0.5 text-slate-300">
          tier: {tier}
        </span>
      )}
      {bpo !== undefined && (
        <span className="rounded-full border border-electric-400/30 bg-electric-500/10 px-2 py-0.5 text-electric-200">
          {bpo}-ball overs
        </span>
      )}
    </div>
  );
}

export function UnsupportedCohortCard({
  canonicalFormat,
  gender,
  reason,
}: {
  canonicalFormat: string;
  gender: string;
  reason: string;
}) {
  return (
    <div
      role="alert"
      data-testid="unsupported-cohort-banner"
      className="rounded-2xl border border-rose-400/30 bg-rose-950/20 p-5 flex items-start gap-3.5"
    >
      <ShieldAlert className="h-5 w-5 text-rose-400 shrink-0 mt-0.5" />
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-sm font-semibold text-rose-200">
            Unsupported Model Cohort: {canonicalFormat} ({gender})
          </h3>
          <span className="rounded-full border border-rose-400/35 bg-rose-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-rose-200">
            UNSUPPORTED_MODEL_COHORT
          </span>
        </div>
        <p className="text-xs text-rose-100/85 leading-relaxed">{reason}</p>
        <p className="text-[11px] text-slate-400">
          CricIntel AI blocks predictive extrapolation rather than fabricating scores or win probabilities for underpowered cohorts. Select another format or Men&apos;s {canonicalFormat}.
        </p>
      </div>
    </div>
  );
}

export function SimulatorErrorAlert({
  error,
  onRetry,
}: {
  error: unknown;
  onRetry?: () => void;
}) {
  const apiErr = error as Partial<ApiClientError> | undefined;
  const code = apiErr?.code;
  const message =
    error instanceof Error ? error.message : 'Unexpected simulation error occurred.';

  return (
    <div
      role="alert"
      className="rounded-xl border border-amber-400/30 bg-amber-950/25 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
    >
      <div className="flex items-start gap-2.5">
        <AlertTriangle className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
        <div className="space-y-0.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-amber-200">Simulation Validation / API Notice</span>
            {code && (
              <span className="rounded border border-amber-400/30 bg-amber-500/10 px-1.5 py-0.5 text-[10px] font-mono text-amber-200">
                {code}
              </span>
            )}
          </div>
          <p className="text-xs text-amber-100/85 leading-relaxed">{message}</p>
        </div>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center gap-1.5 rounded-lg border border-amber-400/30 bg-amber-500/10 px-3 py-1.5 text-xs font-medium text-amber-200 hover:bg-amber-500/20 transition shrink-0"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </button>
      )}
    </div>
  );
}

export function SimulatorNoticeList({
  fallbacks,
  warnings,
}: {
  fallbacks?: string[];
  warnings?: string[];
}) {
  const all = [
    ...(fallbacks ?? []).map((t) => ({ kind: 'Fallback', text: t })),
    ...(warnings ?? []).map((t) => ({ kind: 'Notice', text: t })),
  ];
  if (all.length === 0) return null;
  return (
    <div className="rounded-xl border border-sky-400/15 bg-navy-950/80 p-3.5 space-y-1.5">
      <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-sky-300">
        <Info className="h-3.5 w-3.5 text-sky-400" />
        Causal Priors, Fallbacks &amp; Boundary Notices ({all.length})
      </div>
      <ul className="space-y-1 text-xs text-slate-300">
        {all.map((item, i) => (
          <li key={i} className="flex items-start gap-2">
            <span className="mt-0.5 rounded bg-navy-800 px-1.5 py-0.5 text-[10px] font-medium text-sky-300 shrink-0">
              {item.kind}
            </span>
            <span className="leading-relaxed">{item.text}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function SimulatorLoadingGrid() {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <CardSkeleton rows={4} heightClass="h-52" />
      <CardSkeleton rows={4} heightClass="h-52" />
    </div>
  );
}
