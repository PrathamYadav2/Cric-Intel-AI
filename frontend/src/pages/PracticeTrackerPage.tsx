import { Dumbbell, ExternalLink, RefreshCw, Sparkles } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { fetchCoachingDrills, type CuratedDrill, type PracticeGoalOut } from '../api/coachingApi';
import {
  clearPracticeClientCache,
  fetchPracticeAnalytics,
  fetchPracticeCalendar,
  fetchPracticeGoalsList,
  fetchPracticeSessionsList,
  type PracticeAnalyticsReport,
  type PracticeCalendarResponse,
  type PracticeSessionSummaryExt,
} from '../api/practiceApi';
import { CardSkeleton, ErrorStateCard } from '../components/common/StateCards';
import { PracticeCalendarAndPlannerPanel } from '../components/practice/PracticeCalendarAndPlannerPanel';
import { PracticeGoalsAndMilestonesPanel } from '../components/practice/PracticeGoalsAndMilestonesPanel';
import { PracticeOverviewAndAnalytics } from '../components/practice/PracticeOverviewAndAnalytics';
import {
  PracticeSessionLoggerAndHistory,
  type SessionFilterState,
} from '../components/practice/PracticeSessionLoggerAndHistory';

const DEFAULT_FILTERS: SessionFilterState = {
  q: '',
  trainingFocus: '',
  matchFormat: '',
  difficulty: '',
  goalId: '',
};

function currentMonthIso(): string {
  return new Date().toISOString().slice(0, 7);
}

export function PracticeTrackerPage() {
  const [filters, setFilters] = useState<SessionFilterState>(DEFAULT_FILTERS);
  const [activeMonth, setActiveMonth] = useState<string>(currentMonthIso());
  const [analytics, setAnalytics] = useState<PracticeAnalyticsReport | null>(null);
  const [sessions, setSessions] = useState<PracticeSessionSummaryExt[]>([]);
  const [goals, setGoals] = useState<PracticeGoalOut[]>([]);
  const [calendar, setCalendar] = useState<PracticeCalendarResponse | null>(null);
  const [drills, setDrills] = useState<CuratedDrill[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadWorkspace = useCallback(
    async (signal?: AbortSignal) => {
      setError(null);
      try {
        const [analyticsRes, sessionsRes, goalsRes, calendarRes, drillsRes] = await Promise.all([
          fetchPracticeAnalytics({}, signal),
          fetchPracticeSessionsList(
            {
              q: filters.q || undefined,
              trainingFocus: filters.trainingFocus || undefined,
              matchFormat: filters.matchFormat || undefined,
              difficulty: filters.difficulty || undefined,
              goalId: filters.goalId ? Number(filters.goalId) : undefined,
              page: 1,
              pageSize: 50,
            },
            signal,
          ),
          fetchPracticeGoalsList({ pageSize: 100 }, signal),
          fetchPracticeCalendar({ month: activeMonth }, signal),
          fetchCoachingDrills({}, signal),
        ]);
        if (signal?.aborted) return;
        setAnalytics(analyticsRes.data);
        setSessions(sessionsRes.data);
        setGoals(goalsRes.data);
        setCalendar(calendarRes.data);
        setDrills(drillsRes.data);
      } catch (err) {
        if (signal?.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to load Practice & Progress Tracker.');
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [filters, activeMonth],
  );

  useEffect(() => {
    const ctrl = new AbortController();
    setLoading(true);
    void loadWorkspace(ctrl.signal);
    return () => ctrl.abort();
  }, [loadWorkspace]);

  const handleMutated = useCallback(
    async (msg: string) => {
      setNotice(msg);
      await loadWorkspace();
    },
    [loadWorkspace],
  );

  const handleManualRefresh = useCallback(async () => {
    clearPracticeClientCache();
    setLoading(true);
    await loadWorkspace();
    setNotice('Practice tracker data refreshed from SQLite logs.');
  }, [loadWorkspace]);

  return (
    <div className="space-y-6 pb-8">
      {/* Page Header */}
      <header className="cric-card p-5 border border-sky-400/20 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="space-y-1.5">
          <div className="inline-flex items-center gap-2 text-[11px] font-semibold uppercase tracking-widest text-sky-300">
            <Dumbbell className="h-3.5 w-3.5 text-electric-400" /> Module 8 • Practice &amp; Progress Tracker
          </div>
          <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight">
            Cricket Practice &amp; Progress Tracker
          </h1>
          <p className="text-xs sm:text-sm text-slate-300 max-w-3xl leading-relaxed">
            Plan workouts and intentional rest days, log batting/bowling/fielding/wicketkeeping/fitness drills, manage
            custom &amp; Personal Coach goals, and track measured training consistency.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <Link
            to="/personal-coach"
            className="inline-flex items-center gap-1.5 rounded-xl border border-sky-400/30 bg-sky-500/10 px-3 py-2 text-xs font-medium text-sky-200 hover:bg-sky-500/20 transition"
          >
            <Sparkles className="h-3.5 w-3.5" /> Personal Coach <ExternalLink className="h-3 w-3" />
          </Link>
          <button
            type="button"
            onClick={handleManualRefresh}
            className="inline-flex items-center gap-1.5 rounded-xl border border-sky-400/25 bg-navy-900 px-3 py-2 text-xs font-medium text-slate-200 hover:text-white transition"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        </div>
      </header>

      {/* Quick Anchor Strip */}
      <nav aria-label="Practice tracker sections" className="flex flex-wrap items-center gap-2 text-xs">
        <a href="#practice-analytics-section" className="cric-pill hover:border-sky-400/40">
          Analytics &amp; Streaks
        </a>
        <a href="#practice-sessions-section" className="cric-pill hover:border-sky-400/40">
          Sessions &amp; Drills
        </a>
        <a href="#practice-goals-section" className="cric-pill hover:border-sky-400/40">
          Goals &amp; Coach Import
        </a>
        <a href="#practice-calendar-section" className="cric-pill hover:border-sky-400/40">
          Calendar &amp; Planner
        </a>
      </nav>

      {notice && (
        <div
          role="status"
          className="rounded-xl border border-emerald-400/30 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-100 flex items-center justify-between gap-2"
        >
          <span>{notice}</span>
          <button
            type="button"
            onClick={() => setNotice(null)}
            className="text-[11px] text-emerald-300 hover:text-white underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {error && (
        <ErrorStateCard
          title="Practice Tracker API Error"
          message={error}
          onRetry={handleManualRefresh}
        />
      )}

      {loading && !analytics && (
        <div className="space-y-4">
          <CardSkeleton rows={4} heightClass="h-56" />
          <CardSkeleton rows={4} heightClass="h-56" />
        </div>
      )}

      {analytics && <PracticeOverviewAndAnalytics analytics={analytics} />}

      <PracticeSessionLoggerAndHistory
        sessions={sessions}
        goals={goals}
        drills={drills}
        filters={filters}
        onFiltersChange={setFilters}
        onMutated={handleMutated}
      />

      <PracticeGoalsAndMilestonesPanel goals={goals} onMutated={handleMutated} />

      {calendar && (
        <PracticeCalendarAndPlannerPanel
          calendar={calendar}
          activeMonth={activeMonth}
          onMonthChange={setActiveMonth}
          goals={goals}
          onMutated={handleMutated}
        />
      )}
    </div>
  );
}
