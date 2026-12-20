import { apiGet } from './client';
import { fetchCompetitions, fetchSeasons } from './dashboardApi';
import { fetchTeamsCatalog, fetchVenuesCatalog } from './matchCentreApi';
import type {
  ApiResponse,
  BattingDNAProfile,
  BowlingDNAProfile,
  CanonicalFormat,
  CareerEvolutionProfile,
  CompetitionCoverageItem,
  CompetitionTier,
  FormatGroup,
  GenderParam,
  OppositionDNAProfile,
  PlayerArchetypesProfile,
  PlayerDNAProfile,
  PlayerSimilarityProfile,
  PressureDNAProfile,
  ScopeParam,
  SeasonCoverageItem,
  TeamRecordItem,
  VenueDNAProfile,
  VenueStatsItem,
} from '../types/api';

export interface PlayerDnaFilterState {
  scope: ScopeParam;
  canonicalFormat?: CanonicalFormat;
  formatGroup?: FormatGroup;
  gender?: GenderParam;
  competition?: string;
  competitionTier?: CompetitionTier;
  includeDomestic: boolean;
  season?: string;
  venueId?: string;
  opponentTeamId?: string;
  includeSuperOver: boolean;
}

const DNA_CLIENT_CACHE_MAX = 48;
const dnaResponseCache = new Map<string, ApiResponse<unknown>>();
export interface DnaFilterCatalogs {
  competitions: CompetitionCoverageItem[];
  seasons: SeasonCoverageItem[];
  teams: TeamRecordItem[];
  venues: VenueStatsItem[];
}
const dnaCatalogCache = new Map<string, DnaFilterCatalogs>();

export function clearPlayerDnaClientCache(): void {
  dnaResponseCache.clear();
  dnaCatalogCache.clear();
}

export function buildDnaQueryParams(
  filters: PlayerDnaFilterState,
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
    canonical_format: filters.canonicalFormat,
    format_group: filters.formatGroup,
    gender: filters.gender,
    competition: filters.competition,
    competition_tier: filters.competitionTier,
    include_domestic: needsUniversal ? filters.includeDomestic : undefined,
    season: filters.season,
    venue_id: filters.venueId,
    opponent_team_id: filters.opponentTeamId,
    include_super_over: filters.includeSuperOver ? true : undefined,
    ...extra,
  };
}

async function cachedDnaGet<T>(
  cacheBucket: string,
  path: string,
  params: Record<string, string | number | boolean | undefined>,
  signal?: AbortSignal,
): Promise<ApiResponse<T>> {
  const sortedEntries = Object.entries(params)
    .filter(([, v]) => v !== undefined && v !== null && v !== '')
    .sort(([a], [b]) => a.localeCompare(b));
  const cacheKey = `${cacheBucket}:${path}:${JSON.stringify(sortedEntries)}`;

  const hit = dnaResponseCache.get(cacheKey);
  if (hit) {
    // Refresh insertion order for bounded LRU eviction
    dnaResponseCache.delete(cacheKey);
    dnaResponseCache.set(cacheKey, hit);
    return hit as ApiResponse<T>;
  }

  const res = await apiGet<T>(path, params, signal);
  dnaResponseCache.set(cacheKey, res as ApiResponse<unknown>);
  if (dnaResponseCache.size > DNA_CLIENT_CACHE_MAX) {
    const oldestKey = dnaResponseCache.keys().next().value;
    if (oldestKey !== undefined) {
      dnaResponseCache.delete(oldestKey);
    }
  }
  return res;
}

export function fetchPlayerOverview(
  playerId: string,
  filters: PlayerDnaFilterState,
  signal?: AbortSignal,
): Promise<ApiResponse<PlayerDNAProfile>> {
  return cachedDnaGet<PlayerDNAProfile>(
    'overview',
    `/players/${encodeURIComponent(playerId)}`,
    buildDnaQueryParams(filters),
    signal,
  );
}

export function fetchPlayerBattingDna(
  playerId: string,
  filters: PlayerDnaFilterState,
  signal?: AbortSignal,
): Promise<ApiResponse<BattingDNAProfile>> {
  return cachedDnaGet<BattingDNAProfile>(
    'batting',
    `/players/${encodeURIComponent(playerId)}/dna/batting`,
    buildDnaQueryParams(filters),
    signal,
  );
}

export function fetchPlayerBowlingDna(
  playerId: string,
  filters: PlayerDnaFilterState,
  signal?: AbortSignal,
): Promise<ApiResponse<BowlingDNAProfile>> {
  return cachedDnaGet<BowlingDNAProfile>(
    'bowling',
    `/players/${encodeURIComponent(playerId)}/dna/bowling`,
    buildDnaQueryParams(filters),
    signal,
  );
}

export function fetchPlayerPressureDna(
  playerId: string,
  filters: PlayerDnaFilterState,
  signal?: AbortSignal,
): Promise<ApiResponse<PressureDNAProfile>> {
  return cachedDnaGet<PressureDNAProfile>(
    'pressure',
    `/players/${encodeURIComponent(playerId)}/dna/pressure`,
    buildDnaQueryParams(filters),
    signal,
  );
}

export function fetchPlayerOppositionDna(
  playerId: string,
  filters: PlayerDnaFilterState,
  signal?: AbortSignal,
): Promise<ApiResponse<OppositionDNAProfile>> {
  return cachedDnaGet<OppositionDNAProfile>(
    'opposition',
    `/players/${encodeURIComponent(playerId)}/dna/opposition`,
    buildDnaQueryParams(filters),
    signal,
  );
}

export function fetchPlayerVenueDna(
  playerId: string,
  filters: PlayerDnaFilterState,
  signal?: AbortSignal,
): Promise<ApiResponse<VenueDNAProfile>> {
  return cachedDnaGet<VenueDNAProfile>(
    'venues',
    `/players/${encodeURIComponent(playerId)}/dna/venues`,
    buildDnaQueryParams(filters),
    signal,
  );
}

export function fetchPlayerEvolutionDna(
  playerId: string,
  filters: PlayerDnaFilterState,
  signal?: AbortSignal,
): Promise<ApiResponse<CareerEvolutionProfile>> {
  return cachedDnaGet<CareerEvolutionProfile>(
    'evolution',
    `/players/${encodeURIComponent(playerId)}/dna/evolution`,
    buildDnaQueryParams(filters),
    signal,
  );
}

export function fetchPlayerArchetypesDna(
  playerId: string,
  filters: PlayerDnaFilterState,
  signal?: AbortSignal,
): Promise<ApiResponse<PlayerArchetypesProfile>> {
  return cachedDnaGet<PlayerArchetypesProfile>(
    'archetypes',
    `/players/${encodeURIComponent(playerId)}/dna/archetypes`,
    buildDnaQueryParams(filters),
    signal,
  );
}

export function fetchPlayerSimilarityDna(
  playerId: string,
  role: 'batting' | 'bowling',
  limit: number,
  filters: PlayerDnaFilterState,
  signal?: AbortSignal,
): Promise<ApiResponse<PlayerSimilarityProfile>> {
  return cachedDnaGet<PlayerSimilarityProfile>(
    'similarity',
    `/players/${encodeURIComponent(playerId)}/dna/similarity`,
    buildDnaQueryParams(filters, { role, limit }),
    signal,
  );
}

export async function fetchDnaFilterCatalogs(
  params: {
    canonicalFormat?: CanonicalFormat;
    gender?: GenderParam;
    includeDomestic: boolean;
  },
  signal?: AbortSignal,
): Promise<DnaFilterCatalogs> {
  const key = `${params.canonicalFormat || ''}|${params.gender || ''}|${params.includeDomestic}`;
  const hit = dnaCatalogCache.get(key);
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

  const result: DnaFilterCatalogs = {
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
    dnaCatalogCache.set(key, result);
  }
  return result;
}
