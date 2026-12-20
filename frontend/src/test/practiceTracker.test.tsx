import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import { clearCoachingClientCache, type CuratedDrill, type PracticeGoalOut } from '../api/coachingApi';
import {
  clearPracticeClientCache,
  fetchPracticeAnalytics,
  getPracticeCacheSize,
  type CalendarDayItem,
  type GoalProgressLogOut,
  type PracticeAnalyticsReport,
  type PracticeCalendarResponse,
  type PracticeSessionDetailExt,
  type TrainingScheduleOut,
} from '../api/practiceApi';
import { FiltersProvider } from '../context/FiltersContext';

const PROVENANCE = {
  dataset_version: 'universal-sha256:test',
  pipeline_version: '0.3.0-universal',
  generated_at_utc: '2026-12-18T00:00:00Z',
};

function okEnvelope<T>(data: T, meta: Record<string, unknown> | null = null) {
  return {
    ok: true,
    status: 200,
    json: async () => ({ data, meta, provenance: PROVENANCE }),
  } as Response;
}

const SAMPLE_DRILLS: CuratedDrill[] = [
  {
    drill_id: 'bat_powerplay_loft',
    skill_category: 'batting',
    phase: 'powerplay',
    format_focus: 'T20',
    title: 'Powerplay Ring-Clearing Loft Alignment',
    description: 'Clear inner circle with straight bat.',
    measurable_target: '20/24 middle-bat contacts',
    suitable_roles: ['batter', 'all_rounder'],
    objective: 'Clean hitting in overs 1-6.',
    instructions: ['Hit straight over mid-off cone'],
    suggested_duration: '30 mins',
    difficulty: 'intermediate',
    measurable_completion_criteria: '>= 80% solid contact',
    advice_type: 'evidence_backed',
  },
  {
    drill_id: 'fit_yo_yo_repeat',
    skill_category: 'fielding',
    phase: 'all',
    format_focus: 'all',
    title: 'Agility Pick-Up & Direct-Hit Shuttles',
    description: 'Sharpen pick-up and throw under sprint fatigue.',
    measurable_target: '12/15 clean gathers',
    suitable_roles: ['all'],
    objective: 'Combine speed and throwing accuracy.',
    instructions: ['Sprint 15m, pick up and hit single stump'],
    suggested_duration: '20 mins',
    difficulty: 'foundational',
    measurable_completion_criteria: '12+ clean throws',
    advice_type: 'curated_general',
  },
];

describe('Module 8 Practice & Progress Tracker', () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    clearPracticeClientCache();
    clearCoachingClientCache();
  });

  afterEach(() => {
    cleanup();
    globalThis.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  it('bounds practiceApi LRU cache at 32 entries', async () => {
    const mockFetch = vi.fn(async () =>
      okEnvelope<PracticeAnalyticsReport>({
        has_history: false,
        derived_from_logs_only: true,
        disclaimer: 'Derived strictly from SQLite logs.',
        total_sessions: 0,
        total_duration_minutes: 0,
        total_practice_hours: 0,
        total_entries: 0,
        drill_completion_rate_pct: null,
        avg_session_rating: null,
        avg_entry_rating: null,
        recent_7d_sessions: 0,
        prior_7d_sessions: 0,
        recent_7d_minutes: 0,
        prior_7d_minutes: 0,
        weekly_consistency: [],
        monthly_consistency: [],
        category_distribution: [],
        streaks: {
          current_streak_days: 0,
          longest_streak_days: 0,
          active_training_days: 0,
          scheduled_rest_days: 0,
          last_session_date: null,
          streak_rule_definition: 'Rest days bridge gaps without adding active days.',
        },
        goals_summary: { total_goals: 0, status_counts: {}, avg_completion_pct: null, completed_history: [] },
        recent_goal_progress_logs: [],
        personal_records: [],
        provenance: PROVENANCE,
      }),
    );
    globalThis.fetch = mockFetch as unknown as typeof fetch;

    for (let i = 0; i < 40; i += 1) {
      await fetchPracticeAnalytics({ dateFrom: `2026-01-${String((i % 28) + 1).padStart(2, '0')}`, matchFormat: `FMT-${i}` });
    }
    expect(getPracticeCacheSize()).toBe(32);
  });

  it('renders analytics, logs session with drill, imports Coach goals, updates progress checkpoint & completes weekly plan', async () => {
    let nextSessionId = 101;
    let nextEntryId = 201;
    let nextGoalId = 301;
    let nextScheduleId = 401;

    const sessionsStore: PracticeSessionDetailExt[] = [
      {
        id: 1,
        session_date: '2026-12-16',
        session_type: 'nets',
        duration_minutes: 60,
        location: 'Home Oval',
        notes: 'Opening net block',
        match_format: 'T20',
        training_focus: 'batting',
        session_rating: 4,
        difficulty: 'intermediate',
        goal_id: null,
        created_at: '2026-12-16T10:00:00',
        updated_at: '2026-12-16T10:00:00',
        entries: [
          {
            id: 11,
            session_id: 1,
            skill_category: 'batting',
            drill_name: 'Powerplay Ring-Clearing Loft Alignment',
            target: 24,
            actual: 20,
            unit: 'reps',
            rating: 4,
            notes: 'Solid middle contact',
            drill_id: 'bat_powerplay_loft',
            goal_id: null,
            created_at: '2026-12-16T10:00:00',
          },
        ],
      },
    ];

    const goalsStore: PracticeGoalOut[] = [];
    const goalHistoryStore: Record<number, GoalProgressLogOut[]> = {};
    const schedulesStore: TrainingScheduleOut[] = [];

    const buildAnalytics = (): PracticeAnalyticsReport => {
      const totalDuration = sessionsStore.reduce((acc, s) => acc + s.duration_minutes, 0);
      const totalEntries = sessionsStore.reduce((acc, s) => acc + s.entries.length, 0);
      const statusCounts: Record<string, number> = {
        active: 0,
        completed: 0,
        paused: 0,
        abandoned: 0,
        archived: 0,
      };
      for (const g of goalsStore) {
        statusCounts[g.status] = (statusCounts[g.status] ?? 0) + 1;
      }
      return {
        has_history: sessionsStore.length > 0,
        derived_from_logs_only: true,
        disclaimer: 'Derived strictly from recorded SQLite logs only.',
        total_sessions: sessionsStore.length,
        total_duration_minutes: totalDuration,
        total_practice_hours: Number((totalDuration / 60).toFixed(2)),
        total_entries: totalEntries,
        drill_completion_rate_pct: 83.3,
        avg_session_rating: 4.3,
        avg_entry_rating: 4.2,
        recent_7d_sessions: sessionsStore.length,
        prior_7d_sessions: 0,
        recent_7d_minutes: totalDuration,
        prior_7d_minutes: 0,
        weekly_consistency: [
          {
            period: '2026-W51',
            sessions_count: sessionsStore.length,
            duration_minutes: totalDuration,
            practice_hours: Number((totalDuration / 60).toFixed(2)),
            entries_count: totalEntries,
            avg_rating: 4.3,
          },
        ],
        monthly_consistency: [
          {
            period: '2026-12',
            sessions_count: sessionsStore.length,
            duration_minutes: totalDuration,
            practice_hours: Number((totalDuration / 60).toFixed(2)),
            entries_count: totalEntries,
            avg_rating: 4.3,
          },
        ],
        category_distribution: [
          {
            skill_category: 'batting',
            sessions_count: sessionsStore.length,
            entries_count: totalEntries,
            repetitions_target: 24,
            repetitions_completed: 20,
            completion_pct: 83.3,
            share_pct: 100,
            avg_rating: 4.2,
          },
        ],
        streaks: {
          current_streak_days: sessionsStore.length,
          longest_streak_days: sessionsStore.length,
          active_training_days: sessionsStore.length,
          scheduled_rest_days: schedulesStore.filter((s) => s.entry_kind === 'rest_day').length,
          last_session_date: sessionsStore[0]?.session_date ?? null,
          streak_rule_definition: 'Consecutive active training days; explicit rest days bridge gaps without inflating active days.',
        },
        goals_summary: {
          total_goals: goalsStore.length,
          status_counts: statusCounts,
          avg_completion_pct: goalsStore.length ? 50 : null,
          completed_history: goalsStore
            .filter((g) => g.status === 'completed')
            .map((g) => ({
              goal_id: g.id,
              title: g.title,
              goal_category: g.goal_category,
              target_value: g.target_value,
              unit: g.unit,
              completed_at: g.updated_at,
            })),
        },
        recent_goal_progress_logs: Object.values(goalHistoryStore)
          .flat()
          .map((log) => ({ ...log, goal_title: 'Test Goal', unit: '%' })),
        personal_records: [
          {
            record_key: 'longest_session',
            label: 'Longest Logged Session',
            value: 60,
            unit: 'mins',
            context_date: '2026-12-16',
            detail: 'nets (batting)',
          },
        ],
        provenance: PROVENANCE,
      };
    };

    const buildCalendar = (month: string): PracticeCalendarResponse => {
      const days: CalendarDayItem[] = Array.from({ length: 31 }, (_, i) => {
        const dt = `${month}-${String(i + 1).padStart(2, '0')}`;
        const cs = sessionsStore.filter((s) => s.session_date === dt);
        const ps = schedulesStore.filter((s) => s.plan_date === dt && s.entry_kind === 'planned_session');
        const rd = schedulesStore.filter((s) => s.plan_date === dt && s.entry_kind === 'rest_day');
        return {
          date: dt,
          completed_sessions: cs,
          planned_sessions: ps,
          rest_days: rd,
          total_completed_minutes: cs.reduce((a, b) => a + b.duration_minutes, 0),
          day_status:
            cs.length > 0 && ps.length > 0
              ? 'completed_and_planned'
              : cs.length > 0
                ? 'completed'
                : ps.length > 0
                  ? 'planned'
                  : rd.length > 0
                    ? 'rest'
                    : 'empty',
        };
      });
      const planned = schedulesStore.filter((s) => s.entry_kind === 'planned_session');
      const completedPlanned = planned.filter((s) => s.status === 'completed');
      return {
        month,
        date_from: `${month}-01`,
        date_to: `${month}-31`,
        days,
        upcoming_schedules: [...schedulesStore],
        planned_count: planned.length,
        completed_planned_count: completedPlanned.length,
        skipped_planned_count: planned.filter((s) => s.status === 'skipped').length,
        rest_days_count: schedulesStore.filter((s) => s.entry_kind === 'rest_day').length,
        adherence_pct: planned.length ? Number(((completedPlanned.length / planned.length) * 100).toFixed(1)) : null,
        auto_scheduled: false,
        provenance: PROVENANCE,
      };
    };

    const mockFetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), 'http://127.0.0.1');
      const method = (init?.method || 'GET').toUpperCase();
      const body = init?.body ? JSON.parse(String(init.body)) : null;

      if (url.pathname === '/api/v1/practice/analytics' && method === 'GET') {
        return okEnvelope(buildAnalytics());
      }
      if (url.pathname === '/api/v1/practice/calendar' && method === 'GET') {
        const month = url.searchParams.get('month') || new Date().toISOString().slice(0, 7);
        return okEnvelope(buildCalendar(month));
      }
      if (url.pathname === '/api/v1/coaching/drills' && method === 'GET') {
        return okEnvelope(SAMPLE_DRILLS);
      }
      if (url.pathname === '/api/v1/practice/sessions' && method === 'GET') {
        const q = (url.searchParams.get('q') || '').toLowerCase();
        const items = sessionsStore.filter(
          (s) =>
            !q ||
            (s.notes || '').toLowerCase().includes(q) ||
            (s.training_focus || '').toLowerCase().includes(q) ||
            s.entries.some((e) => e.drill_name.toLowerCase().includes(q)),
        );
        return okEnvelope(items, { page: 1, page_size: 50, total: items.length, total_pages: 1 });
      }
      if (url.pathname === '/api/v1/practice/sessions' && method === 'POST') {
        const id = nextSessionId++;
        const entries = (body.entries || []).map((e: Record<string, unknown>) => ({
          id: nextEntryId++,
          session_id: id,
          skill_category: String(e.skill_category),
          drill_name: String(e.drill_name),
          target: e.target ?? null,
          actual: e.actual ?? null,
          unit: e.unit ?? null,
          rating: e.rating ?? null,
          notes: e.notes ?? null,
          drill_id: e.drill_id ?? null,
          goal_id: e.goal_id ?? null,
          created_at: '2026-12-18T10:00:00',
        }));
        const created: PracticeSessionDetailExt = {
          id,
          session_date: body.session_date,
          session_type: body.session_type,
          duration_minutes: body.duration_minutes,
          location: body.location ?? null,
          notes: body.notes ?? null,
          match_format: body.match_format ?? null,
          training_focus: body.training_focus ?? null,
          session_rating: body.session_rating ?? null,
          difficulty: body.difficulty ?? null,
          goal_id: body.goal_id ?? null,
          created_at: '2026-12-18T10:00:00',
          updated_at: '2026-12-18T10:00:00',
          entries,
        };
        sessionsStore.unshift(created);
        return okEnvelope(created);
      }
      if (url.pathname.match(/^\/api\/v1\/practice\/sessions\/\d+$/) && method === 'GET') {
        const sid = Number(url.pathname.split('/').pop());
        const found = sessionsStore.find((s) => s.id === sid);
        return okEnvelope(found);
      }
      if (url.pathname === '/api/v1/practice/goals' && method === 'GET') {
        return okEnvelope([...goalsStore], { page: 1, page_size: 100, total: goalsStore.length, total_pages: 1 });
      }
      if (url.pathname === '/api/v1/practice/goals' && method === 'POST') {
        const gid = nextGoalId++;
        const goal: PracticeGoalOut = {
          id: gid,
          title: body.title,
          description: body.description ?? null,
          goal_category: body.goal_category,
          target_value: body.target_value,
          current_value: body.current_value,
          unit: body.unit,
          start_date: body.start_date,
          target_date: body.target_date,
          status: body.status || 'active',
          baseline_value: body.baseline_value ?? 0,
          horizon: body.horizon ?? 'short_term',
          created_at: '2026-12-18T10:00:00',
          updated_at: '2026-12-18T10:00:00',
        };
        goalsStore.unshift(goal);
        goalHistoryStore[gid] = [
          {
            id: gid * 10,
            goal_id: gid,
            previous_value: null,
            new_value: goal.current_value,
            previous_status: null,
            new_status: goal.status,
            note: body.progress_note ?? 'Initial target',
            recorded_at: '2026-12-18T10:00:00',
          },
        ];
        return okEnvelope(goal);
      }
      if (url.pathname === '/api/v1/coaching/goals/commit' && method === 'POST') {
        const coachKey = `${body.player_id}:milestone_1`;
        const dup = goalsStore.find((g) => g.source_goal_key === coachKey);
        if (dup) {
          return okEnvelope({
            player_id: body.player_id,
            roadmap_id: 9,
            committed_goals: [],
            skipped_duplicates: [dup],
            starter_session: null,
            committed_count: 0,
            skipped_duplicate_count: 1,
            goals_remain_active_notice: 'Existing active goal preserved; no duplicate created.',
          });
        }
        const gid = nextGoalId++;
        const coachGoal: PracticeGoalOut = {
          id: gid,
          title: `${body.player_id} Middle-Overs Strike Rate Target`,
          description: 'Generated from Module 7 assessment',
          goal_category: 'batting',
          target_value: 138,
          current_value: 126,
          unit: 'SR',
          start_date: '2026-12-18',
          target_date: '2027-01-15',
          status: 'active',
          linked_player_id: body.player_id,
          baseline_value: 126,
          horizon: 'short_term',
          roadmap_id: 9,
          source_goal_key: coachKey,
          created_at: '2026-12-18T10:00:00',
          updated_at: '2026-12-18T10:00:00',
        };
        goalsStore.unshift(coachGoal);
        return okEnvelope({
          player_id: body.player_id,
          roadmap_id: 9,
          committed_goals: [coachGoal],
          skipped_duplicates: [],
          starter_session: null,
          committed_count: 1,
          skipped_duplicate_count: 0,
          goals_remain_active_notice: 'Goals stay active until progress checkpoints complete them.',
        });
      }
      if (url.pathname.match(/^\/api\/v1\/practice\/goals\/\d+\/progress$/) && method === 'POST') {
        const gid = Number(url.pathname.split('/')[5]);
        const targetGoal = goalsStore.find((g) => g.id === gid)!;
        const prevVal = targetGoal.current_value;
        const prevSt = targetGoal.status;
        targetGoal.current_value = body.current_value;
        targetGoal.status = body.status || targetGoal.status;
        const log: GoalProgressLogOut = {
          id: Math.floor(Math.random() * 10000),
          goal_id: gid,
          previous_value: prevVal,
          new_value: targetGoal.current_value,
          previous_status: prevSt,
          new_status: targetGoal.status,
          note: body.note ?? null,
          recorded_at: '2026-12-18T11:30:00',
        };
        goalHistoryStore[gid] = [log, ...(goalHistoryStore[gid] ?? [])];
        return okEnvelope(targetGoal);
      }
      if (url.pathname.match(/^\/api\/v1\/practice\/goals\/\d+\/history$/) && method === 'GET') {
        const gid = Number(url.pathname.split('/')[5]);
        return okEnvelope(goalHistoryStore[gid] ?? []);
      }
      if (url.pathname === '/api/v1/practice/planner' && method === 'POST') {
        const sid = nextScheduleId++;
        const slot: TrainingScheduleOut = {
          id: sid,
          plan_date: body.plan_date,
          entry_kind: body.entry_kind,
          title: body.title,
          session_type: body.session_type ?? null,
          training_focus: body.training_focus ?? null,
          planned_duration_minutes: body.planned_duration_minutes ?? null,
          match_format: body.match_format ?? null,
          goal_id: body.goal_id ?? null,
          linked_session_id: null,
          status: body.entry_kind === 'rest_day' ? 'completed' : 'planned',
          notes: body.notes ?? null,
          created_at: '2026-12-18T10:00:00',
          updated_at: '2026-12-18T10:00:00',
          created: true,
        };
        schedulesStore.push(slot);
        return okEnvelope(slot);
      }
      if (url.pathname.match(/^\/api\/v1\/practice\/planner\/\d+\/complete$/) && method === 'POST') {
        const pid = Number(url.pathname.split('/')[5]);
        const slot = schedulesStore.find((s) => s.id === pid)!;
        const createdSession: PracticeSessionDetailExt = {
          id: nextSessionId++,
          session_date: slot.plan_date,
          session_type: slot.session_type || 'nets',
          duration_minutes: body.duration_minutes || slot.planned_duration_minutes || 45,
          training_focus: slot.training_focus || 'batting',
          match_format: slot.match_format || 'T20',
          session_rating: body.session_rating || 4,
          goal_id: slot.goal_id ?? null,
          notes: slot.title,
          created_at: '2026-12-18T12:00:00',
          updated_at: '2026-12-18T12:00:00',
          entries: [],
        };
        sessionsStore.unshift(createdSession);
        slot.status = 'completed';
        slot.linked_session_id = createdSession.id;
        return okEnvelope({ schedule: slot, created_session: createdSession });
      }

      throw new Error(`Unhandled fetch ${method} ${url.pathname}`);
    });

    globalThis.fetch = mockFetch as unknown as typeof fetch;

    render(
      <MemoryRouter initialEntries={['/practice-tracker']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    // 1. Verify initial Analytics overview renders from recorded logs
    expect(await screen.findByText(/Cricket Practice & Progress Tracker/i)).toBeTruthy();
    expect(screen.getByText('60 mins')).toBeTruthy();
    expect(screen.getByText(/Streak Rule/i)).toBeTruthy();
    expect(screen.getByText('Longest Logged Session')).toBeTruthy();

    // 2. Log a new practice session with curated drill entry
    fireEvent.change(screen.getByLabelText(/Curated drill picker 1/i), {
      target: { value: 'fit_yo_yo_repeat' },
    });
    fireEvent.change(screen.getByPlaceholderText(/Key takeaway or fatigue note/i), {
      target: { value: 'Evening direct hit drill' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Log Practice Session/i }));

    expect(await screen.findByText(/Evening direct hit drill/i)).toBeTruthy();
    expect(await screen.findByText(/Practice session logged/i)).toBeTruthy();

    // 3. Create custom goal + import Coach goal twice (duplicate-safe) + record completed checkpoint
    fireEvent.change(screen.getByPlaceholderText(/Goal title/i), {
      target: { value: 'Death Bowling Yorker Accuracy' },
    });
    fireEvent.click(screen.getByRole('button', { name: /^Create Goal$/i }));
    expect((await screen.findAllByText('Death Bowling Yorker Accuracy')).length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole('button', { name: /Import Goals/i }));
    expect(
      (await screen.findAllByText(/ba607b88 Middle-Overs Strike Rate Target/i)).length,
    ).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole('button', { name: /Import Goals/i }));
    expect(await screen.findByText(/1 duplicate\(s\) skipped/i)).toBeTruthy();

    fireEvent.click(screen.getAllByRole('button', { name: /Update Progress/i })[0]);
    const valInput = screen.getByLabelText(/Checkpoint value for/i);
    fireEvent.change(valInput, { target: { value: '138' } });
    fireEvent.change(screen.getByLabelText(/Checkpoint status for/i), { target: { value: 'completed' } });
    fireEvent.click(screen.getByRole('button', { name: /^Save$/i }));

    await waitFor(() => {
      expect(screen.getByText(/Goal progress checkpoint recorded/i)).toBeTruthy();
    });

    // 4. Add planned workout -> complete & convert into real logged session
    fireEvent.change(screen.getByPlaceholderText(/Workout title/i), {
      target: { value: 'Friday Turf Simulation' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Add Planned Workout/i }));
    expect((await screen.findAllByText('Friday Turf Simulation')).length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole('button', { name: /Complete & Log Session/i }));
    await waitFor(() => {
      expect(screen.getByText(/Planned workout completed and converted into a logged practice session/i)).toBeTruthy();
    });
  }, 15000);

  it('displays error banner and recovers on retry', async () => {
    let failAnalytics = true;
    const mockFetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(String(input), 'http://127.0.0.1');
      if (url.pathname === '/api/v1/practice/analytics' && failAnalytics) {
        return {
          ok: false,
          status: 500,
          json: async () => ({ detail: 'SQLite busy' }),
        } as Response;
      }
      if (url.pathname === '/api/v1/practice/analytics') {
        return okEnvelope<PracticeAnalyticsReport>({
          has_history: false,
          derived_from_logs_only: true,
          disclaimer: 'Derived strictly from SQLite logs.',
          total_sessions: 0,
          total_duration_minutes: 0,
          total_practice_hours: 0,
          total_entries: 0,
          drill_completion_rate_pct: null,
          avg_session_rating: null,
          avg_entry_rating: null,
          recent_7d_sessions: 0,
          prior_7d_sessions: 0,
          recent_7d_minutes: 0,
          prior_7d_minutes: 0,
          weekly_consistency: [],
          monthly_consistency: [],
          category_distribution: [],
          streaks: {
            current_streak_days: 0,
            longest_streak_days: 0,
            active_training_days: 0,
            scheduled_rest_days: 0,
            last_session_date: null,
            streak_rule_definition: 'Rest days bridge gaps without adding active days.',
          },
          goals_summary: { total_goals: 0, status_counts: {}, avg_completion_pct: null, completed_history: [] },
          recent_goal_progress_logs: [],
          personal_records: [],
          provenance: PROVENANCE,
        });
      }
      if (url.pathname === '/api/v1/practice/calendar') {
        return okEnvelope<PracticeCalendarResponse>({
          month: '2026-12',
          date_from: '2026-12-01',
          date_to: '2026-12-31',
          days: [],
          upcoming_schedules: [],
          planned_count: 0,
          completed_planned_count: 0,
          skipped_planned_count: 0,
          rest_days_count: 0,
          adherence_pct: null,
          auto_scheduled: false,
          provenance: PROVENANCE,
        });
      }
      return okEnvelope([], { page: 1, page_size: 50, total: 0, total_pages: 0 });
    });
    globalThis.fetch = mockFetch as unknown as typeof fetch;

    render(
      <MemoryRouter initialEntries={['/practice-tracker']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByText(/Practice Tracker API Error/i)).toBeTruthy();
    failAnalytics = false;
    fireEvent.click(screen.getByRole('button', { name: /Retry/i }));
    expect(await screen.findByText(/Overview Dashboard & Progress Analytics/i)).toBeTruthy();
  });
});
