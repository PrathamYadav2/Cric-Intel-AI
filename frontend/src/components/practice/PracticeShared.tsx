import type { ReactNode } from 'react';

export function PracticeSectionFrame({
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

export function GoalStatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    active: 'border-sky-400/35 bg-sky-500/15 text-sky-200',
    completed: 'border-emerald-400/35 bg-emerald-500/20 text-emerald-200',
    paused: 'border-amber-400/35 bg-amber-500/15 text-amber-200',
    abandoned: 'border-rose-400/35 bg-rose-500/15 text-rose-200',
    archived: 'border-slate-500/40 bg-slate-700/30 text-slate-300',
  };
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${
        map[status] ?? map.archived
      }`}
    >
      {status}
    </span>
  );
}

export function RecordedLogBadge({ label = 'Recorded Logs Only' }: { label?: string }) {
  return (
    <span className="inline-flex items-center rounded-full border border-sky-400/30 bg-sky-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-sky-200">
      {label}
    </span>
  );
}

export function PracticeConfirmDelete({
  label = 'Delete',
  confirmLabel = 'Confirm Delete',
  confirming,
  onToggle,
  onConfirm,
  disabled,
}: {
  label?: string;
  confirmLabel?: string;
  confirming: boolean;
  onToggle: (next: boolean) => void;
  onConfirm: () => void;
  disabled?: boolean;
}) {
  if (!confirming) {
    return (
      <button
        type="button"
        disabled={disabled}
        onClick={() => onToggle(true)}
        className="rounded-lg border border-rose-400/25 bg-rose-500/10 px-2.5 py-1 text-[11px] font-medium text-rose-200 hover:bg-rose-500/20 disabled:opacity-50 transition"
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
        className="rounded-lg border border-rose-400/50 bg-rose-600/30 px-2.5 py-1 text-[11px] font-semibold text-rose-100 hover:bg-rose-600/45 disabled:opacity-50 transition"
      >
        {confirmLabel}
      </button>
      <button
        type="button"
        disabled={disabled}
        onClick={() => onToggle(false)}
        className="rounded-lg border border-slate-600/50 bg-navy-800 px-2 py-1 text-[11px] text-slate-300 hover:text-white transition"
      >
        Cancel
      </button>
    </div>
  );
}
