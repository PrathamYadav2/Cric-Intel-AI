import { apiDelete, apiGet, apiPatch, apiPost, apiPut } from './client';
import {
  commitCoachingGoals,
  invalidateCoachingCaches,
  type CoachingGoalsCommitResult,
  type PracticeGoalOut,
  type PracticeSessionDetail,
  type PracticeSessionEntryOut,
  type PracticeSessionSummary,
} from './coachingApi';
import type { ApiResponse, PaginationMeta, ProvenanceInfo } from '../types/api';

export type GoalStatusType = 'active' | 'completed' | 'paused' | 'abandoned' | 'archived';
export type SessionDifficultyType = 'foundational' | 'intermediate' | 'advanced';
export type ScheduleKindType = 'planned_session' | 'rest_day';
export type ScheduleStatusType = 'planned' | 'completed' | 'skipped';

export interface PracticeSessionSummaryExt extends PracticeSessionSummary {
  training_focus?: string | null;
  session_rating?: number | null;
  difficulty?: string | null;
  goal_id?: number | null;
}

export interface PracticeSessionDetailExt extends PracticeSessionSummaryExt {
  entries: PracticeSessionEntryOut[];
}

export interface PracticeEntryCreatePayload {
  skill_category: string;
  drill_name: string;
  target?: number;
  actual?: number;
  unit?: string;
  rating?: number;
  notes?: string;
  drill_id?: string;
  goal_id?: number;
}

export interface PracticeSessionCreatePayload {
  session_date: string;
  session_type: string;
  duration_minutes: number;
  location?: string;
  notes?: string;
  match_format?: string;
  training_focus?: string;
  session_rating?: number;
  difficulty?: SessionDifficultyType;
  goal_id?: number;
  entries: PracticeEntryCreatePayload[];
}

export interface PracticeSessionUpdatePayload {
  session_date: string;
  session_type: string;
  duration_minutes: number;
  location?: string;
  notes?: string;
  match_format?: string;
  training_focus?: string;
  session_rating?: number;
  difficulty?: SessionDifficultyType;
  goal_id?: number;
}

export interface GoalCreatePayload {
  title: string;
  description?: string | null;
  goal_category: string;
  target_value: number;
  current_value: number;
  unit: string;
  start_date: string;
  target_date: string;
  status: GoalStatusType;
  baseline_value?: number | null;
  horizon?: 'short_term' | 'long_term' | null;
  linked_player_id?: string | null;
  progress_note?: string | null;
}

export interface GoalProgressLogOut {
  id: number;
  goal_id: number;
  previous_value?: number | null;
  new_value: number;
  previous_status?: string | null;
  new_status: string;
  note?: string | null;
  recorded_at: string;
}

export interface PeriodConsistencyPoint {
  period: string;
  sessions_count: number;
  duration_minutes: number;
  practice_hours: number;
  entries_count: number;
  avg_rating?: number | null;
}

export interface SkillCategoryDistribution {
  skill_category: string;
  sessions_count: number;
  entries_count: number;
  repetitions_target: number;
  repetitions_completed: number;
  completion_pct?: number | null;
  share_pct: number;
  avg_rating?: number | null;
}

export interface TrainingStreakSummary {
  current_streak_days: number;
  longest_streak_days: number;
  active_training_days: number;
  scheduled_rest_days: number;
  last_session_date?: string | null;
  streak_rule_definition: string;
}

export interface PracticePersonalRecord {
  record_key: string;
  label: string;
  value: number | string;
  unit: string;
  context_date?: string | null;
  detail: string;
}

export interface PracticeAnalyticsReport {
  has_history: boolean;
  derived_from_logs_only: boolean;
  disclaimer: string;
  total_sessions: number;
  total_duration_minutes: number;
  total_practice_hours: number;
  total_entries: number;
  drill_completion_rate_pct?: number | null;
  avg_session_rating?: number | null;
  avg_entry_rating?: number | null;
  recent_7d_sessions: number;
  prior_7d_sessions: number;
  recent_7d_minutes: number;
  prior_7d_minutes: number;
  weekly_consistency: PeriodConsistencyPoint[];
  monthly_consistency: PeriodConsistencyPoint[];
  category_distribution: SkillCategoryDistribution[];
  streaks: TrainingStreakSummary;
  goals_summary: {
    total_goals: number;
    status_counts: Record<string, number>;
    avg_completion_pct?: number | null;
    completed_history: Array<{
      goal_id: number;
      title: string;
      goal_category: string;
      target_value: number;
      unit: string;
      completed_at?: string | null;
    }>;
  };
  recent_goal_progress_logs: Array<
    GoalProgressLogOut & {
      goal_title?: string;
      goal_category?: string;
      unit?: string;
    }
  >;
  personal_records: PracticePersonalRecord[];
  provenance: ProvenanceInfo;
}

export interface TrainingScheduleOut {
  id: number;
  plan_date: string;
  entry_kind: ScheduleKindType;
  title: string;
  session_type?: string | null;
  training_focus?: string | null;
  planned_duration_minutes?: number | null;
  match_format?: string | null;
  goal_id?: number | null;
  linked_session_id?: number | null;
  status: ScheduleStatusType;
  notes?: string | null;
  created_at: string;
  updated_at: string;
  created?: boolean | null;
}

export interface CalendarDayItem {
  date: string;
  completed_sessions: PracticeSessionSummaryExt[];
  planned_sessions: TrainingScheduleOut[];
  rest_days: TrainingScheduleOut[];
  total_completed_minutes: number;
  day_status: 'completed' | 'planned' | 'rest' | 'completed_and_planned' | 'empty';
}

export interface PracticeCalendarResponse {
  month?: string | null;
  date_from: string;
  date_to: string;
  days: CalendarDayItem[];
  upcoming_schedules: TrainingScheduleOut[];
  planned_count: number;
  completed_planned_count: number;
  skipped_planned_count: number;
  rest_days_count: number;
  adherence_pct?: number | null;
  auto_scheduled: boolean;
  provenance: ProvenanceInfo;
}

const PRACTICE_CACHE_MAX = 32;
const practiceCache = new Map<string, unknown>();

function getCached<T>(key: string): T | undefined {
  if (!practiceCache.has(key)) return undefined;
  const val = practiceCache.get(key) as T;
  practiceCache.delete(key);
  practiceCache.set(key, val);
  return val;
}

function setCached<T>(key: string, val: T): T {
  if (practiceCache.has(key)) {
    practiceCache.delete(key);
  } else if (practiceCache.size >= PRACTICE_CACHE_MAX) {
    const oldest = practiceCache.keys().next().value;
    if (oldest !== undefined) practiceCache.delete(oldest);
  }
  practiceCache.set(key, val);
  return val;
}

export function clearPracticeClientCache(): void {
  practiceCache.clear();
}

export function getPracticeCacheSize(): number {
  return practiceCache.size;
}

function invalidateAllPracticeAndCoachCaches(): void {
  practiceCache.clear();
  invalidateCoachingCaches(['progress:', 'goals:', 'sessions:', 'assessment:', 'roadmaps:']);
}

export async function fetchPracticeAnalytics(
  params: { dateFrom?: string; dateTo?: string; matchFormat?: string } = {},
  signal?: AbortSignal,
): Promise<ApiResponse<PracticeAnalyticsReport>> {
  const q = { date_from: params.dateFrom, date_to: params.dateTo, match_format: params.matchFormat };
  const key = `analytics:${JSON.stringify(q)}`;
  const hit = getCached<ApiResponse<PracticeAnalyticsReport>>(key);
  if (hit) return hit;
  const res = await apiGet<PracticeAnalyticsReport>('/practice/analytics', q, signal);
  return setCached(key, res);
}

export async function fetchPracticeCalendar(
  params: { month?: string; dateFrom?: string; dateTo?: string } = {},
  signal?: AbortSignal,
): Promise<ApiResponse<PracticeCalendarResponse>> {
  const q = { month: params.month, date_from: params.dateFrom, date_to: params.dateTo };
  const key = `calendar:${JSON.stringify(q)}`;
  const hit = getCached<ApiResponse<PracticeCalendarResponse>>(key);
  if (hit) return hit;
  const res = await apiGet<PracticeCalendarResponse>('/practice/calendar', q, signal);
  return setCached(key, res);
}

export async function fetchPracticeSessionsList(
  params: {
    q?: string;
    sessionType?: string;
    matchFormat?: string;
    trainingFocus?: string;
    difficulty?: SessionDifficultyType;
    goalId?: number;
    page?: number;
    pageSize?: number;
  } = {},
  signal?: AbortSignal,
): Promise<ApiResponse<PracticeSessionSummaryExt[], PaginationMeta>> {
  const q = {
    q: params.q,
    session_type: params.sessionType,
    match_format: params.matchFormat,
    training_focus: params.trainingFocus,
    difficulty: params.difficulty,
    goal_id: params.goalId,
    page: params.page ?? 1,
    page_size: params.pageSize ?? 50,
  };
  const key = `sessions:${JSON.stringify(q)}`;
  const hit = getCached<ApiResponse<PracticeSessionSummaryExt[], PaginationMeta>>(key);
  if (hit) return hit;
  const res = await apiGet<PracticeSessionSummaryExt[], PaginationMeta>('/practice/sessions', q, signal);
  return setCached(key, res);
}

export async function fetchPracticeSessionDetail(
  sessionId: number,
  signal?: AbortSignal,
): Promise<ApiResponse<PracticeSessionDetailExt>> {
  const key = `session_detail:${sessionId}`;
  const hit = getCached<ApiResponse<PracticeSessionDetailExt>>(key);
  if (hit) return hit;
  const res = await apiGet<PracticeSessionDetailExt>(`/practice/sessions/${sessionId}`, undefined, signal);
  return setCached(key, res);
}

export async function createPracticeSession(
  payload: PracticeSessionCreatePayload,
  signal?: AbortSignal,
): Promise<ApiResponse<PracticeSessionDetailExt>> {
  const res = await apiPost<PracticeSessionDetailExt, PracticeSessionCreatePayload>(
    '/practice/sessions',
    payload,
    signal,
  );
  invalidateAllPracticeAndCoachCaches();
  return res;
}

export async function updatePracticeSession(
  sessionId: number,
  payload: PracticeSessionUpdatePayload,
  signal?: AbortSignal,
): Promise<ApiResponse<PracticeSessionDetailExt>> {
  const res = await apiPut<PracticeSessionDetailExt, PracticeSessionUpdatePayload>(
    `/practice/sessions/${sessionId}`,
    payload,
    signal,
  );
  invalidateAllPracticeAndCoachCaches();
  return res;
}

export async function deletePracticeSession(
  sessionId: number,
  signal?: AbortSignal,
): Promise<ApiResponse<{ deleted_session_id: number; deleted_entries_count: number }>> {
  const res = await apiDelete<{ deleted_session_id: number; deleted_entries_count: number }>(
    `/practice/sessions/${sessionId}`,
    signal,
  );
  invalidateAllPracticeAndCoachCaches();
  return res;
}

export async function addPracticeEntry(
  sessionId: number,
  payload: PracticeEntryCreatePayload,
  signal?: AbortSignal,
): Promise<ApiResponse<PracticeSessionEntryOut>> {
  const res = await apiPost<PracticeSessionEntryOut, PracticeEntryCreatePayload>(
    `/practice/sessions/${sessionId}/entries`,
    payload,
    signal,
  );
  invalidateAllPracticeAndCoachCaches();
  return res;
}

export async function updatePracticeEntry(
  entryId: number,
  payload: PracticeEntryCreatePayload,
  signal?: AbortSignal,
): Promise<ApiResponse<PracticeSessionEntryOut>> {
  const res = await apiPut<PracticeSessionEntryOut, PracticeEntryCreatePayload>(
    `/practice/entries/${entryId}`,
    payload,
    signal,
  );
  invalidateAllPracticeAndCoachCaches();
  return res;
}

export async function deletePracticeEntry(
  entryId: number,
  signal?: AbortSignal,
): Promise<ApiResponse<{ deleted_entry_id: number }>> {
  const res = await apiDelete<{ deleted_entry_id: number }>(`/practice/entries/${entryId}`, signal);
  invalidateAllPracticeAndCoachCaches();
  return res;
}

export async function fetchPracticeGoalsList(
  params: { status?: string; goalCategory?: string; pageSize?: number } = {},
  signal?: AbortSignal,
): Promise<ApiResponse<PracticeGoalOut[], PaginationMeta>> {
  const q = { status: params.status, goal_category: params.goalCategory, page: 1, page_size: params.pageSize ?? 100 };
  const key = `goals:${JSON.stringify(q)}`;
  const hit = getCached<ApiResponse<PracticeGoalOut[], PaginationMeta>>(key);
  if (hit) return hit;
  const res = await apiGet<PracticeGoalOut[], PaginationMeta>('/practice/goals', q, signal);
  return setCached(key, res);
}

export async function createPracticeGoal(
  payload: GoalCreatePayload,
  signal?: AbortSignal,
): Promise<ApiResponse<PracticeGoalOut>> {
  const res = await apiPost<PracticeGoalOut, GoalCreatePayload>('/practice/goals', payload, signal);
  invalidateAllPracticeAndCoachCaches();
  return res;
}

export async function updatePracticeGoalFull(
  goalId: number,
  payload: GoalCreatePayload,
  signal?: AbortSignal,
): Promise<ApiResponse<PracticeGoalOut>> {
  const res = await apiPut<PracticeGoalOut, GoalCreatePayload>(`/practice/goals/${goalId}`, payload, signal);
  invalidateAllPracticeAndCoachCaches();
  return res;
}

export async function recordGoalProgressCheckpoint(
  goalId: number,
  payload: { current_value: number; status?: GoalStatusType; note?: string },
  signal?: AbortSignal,
): Promise<ApiResponse<PracticeGoalOut>> {
  const res = await apiPost<PracticeGoalOut, typeof payload>(`/practice/goals/${goalId}/progress`, payload, signal);
  invalidateAllPracticeAndCoachCaches();
  return res;
}

export async function fetchGoalProgressHistory(
  goalId: number,
  signal?: AbortSignal,
): Promise<ApiResponse<GoalProgressLogOut[]>> {
  const key = `goal_hist:${goalId}`;
  const hit = getCached<ApiResponse<GoalProgressLogOut[]>>(key);
  if (hit) return hit;
  const res = await apiGet<GoalProgressLogOut[]>(`/practice/goals/${goalId}/history`, undefined, signal);
  return setCached(key, res);
}

export async function deletePracticeGoal(
  goalId: number,
  signal?: AbortSignal,
): Promise<ApiResponse<{ deleted_goal_id: number }>> {
  const res = await apiDelete<{ deleted_goal_id: number }>(`/practice/goals/${goalId}`, signal);
  invalidateAllPracticeAndCoachCaches();
  return res;
}

export async function createPlannerSlot(
  payload: {
    plan_date: string;
    entry_kind: ScheduleKindType;
    title: string;
    session_type?: string;
    training_focus?: string;
    planned_duration_minutes?: number;
    match_format?: string;
    goal_id?: number;
    notes?: string;
  },
  signal?: AbortSignal,
): Promise<ApiResponse<TrainingScheduleOut>> {
  const res = await apiPost<TrainingScheduleOut, typeof payload>('/practice/planner', payload, signal);
  invalidateAllPracticeAndCoachCaches();
  return res;
}

export async function updatePlannerSlot(
  scheduleId: number,
  payload: {
    status?: ScheduleStatusType;
    title?: string;
    plan_date?: string;
    planned_duration_minutes?: number;
    notes?: string;
  },
  signal?: AbortSignal,
): Promise<ApiResponse<TrainingScheduleOut>> {
  const res = await apiPatch<TrainingScheduleOut, typeof payload>(`/practice/planner/${scheduleId}`, payload, signal);
  invalidateAllPracticeAndCoachCaches();
  return res;
}

export async function completePlannerSlot(
  scheduleId: number,
  payload: {
    duration_minutes?: number;
    session_rating?: number;
    difficulty?: SessionDifficultyType;
    notes?: string;
  } = {},
  signal?: AbortSignal,
): Promise<ApiResponse<{ schedule: TrainingScheduleOut; created_session: PracticeSessionDetail | null }>> {
  const res = await apiPost<{ schedule: TrainingScheduleOut; created_session: PracticeSessionDetail | null }, typeof payload>(
    `/practice/planner/${scheduleId}/complete`,
    payload,
    signal,
  );
  invalidateAllPracticeAndCoachCaches();
  return res;
}

export async function deletePlannerSlot(
  scheduleId: number,
  signal?: AbortSignal,
): Promise<ApiResponse<{ deleted_schedule_id: number }>> {
  const res = await apiDelete<{ deleted_schedule_id: number }>(`/practice/planner/${scheduleId}`, signal);
  invalidateAllPracticeAndCoachCaches();
  return res;
}

export async function importCoachGoalsToTracker(
  params: { player_id: string; canonical_format?: string; gender?: string; horizon?: 'short_term' | 'long_term' },
  signal?: AbortSignal,
): Promise<ApiResponse<CoachingGoalsCommitResult>> {
  const res = await commitCoachingGoals(
    {
      player_id: params.player_id,
      scope: 'universal',
      canonical_format: params.canonical_format ?? 'T20I',
      gender: params.gender ?? 'male',
      horizon: params.horizon,
      log_starter_practice_entries: false,
    },
    signal,
  );
  invalidateAllPracticeAndCoachCaches();
  return res;
}
