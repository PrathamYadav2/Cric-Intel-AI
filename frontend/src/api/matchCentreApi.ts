import { apiGet } from './client';
import type {
  ApiResponse,
  CanonicalFormat,
  CompetitionTier,
  GenderParam,
  MatchSummary,
  PaginationMeta,
  ScopeParam,
  TeamRecordItem,
  VenueStatsItem,
} from '../types/api';

export interface MatchCentreQuery {
  scope?: ScopeParam;
  canonicalFormat?: CanonicalFormat;
  gender?: GenderParam;
  competition?: string;
  competitionTier?: CompetitionTier;
  includeDomestic: boolean;
  season?: string;
  teamId?: string;
  venueId?: string;
  outcomeMethod?: string;
  dateFrom?: string;
  dateTo?: string;
  sortOrder: 'newest' | 'oldest';
  page: number;
  pageSize: number;
}

function buildFilterParams(q: MatchCentreQuery): Record<string, string | number | boolean | undefined> {
  const needsUniversal =
    q.scope !== 'ipl' ||
    Boolean(q.canonicalFormat && q.canonicalFormat !== 'T20') ||
    Boolean(q.gender && q.gender !== 'male') ||
    Boolean(q.competition && q.competition !== 'Indian Premier League') ||
    Boolean(q.competitionTier && q.competitionTier !== 'major_franchise') ||
    q.includeDomestic;

  return {
    scope: needsUniversal ? 'universal' : 'ipl',
    canonical_format: q.canonicalFormat,
    gender: q.gender,
    competition: q.competition,
    competition_tier: q.competitionTier,
    include_domestic: needsUniversal ? q.includeDomestic : undefined,
    season: q.season,
    team_id: q.teamId,
    venue_id: q.venueId,
    outcome_method: q.outcomeMethod,
    date_from: q.dateFrom,
    date_to: q.dateTo,
  };
}

/**
 * Fetch paginated matches from `/api/v1/matches`.
 * Because the backend sorts ascending by `(match_date, match_id)`,
 * `sortOrder === 'newest'` maps UI pages cleanly from the tail of the result set.
 */
export async function fetchMatchCentreMatches(
  q: MatchCentreQuery,
  signal?: AbortSignal,
): Promise<ApiResponse<MatchSummary[], PaginationMeta>> {
  const baseParams = buildFilterParams(q);
  const pageSize = q.pageSize;

  if (q.sortOrder === 'oldest') {
    return apiGet<MatchSummary[], PaginationMeta>(
      '/matches',
      { ...baseParams, page: q.page, page_size: pageSize },
      signal,
    );
  }

  // Probe page 1 to read exact total count
  const probe = await apiGet<MatchSummary[], PaginationMeta>(
    '/matches',
    { ...baseParams, page: 1, page_size: pageSize },
    signal,
  );
  const total = probe.meta.total;
  if (total === 0) return probe;

  if (total <= pageSize) {
    return {
      ...probe,
      meta: { page: 1, page_size: pageSize, total },
      data: [...probe.data].reverse(),
    };
  }

  // Compute exact ascending slice [ascStart, ascEnd) for UI page `q.page` in newest-first order
  const ascEnd = Math.max(0, total - (q.page - 1) * pageSize);
  const ascStart = Math.max(0, ascEnd - pageSize);
  if (ascEnd <= 0) {
    return {
      ...probe,
      meta: { page: q.page, page_size: pageSize, total },
      data: [],
    };
  }

  const firstBackendPage = Math.floor(ascStart / pageSize) + 1;
  const lastBackendPage = Math.floor((ascEnd - 1) / pageSize) + 1;

  if (firstBackendPage === lastBackendPage) {
    const res = await apiGet<MatchSummary[], PaginationMeta>(
      '/matches',
      { ...baseParams, page: firstBackendPage, page_size: pageSize },
      signal,
    );
    const localStart = ascStart - (firstBackendPage - 1) * pageSize;
    const localEnd = ascEnd - (firstBackendPage - 1) * pageSize;
    return {
      ...res,
      meta: { page: q.page, page_size: pageSize, total },
      data: res.data.slice(localStart, localEnd).reverse(),
    };
  }

  const [pA, pB] = await Promise.all([
    apiGet<MatchSummary[], PaginationMeta>(
      '/matches',
      { ...baseParams, page: firstBackendPage, page_size: pageSize },
      signal,
    ),
    apiGet<MatchSummary[], PaginationMeta>(
      '/matches',
      { ...baseParams, page: lastBackendPage, page_size: pageSize },
      signal,
    ),
  ]);

  const offsetStart = ascStart - (firstBackendPage - 1) * pageSize;
  const offsetEnd = ascEnd - (lastBackendPage - 1) * pageSize;
  const combined = [...pA.data.slice(offsetStart), ...pB.data.slice(0, offsetEnd)].reverse();

  return {
    ...pB,
    meta: { page: q.page, page_size: pageSize, total },
    data: combined,
  };
}

export function fetchTeamsCatalog(
  params: {
    scope?: ScopeParam;
    canonicalFormat?: CanonicalFormat;
    gender?: GenderParam;
    includeDomestic: boolean;
  },
  signal?: AbortSignal,
): Promise<ApiResponse<TeamRecordItem[], PaginationMeta>> {
  const needsUni = params.scope !== 'ipl' || params.includeDomestic;
  return apiGet<TeamRecordItem[], PaginationMeta>(
    '/teams',
    {
      scope: needsUni ? 'universal' : 'ipl',
      canonical_format: params.canonicalFormat,
      gender: params.gender,
      include_domestic: needsUni ? params.includeDomestic : undefined,
      page: 1,
      page_size: 100,
    },
    signal,
  );
}

export function fetchVenuesCatalog(
  params: {
    scope?: ScopeParam;
    canonicalFormat?: CanonicalFormat;
    gender?: GenderParam;
    includeDomestic: boolean;
  },
  signal?: AbortSignal,
): Promise<ApiResponse<VenueStatsItem[], PaginationMeta>> {
  const needsUni = params.scope !== 'ipl' || params.includeDomestic;
  return apiGet<VenueStatsItem[], PaginationMeta>(
    '/venues',
    {
      scope: needsUni ? 'universal' : 'ipl',
      canonical_format: params.canonicalFormat,
      gender: params.gender,
      include_domestic: needsUni ? params.includeDomestic : undefined,
      page: 1,
      page_size: 100,
    },
    signal,
  );
}
