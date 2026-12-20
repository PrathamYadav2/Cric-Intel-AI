import { apiGet } from './client';
import type {
  ApiResponse,
  CanonicalFormat,
  LiveListMeta,
  LiveMatchDetail,
  LiveMatchSummary,
  LiveScorecardData,
  LiveStatusData,
} from '../types/api';

export type LiveFeedStatusParam = 'all' | 'live' | 'recent' | 'upcoming';

export interface LiveMatchesQuery {
  status: LiveFeedStatusParam;
  canonicalFormat?: CanonicalFormat;
  gender?: 'male' | 'female' | 'unknown';
  competition?: string;
  q?: string;
  forceRefresh?: boolean;
  page?: number;
  pageSize?: number;
}

export function isLiveProviderMatchId(matchId: string | undefined): boolean {
  return Boolean(matchId && matchId.includes(':'));
}

export function fetchLiveStatus(
  signal?: AbortSignal,
): Promise<ApiResponse<LiveStatusData>> {
  return apiGet<LiveStatusData>('/live/status', undefined, signal);
}

export function fetchLiveMatches(
  params: LiveMatchesQuery,
  signal?: AbortSignal,
): Promise<ApiResponse<LiveMatchSummary[], LiveListMeta>> {
  return apiGet<LiveMatchSummary[], LiveListMeta>(
    '/live/matches',
    {
      status: params.status,
      canonical_format: params.canonicalFormat,
      gender: params.gender,
      competition: params.competition,
      q: params.q,
      force_refresh: params.forceRefresh ? true : undefined,
      page: params.page ?? 1,
      page_size: params.pageSize ?? 100,
    },
    signal,
  );
}

export function fetchLiveMatchDetail(
  liveMatchId: string,
  forceRefresh = false,
  signal?: AbortSignal,
): Promise<ApiResponse<LiveMatchDetail>> {
  return apiGet<LiveMatchDetail>(
    `/live/matches/${encodeURIComponent(liveMatchId)}`,
    forceRefresh ? { force_refresh: true } : undefined,
    signal,
  );
}

export function fetchLiveMatchScorecard(
  liveMatchId: string,
  forceRefresh = false,
  signal?: AbortSignal,
): Promise<ApiResponse<LiveScorecardData>> {
  return apiGet<LiveScorecardData>(
    `/live/matches/${encodeURIComponent(liveMatchId)}/scorecard`,
    forceRefresh ? { force_refresh: true } : undefined,
    signal,
  );
}
