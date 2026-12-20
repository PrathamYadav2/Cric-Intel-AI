import { BookmarkPlus, CalendarCheck2, CheckCircle2, RefreshCw } from 'lucide-react';
import { useState } from 'react';
import type {
  DevelopmentRoadmap,
  RoadmapStatus,
  SavedCoachingRoadmapOut,
} from '../../api/coachingApi';
import { CoachSectionFrame, EpistemicBadge, InlineConfirmButton } from './CoachShared';

export function DevelopmentRoadmapPanel({
  roadmap,
  savedRoadmaps,
  roadmapBusy,
  roadmapNotice,
  onSaveRoadmap,
  onUpdateRoadmapStatus,
  onUpdateMilestoneStatus,
  onDeleteRoadmap,
}: {
  roadmap: DevelopmentRoadmap;
  savedRoadmaps: SavedCoachingRoadmapOut[];
  roadmapBusy: boolean;
  roadmapNotice?: string | null;
  onSaveRoadmap: (refreshExisting: boolean) => Promise<void>;
  onUpdateRoadmapStatus: (roadmapId: number, status: RoadmapStatus) => Promise<void>;
  onUpdateMilestoneStatus: (roadmapId: number, milestoneId: string, nextStatus: 'pending' | 'in_progress' | 'completed') => Promise<void>;
  onDeleteRoadmap: (roadmapId: number) => Promise<void>;
}) {
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);

  return (
    <CoachSectionFrame
      id="coach-roadmap-section"
      title="Development Roadmap & Reassessment Schedule"
      subtitle="Structured weekly training blocks, Week 4 & Week 12 telemetry review checkpoints, and saved SQLite roadmap persistence."
      badge={<EpistemicBadge kind="recommendation" label={`${roadmap.reassessment_points.length} Reassessment Gates`} />}
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={roadmapBusy}
            onClick={() => onSaveRoadmap(false)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-electric-400/35 bg-electric-500/20 px-3 py-1.5 text-xs font-semibold text-white hover:bg-electric-500/30 disabled:opacity-50 transition"
          >
            <BookmarkPlus className="h-3.5 w-3.5" />
            {roadmapBusy ? 'Saving...' : 'Save Roadmap'}
          </button>
          <button
            type="button"
            disabled={roadmapBusy}
            onClick={() => onSaveRoadmap(true)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-sky-400/25 bg-navy-900 px-3 py-1.5 text-xs font-medium text-sky-200 hover:bg-navy-800 disabled:opacity-50 transition"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh Active
          </button>
        </div>
      }
    >
      {roadmapNotice && (
        <div className="rounded-lg border border-sky-400/25 bg-sky-500/10 px-3 py-2 text-xs text-sky-200 flex items-center gap-2">
          <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
          <span>{roadmapNotice}</span>
        </div>
      )}

      {/* Weekly Structure & Reassessment Checkpoints */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="cric-panel p-4 space-y-2.5">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-sky-300">
            Weekly Practice Allocation
          </h3>
          <div className="space-y-2">
            {roadmap.weekly_practice_structure.map((blk) => (
              <div key={blk.block} className="rounded-xl border border-sky-400/10 bg-navy-900/60 p-3 space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-white">{blk.block}</span>
                  <span className="text-[11px] tabular-nums-mono text-sky-300">{blk.suggested_minutes} mins</span>
                </div>
                <div className="text-[11px] text-slate-300">Focus: {blk.focus}</div>
                <div className="flex flex-wrap items-center justify-between gap-1 text-[10px] text-slate-400">
                  <span>Drills: {blk.drill_ids.join(', ')}</span>
                  <EpistemicBadge
                    kind={blk.advice_type === 'evidence_backed' ? 'recommendation' : 'inference'}
                    label={blk.advice_type === 'evidence_backed' ? 'Evidence-Backed' : 'General'}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="cric-panel p-4 space-y-2.5">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-emerald-300 flex items-center gap-1.5">
            <CalendarCheck2 className="h-4 w-4" />
            Week 4 &amp; Week 12 Reassessment Checkpoints
          </h3>
          <div className="space-y-2">
            {roadmap.reassessment_points.map((cp) => (
              <div key={cp.checkpoint_week} className="rounded-xl border border-emerald-400/15 bg-navy-900/60 p-3 space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-white">{cp.label}</span>
                  <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-200">
                    Week {cp.checkpoint_week}
                  </span>
                </div>
                <div className="text-[11px] text-slate-300">
                  <strong>Practice Tracker Gate:</strong> {cp.practice_tracker_criteria}
                </div>
                <div className="text-[11px] text-slate-400">
                  <strong>Match Sample Gate:</strong> {cp.match_sample_criteria}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Persisted Roadmaps Management */}
      <div className="space-y-2 pt-1">
        <div className="text-xs font-semibold text-slate-200">Saved Roadmaps ({savedRoadmaps.length})</div>
        {savedRoadmaps.length === 0 ? (
          <div className="cric-panel p-4 text-xs text-slate-400">
            No saved coaching roadmaps in SQLite yet. Click <strong>Save Roadmap</strong> above to store this plan and track milestone progress.
          </div>
        ) : (
          <div className="space-y-3">
            {savedRoadmaps.map((rm) => (
              <div key={rm.id} className="cric-panel p-4 space-y-3 border-sky-400/20">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div>
                    <div className="text-xs font-semibold text-white">{rm.title}</div>
                    <div className="text-[11px] text-slate-400">
                      Role: {rm.focus_role.replace('_', ' ')} • {rm.canonical_format || rm.format_group} ({rm.gender ?? 'all'}) • Status:{' '}
                      <strong className="text-sky-300 uppercase">{rm.status}</strong>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      aria-label={`Roadmap status for ${rm.title}`}
                      value={rm.status}
                      disabled={roadmapBusy}
                      onChange={(e) => onUpdateRoadmapStatus(rm.id, e.target.value as RoadmapStatus)}
                      className="cric-select text-[11px]"
                    >
                      <option value="active">Active</option>
                      <option value="completed">Completed</option>
                      <option value="archived">Archived</option>
                    </select>
                    <InlineConfirmButton
                      label="Delete"
                      confirmLabel="Confirm Delete Roadmap"
                      confirming={confirmDeleteId === rm.id}
                      onToggleConfirm={(next) => setConfirmDeleteId(next ? rm.id : null)}
                      disabled={roadmapBusy}
                      onConfirm={async () => {
                        await onDeleteRoadmap(rm.id);
                        setConfirmDeleteId(null);
                      }}
                    />
                  </div>
                </div>

                {rm.roadmap.measurable_milestones.length > 0 && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {rm.roadmap.measurable_milestones.slice(0, 6).map((ms) => {
                      const mStat = (rm.milestone_statuses[ms.milestone_id] ?? 'pending') as
                        | 'pending'
                        | 'in_progress'
                        | 'completed';
                      return (
                        <div
                          key={ms.milestone_id}
                          className="rounded-lg border border-sky-400/10 bg-navy-900/70 px-3 py-2 flex items-center justify-between gap-2"
                        >
                          <div className="min-w-0">
                            <div className="text-[11px] font-medium text-slate-100 truncate">{ms.title}</div>
                            <div className="text-[10px] text-slate-400 tabular-nums-mono">
                              Wk {ms.target_week}: {ms.baseline_value} → {ms.target_value} {ms.unit}
                            </div>
                          </div>
                          <select
                            aria-label={`Milestone status for ${ms.title}`}
                            value={mStat}
                            disabled={roadmapBusy}
                            onChange={(e) =>
                              onUpdateMilestoneStatus(
                                rm.id,
                                ms.milestone_id,
                                e.target.value as 'pending' | 'in_progress' | 'completed',
                              )
                            }
                            className="cric-select text-[10px] shrink-0"
                          >
                            <option value="pending">Pending</option>
                            <option value="in_progress">In Progress</option>
                            <option value="completed">Completed</option>
                          </select>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </CoachSectionFrame>
  );
}
