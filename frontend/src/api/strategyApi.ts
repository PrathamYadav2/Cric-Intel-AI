import { apiDelete, apiGet, apiPost, apiPut } from './client';
import type {
  ApiResponse,
  CanonicalFormat,
  GenderParam,
  PaginationMeta,
  PlanStatus,
  ProvenanceInfo,
  TacticalPlanOut,
  TacticalPlanPayload,
} from '../types/api';

export interface StrategyPlanPayloadExt extends TacticalPlanPayload {
  gender?: GenderParam | null;
  competition?: string | null;
  change_summary?: string | null;
}

export interface StrategyPlanOutExt extends TacticalPlanOut {
  gender?: string | null;
  competition?: string | null;
  revision_number?: number;
  parent_plan_id?: number | null;
}

export interface TacticalPlanRevisionOut {
  id: number;
  plan_id: number;
  revision_number: number;
  title: string;
  description?: string | null;
  plan_type: string;
  match_format: string;
  gender?: string | null;
  competition?: string | null;
  team_id?: string | null;
  opponent_team_id?: string | null;
  venue_id?: string | null;
  season?: string | null;
  status: string;
  plan_data: Record<string, unknown>;
  change_summary?: string | null;
  created_at: string;
}

export interface PlanDiffField {
  field: string;
  left_value: unknown;
  right_value: unknown;
  changed: boolean;
}

export interface PlanComparisonResponse {
  left_plan: StrategyPlanOutExt & { revisions_count?: number };
  right_plan: StrategyPlanOutExt & { revisions_count?: number };
  metadata_diffs: PlanDiffField[];
  section_diffs: PlanDiffField[];
  identical_sections: string[];
  changed_sections: string[];
  provenance: ProvenanceInfo;
}

export interface FormatTacticalCapabilities {
  canonical_format: CanonicalFormat;
  format_group: string;
  gender: GenderParam;
  balls_per_over: number;
  is_multi_innings: boolean;
  supports_white_ball_phases: boolean;
  phases: string[];
  innings_slots: string[];
  predictive_model_supported: boolean;
  predictive_block_reason?: string | null;
  notes: string[];
}

export interface PinnedMatchupNote {
  key: string;
  label: string;
  format: string;
  balls: number;
  runs: number;
  wickets_or_outs: number;
  observed_sr_or_econ: string;
  estimated_sr?: number | null;
  shrinkage_status?: string;
  edge_summary: string;
}

export interface PinnedSimulationSnapshot {
  key: string;
  title: string;
  format: string;
  gender: string;
  baseline_win_pct?: number | null;
  scenario_win_pct?: number | null;
  score_delta?: number | null;
  draw_prob_pct?: number | null;
  is_heuristic?: boolean;
  summary: string;
}

export interface PinnedDecisionNote {
  key: string;
  topic: string;
  title: string;
  summary: string;
  top_drivers: string[];
  proves_causation: boolean;
}

const STRATEGY_CACHE_MAX = 32;
const strategyCache = new Map<string, unknown>();

function getCached<T>(key: string): T | undefined {
  if (!strategyCache.has(key)) return undefined;
  const hit = strategyCache.get(key) as T;
  strategyCache.delete(key);
  strategyCache.set(key, hit);
  return hit;
}

function setCached<T>(key: string, val: T): T {
  if (strategyCache.has(key)) {
    strategyCache.delete(key);
  } else if (strategyCache.size >= STRATEGY_CACHE_MAX) {
    const oldest = strategyCache.keys().next().value;
    if (oldest !== undefined) strategyCache.delete(oldest);
  }
  strategyCache.set(key, val);
  return val;
}

export function clearStrategyClientCache(): void {
  strategyCache.clear();
}

export function getStrategyCacheSize(): number {
  return strategyCache.size;
}

export function listStrategyPlans(
  params?: {
    status?: PlanStatus;
    planType?: string;
    matchFormat?: string;
    gender?: GenderParam;
    competition?: string;
    season?: string;
    q?: string;
    page?: number;
    pageSize?: number;
  },
  signal?: AbortSignal,
): Promise<ApiResponse<StrategyPlanOutExt[], PaginationMeta>> {
  const qParams = {
    status: params?.status,
    plan_type: params?.planType,
    match_format: params?.matchFormat,
    gender: params?.gender,
    competition: params?.competition,
    season: params?.season,
    q: params?.q,
    page: params?.page ?? 1,
    page_size: params?.pageSize ?? 25,
  };
  const key = `plans:${JSON.stringify(qParams)}`;
  const hit = getCached<ApiResponse<StrategyPlanOutExt[], PaginationMeta>>(key);
  if (hit) return Promise.resolve(hit);
  return apiGet<StrategyPlanOutExt[], PaginationMeta>('/strategy/plans', qParams, signal).then((res) =>
    setCached(key, res),
  );
}

export async function createStrategyPlan(
  payload: StrategyPlanPayloadExt,
  signal?: AbortSignal,
): Promise<ApiResponse<StrategyPlanOutExt>> {
  const res = await apiPost<StrategyPlanOutExt, StrategyPlanPayloadExt>('/strategy/plans', payload, signal);
  clearStrategyClientCache();
  return res;
}

export async function updateStrategyPlan(
  planId: number,
  payload: StrategyPlanPayloadExt,
  signal?: AbortSignal,
): Promise<ApiResponse<StrategyPlanOutExt>> {
  const res = await apiPut<StrategyPlanOutExt, StrategyPlanPayloadExt>(
    `/strategy/plans/${planId}`,
    payload,
    signal,
  );
  clearStrategyClientCache();
  return res;
}

export async function duplicateStrategyPlan(
  planId: number,
  opts: { title?: string; status?: PlanStatus } = {},
  signal?: AbortSignal,
): Promise<ApiResponse<StrategyPlanOutExt>> {
  const res = await apiPost<StrategyPlanOutExt, { title?: string; status?: PlanStatus }>(
    `/strategy/plans/${planId}/duplicate`,
    opts,
    signal,
  );
  clearStrategyClientCache();
  return res;
}

export function fetchStrategyPlanRevisions(
  planId: number,
  signal?: AbortSignal,
): Promise<ApiResponse<TacticalPlanRevisionOut[]>> {
  const key = `revisions:${planId}`;
  const hit = getCached<ApiResponse<TacticalPlanRevisionOut[]>>(key);
  if (hit) return Promise.resolve(hit);
  return apiGet<TacticalPlanRevisionOut[]>(`/strategy/plans/${planId}/revisions`, undefined, signal).then((res) =>
    setCached(key, res),
  );
}

export async function restoreStrategyPlanRevision(
  planId: number,
  revisionId: number,
  signal?: AbortSignal,
): Promise<ApiResponse<StrategyPlanOutExt>> {
  const res = await apiPost<StrategyPlanOutExt, Record<string, never>>(
    `/strategy/plans/${planId}/revisions/${revisionId}/restore`,
    {},
    signal,
  );
  clearStrategyClientCache();
  return res;
}

export function compareStrategyPlans(
  leftId: number,
  rightId: number,
  signal?: AbortSignal,
): Promise<ApiResponse<PlanComparisonResponse>> {
  const key = `compare:${leftId}:${rightId}`;
  const hit = getCached<ApiResponse<PlanComparisonResponse>>(key);
  if (hit) return Promise.resolve(hit);
  return apiGet<PlanComparisonResponse>(
    '/strategy/plans/compare',
    { left_id: leftId, right_id: rightId },
    signal,
  ).then((res) => setCached(key, res));
}

export async function deleteStrategyPlan(
  planId: number,
  signal?: AbortSignal,
): Promise<ApiResponse<{ deleted_plan_id: number }>> {
  const res = await apiDelete<{ deleted_plan_id: number }>(`/strategy/plans/${planId}`, signal);
  clearStrategyClientCache();
  return res;
}

export function exportStrategyPlan(
  planId: number,
  signal?: AbortSignal,
): Promise<ApiResponse<Record<string, unknown>>> {
  return apiGet<Record<string, unknown>>(`/strategy/plans/${planId}/export`, undefined, signal);
}

export function computeClientFormatCapabilities(
  canonicalFormat: CanonicalFormat,
  gender: GenderParam,
): FormatTacticalCapabilities {
  const isMulti = canonicalFormat === 'Test' || canonicalFormat === 'First-Class';
  const bpo = canonicalFormat === 'Hundred' ? 5 : 6;
  const fg = isMulti ? 'Test_FC' : canonicalFormat === 'ODI' || canonicalFormat === 'List-A' ? 'ODI_LA' : 'T20';
  const predictiveOk = !(isMulti && gender === 'female');
  return {
    canonical_format: canonicalFormat,
    format_group: fg,
    gender,
    balls_per_over: bpo,
    is_multi_innings: isMulti,
    supports_white_ball_phases: !isMulti,
    phases: isMulti ? ['new_ball', 'middle_overs', 'late_innings'] : ['powerplay', 'middle', 'death'],
    innings_slots: isMulti ? ['1st_innings', '2nd_innings', '3rd_innings', '4th_innings'] : ['1st_innings', '2nd_innings'],
    predictive_model_supported: predictiveOk,
    predictive_block_reason: predictiveOk
      ? null
      : `Women's ${canonicalFormat} predictive models remain intentionally blocked (UNSUPPORTED_MODEL_COHORT: 24 matches available). Historical rules & team/matchup evidence stay active.`,
    notes: [],
  };
}
