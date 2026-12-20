import { ArrowUpRight, CheckCircle2, Clock, Dumbbell, ListChecks } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import type {
  CoachingPracticeProgressSummary,
  PracticeGoalOut,
  PracticeReassessmentSummary,
  PracticeSessionSummary,
} from '../../api/coachingApi';
import { CoachSectionFrame, EpistemicBadge } from './CoachShared';

export function PracticeIntegrationPanel({
  progress,
  reassessment,
  goals,
  sessions,
  onUpdateGoalProgress,
}: {
  progress?: CoachingPracticeProgressSummary | null;
  reassessment?: PracticeReassessmentSummary | null;
  goals: PracticeGoalOut[];
  sessions: PracticeSessionSummary[];
  onUpdateGoalProgress: (
    goal: PracticeGoalOut,
    currentValue: number,
    status: 'active' | 'completed' | 'paused' | 'archived',
  ) => Promise<void>;
}) {
  const [editingGoalId, setEditingGoalId] = useState<number | null>(null);
  const [draftVal, setDraftVal] = useState('');
  const [draftStatus, setDraftStatus] = useState<'active' | 'completed' | 'paused' | 'archived'>('active');
  const [savingGoal, setSavingGoal] = useState(false);

  const activeGoals = goals.filter((g) => g.status === 'active' || g.status === 'paused');
  const completedGoals = goals.filter((g) => g.status === 'completed');

  return (
    <CoachSectionFrame
      id="coach-practice-bridge-section"
      title="Module 8 Practice Tracker Integration"
      subtitle="Practice Tracker is the authoritative source of truth for completed sessions and goal attainment. Update live goal progress here or open the full Practice Tracker workspace."
      badge={<EpistemicBadge kind="measured" label="SQLite Module 8 Sync" />}
      actions={
        <Link
          to="/practice-tracker"
          className="inline-flex items-center gap-1.5 rounded-xl border border-sky-400/30 bg-sky-500/15 px-3 py-1.5 text-xs font-semibold text-sky-200 hover:bg-sky-500/25 transition"
        >
          Open Practice Tracker
          <ArrowUpRight className="h-3.5 w-3.5" />
        </Link>
      }
    >
      {/* Top KPI Summary */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 tabular-nums-mono">
        <div className="cric-panel p-3.5">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Sessions Logged</div>
          <div className="text-lg font-bold text-white mt-0.5">{progress?.total_sessions ?? 0}</div>
          <div className="text-[11px] text-slate-400">
            {progress?.total_duration_minutes ?? 0} mins total
          </div>
        </div>
        <div className="cric-panel p-3.5">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Active Goals</div>
          <div className="text-lg font-bold text-sky-300 mt-0.5">{activeGoals.length}</div>
          <div className="text-[11px] text-slate-400">Pending completion in tracker</div>
        </div>
        <div className="cric-panel p-3.5">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Completed Goals</div>
          <div className="text-lg font-bold text-emerald-300 mt-0.5">{completedGoals.length}</div>
          <div className="text-[11px] text-slate-400">Verified in SQLite user_goals</div>
        </div>
        <div className="cric-panel p-3.5">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Reassessment Cue</div>
          <div className="text-sm font-bold text-white mt-1">
            {reassessment?.recommended_reassessment_due ? 'Due Now' : 'Building Volume'}
          </div>
          <div className="text-[11px] text-slate-400">
            Cohort sessions: {reassessment?.sessions_in_cohort_format ?? 0}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Tracked Goals */}
        <div className="cric-panel p-4 space-y-2.5">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-sky-300 flex items-center gap-1.5">
            <ListChecks className="h-4 w-4" />
            Committed Practice Goals ({goals.length})
          </h3>
          {goals.length === 0 ? (
            <p className="text-xs text-slate-400">
              No Practice Tracker goals recorded yet. Commit 4-week or 12-week goals in Section D above to track progress here.
            </p>
          ) : (
            <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
              {goals.map((g) => {
                const isEditing = editingGoalId === g.id;
                return (
                  <div key={g.id} className="rounded-xl border border-sky-400/12 bg-navy-900/60 p-3 space-y-2">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="text-xs font-semibold text-white">{g.title}</div>
                        <div className="text-[11px] text-slate-400 tabular-nums-mono">
                          Current: <strong className="text-slate-200">{g.current_value}</strong> / Target:{' '}
                          <strong className="text-emerald-300">{g.target_value}</strong> {g.unit} • Due {g.target_date}
                        </div>
                      </div>
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                          g.status === 'completed'
                            ? 'bg-emerald-500/20 text-emerald-200'
                            : 'bg-sky-500/15 text-sky-200'
                        }`}
                      >
                        {g.status === 'completed' && <CheckCircle2 className="h-3 w-3" />}
                        {g.status}
                      </span>
                    </div>

                    {isEditing ? (
                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        <input
                          type="number"
                          step="0.1"
                          value={draftVal}
                          onChange={(e) => setDraftVal(e.target.value)}
                          aria-label={`Updated value for ${g.title}`}
                          className="cric-input w-24 text-xs py-1"
                        />
                        <select
                          aria-label={`Updated status for ${g.title}`}
                          value={draftStatus}
                          onChange={(e) => setDraftStatus(e.target.value as typeof draftStatus)}
                          className="cric-select text-[11px]"
                        >
                          <option value="active">Active</option>
                          <option value="completed">Completed</option>
                          <option value="paused">Paused</option>
                          <option value="archived">Archived</option>
                        </select>
                        <button
                          type="button"
                          disabled={savingGoal}
                          onClick={async () => {
                            setSavingGoal(true);
                            try {
                              await onUpdateGoalProgress(g, Number(draftVal) || 0, draftStatus);
                              setEditingGoalId(null);
                            } finally {
                              setSavingGoal(false);
                            }
                          }}
                          className="rounded-lg bg-electric-500/25 border border-electric-400/40 px-2.5 py-1 text-[11px] font-semibold text-white"
                        >
                          Save
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingGoalId(null)}
                          className="text-[11px] text-slate-400 hover:text-white"
                        >
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={() => {
                          setEditingGoalId(g.id);
                          setDraftVal(String(g.current_value));
                          setDraftStatus(g.status);
                        }}
                        className="text-[11px] text-sky-300 hover:underline"
                      >
                        Update Real Progress in Tracker
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Linked Practice Sessions */}
        <div className="cric-panel p-4 space-y-2.5">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-sky-300 flex items-center gap-1.5">
            <Dumbbell className="h-4 w-4" />
            Recent Linked Practice Sessions ({sessions.length})
          </h3>
          {sessions.length === 0 ? (
            <p className="text-xs text-slate-400">
              No sessions recorded yet. Log any drill from the Coaching Drills Library to record execution ratings and build reassessment history.
            </p>
          ) : (
            <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
              {sessions.map((s) => (
                <div key={s.id} className="rounded-xl border border-sky-400/12 bg-navy-900/60 p-3 flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-white capitalize truncate">
                      {s.session_type.replace(/_/g, ' ')} {s.match_format ? `• ${s.match_format}` : ''}
                    </div>
                    <div className="text-[11px] text-slate-400 truncate">
                      {s.session_date} {s.notes ? `— ${s.notes}` : ''}
                    </div>
                  </div>
                  <span className="inline-flex items-center gap-1 text-[11px] tabular-nums-mono text-sky-300 shrink-0">
                    <Clock className="h-3 w-3" /> {s.duration_minutes}m
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </CoachSectionFrame>
  );
}
