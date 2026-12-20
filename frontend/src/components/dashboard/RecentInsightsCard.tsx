import { Brain, Dumbbell, FlaskConical, MapPin, ShieldCheck } from 'lucide-react';
import { Link } from 'react-router-dom';
import type {
  DecisionExplanation,
  PracticeProgressSummary,
  TacticalPlanOut,
} from '../../types/api';
import { CardSkeleton, EmptyStateCard } from '../common/StateCards';
import { TeamBadge } from '../common/TeamBadge';

interface RecentInsightsCardProps {
  featuredTeamName?: string | null;
  featuredVenueName?: string | null;
  teamInsight: DecisionExplanation | null;
  venueInsight: DecisionExplanation | null;
  practiceProgress: PracticeProgressSummary | null;
  tacticalPlans: TacticalPlanOut[];
  loading: boolean;
}

function extractStatPills(evidence: Record<string, unknown>): Array<{ label: string; value: string }> {
  const pills: Array<{ label: string; value: string }> = [];
  const candidateKeys: Array<[string, string]> = [
    ['matches_played', 'Matches'],
    ['normal_win_pct', 'Win %'],
    ['completed_normal_matches', 'Completed'],
    ['avg_1st_innings_score', 'Avg 1st Inn'],
    ['chase_win_pct', 'Chase Win %'],
  ];

  for (const [key, label] of candidateKeys) {
    const val = evidence[key];
    if (typeof val === 'number') {
      const formatted = key.endsWith('pct') ? `${val.toFixed(1)}%` : String(val);
      pills.push({ label, value: formatted });
    }
    if (pills.length >= 3) break;
  }
  return pills;
}

export function RecentInsightsCard({
  featuredTeamName,
  featuredVenueName,
  teamInsight,
  venueInsight,
  practiceProgress,
  tacticalPlans,
  loading,
}: RecentInsightsCardProps) {
  if (loading) {
    return <CardSkeleton rows={5} heightClass="min-h-[280px]" />;
  }

  const teamPills = teamInsight ? extractStatPills(teamInsight.statistical_evidence) : [];
  const venuePills = venueInsight ? extractStatPills(venueInsight.statistical_evidence) : [];

  return (
    <section
      aria-label="Recent Insights"
      className="cric-card p-5 flex flex-col justify-between gap-4 h-full"
    >
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <Brain className="h-4 w-4 text-sky-400" />
            Recent Insights
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Genuine analytics briefs from `/explainer` & SQLite workspace progress
          </p>
        </div>
        <span className="cric-pill text-[10px]">
          <ShieldCheck className="h-3 w-3 text-emerald-400" />
          Verified Analytics
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3.5 flex-1">
        {/* Column 1: Team & Venue Insight Feed */}
        <div className="space-y-3 flex flex-col">
          {teamInsight ? (
            <article className="cric-panel p-4 space-y-2.5 flex-1 hover:border-sky-400/30 transition">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  {featuredTeamName && <TeamBadge teamName={featuredTeamName} size="sm" />}
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-white truncate">
                      {featuredTeamName || 'Team Performance Brief'}
                    </div>
                    <div className="text-[10px] uppercase tracking-wider text-sky-400">
                      Team Intelligence
                    </div>
                  </div>
                </div>
                {teamInsight.is_low_sample && (
                  <span className="rounded-full border border-amber-400/30 bg-amber-500/10 px-2 py-0.5 text-[10px] text-amber-300 shrink-0">
                    Low Sample
                  </span>
                )}
              </div>

              <p className="text-xs text-slate-200 leading-relaxed">{teamInsight.summary}</p>

              {teamPills.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-0.5">
                  {teamPills.map((p) => (
                    <span
                      key={p.label}
                      className="rounded-lg border border-sky-400/15 bg-navy-900/90 px-2 py-0.5 text-[10px] text-slate-300 tabular-nums-mono"
                    >
                      {p.label}: <strong className="text-sky-300">{p.value}</strong>
                    </span>
                  ))}
                </div>
              )}
            </article>
          ) : null}

          {venueInsight ? (
            <article className="cric-panel p-4 space-y-2.5 flex-1 hover:border-sky-400/30 transition">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  <div className="h-7 w-7 rounded-lg border border-sky-400/25 bg-electric-600/15 flex items-center justify-center text-sky-300 shrink-0">
                    <MapPin className="h-3.5 w-3.5" />
                  </div>
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-white truncate">
                      {featuredVenueName || 'Venue Dynamics Brief'}
                    </div>
                    <div className="text-[10px] uppercase tracking-wider text-sky-400">
                      Ground Conditions
                    </div>
                  </div>
                </div>
                {venueInsight.is_low_sample && (
                  <span className="rounded-full border border-amber-400/30 bg-amber-500/10 px-2 py-0.5 text-[10px] text-amber-300 shrink-0">
                    Low Sample
                  </span>
                )}
              </div>

              <p className="text-xs text-slate-200 leading-relaxed">{venueInsight.summary}</p>

              {venuePills.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-0.5">
                  {venuePills.map((p) => (
                    <span
                      key={p.label}
                      className="rounded-lg border border-sky-400/15 bg-navy-900/90 px-2 py-0.5 text-[10px] text-slate-300 tabular-nums-mono"
                    >
                      {p.label}: <strong className="text-sky-300">{p.value}</strong>
                    </span>
                  ))}
                </div>
              )}
            </article>
          ) : null}

          {!teamInsight && !venueInsight && (
            <EmptyStateCard
              title="No automated briefs generated yet"
              message="Select a match with team and venue records to generate format-aware tactical explanations."
            />
          )}
        </div>

        {/* Column 2: Practice & Tactical Plans Feed */}
        <div className="space-y-3 flex flex-col justify-between">
          <div className="cric-panel p-4 space-y-2.5 flex-1 hover:border-sky-400/30 transition">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <div className="h-7 w-7 rounded-lg border border-sky-400/25 bg-electric-600/15 flex items-center justify-center text-sky-300">
                  <Dumbbell className="h-3.5 w-3.5" />
                </div>
                <div>
                  <div className="text-xs font-semibold text-white">Practice & Progress</div>
                  <div className="text-[10px] uppercase tracking-wider text-sky-400">
                    SQLite Tracker
                  </div>
                </div>
              </div>
              <Link to="/practice-tracker" className="text-[11px] font-medium text-sky-400 hover:text-sky-300">
                Open →
              </Link>
            </div>
            {practiceProgress?.has_history ? (
              <div className="grid grid-cols-3 gap-2 pt-1">
                <div className="rounded-lg bg-navy-900/90 p-2">
                  <div className="text-[10px] text-slate-400">Sessions</div>
                  <div className="text-sm font-bold text-white tabular-nums-mono">
                    {practiceProgress.total_sessions}
                  </div>
                </div>
                <div className="rounded-lg bg-navy-900/90 p-2">
                  <div className="text-[10px] text-slate-400">Minutes</div>
                  <div className="text-sm font-bold text-white tabular-nums-mono">
                    {practiceProgress.total_minutes}
                  </div>
                </div>
                <div className="rounded-lg bg-navy-900/90 p-2">
                  <div className="text-[10px] text-slate-400">Active Goals</div>
                  <div className="text-sm font-bold text-sky-300 tabular-nums-mono">
                    {practiceProgress.active_goals}
                  </div>
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-400 leading-relaxed">
                No practice sessions logged in SQLite yet. Log net sessions and drill targets in
                Practice Tracker.
              </p>
            )}
          </div>

          <div className="cric-panel p-4 space-y-2.5 flex-1 hover:border-sky-400/30 transition">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <div className="h-7 w-7 rounded-lg border border-sky-400/25 bg-electric-600/15 flex items-center justify-center text-sky-300">
                  <FlaskConical className="h-3.5 w-3.5" />
                </div>
                <div>
                  <div className="text-xs font-semibold text-white">Saved Tactical Plans</div>
                  <div className="text-[10px] uppercase tracking-wider text-sky-400">
                    Strategy Lab
                  </div>
                </div>
              </div>
              <Link to="/tactical-lab" className="text-[11px] font-medium text-sky-400 hover:text-sky-300">
                Open →
              </Link>
            </div>
            {tacticalPlans.length > 0 ? (
              <ul className="space-y-1.5">
                {tacticalPlans.map((plan) => (
                  <li
                    key={plan.id}
                    className="flex items-center justify-between text-xs text-slate-200 border-b border-sky-400/10 pb-1 last:border-0 last:pb-0"
                  >
                    <span className="truncate font-medium">{plan.title}</span>
                    <span className="text-[10px] font-mono text-sky-300 shrink-0 ml-2">
                      {plan.match_format} · {plan.status}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-slate-400 leading-relaxed">
                No tactical plans saved yet. Create opponent exploitation plans in Tactical Lab.
              </p>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
