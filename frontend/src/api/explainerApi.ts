import { apiPost } from './client';
import type {
  ApiResponse,
  DecisionExplanation,
  HistoricalReviewRequest,
  HistoricalReviewResponse,
  MatchDecisionExplainRequest,
  MatchDecisionExplainResponse,
  MatchupExplainRequest,
  PlayerExplainRequest,
  PredictionExplainRequest,
  PredictionExplainResponse,
  StrategyExplainRequest,
  TeamExplainRequest,
  VenueExplainRequest,
} from '../types/api';

const EXPLAINER_CACHE_MAX = 32;
const explainerCache = new Map<string, ApiResponse<unknown>>();

export function clearExplainerClientCache(): void {
  explainerCache.clear();
}

function getCached(key: string): ApiResponse<unknown> | undefined {
  const hit = explainerCache.get(key);
  if (hit) {
    explainerCache.delete(key);
    explainerCache.set(key, hit);
  }
  return hit;
}

function setCached(key: string, value: ApiResponse<unknown>): void {
  explainerCache.set(key, value);
  if (explainerCache.size > EXPLAINER_CACHE_MAX) {
    const oldest = explainerCache.keys().next().value;
    if (oldest !== undefined) explainerCache.delete(oldest);
  }
}

async function cachedExplainerPost<T, B>(
  prefix: string,
  path: string,
  payload: B,
  signal?: AbortSignal,
): Promise<ApiResponse<T>> {
  const key = `${prefix}:${JSON.stringify(payload)}`;
  const cached = getCached(key);
  if (cached) {
    return cached as ApiResponse<T>;
  }
  const res = await apiPost<T, B>(path, payload, signal);
  setCached(key, res as ApiResponse<unknown>);
  return res;
}

export function explainPlayerDecision(
  payload: PlayerExplainRequest,
  signal?: AbortSignal,
): Promise<ApiResponse<DecisionExplanation>> {
  return cachedExplainerPost('player', '/explainer/player', payload, signal);
}

export function explainMatchupDecision(
  payload: MatchupExplainRequest,
  signal?: AbortSignal,
): Promise<ApiResponse<DecisionExplanation>> {
  return cachedExplainerPost('matchup', '/explainer/matchup', payload, signal);
}

export function explainTeamDecision(
  payload: TeamExplainRequest,
  signal?: AbortSignal,
): Promise<ApiResponse<DecisionExplanation>> {
  return cachedExplainerPost('team', '/explainer/team', payload, signal);
}

export function explainVenueDecision(
  payload: VenueExplainRequest,
  signal?: AbortSignal,
): Promise<ApiResponse<DecisionExplanation>> {
  return cachedExplainerPost('venue', '/explainer/venue', payload, signal);
}

export function explainStrategyDecision(
  payload: StrategyExplainRequest,
  signal?: AbortSignal,
): Promise<ApiResponse<DecisionExplanation>> {
  return cachedExplainerPost('strategy', '/explainer/strategy', payload, signal);
}

export function explainPredictionDecision(
  payload: PredictionExplainRequest,
  signal?: AbortSignal,
): Promise<ApiResponse<PredictionExplainResponse>> {
  return cachedExplainerPost('prediction', '/explainer/prediction', payload, signal);
}

export function explainMatchDecision(
  payload: MatchDecisionExplainRequest,
  signal?: AbortSignal,
): Promise<ApiResponse<MatchDecisionExplainResponse>> {
  return cachedExplainerPost('match-decision', '/explainer/match-decision', payload, signal);
}

export function explainHistoricalReview(
  payload: HistoricalReviewRequest,
  signal?: AbortSignal,
): Promise<ApiResponse<HistoricalReviewResponse>> {
  return cachedExplainerPost('historical-review', '/explainer/historical-review', payload, signal);
}
