import { ApiClientError, apiGet } from './client';
import { fetchCompetitions, fetchPlayers, fetchSeasons } from './dashboardApi';
import { fetchTeamsCatalog, fetchVenuesCatalog } from './matchCentreApi';
import type {
  AlternativeMatchupsResponse,
  AlternativeRole,
  ApiResponse,
  AttackIntelligenceResponse,
  CanonicalFormat,
  CompetitionCoverageItem,
  CompetitionTier,
  DuelIntelligenceResponse,
  FormatGroup,
  GenderParam,
  LineupIntelligenceResponse,
  MatrixIntelligenceResponse,
  PaginationMeta,
  PhaseType,
  PlayerSummary,
  ScopeParam,
  SeasonCoverageItem,
  TeamRecordItem,
  VenueStatsItem,
} from '../types/api';

export const MAX_MATRIX_PLAYERS = 11;

export interface MatchupFinderFilterState {
  scope: ScopeParam;
  canonicalFormat?: CanonicalFormat;
  formatGroup?: FormatGroup;
  gender?: GenderParam;
  competition?: string;
  competitionTier?: CompetitionTier;
  includeDomestic: boolean;
  season?: string;
  venueId?: string;
  phase?: PhaseType;
  opponentTeamId?: string;
  includeSuperOver: boolean;
}

export interface MatchupFinderCatalogs {
  competitions: CompetitionCoverageItem[];
  seasons: SeasonCoverageItem[];
  teams: TeamRecordItem[];
  venues: VenueStatsItem[];
}

const MATCHUP_CLIENT_CACHE_MAX = 32;
const matchupResponseCache = new Map<string, ApiResponse<unknown>>();
const matchupCatalogCache = new Map<string, MatchupFinderCatalogs>();

export function clearMatchupFinderClientCache(): void {
  matchupResponseCache.clear();
  matchupCatalogCache.clear();
}

export function buildMatchupFinderQueryParams(
  filters: MatchupFinderFilterState,
  extra?: Record<string, string | number | boolean | undefined>,
): Record<string, string | number | boolean | undefined> {
  const needsUniversal =
    filters.scope === 'universal' ||
    Boolean(filters.canonicalFormat && filters.canonicalFormat !== 'T20') ||
    Boolean(filters.formatGroup && filters.formatGroup !== 'T20') ||
    Boolean(filters.gender && filters.gender !== 'male') ||
    Boolean(filters.competition && filters.competition !== 'Indian Premier League') ||
    Boolean(filters.competitionTier && filters.competitionTier !== 'major_franchise') ||
    filters.includeDomestic;

  return {
    scope: needsUniversal ? 'universal' : 'ipl',
    canonical_format: needsUniversal ? filters.canonicalFormat : undefined,
    format_group: needsUniversal ? filters.formatGroup : undefined,
    gender: needsUniversal ? filters.gender : undefined,
    competition: needsUniversal ? filters.competition : undefined,
    competition_tier: needsUniversal ? filters.competitionTier : undefined,
    include_domestic: needsUniversal ? filters.includeDomestic : undefined,
    season: filters.season,
    venue_id: filters.venueId,
    phase: filters.phase,
    opponent_team_id: filters.opponentTeamId,
    include_super_over: filters.includeSuperOver ? true : undefined,
    ...extra,
  };
}

async function cachedMatchupGet<T>(
  bucket: string,
  path: string,
  params: Record<string, string | number | boolean | undefined>,
  signal?: AbortSignal,
): Promise<ApiResponse<T>> {
  const sortedEntries = Object.entries(params)
    .filter(([, v]) => v !== undefined && v !== null && v !== '')
    .sort(([a], [b]) => a.localeCompare(b));
  const key = `${bucket}:${path}:${JSON.stringify(sortedEntries)}`;

  const hit = matchupResponseCache.get(key);
  if (hit) {
    matchupResponseCache.delete(key);
    matchupResponseCache.set(key, hit);
    return hit as ApiResponse<T>;
  }

  const res = await apiGet<T>(path, params, signal);
  matchupResponseCache.set(key, res as ApiResponse<unknown>);
  if (matchupResponseCache.size > MATCHUP_CLIENT_CACHE_MAX) {
    const oldestKey = matchupResponseCache.keys().next().value;
    if (oldestKey !== undefined) {
      matchupResponseCache.delete(oldestKey);
    }
  }
  return res;
}

function validatePlayerListBounds(ids: string[] | undefined, fieldLabel: string): string | undefined {
  if (!ids || ids.length === 0) return undefined;
  const cleaned = ids.map((id) => id.trim()).filter(Boolean);
  if (cleaned.length > MAX_MATRIX_PLAYERS) {
    throw new ApiClientError(
      400,
      'MATRIX_LIMIT_EXCEEDED',
      `${fieldLabel} supports at most ${MAX_MATRIX_PLAYERS} players per request.`,
    );
  }
  if (new Set(cleaned).size !== cleaned.length) {
    throw new ApiClientError(
      400,
      'DUPLICATE_PLAYER_IDS',
      `${fieldLabel} contains duplicate players.`,
    );
  }
  return cleaned.join(',');
}

export function fetchMatchupDuel(
  batterId: string,
  bowlerId: string,
  filters: MatchupFinderFilterState,
  historyLimit = 50,
  signal?: AbortSignal,
): Promise<ApiResponse<DuelIntelligenceResponse>> {
  return cachedMatchupGet<DuelIntelligenceResponse>(
    'duel',
    '/matchup-finder/duel',
    buildMatchupFinderQueryParams(filters, {
      batter_id: batterId,
      bowler_id: bowlerId,
      history_limit: historyLimit,
    }),
    signal,
  );
}

export function fetchBowlerVsLineup(
  bowlerId: string,
  options: { batterIds?: string[]; battingTeamId?: string },
  filters: MatchupFinderFilterState,
  signal?: AbortSignal,
): Promise<ApiResponse<LineupIntelligenceResponse>> {
  const csv = validatePlayerListBounds(options.batterIds, 'Batting lineup');
  // /bowler-vs-lineup does not accept opponent_team_id
  const { opponentTeamId: _omit, ...restFilters } = filters;
  return cachedMatchupGet<LineupIntelligenceResponse>(
    'lineup',
    '/matchup-finder/bowler-vs-lineup',
    buildMatchupFinderQueryParams(restFilters, {
      bowler_id: bowlerId,
      batter_ids: csv,
      batting_team_id: csv ? undefined : options.battingTeamId,
    }),
    signal,
  );
}

export function fetchBatterVsAttack(
  batterId: string,
  options: { bowlerIds?: string[]; bowlingTeamId?: string },
  filters: MatchupFinderFilterState,
  signal?: AbortSignal,
): Promise<ApiResponse<AttackIntelligenceResponse>> {
  const csv = validatePlayerListBounds(options.bowlerIds, 'Bowling attack');
  const { opponentTeamId: _omit, ...restFilters } = filters;
  return cachedMatchupGet<AttackIntelligenceResponse>(
    'attack',
    '/matchup-finder/batter-vs-attack',
    buildMatchupFinderQueryParams(restFilters, {
      batter_id: batterId,
      bowler_ids: csv,
      bowling_team_id: csv ? undefined : options.bowlingTeamId,
    }),
    signal,
  );
}

export function fetchAlternativeMatchups(
  targetPlayerId: string,
  options: {
    role: AlternativeRole;
    candidateTeamId?: string;
    candidateIds?: string[];
    excludePlayerId?: string;
    limit?: number;
  },
  filters: MatchupFinderFilterState,
  signal?: AbortSignal,
): Promise<ApiResponse<AlternativeMatchupsResponse>> {
  const csv = validatePlayerListBounds(options.candidateIds, 'Candidate players');
  const { opponentTeamId: _omit, ...restFilters } = filters;
  return cachedMatchupGet<AlternativeMatchupsResponse>(
    'alternatives',
    '/matchup-finder/alternatives',
    buildMatchupFinderQueryParams(restFilters, {
      target_player_id: targetPlayerId,
      role: options.role,
      candidate_team_id: csv ? undefined : options.candidateTeamId,
      candidate_ids: csv,
      exclude_player_id: options.excludePlayerId,
      limit: options.limit ?? 8,
    }),
    signal,
  );
}

export function fetchMatchupMatrix(
  options: {
    batterIds?: string[];
    bowlerIds?: string[];
    battingTeamId?: string;
    bowlingTeamId?: string;
  },
  filters: MatchupFinderFilterState,
  signal?: AbortSignal,
): Promise<ApiResponse<MatrixIntelligenceResponse>> {
  const batCsv = validatePlayerListBounds(options.batterIds, 'Matrix batters');
  const bowlCsv = validatePlayerListBounds(options.bowlerIds, 'Matrix bowlers');
  const { opponentTeamId: _omit, ...restFilters } = filters;
  return cachedMatchupGet<MatrixIntelligenceResponse>(
    'matrix',
    '/matchup-finder/matrix',
    buildMatchupFinderQueryParams(restFilters, {
      batter_ids: batCsv,
      bowler_ids: bowlCsv,
      batting_team_id: batCsv ? undefined : options.battingTeamId,
      bowling_team_id: bowlCsv ? undefined : options.bowlingTeamId,
    }),
    signal,
  );
}

export async function searchMatchupPlayers(
  params: {
    q?: string;
    gender?: GenderParam;
    page?: number;
    pageSize?: number;
  },
  signal?: AbortSignal,
): Promise<ApiResponse<PlayerSummary[], PaginationMeta>> {
  return fetchPlayers(
    {
      q: params.q?.trim() || undefined,
      scope: 'universal',
      gender: params.gender,
      page: params.page ?? 1,
      pageSize: params.pageSize ?? 24,
    },
    signal,
  );
}

export async function fetchMatchupFinderCatalogs(
  params: {
    canonicalFormat?: CanonicalFormat;
    gender?: GenderParam;
    includeDomestic: boolean;
  },
  signal?: AbortSignal,
): Promise<MatchupFinderCatalogs> {
  const key = `${params.canonicalFormat || ''}|${params.gender || ''}|${params.includeDomestic}`;
  const hit = matchupCatalogCache.get(key);
  if (hit) return hit;

  const uniParams = {
    scope: 'universal' as const,
    canonicalFormat: params.canonicalFormat,
    gender: params.gender,
    includeDomestic: params.includeDomestic,
  };

  const [cRes, sRes, tRes, vRes] = await Promise.allSettled([
    fetchCompetitions(uniParams, signal),
    fetchSeasons(uniParams, signal),
    fetchTeamsCatalog(uniParams, signal),
    fetchVenuesCatalog(uniParams, signal),
  ]);

  const result: MatchupFinderCatalogs = {
    competitions: cRes.status === 'fulfilled' ? cRes.value.data : [],
    seasons: sRes.status === 'fulfilled' ? sRes.value.data : [],
    teams: tRes.status === 'fulfilled' ? tRes.value.data : [],
    venues: vRes.status === 'fulfilled' ? vRes.value.data : [],
  };
  if (
    !signal?.aborted &&
    (cRes.status === 'fulfilled' ||
      sRes.status === 'fulfilled' ||
      tRes.status === 'fulfilled' ||
      vRes.status === 'fulfilled')
  ) {
    matchupCatalogCache.set(key, result);
  }
  return result;
}
