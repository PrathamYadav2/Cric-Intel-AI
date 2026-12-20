import { apiDelete, apiGet, apiPatch, apiPost, apiPut } from './client';
import type {
  ApiResponse,
  CanonicalFormat,
  CompetitionTier,
  FormatGroup,
  GenderParam,
  PaginationMeta,
  ProvenanceInfo,
  ScopeParam,
} from '../types/api';

export type CoachRoleType =
  | 'batter'
  | 'bowler'
  | 'all_rounder'
  | 'wicketkeeper_batter'
  | 'insufficient_data';

export type CoachConfidenceLabel = 'high' | 'moderate' | 'low' | 'insufficient';
export type DrillSkillCategory = 'batting' | 'bowling' | 'fielding' | 'wicketkeeping' | 'pressure';
export type DrillDifficulty = 'foundational' | 'intermediate' | 'advanced';
export type RoadmapStatus = 'active' | 'completed' | 'archived';

export interface FieldingAliasStatus {
  alias_status: 'unique_resolved' | 'ambiguous_alias' | 'no_alias_found' | 'unavailable_in_ipl_scope';
  unique_aliases: string[];
  ambiguous_aliases: string[];
  catches?: number | null;
  stumpings?: number | null;
  run_outs?: number | null;
  caught_and_bowled?: number | null;
  matches_with_events: number;
  disclosure: string;
}

export interface PlayerRoleClassification {
  role: CoachRoleType;
  is_heuristic: boolean;
  confidence_score: number;
  confidence_label: CoachConfidenceLabel;
  rules_triggered: string[];
  evidence_summary: Record<string, unknown>;
  warning?: string | null;
}

export interface CohortMetricComparison {
  metric_key: string;
  label: string;
  domain: 'batting' | 'bowling';
  player_value?: number | null;
  unit: string;
  cohort_mean?: number | null;
  cohort_std?: number | null;
  cohort_peer_count: number;
  z_score?: number | null;
  higher_is_better: boolean;
  performance_band: 'strength' | 'neutral' | 'improvement_area' | 'insufficient_data';
  sample_size: number;
  sample_unit: string;
  is_statistical_inference: boolean;
}

export interface CoachingInsightItem {
  insight_id: string;
  category: string;
  kind: 'strength' | 'weakness';
  title: string;
  summary: string;
  metric_key: string;
  observed_value?: number | null;
  unit: string;
  cohort_mean?: number | null;
  z_score?: number | null;
  sample_size: number;
  sample_unit: string;
  confidence_score: number;
  evidence_strength: string;
  is_low_sample: boolean;
}

export interface MatchupVulnerabilitySummary {
  opponent_player_id: string;
  opponent_name: string;
  duel_role: 'vs_bowler' | 'vs_batter';
  balls: number;
  runs: number;
  dismissals: number;
  strike_rate_or_economy?: number | null;
  dot_pct?: number | null;
  confidence_score: number;
  evidence_strength: string;
  is_low_sample: boolean;
  summary: string;
}

export interface ManualCoachingInputPrompt {
  input_key: string;
  label: string;
  why_needed: string;
  example_values: string[];
}

export interface UnsupportedTelemetryItem {
  metric_key: string;
  label: string;
  status: string;
  reason: string;
}

export interface CoachingEpistemicDisclaimer {
  is_heuristic: boolean;
  uses_native_video_or_biomechanics: boolean;
  proves_causation: boolean;
  no_medical_advice: boolean;
  statement: string;
}

export interface CoachingProfileOut {
  id: number;
  profile_name: string;
  linked_player_id?: string | null;
  preferred_format?: string | null;
  gender?: string | null;
  self_reported_role?: string | null;
  batting_hand?: string | null;
  bowling_style?: string | null;
  weekly_practice_hours?: number | null;
  constraints_notes?: string | null;
  created_at: string;
  updated_at: string;
  created?: boolean;
}

export interface CoachingProfilePayload {
  profile_id?: number;
  profile_name: string;
  linked_player_id?: string | null;
  preferred_format?: string | null;
  gender?: GenderParam | null;
  self_reported_role?: 'batter' | 'bowler' | 'all_rounder' | 'wicketkeeper_batter' | null;
  batting_hand?: 'right' | 'left' | null;
  bowling_style?: string | null;
  weekly_practice_hours?: number | null;
  constraints_notes?: string | null;
}

export interface CoachingPracticeGoalBrief {
  goal_id: number;
  title: string;
  goal_category: string;
  current_value: number;
  target_value: number;
  unit: string;
  status: string;
  completion_pct?: number | null;
}

export interface CoachingPracticeProgressSummary {
  has_history: boolean;
  total_sessions: number;
  total_duration_minutes: number;
  total_entries: number;
  sessions_by_type: Record<string, number>;
  sessions_by_format: Record<string, number>;
  skill_breakdown: Record<
    string,
    {
      entries: number;
      avg_rating?: number | null;
      avg_target_achievement_pct?: number | null;
    }
  >;
  goals_summary: {
    total_goals: number;
    active_goals: number;
    completed_goals: number;
    avg_completion_pct?: number | null;
    goals: CoachingPracticeGoalBrief[];
  };
  recent_sessions: Array<{
    id: number;
    session_date: string;
    session_type: string;
    duration_minutes: number;
    location?: string | null;
    notes?: string | null;
    match_format?: string | null;
  }>;
  provenance: ProvenanceInfo;
}

export interface PracticeReassessmentSummary {
  has_practice_history: boolean;
  total_sessions: number;
  sessions_in_cohort_format: number;
  active_player_goals_count: number;
  completed_player_goals_count: number;
  recommended_reassessment_due: boolean;
  progress_summary: CoachingPracticeProgressSummary;
}

export interface PersonalAssessmentResponse {
  player_id: string;
  player_name: string;
  scope: string;
  canonical_format?: string | null;
  format_group: string;
  formats_included: string[];
  gender?: string | null;
  balls_per_over?: number | null;
  data_status: 'available' | 'low_sample' | 'insufficient_data';
  role_classification: PlayerRoleClassification;
  measured_performance: {
    data_kind: string;
    batting: {
      innings: number;
      runs: number;
      balls_faced: number;
      dismissals: number;
      average?: number | null;
      strike_rate?: number | null;
      dot_pct?: number | null;
      boundary_pct?: number | null;
      early_entry_dismissal_pct?: number | null;
      phases: Array<{
        phase: string;
        balls_faced: number;
        runs: number;
        strike_rate?: number | null;
        dot_pct?: number | null;
        data_status: string;
      }>;
      consistency: {
        median_runs?: number | null;
        duck_pct?: number | null;
        thirty_plus_pct?: number | null;
        fifty_plus_pct?: number | null;
      };
      pressure_splits: Record<string, Record<string, unknown>>;
      data_status: string;
    };
    bowling: {
      innings: number;
      overs?: string | null;
      legal_balls: number;
      balls_per_over?: number | null;
      runs_conceded: number;
      wickets: number;
      economy?: number | null;
      bowling_average?: number | null;
      bowling_strike_rate?: number | null;
      dot_pct?: number | null;
      wides: number;
      noballs: number;
      phases: Array<{
        phase: string;
        overs: string;
        legal_balls: number;
        economy?: number | null;
        dot_pct?: number | null;
        wickets: number;
        data_status: string;
      }>;
      pressure_splits: Record<string, Record<string, unknown>>;
      data_status: string;
    };
    fielding: FieldingAliasStatus;
  };
  statistical_inference: {
    data_kind: string;
    z_score_cohort: {
      scope: string;
      canonical_format?: string | null;
      format_group: string;
      gender?: string | null;
    };
    cohort_comparisons: CohortMetricComparison[];
    archetypes: Array<{
      archetype_id: string;
      label: string;
      role: string;
      confidence: string;
      rules_triggered: string[];
    }>;
  };
  strengths: CoachingInsightItem[];
  weaknesses: CoachingInsightItem[];
  matchup_vulnerabilities: MatchupVulnerabilitySummary[];
  fielding_assessment: FieldingAliasStatus;
  manual_inputs_needed: ManualCoachingInputPrompt[];
  unsupported_telemetry: UnsupportedTelemetryItem[];
  confidence_summary: {
    overall_confidence_score: number;
    evidence_strength: string;
    batting_balls_faced: number;
    bowling_legal_balls: number;
    fielding_alias_status: string;
    cohort_comparisons_computed: number;
  };
  scans_executed: number;
  cache_hit: boolean;
  disclaimer: CoachingEpistemicDisclaimer;
  provenance: ProvenanceInfo;
  linked_profile?: CoachingProfileOut | null;
  practice_reassessment: PracticeReassessmentSummary;
}

export interface CuratedDrill {
  drill_id: string;
  skill_category: string;
  phase: string;
  format_focus: string;
  title: string;
  description: string;
  measurable_target: string;
  suitable_roles: string[];
  objective: string;
  instructions: string[];
  suggested_duration: string;
  difficulty: DrillDifficulty;
  measurable_completion_criteria: string;
  advice_type: 'evidence_backed' | 'curated_general';
}

export interface RoadmapPrioritySkill {
  rank: number;
  skill_category: string;
  focus_area: string;
  priority_level: 'high' | 'medium' | 'maintenance';
  advice_type: 'evidence_backed' | 'curated_general';
  evidence_basis: string;
  confidence_score: number;
  recommended_drill_ids: string[];
}

export interface RoadmapMilestone {
  milestone_id: string;
  horizon: 'short_term' | 'long_term';
  target_week: number;
  title: string;
  metric_name: string;
  baseline_value: number;
  target_value: number;
  unit: string;
  completion_criteria: string;
}

export interface ReassessmentCheckpoint {
  checkpoint_week: number;
  label: string;
  metrics_to_review: string[];
  practice_tracker_criteria: string;
  match_sample_criteria: string;
}

export interface DevelopmentRoadmap {
  player_id: string;
  player_name: string;
  scope: string;
  canonical_format?: string | null;
  format_group: string;
  gender?: string | null;
  role: PlayerRoleClassification;
  data_status: 'available' | 'low_sample' | 'insufficient_data';
  suppressed_reason?: string | null;
  priority_skills: RoadmapPrioritySkill[];
  recommended_drills: CuratedDrill[];
  measurable_milestones: RoadmapMilestone[];
  reassessment_points: ReassessmentCheckpoint[];
  weekly_practice_structure: Array<{
    block: string;
    focus: string;
    drill_ids: string[];
    advice_type: 'evidence_backed' | 'curated_general';
    suggested_minutes: number;
  }>;
  practice_tracker_alignment?: CoachingPracticeProgressSummary | null;
  manual_inputs_needed: ManualCoachingInputPrompt[];
  unsupported_telemetry: UnsupportedTelemetryItem[];
  disclaimer: CoachingEpistemicDisclaimer;
  provenance: ProvenanceInfo;
}

export interface SavedCoachingRoadmapOut {
  id: number;
  profile_id?: number | null;
  linked_player_id: string;
  title: string;
  scope: string;
  canonical_format?: string | null;
  format_group: string;
  gender?: string | null;
  focus_role: string;
  status: RoadmapStatus;
  duplicate_prevented: boolean;
  milestone_statuses: Record<string, string>;
  roadmap: DevelopmentRoadmap;
  created_at: string;
  updated_at: string;
}

export interface CoachingRoadmapCreateResponse {
  roadmap: DevelopmentRoadmap;
  saved_roadmap?: SavedCoachingRoadmapOut | null;
  persisted: boolean;
  duplicate_prevented: boolean;
}

export interface CoachingGoalsCommitResult {
  player_id: string;
  roadmap_id?: number | null;
  committed_goals: PracticeGoalOut[];
  skipped_duplicates: PracticeGoalOut[];
  starter_session?: PracticeSessionDetail | null;
  committed_count: number;
  skipped_duplicate_count: number;
  goals_remain_active_notice: string;
}

export interface PracticeGoalOut {
  id: number;
  title: string;
  description?: string | null;
  goal_category: string;
  target_value: number;
  current_value: number;
  unit: string;
  start_date: string;
  target_date: string;
  status: 'active' | 'completed' | 'paused' | 'archived';
  linked_player_id?: string | null;
  baseline_value?: number | null;
  horizon?: 'short_term' | 'long_term' | null;
  roadmap_id?: number | null;
  source_goal_key?: string | null;
  created_at: string;
  updated_at: string;
}

export interface PracticeSessionEntryOut {
  id: number;
  session_id: number;
  skill_category: string;
  drill_name: string;
  target?: number | null;
  actual?: number | null;
  unit?: string | null;
  rating?: number | null;
  notes?: string | null;
  drill_id?: string | null;
  goal_id?: number | null;
  created_at: string;
}

export interface PracticeSessionSummary {
  id: number;
  session_date: string;
  session_type: string;
  duration_minutes: number;
  location?: string | null;
  notes?: string | null;
  match_format?: string | null;
  created_at: string;
  updated_at: string;
}

export interface PracticeSessionDetail extends PracticeSessionSummary {
  entries: PracticeSessionEntryOut[];
}

export interface CoachFilterParams {
  scope?: ScopeParam;
  canonicalFormat?: CanonicalFormat;
  formatGroup?: FormatGroup;
  gender?: GenderParam;
  competition?: string;
  competitionTier?: CompetitionTier;
  includeDomestic?: boolean;
  season?: string;
  profileId?: number;
  includeCohortComparison?: boolean;
}

// Bounded 32-entry LRU cache strictly for safe read queries
const COACHING_CACHE_MAX = 32;
const coachingReadCache = new Map<string, unknown>();

function getCached<T>(key: string): T | undefined {
  if (!coachingReadCache.has(key)) return undefined;
  const val = coachingReadCache.get(key) as T;
  coachingReadCache.delete(key);
  coachingReadCache.set(key, val);
  return val;
}

function setCached<T>(key: string, value: T): T {
  if (coachingReadCache.has(key)) {
    coachingReadCache.delete(key);
  } else if (coachingReadCache.size >= COACHING_CACHE_MAX) {
    const oldest = coachingReadCache.keys().next().value;
    if (oldest !== undefined) coachingReadCache.delete(oldest);
  }
  coachingReadCache.set(key, value);
  return value;
}

export function clearCoachingClientCache(): void {
  coachingReadCache.clear();
}

export function invalidateCoachingCaches(prefixes?: string[]): void {
  if (!prefixes || prefixes.length === 0) {
    coachingReadCache.clear();
    return;
  }
  for (const key of Array.from(coachingReadCache.keys())) {
    if (prefixes.some((p) => key.startsWith(p))) {
      coachingReadCache.delete(key);
    }
  }
}

export function getCoachingCacheSize(): number {
  return coachingReadCache.size;
}

export function buildCoachQueryParams(filters: CoachFilterParams): Record<string, string | number | boolean | undefined> {
  const needsUniversal =
    filters.scope === 'universal' ||
    Boolean(filters.canonicalFormat && filters.canonicalFormat !== 'T20') ||
    Boolean(filters.formatGroup && filters.formatGroup !== 'T20') ||
    Boolean(filters.gender && filters.gender !== 'male') ||
    Boolean(filters.competition && filters.competition !== 'Indian Premier League') ||
    Boolean(filters.competitionTier && filters.competitionTier !== 'major_franchise') ||
    Boolean(filters.includeDomestic);

  return {
    scope: needsUniversal ? 'universal' : filters.scope ?? 'ipl',
    canonical_format: filters.canonicalFormat,
    format_group: filters.formatGroup,
    gender: filters.gender,
    competition: filters.competition,
    competition_tier: filters.competitionTier,
    include_domestic: needsUniversal ? filters.includeDomestic ?? true : undefined,
    season: filters.season,
    profile_id: filters.profileId,
    include_cohort_comparison: filters.includeCohortComparison ?? true,
  };
}

export async function fetchCoachingAssessment(
  playerId: string,
  filters: CoachFilterParams = {},
  signal?: AbortSignal,
): Promise<ApiResponse<PersonalAssessmentResponse>> {
  const params = buildCoachQueryParams(filters);
  const key = `assessment:${playerId}:${JSON.stringify(params)}`;
  const cached = getCached<ApiResponse<PersonalAssessmentResponse>>(key);
  if (cached) return cached;
  const res = await apiGet<PersonalAssessmentResponse>(
    `/coaching/assessment/${encodeURIComponent(playerId)}`,
    params,
    signal,
  );
  return setCached(key, res);
}

export async function fetchCoachingDrills(
  params: {
    skillCategory?: DrillSkillCategory;
    phase?: string;
    formatFocus?: string;
    role?: string;
    difficulty?: DrillDifficulty;
  } = {},
  signal?: AbortSignal,
): Promise<ApiResponse<CuratedDrill[]>> {
  const q = {
    skill_category: params.skillCategory,
    phase: params.phase,
    format_focus: params.formatFocus,
    role: params.role,
    difficulty: params.difficulty,
  };
  const key = `drills:${JSON.stringify(q)}`;
  const cached = getCached<ApiResponse<CuratedDrill[]>>(key);
  if (cached) return cached;
  const res = await apiGet<CuratedDrill[]>('/coaching/drills', q, signal);
  return setCached(key, res);
}

export async function fetchCoachingProfiles(
  linkedPlayerId?: string,
  signal?: AbortSignal,
): Promise<ApiResponse<CoachingProfileOut[]>> {
  const q = linkedPlayerId ? { linked_player_id: linkedPlayerId } : undefined;
  const key = `profiles:${linkedPlayerId ?? 'all'}`;
  const cached = getCached<ApiResponse<CoachingProfileOut[]>>(key);
  if (cached) return cached;
  const res = await apiGet<CoachingProfileOut[]>('/coaching/profiles', q, signal);
  return setCached(key, res);
}

export async function saveCoachingProfile(
  payload: CoachingProfilePayload,
  signal?: AbortSignal,
): Promise<ApiResponse<CoachingProfileOut>> {
  const res = await apiPost<CoachingProfileOut, CoachingProfilePayload>('/coaching/profile', payload, signal);
  invalidateCoachingCaches(['profiles:', 'assessment:']);
  return res;
}

export async function deleteCoachingProfile(
  profileId: number,
  signal?: AbortSignal,
): Promise<ApiResponse<{ deleted_profile_id: number }>> {
  const res = await apiDelete<{ deleted_profile_id: number }>(`/coaching/profile/${profileId}`, signal);
  invalidateCoachingCaches(['profiles:', 'roadmaps:', 'assessment:']);
  return res;
}

export async function createOrPreviewRoadmap(
  payload: {
    player_id: string;
    profile_id?: number;
    title?: string;
    persist?: boolean;
    refresh_existing?: boolean;
    include_cohort_comparison?: boolean;
    include_practice_alignment?: boolean;
  } & Partial<Record<string, string | number | boolean | undefined>>,
  signal?: AbortSignal,
): Promise<ApiResponse<CoachingRoadmapCreateResponse>> {
  const key = !payload.persist ? `roadmap_preview:${JSON.stringify(payload)}` : null;
  if (key) {
    const cached = getCached<ApiResponse<CoachingRoadmapCreateResponse>>(key);
    if (cached) return cached;
  }
  const res = await apiPost<CoachingRoadmapCreateResponse, typeof payload>('/coaching/roadmap', payload, signal);
  if (payload.persist) {
    invalidateCoachingCaches(['roadmaps:', 'assessment:']);
  } else if (key) {
    setCached(key, res);
  }
  return res;
}

export async function fetchSavedRoadmaps(
  params: {
    playerId?: string;
    profileId?: number;
    canonicalFormat?: string;
    gender?: string;
    status?: RoadmapStatus;
  } = {},
  signal?: AbortSignal,
): Promise<ApiResponse<SavedCoachingRoadmapOut[], PaginationMeta>> {
  const q = {
    player_id: params.playerId,
    profile_id: params.profileId,
    canonical_format: params.canonicalFormat,
    gender: params.gender,
    status: params.status,
    page: 1,
    page_size: 25,
  };
  const key = `roadmaps:${JSON.stringify(q)}`;
  const cached = getCached<ApiResponse<SavedCoachingRoadmapOut[], PaginationMeta>>(key);
  if (cached) return cached;
  const res = await apiGet<SavedCoachingRoadmapOut[], PaginationMeta>('/coaching/roadmaps', q, signal);
  return setCached(key, res);
}

export async function updateCoachingRoadmap(
  roadmapId: number,
  payload: {
    title?: string;
    status?: RoadmapStatus;
    milestone_updates?: Record<string, 'pending' | 'in_progress' | 'completed'>;
  },
  signal?: AbortSignal,
): Promise<ApiResponse<SavedCoachingRoadmapOut>> {
  const res = await apiPatch<SavedCoachingRoadmapOut, typeof payload>(
    `/coaching/roadmaps/${roadmapId}`,
    payload,
    signal,
  );
  invalidateCoachingCaches(['roadmaps:']);
  return res;
}

export async function deleteCoachingRoadmap(
  roadmapId: number,
  signal?: AbortSignal,
): Promise<ApiResponse<{ deleted_roadmap_id: number }>> {
  const res = await apiDelete<{ deleted_roadmap_id: number }>(`/coaching/roadmaps/${roadmapId}`, signal);
  invalidateCoachingCaches(['roadmaps:', 'goals:', 'assessment:']);
  return res;
}

export async function commitCoachingGoals(
  payload: {
    player_id: string;
    roadmap_id?: number;
    goal_ids?: string[];
    horizon?: 'short_term' | 'long_term';
    log_starter_practice_entries?: boolean;
    scope?: string;
    canonical_format?: string;
    format_group?: string;
    gender?: string;
    competition?: string;
    competition_tier?: string;
    include_domestic?: boolean;
    season?: string;
  },
  signal?: AbortSignal,
): Promise<ApiResponse<CoachingGoalsCommitResult>> {
  const res = await apiPost<CoachingGoalsCommitResult, typeof payload>('/coaching/goals/commit', payload, signal);
  invalidateCoachingCaches(['assessment:', 'roadmaps:', 'goals:', 'progress:', 'sessions:']);
  return res;
}

export async function fetchCoachingPracticeProgress(
  signal?: AbortSignal,
): Promise<ApiResponse<CoachingPracticeProgressSummary>> {
  const key = 'progress:latest';
  const cached = getCached<ApiResponse<CoachingPracticeProgressSummary>>(key);
  if (cached) return cached;
  const res = await apiGet<CoachingPracticeProgressSummary>('/coaching/progress', undefined, signal);
  return setCached(key, res);
}

export async function fetchPracticeGoals(
  params: { status?: string; pageSize?: number } = {},
  signal?: AbortSignal,
): Promise<ApiResponse<PracticeGoalOut[], PaginationMeta>> {
  const q = { status: params.status, page: 1, page_size: params.pageSize ?? 50 };
  const key = `goals:${JSON.stringify(q)}`;
  const cached = getCached<ApiResponse<PracticeGoalOut[], PaginationMeta>>(key);
  if (cached) return cached;
  const res = await apiGet<PracticeGoalOut[], PaginationMeta>('/practice/goals', q, signal);
  return setCached(key, res);
}

export async function updatePracticeGoal(
  goalId: number,
  payload: {
    title: string;
    description?: string | null;
    goal_category: string;
    target_value: number;
    current_value: number;
    unit: string;
    start_date: string;
    target_date: string;
    status: 'active' | 'completed' | 'paused' | 'archived';
  },
  signal?: AbortSignal,
): Promise<ApiResponse<PracticeGoalOut>> {
  const res = await apiPut<PracticeGoalOut, typeof payload>(`/practice/goals/${goalId}`, payload, signal);
  invalidateCoachingCaches(['goals:', 'progress:', 'assessment:', 'roadmaps:']);
  return res;
}

export async function fetchPracticeSessions(
  params: { matchFormat?: string; pageSize?: number } = {},
  signal?: AbortSignal,
): Promise<ApiResponse<PracticeSessionSummary[], PaginationMeta>> {
  const q = { match_format: params.matchFormat, page: 1, page_size: params.pageSize ?? 10 };
  const key = `sessions:${JSON.stringify(q)}`;
  const cached = getCached<ApiResponse<PracticeSessionSummary[], PaginationMeta>>(key);
  if (cached) return cached;
  const res = await apiGet<PracticeSessionSummary[], PaginationMeta>('/practice/sessions', q, signal);
  return setCached(key, res);
}

export async function logPracticeSession(
  payload: {
    session_date: string;
    session_type: string;
    duration_minutes: number;
    location?: string;
    notes?: string;
    match_format?: string;
    entries: Array<{
      skill_category: string;
      drill_name: string;
      target?: number;
      actual?: number;
      unit?: string;
      rating?: number;
      notes?: string;
    }>;
  },
  signal?: AbortSignal,
): Promise<ApiResponse<PracticeSessionDetail>> {
  const res = await apiPost<PracticeSessionDetail, typeof payload>('/practice/sessions', payload, signal);
  invalidateCoachingCaches(['sessions:', 'progress:', 'assessment:', 'roadmaps:']);
  return res;
}
