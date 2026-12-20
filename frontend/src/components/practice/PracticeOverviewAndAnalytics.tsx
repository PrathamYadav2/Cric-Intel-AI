import { Award, BarChart3, Clock, Flame, Info, Target, Trophy } from 'lucide-react';
import { useState } from 'react';
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { PracticeAnalyticsReport } from '../../api/practiceApi';
import { PracticeSectionFrame, RecordedLogBadge } from './PracticeShared';

export function PracticeOverviewAndAnalytics({
  analytics,
}: {
  analytics: PracticeAnalyticsReport;
}) {
  const [periodView, setPeriodView] = useState<'weekly' | 'monthly'>('weekly');
  const series = periodView === 'weekly' ? analytics.weekly_consistency : analytics.monthly_consistency;
  const gCounts = analytics.goals_summary.status_counts;

  return (
    <PracticeSectionFrame
      id="practice-analytics-section"
      title="Overview Dashboard & Progress Analytics"
      subtitle={analytics.disclaimer}
      badge={<RecordedLogBadge label="Strictly Logged Evidence" />}
      actions={
        <div className="inline-flex rounded-xl border border-sky-400/20 bg-navy-950 p-0.5 text-[11px]">
          <button
            type="button"
            onClick={() => setPeriodView('weekly')}
            className={`rounded-lg px-2.5 py-1 font-medium transition ${
              periodView === 'weekly' ? 'bg-electric-500/25 text-white' : 'text-slate-400 hover:text-white'
            }`}
          >
            Weekly
          </button>
          <button
            type="button"
            onClick={() => setPeriodView('monthly')}
            className={`rounded-lg px-2.5 py-1 font-medium transition ${
              periodView === 'monthly' ? 'bg-electric-500/25 text-white' : 'text-slate-400 hover:text-white'
            }`}
          >
            Monthly
          </button>
        </div>
      }
    >
      {/* Top 5 Overview KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3 tabular-nums-mono">
        <div className="cric-panel p-3.5 space-y-0.5">
          <div className="text-[10px] uppercase tracking-wider text-slate-400 flex items-center gap-1">
            <Clock className="h-3 w-3 text-sky-400" /> Practice Hours
          </div>
          <div className="text-lg font-bold text-white">{analytics.total_practice_hours}h</div>
          <div className="text-[11px] text-slate-400">{analytics.total_duration_minutes} mins</div>
        </div>

        <div className="cric-panel p-3.5 space-y-0.5">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Sessions Completed</div>
          <div className="text-lg font-bold text-white">{analytics.total_sessions}</div>
          <div className="text-[11px] text-slate-400">
            Last 7d: {analytics.recent_7d_sessions} (Prev: {analytics.prior_7d_sessions})
          </div>
        </div>

        <div className="cric-panel p-3.5 space-y-0.5">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Drill Completion</div>
          <div className="text-lg font-bold text-emerald-300">
            {analytics.drill_completion_rate_pct != null ? `${analytics.drill_completion_rate_pct}%` : '—'}
          </div>
          <div className="text-[11px] text-slate-400">
            {analytics.total_entries} logged drills • Avg rating {analytics.avg_entry_rating ?? '—'}
          </div>
        </div>

        <div className="cric-panel p-3.5 space-y-0.5">
          <div className="text-[10px] uppercase tracking-wider text-slate-400 flex items-center gap-1">
            <Flame className="h-3 w-3 text-amber-400" /> Active Streak
          </div>
          <div className="text-lg font-bold text-amber-200">{analytics.streaks.current_streak_days}d</div>
          <div className="text-[11px] text-slate-400">
            Best: {analytics.streaks.longest_streak_days}d • Rest bridged: {analytics.streaks.scheduled_rest_days}
          </div>
        </div>

        <div className="cric-panel p-3.5 space-y-0.5 col-span-2 md:col-span-1">
          <div className="text-[10px] uppercase tracking-wider text-slate-400 flex items-center gap-1">
            <Target className="h-3 w-3 text-sky-400" /> Goal Progress
          </div>
          <div className="text-lg font-bold text-sky-300">
            {analytics.goals_summary.avg_completion_pct != null
              ? `${analytics.goals_summary.avg_completion_pct}%`
              : '—'}
          </div>
          <div className="text-[11px] text-slate-400">
            {gCounts.completed ?? 0} done / {gCounts.active ?? 0} active
          </div>
        </div>
      </div>

      {/* Consistency Chart + Skill Distribution */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7 cric-panel p-4 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-sky-300 flex items-center gap-1.5">
              <BarChart3 className="h-4 w-4" />
              {periodView === 'weekly' ? 'Weekly' : 'Monthly'} Practice Consistency (Hours)
            </h3>
            <span className="text-[10px] text-slate-400">{series.length} period(s)</span>
          </div>

          {series.length === 0 ? (
            <div className="h-44 flex items-center justify-center text-xs text-slate-400">
              Log your first practice session below to track {periodView} training consistency.
            </div>
          ) : (
            <div className="h-48 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={series} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
                  <XAxis dataKey="period" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#070c1b',
                      borderColor: 'rgba(56, 189, 248, 0.3)',
                      borderRadius: '0.75rem',
                      fontSize: '11px',
                      color: '#f1f5f9',
                    }}
                  />
                  <Bar dataKey="practice_hours" name="Hours" fill="#38bdf8" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="lg:col-span-5 cric-panel p-4 space-y-3">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-sky-300">
            Skill-Specific Distribution
          </h3>
          {analytics.category_distribution.length === 0 ? (
            <p className="text-xs text-slate-400">
              Skill shares across Batting, Bowling, Fielding, Wicketkeeping, and Fitness appear as drill entries are logged.
            </p>
          ) : (
            <div className="space-y-2.5">
              {analytics.category_distribution.map((cat) => (
                <div key={cat.skill_category} className="space-y-1">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-semibold text-white capitalize">{cat.skill_category}</span>
                    <span className="text-slate-300 tabular-nums-mono">
                      {cat.share_pct}% ({cat.entries_count} drills • Comp: {cat.completion_pct ?? '—'}%)
                    </span>
                  </div>
                  <div className="h-1.5 rounded-full bg-navy-900 overflow-hidden">
                    <div
                      className="h-full rounded-full bg-electric-400 transition-all"
                      style={{ width: `${Math.min(100, Math.max(4, cat.share_pct))}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Explicit Streak Rule */}
          <div className="rounded-xl border border-sky-400/15 bg-navy-900/60 p-3 text-[11px] text-slate-400 space-y-1">
            <div className="font-semibold text-slate-200 inline-flex items-center gap-1">
              <Info className="h-3.5 w-3.5 text-sky-400" /> Streak Rule
            </div>
            <p className="leading-relaxed">{analytics.streaks.streak_rule_definition}</p>
          </div>
        </div>
      </div>

      {/* Personal Records & Goal Completion History */}
      {(analytics.personal_records.length > 0 || analytics.recent_goal_progress_logs.length > 0) && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="cric-panel p-4 space-y-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-emerald-300 flex items-center gap-1.5">
              <Trophy className="h-4 w-4" /> Recorded Training Personal Records
            </h3>
            {analytics.personal_records.length === 0 ? (
              <p className="text-xs text-slate-400">No session records yet.</p>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {analytics.personal_records.map((rec) => (
                  <div key={rec.record_key} className="rounded-xl border border-emerald-400/20 bg-emerald-950/15 p-3">
                    <div className="text-[10px] uppercase tracking-wider text-emerald-300">{rec.label}</div>
                    <div className="text-sm font-bold text-white tabular-nums-mono mt-0.5">
                      {rec.value} <span className="text-xs font-normal text-slate-300">{rec.unit}</span>
                    </div>
                    <div className="text-[10px] text-slate-400 mt-0.5">{rec.detail}</div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="cric-panel p-4 space-y-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-sky-300 flex items-center gap-1.5">
              <Award className="h-4 w-4" /> Recent Goal Progress &amp; Completion Logs
            </h3>
            {analytics.recent_goal_progress_logs.length === 0 ? (
              <p className="text-xs text-slate-400">No timestamped goal progress updates yet.</p>
            ) : (
              <div className="space-y-1.5 max-h-40 overflow-y-auto pr-1">
                {analytics.recent_goal_progress_logs.slice(0, 8).map((log) => (
                  <div
                    key={log.id}
                    className="rounded-lg border border-sky-400/10 bg-navy-900/60 px-3 py-1.5 text-[11px] flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <div className="font-medium text-white truncate">{log.goal_title || `Goal #${log.goal_id}`}</div>
                      <div className="text-[10px] text-slate-400 truncate">
                        {log.previous_value ?? '0'} → {log.new_value} {log.unit || ''} ({log.new_status})
                        {log.note ? ` • ${log.note}` : ''}
                      </div>
                    </div>
                    <span className="text-[10px] text-slate-400 tabular-nums-mono shrink-0">
                      {log.recorded_at.slice(0, 10)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </PracticeSectionFrame>
  );
}
