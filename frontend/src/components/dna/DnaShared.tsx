import type { ReactNode } from 'react';
import { HelpCircle, Layers, ShieldAlert } from 'lucide-react';
import { ApiClientError } from '../../api/client';
import type {
  CanonicalFormat,
  DNAMetricValue,
  DnaDataStatus,
  GenderParam,
  UnsupportedMetricNotice,
} from '../../types/api';
import { formatCompactNumber } from '../../utils/formatters';
import { CardSkeleton, EmptyStateCard, ErrorStateCard } from '../common/StateCards';

export function formatMetricValue(val: DNAMetricValue['value'], unit: string): string {
  if (val === null || val === undefined || val === '') return '—';
  if (typeof val === 'string') return val;
  if (Number.isNaN(val)) return '—';
  if (unit === 'pct') return `${val.toFixed(1)}%`;
  if (
    unit === 'runs' ||
    unit === 'balls' ||
    unit === 'deliveries' ||
    unit === 'wickets' ||
    unit === 'innings' ||
    unit === 'dismissals'
  ) {
    return formatCompactNumber(Math.round(val));
  }
  return Number.isInteger(val) ? formatCompactNumber(val) : val.toFixed(2);
}

export function formatPhaseLabel(phase: string): string {
  const labels: Record<string, string> = {
    powerplay: 'Powerplay',
    middle: 'Middle Overs',
    death: 'Death Overs',
    shortened_post_powerplay: 'Shortened Post-PP',
    super_over: 'Super Over',
    new_ball: 'New Ball (1–20 ov)',
    middle_overs: 'Middle Phase (20–80 ov)',
    late_innings: 'Late Innings (80+ ov)',
  };
  return labels[phase] || phase;
}

export function DataStatusBadge({ status }: { status: DnaDataStatus }) {
  if (status === 'available') {
    return (
      <span className="inline-flex items-center rounded-full border border-emerald-400/25 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-medium text-emerald-300">
        Verified Data
      </span>
    );
  }
  if (status === 'low_sample') {
    return (
      <span className="inline-flex items-center rounded-full border border-amber-400/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-200">
        Low Sample
      </span>
    );
  }
  if (status === 'insufficient_data') {
    return (
      <span className="inline-flex items-center rounded-full border border-slate-500/35 bg-slate-800/80 px-2 py-0.5 text-[10px] font-medium text-slate-300">
        Insufficient Data
      </span>
    );
  }
  return (
    <span className="inline-flex items-center rounded-full border border-slate-600/30 bg-slate-900/80 px-2 py-0.5 text-[10px] font-medium text-slate-400">
      Not Applicable
    </span>
  );
}

export function DnaMetricCard({
  label,
  metric,
  badgeText,
  accentClass = 'text-slate-100',
}: {
  label: string;
  metric: DNAMetricValue;
  badgeText?: string;
  accentClass?: string;
}) {
  const displayVal = formatMetricValue(metric.value, metric.unit);
  const denStr =
    metric.denominator !== null && metric.denominator !== undefined
      ? `${formatCompactNumber(metric.denominator)} ${metric.denominator_label}`
      : metric.denominator_label;

  return (
    <div className="cric-panel p-4 flex flex-col justify-between gap-2 group relative">
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-medium text-slate-400 flex items-center gap-1.5">
          {label}
          <span
            title={`${metric.definition} (${metric.metric_kind === 'measured' ? 'Measured' : 'Derived'}; denominator: ${denStr})`}
            aria-label={`${label}: ${metric.definition}`}
            className="text-slate-500 hover:text-sky-300 cursor-help transition"
          >
            <HelpCircle className="h-3.5 w-3.5" />
          </span>
        </span>
        <span
          className={`rounded-full px-2 py-0.5 text-[10px] font-medium border ${
            metric.metric_kind === 'measured'
              ? 'border-sky-400/20 bg-sky-500/10 text-sky-300'
              : 'border-indigo-400/25 bg-indigo-500/10 text-indigo-200'
          }`}
        >
          {metric.metric_kind === 'measured' ? 'Measured' : 'Derived'}
        </span>
      </div>

      <div className="flex items-baseline gap-2">
        <span className={`text-2xl font-bold tracking-tight tabular-nums-mono ${accentClass}`}>
          {displayVal}
        </span>
        {badgeText && (
          <span className="rounded-md border border-electric-400/30 bg-electric-500/10 px-1.5 py-0.5 text-[10px] font-semibold text-sky-300">
            {badgeText}
          </span>
        )}
      </div>

      <div className="flex items-center justify-between gap-2 text-[11px] text-slate-500">
        <span className="truncate" title={denStr}>
          Base: {denStr}
        </span>
        {metric.data_status !== 'available' && <DataStatusBadge status={metric.data_status} />}
      </div>
    </div>
  );
}

export function CohortRequiredBanner({
  error,
  onSelectFormat,
  onSelectGender,
}: {
  error: ApiClientError;
  onSelectFormat: (fmt: CanonicalFormat) => void;
  onSelectGender: (gender: GenderParam) => void;
}) {
  const details = (error.details || {}) as {
    available_formats?: string[];
    available_genders?: string[];
  };

  if (error.code === 'MIXED_INCOMPATIBLE_FORMATS' && details.available_formats?.length) {
    return (
      <div className="cric-card border-sky-400/30 p-6 flex flex-col gap-3">
        <div className="flex items-center gap-2 text-sky-300">
          <Layers className="h-5 w-5" />
          <h3 className="text-sm font-semibold">Select a Format Cohort for Accurate Analysis</h3>
        </div>
        <p className="text-xs text-slate-300 leading-relaxed max-w-2xl">
          This player spans incompatible cricket formats ({details.available_formats.join(', ')}).
          CricIntel AI keeps red-ball and white-ball profiles isolated so phase splits, pacing, and
          baselines are never distorted. Choose a format to inspect:
        </p>
        <div className="flex flex-wrap gap-2 pt-1">
          {details.available_formats.map((fmt) => (
            <button
              key={fmt}
              type="button"
              onClick={() => onSelectFormat(fmt as CanonicalFormat)}
              className="rounded-xl border border-electric-400/35 bg-electric-500/15 px-3.5 py-1.5 text-xs font-semibold text-sky-200 hover:bg-electric-500/25 transition"
            >
              Load {fmt} Profile
            </button>
          ))}
        </div>
      </div>
    );
  }

  if (error.code === 'MIXED_GENDERS' && details.available_genders?.length) {
    return (
      <div className="cric-card border-sky-400/30 p-6 flex flex-col gap-3">
        <div className="flex items-center gap-2 text-sky-300">
          <Layers className="h-5 w-5" />
          <h3 className="text-sm font-semibold">Select Men&apos;s or Women&apos;s Cohort</h3>
        </div>
        <p className="text-xs text-slate-300 leading-relaxed">
          Records for this player appear under multiple gender divisions. Select a cohort:
        </p>
        <div className="flex flex-wrap gap-2">
          {details.available_genders.map((g) => (
            <button
              key={g}
              type="button"
              onClick={() => onSelectGender(g as GenderParam)}
              className="rounded-xl border border-electric-400/35 bg-electric-500/15 px-3.5 py-1.5 text-xs font-semibold text-sky-200 hover:bg-electric-500/25 transition"
            >
              {g === 'female' ? "Women's Cricket" : "Men's Cricket"}
            </button>
          ))}
        </div>
      </div>
    );
  }

  return null;
}

export function UnsupportedNoticesPanel({ notices }: { notices: UnsupportedMetricNotice[] }) {
  if (!notices.length) return null;
  return (
    <div className="cric-panel p-4 border-slate-700/60">
      <div className="flex items-center gap-2 text-xs font-semibold text-slate-300 mb-2">
        <ShieldAlert className="h-4 w-4 text-slate-400" />
        Unavailable Telemetry (Not Fabricated from Source Feeds)
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
        {notices.map((n) => (
          <div
            key={n.metric_key}
            className="rounded-lg border border-slate-800 bg-navy-900/60 px-3 py-2 text-[11px]"
          >
            <div className="font-medium text-slate-200">{n.label}</div>
            <div className="text-slate-400 mt-0.5 leading-snug">{n.reason}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function DnaSectionFrame({
  loading,
  error,
  onRetry,
  onSelectFormat,
  onSelectGender,
  isEmpty,
  emptyTitle,
  emptyMessage,
  children,
}: {
  loading: boolean;
  error: unknown;
  onRetry: () => void;
  onSelectFormat: (fmt: CanonicalFormat) => void;
  onSelectGender: (gender: GenderParam) => void;
  isEmpty?: boolean;
  emptyTitle?: string;
  emptyMessage?: string;
  children: ReactNode;
}) {
  if (loading) {
    return (
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <CardSkeleton rows={4} heightClass="h-56" />
        <CardSkeleton rows={4} heightClass="h-56" />
      </div>
    );
  }

  if (error) {
    if (
      error instanceof ApiClientError &&
      (error.code === 'MIXED_INCOMPATIBLE_FORMATS' || error.code === 'MIXED_GENDERS')
    ) {
      return (
        <CohortRequiredBanner
          error={error}
          onSelectFormat={onSelectFormat}
          onSelectGender={onSelectGender}
        />
      );
    }
    const msg = error instanceof Error ? error.message : 'Unable to load Cricket DNA analytics.';
    return <ErrorStateCard title="Section Unavailable" message={msg} onRetry={onRetry} />;
  }

  if (isEmpty) {
    return (
      <EmptyStateCard
        title={emptyTitle || 'Insufficient Data for Active Filters'}
        message={
          emptyMessage ||
          'No recorded deliveries match this player with the selected format, gender, competition, season, venue, or opponent filters.'
        }
      />
    );
  }

  return <>{children}</>;
}
