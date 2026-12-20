import { AlertCircle, CheckCircle2, Target } from 'lucide-react';
import { useEffect, useState } from 'react';
import type {
  CoachingGoalsCommitResult,
  PracticeGoalOut,
  RoadmapMilestone,
} from '../../api/coachingApi';
import { CoachSectionFrame, EpistemicBadge } from './CoachShared';

export function CoachingGoalsPanel({
  milestones,
  suppressedReason,
  dataStatus,
  committedGoals,
  commitBusy,
  lastCommitResult,
  onCommitGoals,
}: {
  milestones: RoadmapMilestone[];
  suppressedReason?: string | null;
  dataStatus: 'available' | 'low_sample' | 'insufficient_data';
  committedGoals: PracticeGoalOut[];
  commitBusy: boolean;
  lastCommitResult: CoachingGoalsCommitResult | null;
  onCommitGoals: (goalIds: string[], includeStarterEntries: boolean) => Promise<void>;
}) {
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [includeStarter, setIncludeStarter] = useState(false);

  useEffect(() => {
    setSelectedIds(milestones.map((m) => m.milestone_id));
  }, [milestones]);

  const shortGoals = milestones.filter((m) => m.horizon === 'short_term');
  const longGoals = milestones.filter((m) => m.horizon === 'long_term');

  function findCommittedMatch(m: RoadmapMilestone): PracticeGoalOut | undefined {
    return committedGoals.find(
      (g) => g.status === 'active' || g.status === 'completed'
        ? g.title === m.title || (g.source_goal_key?.endsWith(`:${m.milestone_id}`) ?? false)
        : false,
    );
  }

  function renderGoalGroup(title: string, items: RoadmapMilestone[]) {
    return (
      <div className="space-y-2.5">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-sky-300">{title}</h3>
        {items.length === 0 ? (
          <div className="cric-panel p-3.5 text-xs text-slate-400">No goals generated in this horizon.</div>
        ) : (
          <div className="space-y-2">
            {items.map((m) => {
              const checked = selectedIds.includes(m.milestone_id);
              const linked = findCommittedMatch(m);
              const pct =
                linked && linked.target_value > 0
                  ? Math.min(100, Math.max(0, Math.round((linked.current_value / linked.target_value) * 100)))
                  : null;
              return (
                <div
                  key={m.milestone_id}
                  className="cric-panel p-3.5 space-y-2 border-sky-400/15 hover:border-sky-400/30 transition"
                >
                  <div className="flex items-start justify-between gap-2">
                    <label className="flex items-start gap-2 cursor-pointer min-w-0">
                      <input
                        type="checkbox"
                        checked={checked}
                        disabled={Boolean(linked)}
                        onChange={(e) => {
                          if (e.target.checked) {
                            setSelectedIds((prev) => Array.from(new Set([...prev, m.milestone_id])));
                          } else {
                            setSelectedIds((prev) => prev.filter((id) => id !== m.milestone_id));
                          }
                        }}
                        className="mt-0.5 rounded border-sky-400/40 bg-navy-900 text-electric-500 disabled:opacity-50"
                      />
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-white">{m.title}</div>
                        <div className="text-[11px] text-slate-400 tabular-nums-mono">
                          Week {m.target_week} • Baseline: <strong className="text-slate-200">{m.baseline_value}</strong>{' '}
                          → Target: <strong className="text-emerald-300">{m.target_value}</strong> {m.unit}
                        </div>
                      </div>
                    </label>

                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase shrink-0 ${
                        linked
                          ? linked.status === 'completed'
                            ? 'bg-emerald-500/20 text-emerald-200'
                            : 'bg-sky-500/20 text-sky-200'
                          : 'bg-slate-800 text-slate-400'
                      }`}
                    >
                      {linked ? `Tracker: ${linked.status}` : 'Ready to Commit'}
                    </span>
                  </div>

                  <p className="text-[11px] text-slate-400 leading-relaxed">{m.completion_criteria}</p>

                  {linked && pct !== null && (
                    <div className="space-y-1 pt-1">
                      <div className="flex justify-between text-[10px] text-slate-400 tabular-nums-mono">
                        <span>Module 8 Progress (Current {linked.current_value} / {linked.target_value} {linked.unit})</span>
                        <span>{pct}%</span>
                      </div>
                      <div className="h-1.5 rounded-full bg-navy-950 overflow-hidden">
                        <div className="h-full rounded-full bg-electric-400 transition-all" style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    );
  }

  return (
    <CoachSectionFrame
      id="coach-goals-section"
      title="Personalized 4-Week & 12-Week Coaching Goals"
      subtitle="Baseline-anchored quantitative targets ready to commit into Module 8 Practice Tracker. Recommending a drill never marks a goal completed."
      badge={<EpistemicBadge kind="inference" label="Baseline → Target" />}
      actions={
        milestones.length > 0 ? (
          <button
            type="button"
            disabled={commitBusy || selectedIds.length === 0}
            onClick={() => onCommitGoals(selectedIds, includeStarter)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-400/35 bg-emerald-500/20 px-3.5 py-1.5 text-xs font-semibold text-emerald-100 hover:bg-emerald-500/30 disabled:opacity-50 transition"
          >
            <Target className="h-3.5 w-3.5" />
            {commitBusy ? 'Committing...' : `Commit ${selectedIds.length} Goal(s) to Tracker`}
          </button>
        ) : null
      }
    >
      {lastCommitResult && (
        <div className="rounded-xl border border-emerald-400/30 bg-emerald-950/20 p-3 text-xs text-emerald-100 flex items-start gap-2">
          <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
          <div className="space-y-0.5">
            <div>
              Committed <strong>{lastCommitResult.committed_count}</strong> new goal(s); skipped{' '}
              <strong>{lastCommitResult.skipped_duplicate_count}</strong> active duplicate(s).
            </div>
            <div className="text-[11px] text-emerald-200/80">{lastCommitResult.goals_remain_active_notice}</div>
          </div>
        </div>
      )}

      {dataStatus === 'insufficient_data' || milestones.length === 0 ? (
        <div className="rounded-xl border border-amber-400/25 bg-amber-950/20 p-4 flex items-start gap-2.5 text-xs text-amber-200">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <div>
            <div className="font-semibold">Quantitative Goals Suppressed</div>
            <p className="text-amber-100/80 mt-0.5">
              {suppressedReason ||
                'Insufficient match deliveries in this format/gender cohort to compute reliable baselines.'}
            </p>
          </div>
        </div>
      ) : (
        <>
          <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={includeStarter}
              onChange={(e) => setIncludeStarter(e.target.checked)}
              className="rounded border-sky-400/40 bg-navy-900 text-electric-500"
            />
            <span>Also log recommended starter drills as planned Practice Tracker entries (goals remain Active)</span>
          </label>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {renderGoalGroup('4-Week Short-Term Goals', shortGoals)}
            {renderGoalGroup('12-Week Long-Term Goals', longGoals)}
          </div>
        </>
      )}
    </CoachSectionFrame>
  );
}
