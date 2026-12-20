import { Dumbbell, Sparkles } from 'lucide-react';
import type { CuratedDrill, RoadmapPrioritySkill } from '../../api/coachingApi';
import { CoachSectionFrame, EpistemicBadge } from './CoachShared';

export function SkillDevelopmentPanel({
  prioritySkills,
  drillsById,
  onSelectDrillToLog,
}: {
  prioritySkills: RoadmapPrioritySkill[];
  drillsById: Record<string, CuratedDrill>;
  onSelectDrillToLog: (drill: CuratedDrill) => void;
}) {
  return (
    <CoachSectionFrame
      id="coach-skill-dev-section"
      title="Skill Development Priorities"
      subtitle="Ranked technical focus areas pairing telemetry-backed weaknesses with curated coaching drills. Evidence-backed recommendations are strictly separated from general role guidance."
      badge={<EpistemicBadge kind="recommendation" label="Non-Medical Skill Focus" />}
    >
      {prioritySkills.length === 0 ? (
        <p className="text-xs text-slate-400">
          Select a player and cohort above to inspect tailored skill priorities.
        </p>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {prioritySkills.map((item) => {
            const isEvidence = item.advice_type === 'evidence_backed';
            return (
              <div
                key={`${item.rank}-${item.focus_area}`}
                className={`cric-panel p-4 space-y-2.5 ${
                  isEvidence ? 'border-emerald-400/25' : 'border-sky-400/15'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-electric-500/20 text-[10px] font-bold text-sky-200 tabular-nums-mono">
                        #{item.rank}
                      </span>
                      <span className="text-xs font-semibold text-white">{item.focus_area}</span>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <EpistemicBadge
                        kind={isEvidence ? 'recommendation' : 'inference'}
                        label={isEvidence ? 'Evidence-Backed' : 'Curated General'}
                      />
                      <span className="text-[10px] uppercase tracking-wider text-slate-400">
                        {item.skill_category} • Priority: {item.priority_level}
                      </span>
                    </div>
                  </div>
                  <span className="text-[11px] tabular-nums-mono text-sky-300 shrink-0">
                    Conf {item.confidence_score.toFixed(0)}%
                  </span>
                </div>

                <p className="text-[11px] text-slate-300 leading-relaxed">{item.evidence_basis}</p>

                <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-sky-400/10">
                  {item.recommended_drill_ids.map((did) => {
                    const drill = drillsById[did];
                    return (
                      <button
                        key={did}
                        type="button"
                        onClick={() => drill && onSelectDrillToLog(drill)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-sky-400/25 bg-sky-500/10 px-2.5 py-1 text-[11px] font-medium text-sky-200 hover:bg-sky-500/20 transition"
                      >
                        <Dumbbell className="h-3 w-3" />
                        {drill ? `Log: ${drill.title}` : did}
                      </button>
                    );
                  })}
                  <span className="text-[10px] text-slate-400 inline-flex items-center gap-1 ml-auto">
                    <Sparkles className="h-3 w-3 text-sky-400" />
                    Skill Drill Only
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </CoachSectionFrame>
  );
}
