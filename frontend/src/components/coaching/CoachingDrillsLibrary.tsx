import { BookOpen, CheckCircle2, Clock, Dumbbell, Filter } from 'lucide-react';
import { useMemo, useState } from 'react';
import type { CuratedDrill, DrillDifficulty, DrillSkillCategory } from '../../api/coachingApi';
import { CoachSectionFrame, EpistemicBadge } from './CoachShared';

export function CoachingDrillsLibrary({
  drills,
  evidenceDrillIds,
  detectedRole,
  onLogDrillSession,
}: {
  drills: CuratedDrill[];
  evidenceDrillIds: Set<string>;
  detectedRole?: string;
  onLogDrillSession: (drill: CuratedDrill, targetReps: number, actualReps: number, rating: number) => Promise<void>;
}) {
  const [categoryFilter, setCategoryFilter] = useState<'all' | DrillSkillCategory>('all');
  const [roleFilter, setRoleFilter] = useState<string>('all');
  const [difficultyFilter, setDifficultyFilter] = useState<'all' | DrillDifficulty>('all');
  const [onlyEvidence, setOnlyEvidence] = useState(false);
  const [activeLogDrill, setActiveLogDrill] = useState<CuratedDrill | null>(null);
  const [targetReps, setTargetReps] = useState('24');
  const [actualReps, setActualReps] = useState('20');
  const [rating, setRating] = useState('4');
  const [loggingBusy, setLoggingBusy] = useState(false);
  const [logNotice, setLogNotice] = useState<string | null>(null);

  const filteredDrills = useMemo(() => {
    return drills.filter((d) => {
      if (categoryFilter !== 'all' && d.skill_category !== categoryFilter) return false;
      if (roleFilter !== 'all') {
        const roles = d.suitable_roles ?? ['all'];
        if (!roles.includes(roleFilter) && !roles.includes('all')) return false;
      }
      if (difficultyFilter !== 'all' && d.difficulty !== difficultyFilter) return false;
      if (onlyEvidence && !evidenceDrillIds.has(d.drill_id)) return false;
      return true;
    });
  }, [drills, categoryFilter, roleFilter, difficultyFilter, onlyEvidence, evidenceDrillIds]);

  async function handleQuickLog(e: React.FormEvent) {
    e.preventDefault();
    if (!activeLogDrill) return;
    setLoggingBusy(true);
    try {
      await onLogDrillSession(
        activeLogDrill,
        Math.max(1, Number(targetReps) || 24),
        Math.max(0, Number(actualReps) || 0),
        Math.min(5, Math.max(1, Number(rating) || 4)),
      );
      setLogNotice(`Logged '${activeLogDrill.title}' into Module 8 Practice Tracker.`);
      setActiveLogDrill(null);
    } finally {
      setLoggingBusy(false);
    }
  }

  return (
    <CoachSectionFrame
      id="coach-drills-section"
      title={`Coaching Drills Library (${filteredDrills.length} of ${drills.length} Drills)`}
      subtitle="Full non-medical technical drill catalog covering Batting, Bowling, Fielding, Wicketkeeping, and Pressure Situations."
      badge={<EpistemicBadge kind="recommendation" label={`${drills.length} Skill Drills`} />}
      actions={
        detectedRole && detectedRole !== 'insufficient_data' ? (
          <button
            type="button"
            onClick={() => setRoleFilter(roleFilter === detectedRole ? 'all' : detectedRole)}
            className={`rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
              roleFilter === detectedRole
                ? 'border-electric-400 bg-electric-500/20 text-white'
                : 'border-sky-400/20 bg-navy-950 text-sky-200 hover:border-sky-400/40'
            }`}
          >
            Match Role: {detectedRole.replace('_', ' ')}
          </button>
        ) : null
      }
    >
      {/* Filters */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 items-end">
        <label className="space-y-1 text-[11px] text-slate-400">
          <span className="inline-flex items-center gap-1">
            <Filter className="h-3 w-3" /> Skill Category
          </span>
          <select
            aria-label="Filter Drills by Skill Category"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value as 'all' | DrillSkillCategory)}
            className="cric-select w-full"
          >
            <option value="all">All Categories ({drills.length})</option>
            <option value="batting">Batting</option>
            <option value="bowling">Bowling</option>
            <option value="fielding">Fielding</option>
            <option value="wicketkeeping">Wicketkeeping</option>
            <option value="pressure">Pressure Situations</option>
          </select>
        </label>

        <label className="space-y-1 text-[11px] text-slate-400">
          <span>Player Role Suitability</span>
          <select
            aria-label="Filter Drills by Role"
            value={roleFilter}
            onChange={(e) => setRoleFilter(e.target.value)}
            className="cric-select w-full"
          >
            <option value="all">All Roles</option>
            <option value="batter">Batter</option>
            <option value="bowler">Bowler</option>
            <option value="all_rounder">All-Rounder</option>
            <option value="wicketkeeper_batter">Wicketkeeper-Batter</option>
          </select>
        </label>

        <label className="space-y-1 text-[11px] text-slate-400">
          <span>Difficulty Level</span>
          <select
            aria-label="Filter Drills by Difficulty"
            value={difficultyFilter}
            onChange={(e) => setDifficultyFilter(e.target.value as 'all' | DrillDifficulty)}
            className="cric-select w-full"
          >
            <option value="all">All Difficulties</option>
            <option value="foundational">Foundational</option>
            <option value="intermediate">Intermediate</option>
            <option value="advanced">Advanced</option>
          </select>
        </label>

        <label className="flex items-center gap-2 rounded-xl border border-sky-400/15 bg-navy-950/75 px-3 py-2 text-xs text-slate-200 cursor-pointer">
          <input
            type="checkbox"
            checked={onlyEvidence}
            onChange={(e) => setOnlyEvidence(e.target.checked)}
            className="rounded border-sky-400/40 bg-navy-900 text-electric-500"
          />
          <span>Evidence-Backed Only ({evidenceDrillIds.size})</span>
        </label>
      </div>

      {logNotice && (
        <div className="rounded-lg border border-emerald-400/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200 flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5">
            <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
            {logNotice}
          </span>
          <button type="button" onClick={() => setLogNotice(null)} className="text-[11px] underline">
            Dismiss
          </button>
        </div>
      )}

      {/* Inline Practice Logger */}
      {activeLogDrill && (
        <form onSubmit={handleQuickLog} className="cric-panel p-4 border-electric-400/35 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="text-xs font-semibold text-white">
              Log Completed Reps to Practice Tracker: {activeLogDrill.title}
            </div>
            <button type="button" onClick={() => setActiveLogDrill(null)} className="text-xs text-slate-400 hover:text-white">
              Cancel
            </button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Target Balls / Reps</span>
              <input
                type="number"
                min={1}
                value={targetReps}
                onChange={(e) => setTargetReps(e.target.value)}
                className="cric-input w-full text-xs"
              />
            </label>
            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Actual Completed</span>
              <input
                type="number"
                min={0}
                value={actualReps}
                onChange={(e) => setActualReps(e.target.value)}
                className="cric-input w-full text-xs"
              />
            </label>
            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Execution Rating (1–5)</span>
              <select value={rating} onChange={(e) => setRating(e.target.value)} className="cric-select w-full">
                <option value="5">5 — High Precision</option>
                <option value="4">4 — Solid Control</option>
                <option value="3">3 — Consistent Base</option>
                <option value="2">2 — Needs Repetition</option>
                <option value="1">1 — Early Warmup</option>
              </select>
            </label>
          </div>
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={loggingBusy}
              className="rounded-lg border border-sky-400/40 bg-electric-500/25 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-electric-500/35 disabled:opacity-50"
            >
              {loggingBusy ? 'Logging...' : 'Save Session to Module 8'}
            </button>
          </div>
        </form>
      )}

      {/* Drill Cards Grid */}
      {filteredDrills.length === 0 ? (
        <div className="cric-panel p-5 text-center text-xs text-slate-400">
          No drills matched the current category/role/difficulty filters. Reset filters to inspect all {drills.length} drills.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {filteredDrills.map((d) => {
            const isEvidence = evidenceDrillIds.has(d.drill_id);
            return (
              <article
                key={d.drill_id}
                className={`cric-panel p-4 flex flex-col justify-between gap-3 ${
                  isEvidence ? 'border-emerald-400/30' : 'border-sky-400/12'
                }`}
              >
                <div className="space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div className="space-y-1">
                      <h3 className="text-xs font-semibold text-white">{d.title}</h3>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <EpistemicBadge
                          kind={isEvidence ? 'recommendation' : 'inference'}
                          label={isEvidence ? 'Evidence-Backed' : 'General Guidance'}
                        />
                        <span className="rounded-md bg-navy-800 px-1.5 py-0.5 text-[10px] font-medium uppercase text-sky-200">
                          {d.skill_category}
                        </span>
                        <span className="rounded-md bg-navy-900 px-1.5 py-0.5 text-[10px] capitalize text-slate-300">
                          {d.difficulty}
                        </span>
                        <span className="text-[10px] text-slate-400 inline-flex items-center gap-1">
                          <Clock className="h-3 w-3" /> {d.suggested_duration}
                        </span>
                      </div>
                    </div>
                  </div>

                  <p className="text-[11px] text-slate-200">
                    <strong className="text-sky-300">Objective:</strong> {d.objective || d.description}
                  </p>

                  {d.instructions.length > 0 && (
                    <ol className="text-[11px] text-slate-400 space-y-0.5 pl-4 list-decimal">
                      {d.instructions.map((step, i) => (
                        <li key={i}>{step}</li>
                      ))}
                    </ol>
                  )}
                </div>

                <div className="space-y-2 border-t border-sky-400/10 pt-2.5">
                  <div className="text-[11px] text-emerald-200/90 flex items-start gap-1.5">
                    <BookOpen className="h-3.5 w-3.5 shrink-0 mt-0.5 text-emerald-400" />
                    <span>
                      <strong>Completion Criteria:</strong> {d.measurable_completion_criteria || d.measurable_target}
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-2 text-[10px] text-slate-400">
                    <span>Roles: {d.suitable_roles.join(', ')}</span>
                    <button
                      type="button"
                      onClick={() => setActiveLogDrill(d)}
                      className="inline-flex items-center gap-1 rounded-lg border border-sky-400/25 bg-sky-500/10 px-2.5 py-1 text-[11px] font-medium text-sky-200 hover:bg-sky-500/20 transition"
                    >
                      <Dumbbell className="h-3 w-3" />
                      Log Drill
                    </button>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </CoachSectionFrame>
  );
}
