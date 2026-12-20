import type { ReactNode } from 'react';

export function EpistemicBadge({
  kind,
  label,
}: {
  kind: 'measured' | 'inference' | 'recommendation' | 'manual';
  label?: string;
}) {
  const styles: Record<typeof kind, { cls: string; text: string }> = {
    measured: {
      cls: 'border-sky-400/30 bg-sky-500/15 text-sky-200',
      text: label ?? 'Measured Telemetry',
    },
    inference: {
      cls: 'border-electric-400/35 border-dashed bg-electric-500/15 text-electric-200',
      text: label ?? 'Statistical Inference',
    },
    recommendation: {
      cls: 'border-emerald-400/30 bg-emerald-500/15 text-emerald-200',
      text: label ?? 'Training Recommendation',
    },
    manual: {
      cls: 'border-amber-400/30 bg-amber-500/15 text-amber-200',
      text: label ?? 'Manual User Input',
    },
  };
  const cfg = styles[kind];
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${cfg.cls}`}
    >
      {cfg.text}
    </span>
  );
}

export function CoachSectionFrame({
  id,
  title,
  subtitle,
  badge,
  actions,
  children,
}: {
  id?: string;
  title: string;
  subtitle?: string;
  badge?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section id={id} className="cric-card p-5 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 border-b border-sky-400/10 pb-3.5">
        <div className="space-y-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold text-white tracking-tight">{title}</h2>
            {badge}
          </div>
          {subtitle && <p className="text-xs text-slate-400 leading-relaxed">{subtitle}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>}
      </div>
      {children}
    </section>
  );
}

export function InlineConfirmButton({
  label,
  confirmLabel = 'Confirm Delete',
  onConfirm,
  disabled,
  className = '',
  confirming,
  onToggleConfirm,
}: {
  label: string;
  confirmLabel?: string;
  onConfirm: () => void;
  disabled?: boolean;
  className?: string;
  confirming: boolean;
  onToggleConfirm: (next: boolean) => void;
}) {
  if (!confirming) {
    return (
      <button
        type="button"
        disabled={disabled}
        onClick={() => onToggleConfirm(true)}
        className={`rounded-lg border border-rose-400/25 bg-rose-500/10 px-2.5 py-1 text-xs font-medium text-rose-200 hover:bg-rose-500/20 disabled:opacity-50 transition ${className}`}
      >
        {label}
      </button>
    );
  }
  return (
    <div className="inline-flex items-center gap-1.5">
      <button
        type="button"
        disabled={disabled}
        onClick={onConfirm}
        className="rounded-lg border border-rose-400/50 bg-rose-600/30 px-2.5 py-1 text-xs font-semibold text-rose-100 hover:bg-rose-600/45 disabled:opacity-50 transition"
      >
        {confirmLabel}
      </button>
      <button
        type="button"
        disabled={disabled}
        onClick={() => onToggleConfirm(false)}
        className="rounded-lg border border-slate-600/50 bg-navy-800 px-2 py-1 text-xs text-slate-300 hover:text-white transition"
      >
        Cancel
      </button>
    </div>
  );
}
