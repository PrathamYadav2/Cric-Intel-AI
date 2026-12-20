import { AlertTriangle, Info, RefreshCw, Sparkles } from 'lucide-react';

export function CardSkeleton({
  rows = 3,
  heightClass = 'h-48',
}: {
  rows?: number;
  heightClass?: string;
}) {
  return (
    <div
      className={`cric-card p-5 ${heightClass} flex flex-col justify-between animate-pulse`}
      aria-busy="true"
      aria-label="Loading panel"
    >
      <div className="flex items-center justify-between">
        <div className="h-4 w-36 rounded bg-navy-700/80" />
        <div className="h-5 w-20 rounded-full bg-navy-700/60" />
      </div>
      <div className="space-y-2.5 my-3">
        {Array.from({ length: rows }).map((_, idx) => (
          <div
            key={idx}
            className="h-3 rounded bg-navy-800"
            style={{ width: `${92 - idx * 14}%` }}
          />
        ))}
      </div>
      <div className="h-3 w-28 rounded bg-navy-800/70" />
    </div>
  );
}

export function EmptyStateCard({
  title,
  message,
  actionLabel,
  onAction,
}: {
  title: string;
  message: string;
  actionLabel?: string;
  onAction?: () => void;
}) {
  return (
    <div className="cric-panel p-6 text-center flex flex-col items-center justify-center gap-2.5 min-h-[160px]">
      <div className="h-9 w-9 rounded-full border border-sky-400/20 bg-navy-800/80 flex items-center justify-center text-sky-300">
        <Info className="h-4 w-4" />
      </div>
      <h4 className="text-sm font-semibold text-slate-100">{title}</h4>
      <p className="text-xs text-slate-400 max-w-md leading-relaxed">{message}</p>
      {actionLabel && onAction && (
        <button
          type="button"
          onClick={onAction}
          className="mt-1 inline-flex items-center gap-1.5 rounded-lg border border-sky-400/25 bg-sky-500/10 px-3 py-1.5 text-xs font-medium text-sky-300 hover:bg-sky-500/20 transition"
        >
          {actionLabel}
        </button>
      )}
    </div>
  );
}

export function ErrorStateCard({
  title = 'Unable to load data',
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="rounded-xl border border-amber-400/25 bg-amber-950/20 p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className="h-5 w-5 text-amber-400 shrink-0 mt-0.5" />
        <div>
          <h4 className="text-sm font-semibold text-amber-200">{title}</h4>
          <p className="text-xs text-amber-100/80 mt-0.5 leading-relaxed">{message}</p>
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

export function EstimateBadge({ label = 'Statistical Estimate' }: { label?: string }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-sky-400/30 bg-sky-500/10 px-2.5 py-0.5 text-[11px] font-medium text-sky-300">
      <Sparkles className="h-3 w-3 text-sky-400" />
      {label}
    </span>
  );
}
