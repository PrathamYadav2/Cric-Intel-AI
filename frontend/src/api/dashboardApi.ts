import { apiGet, apiPost } from './client';
import type {
  ApiResponse,
  CompetitionCoverageItem,
  DecisionExplanation,
  FormatCoverageItem,
  GenderCoverageItem,
  GlobalCricketFilters,
  HealthPayload,
  MatchDetail,
  MatchScorecard,
  MatchSummary,
  ModelRunItem,
  PaginationMeta,
  PlayerSummary,
  PracticeProgressSummary,
  SeasonCoverageItem,
  TacticalPlanOut,
  TeamRecordItem,
  VenuePhaseItem,
  VenueStatsItem,
  WhatIfSimulationRequest,
  WhatIfSimulationResponse,
} from '../types/api';

function toFilterParams(filters: GlobalCricketFilters): Record<string, string | boolean | undefined> {
  // Automatically promote to universal when any universal-only dimension is selected
  const needsUniversal =
    filters.scope === 'universal' ||
    Boolean(filters.canonicalFormat && filters.canonicalFormat !== 'T20') ||
    Boolean(filters.gender && filters.gender !== 'male') ||
    Boolean(filters.competition && filters.competition !== 'Indian Premier League');

  return {
    scope: needsUniversal ? 'universal' : filters.scope,
    canonical_format: filters.canonicalFormat,
    gender: filters.gender,
    competition: filters.competition,
    season: filters.season,
    include_domestic: needsUniversal ? filters.includeDomestic : undefined,
  };
}

export function fetchHealth(signal?: AbortSignal): Promise<ApiResponse<HealthPayload>> {
  return apiGet<HealthPayload>('/health', undefined, signal);
}

export function fetchFormats(
  includeDomestic = true,
  gender?: string,
  signal?: AbortSignal,
): Promise<ApiResponse<FormatCoverageItem[]>> {
  return apiGet<FormatCoverageItem[]>(
    '/formats',
    { include_domestic: includeDomestic, gender },
    signal,
  );
}

export function fetchGenders(
  includeDomestic = true,
  canonicalFormat?: string,
  signal?: AbortSignal,
): Promise<ApiResponse<GenderCoverageItem[]>> {
  return apiGet<GenderCoverageItem[]>(
    '/genders',
    { include_domestic: includeDomestic, canonical_format: canonicalFormat },
    signal,
  );
}

export function fetchCompetitions(
  params: {
    canonicalFormat?: string;
    gender?: string;
    includeDomestic?: boolean;
    q?: string;
    page?: number;
    pageSize?: number;
  },
  signal?: AbortSignal,
): Promise<ApiResponse<CompetitionCoverageItem[], PaginationMeta>> {
  return apiGet<CompetitionCoverageItem[], PaginationMeta>(
    '/competitions',
    {
      canonical_format: params.canonicalFormat,
      gender: params.gender,
      include_domestic: params.includeDomestic ?? true,
      q: params.q,
      page: params.page ?? 1,
      page_size: params.pageSize ?? 8,
    },
    signal,
  );
}

export function fetchSeasons(
  filters: GlobalCricketFilters,
  signal?: AbortSignal,
): Promise<ApiResponse<SeasonCoverageItem[]>> {
  const { season: _omit, ...rest } = toFilterParams(filters);
  return apiGet<SeasonCoverageItem[]>('/seasons', rest, signal);
}

export async function fetchLatestMatches(
  filters: GlobalCricketFilters,
  limit = 6,
  signal?: AbortSignal,
): Promise<ApiResponse<MatchSummary[], PaginationMeta>> {
  const filterParams = toFilterParams(filters);
  // Backend `/matches` sorts ascending by match_date, so fetch page 1 to read total, then grab the tail page.
  const first = await apiGet<MatchSummary[], PaginationMeta>(
    '/matches',
    { ...filterParams, page: 1, page_size: limit },
    signal,
  );
  const total = first.meta.total;
  if (total <= limit) {
    return {
      ...first,
      data: [...first.data].reverse(),
    };
  }
  const lastPage = Math.max(1, Math.ceil(total / limit));
  const last = await apiGet<MatchSummary[], PaginationMeta>(
    '/matches',
    { ...filterParams, page: lastPage, page_size: limit },
    signal,
  );
  if (last.data.length < limit && lastPage > 1) {
    const prev = await apiGet<MatchSummary[], PaginationMeta>(
      '/matches',
      { ...filterParams, page: lastPage - 1, page_size: limit },
      signal,
    );
    const combined = [...prev.data, ...last.data].reverse().slice(0, limit);
    return { ...last, data: combined };
  }
  return {
    ...last,
    data: [...last.data].reverse(),
  };
}

export function fetchMatchDetail(
  matchId: string,
  scope?: string,
  signal?: AbortSignal,
): Promise<ApiResponse<MatchDetail>> {
  return apiGet<MatchDetail>(`/matches/${encodeURIComponent(matchId)}`, { scope }, signal);
}

export function fetchMatchScorecard(
  matchId: string,
  scope?: string,
  signal?: AbortSignal,
): Promise<ApiResponse<MatchScorecard>> {
  return apiGet<MatchScorecard>(`/matches/${encodeURIComponent(matchId)}/scorecard`, { scope }, signal);
}

export function fetchTeams(
  filters: GlobalCricketFilters,
  pageSize = 6,
  signal?: AbortSignal,
): Promise<ApiResponse<TeamRecordItem[], PaginationMeta>> {
  return apiGet<TeamRecordItem[], PaginationMeta>(
    '/teams',
    { ...toFilterParams(filters), page: 1, page_size: pageSize },
    signal,
  );
}

export function fetchVenues(
  filters: GlobalCricketFilters,
  pageSize = 5,
  signal?: AbortSignal,
): Promise<ApiResponse<VenueStatsItem[], PaginationMeta>> {
  return apiGet<VenueStatsItem[], PaginationMeta>(
    '/venues',
    { ...toFilterParams(filters), page: 1, page_size: pageSize },
    signal,
  );
}

export function fetchVenuePhases(
  venueId: string,
  filters: GlobalCricketFilters,
  signal?: AbortSignal,
): Promise<ApiResponse<VenuePhaseItem[]>> {
  return apiGet<VenuePhaseItem[]>(
    `/venues/${encodeURIComponent(venueId)}/phases`,
    toFilterParams(filters),
    signal,
  );
}

export function fetchPlayers(
  params: {
    q?: string;
    scope?: string;
    gender?: string;
    isIplPlayer?: boolean;
    isInternationalPlayer?: boolean;
    page?: number;
    pageSize?: number;
  },
  signal?: AbortSignal,
): Promise<ApiResponse<PlayerSummary[], PaginationMeta>> {
  return apiGet<PlayerSummary[], PaginationMeta>(
    '/players',
    {
      q: params.q,
      scope: params.scope,
      gender: params.gender,
      is_ipl_player: params.isIplPlayer,
      is_international_player: params.isInternationalPlayer,
      page: params.page ?? 1,
      page_size: params.pageSize ?? 8,
    },
    signal,
  );
}

export function fetchModels(signal?: AbortSignal): Promise<ApiResponse<ModelRunItem[]>> {
  return apiGet<ModelRunItem[]>('/models', undefined, signal);
}

export function runWhatIfSimulation(
  payload: WhatIfSimulationRequest,
  signal?: AbortSignal,
): Promise<ApiResponse<WhatIfSimulationResponse>> {
  return apiPost<WhatIfSimulationResponse, WhatIfSimulationRequest>(
    '/simulations/what-if',
    payload,
    signal,
  );
}

export function explainTeam(
  teamId: string,
  filters: GlobalCricketFilters,
  signal?: AbortSignal,
): Promise<ApiResponse<DecisionExplanation>> {
  return apiPost<DecisionExplanation>(
    '/explainer/team',
    {
      team_id: teamId,
      ...toFilterParams(filters),
    },
    signal,
  );
}

export function explainVenue(
  venueId: string,
  filters: GlobalCricketFilters,
  signal?: AbortSignal,
): Promise<ApiResponse<DecisionExplanation>> {
  return apiPost<DecisionExplanation>(
    '/explainer/venue',
    {
      venue_id: venueId,
      ...toFilterParams(filters),
    },
    signal,
  );
}

export function fetchCoachingProgress(
  signal?: AbortSignal,
): Promise<ApiResponse<PracticeProgressSummary>> {
  return apiGet<PracticeProgressSummary>('/coaching/progress', undefined, signal);
}

export function fetchStrategyPlans(
  pageSize = 3,
  signal?: AbortSignal,
): Promise<ApiResponse<TacticalPlanOut[], PaginationMeta>> {
  return apiGet<TacticalPlanOut[], PaginationMeta>(
    '/strategy/plans',
    { page: 1, page_size: pageSize },
    signal,
  );
}
