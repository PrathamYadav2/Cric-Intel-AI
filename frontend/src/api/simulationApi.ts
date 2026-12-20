import { ApiClientError, apiGet, apiPost } from './client';
import { fetchCompetitions, fetchPlayers } from './dashboardApi';
import {
  fetchMatchCentreMatches,
  fetchTeamsCatalog,
  fetchVenuesCatalog,
} from './matchCentreApi';
import type {
  ApiResponse,
  CanonicalFormat,
  ChaseGridRequest,
  ChaseGridResponse,
  CompareScenariosRequest,
  CompareScenariosResponse,
  CompetitionCoverageItem,
  FormatGroup,
  GenderParam,
  MatchSimulationPresetResponse,
  MatchSummary,
  ModelRunItem,
  PaginationMeta,
  PlayerSummary,
  TacticalImpactRequest,
  TacticalImpactResponse,
  TeamRecordItem,
  VenueStatsItem,
  WhatIfSimulationRequest,
  WhatIfSimulationResponse,
} from '../types/api';

export const MAX_COMPARE_SCENARIOS = 5;
export const MAX_CHASE_GRID_CELLS = 36;
export const SUPPORTED_FORMATS: CanonicalFormat[] = [
  'T20I',
  'T20',
  'Hundred',
  'ODI',
  'List-A',
  'Test',
  'First-Class',
];

export const FORMAT_GROUP_MAP: Record<CanonicalFormat, FormatGroup> = {
  T20I: 'T20',
  T20: 'T20',
  Hundred: 'T20',
  ODI: 'ODI_LA',
  'List-A': 'ODI_LA',
  Test: 'Test_FC',
  'First-Class': 'Test_FC',
};

const SIM_CACHE_MAX = 32;
const simCache = new Map<string, ApiResponse<unknown>>();

export function clearSimulationClientCache(): void {
  simCache.clear();
}

function getCached(key: string): ApiResponse<unknown> | undefined {
  const hit = simCache.get(key);
  if (hit) {
    simCache.delete(key);
    simCache.set(key, hit);
  }
  return hit;
}

function setCached(key: string, val: ApiResponse<unknown>): void {
  simCache.set(key, val);
  if (simCache.size > SIM_CACHE_MAX) {
    const oldest = simCache.keys().next().value;
    if (oldest !== undefined) simCache.delete(oldest);
  }
}

export function ballsPerOverFor(format: CanonicalFormat): number {
  return format === 'Hundred' ? 5 : 6;
}

export function standardMaxBallsFor(format: CanonicalFormat): number | null {
  if (format === 'Test' || format === 'First-Class') return null;
  if (format === 'ODI' || format === 'List-A') return 300;
  if (format === 'Hundred') return 100;
  return 120;
}

export function standardMaxOversFor(format: CanonicalFormat): number | null {
  if (format === 'Test' || format === 'First-Class') return null;
  if (format === 'ODI' || format === 'List-A') return 50;
  return 20;
}

export function oversToLegalBalls(oversVal: number, bpo: number): number {
  if (!Number.isFinite(oversVal) || oversVal < 0) {
    throw new ApiClientError(400, 'INVALID_OVERS', 'Overs must be a finite non-negative number.');
  }
  const whole = Math.floor(oversVal + 1e-9);
  const frac = Math.round((oversVal - whole) * 10);
  if (frac < 0 || frac >= bpo) {
    throw new ApiClientError(
      400,
      'INVALID_OVERS',
      `Invalid overs ${oversVal}: ball digit must be between 0 and ${bpo - 1} for ${bpo}-ball overs.`,
    );
  }
  return whole * bpo + frac;
}

export function legalBallsToOversNumber(legalBalls: number, bpo: number): number {
  const safe = Math.max(0, Math.round(legalBalls));
  const w = Math.floor(safe / bpo);
  const r = safe % bpo;
  return Number(`${w}.${r}`);
}

export function formatLegalBallsAsOvers(legalBalls: number, bpo: number): string {
  const safe = Math.max(0, Math.round(legalBalls));
  return `${Math.floor(safe / bpo)}.${safe % bpo}`;
}

export function checkCohortAvailability(
  canonicalFormat: CanonicalFormat,
  gender: GenderParam,
  models: ModelRunItem[],
): { supported: boolean; reason?: string; relevantModels: ModelRunItem[] } {
  const fg = FORMAT_GROUP_MAP[canonicalFormat];
  const cohortModels = models.filter(
    (m) => m.format_group === fg && m.gender === gender,
  );
  const activeModels = cohortModels.filter((m) => m.is_active && m.status === 'approved');
  if (activeModels.length > 0) {
    return { supported: true, relevantModels: activeModels };
  }
  const blocked = cohortModels.find((m) => m.status === 'insufficient_data');
  if (blocked || (fg === 'Test_FC' && gender === 'female')) {
    return {
      supported: false,
      reason:
        blocked?.limitations ||
        "Women's Test / First-Class predictive simulation is disabled due to insufficient historical match volume (24 matches; UNSUPPORTED_MODEL_COHORT).",
      relevantModels: cohortModels,
    };
  }
  if (models.length === 0) {
    // Allow until registry loads unless known blocked cohort
    return { supported: true, relevantModels: [] };
  }
  return {
    supported: false,
    reason: `No approved active predictive models are registered for ${canonicalFormat} (${gender}).`,
    relevantModels: cohortModels,
  };
}

export function validateSimulationRequestClient(req: WhatIfSimulationRequest): string | null {
  const bpo = ballsPerOverFor(req.canonical_format);
  const fg = FORMAT_GROUP_MAP[req.canonical_format];
  const stdMaxOvers = standardMaxOversFor(req.canonical_format);
  const stdMaxBalls = standardMaxBallsFor(req.canonical_format);

  if (fg !== 'Test_FC' && req.innings_number > 2) {
    return `Innings ${req.innings_number} is invalid for limited-overs ${req.canonical_format}; select 1 or 2.`;
  }
  if (fg !== 'Test_FC' && req.innings_number === 2 && (req.target_runs === undefined || req.target_runs === null || req.target_runs < 1)) {
    return 'Target runs (>= 1) is required for a 2nd-innings limited-overs chase.';
  }
  if (fg !== 'Test_FC' && req.innings_number === 1 && req.target_runs !== undefined && req.target_runs !== null) {
    return 'Target runs cannot be set during a 1st-innings simulation.';
  }
  if (req.wickets_lost < 0 || req.wickets_lost > 9) {
    return 'Wickets lost must be between 0 and 9 for a live innings state.';
  }
  if (req.current_score < 0 || req.current_score > 1500) {
    return 'Current score must be between 0 and 1500.';
  }

  let effectiveMaxBalls = stdMaxBalls;
  if (req.scheduled_overs !== undefined && req.scheduled_overs !== null) {
    if (fg === 'Test_FC') {
      return 'Shortened scheduled_overs applies only to limited-overs formats.';
    }
    try {
      const schedBalls = oversToLegalBalls(req.scheduled_overs, bpo);
      if (schedBalls < bpo || (stdMaxBalls !== null && schedBalls > stdMaxBalls)) {
        return `Scheduled overs must be between 1.0 and ${stdMaxOvers}.0 for ${req.canonical_format}.`;
      }
      effectiveMaxBalls = schedBalls;
    } catch (err) {
      return err instanceof Error ? err.message : 'Invalid scheduled overs.';
    }
  }

  let ballsCompleted: number;
  if (req.balls_completed_override !== undefined && req.balls_completed_override !== null) {
    ballsCompleted = Math.round(req.balls_completed_override);
    if (req.canonical_format === 'Hundred' && (ballsCompleted < 0 || ballsCompleted > 99)) {
      return 'Hundred direct balls override must be between 0 and 99.';
    }
    if (ballsCompleted < 0 || ballsCompleted > 1800) {
      return 'Direct balls override is out of range.';
    }
  } else {
    try {
      ballsCompleted = oversToLegalBalls(req.overs_completed, bpo);
    } catch (err) {
      return err instanceof Error ? err.message : 'Invalid overs completed.';
    }
  }

  if (effectiveMaxBalls !== null && ballsCompleted >= effectiveMaxBalls) {
    return `Balls completed (${ballsCompleted}) must be < scheduled max (${effectiveMaxBalls} legal balls).`;
  }
  return null;
}

export async function fetchRegisteredModels(
  params?: {
    formatGroup?: FormatGroup;
    gender?: GenderParam;
    activeOnly?: boolean;
  },
  signal?: AbortSignal,
): Promise<ApiResponse<ModelRunItem[]>> {
  const key = `models:${JSON.stringify(params ?? {})}`;
  const hit = getCached(key);
  if (hit) return hit as ApiResponse<ModelRunItem[]>;
  const res = await apiGet<ModelRunItem[]>(
    '/models',
    {
      format_group: params?.formatGroup,
      gender: params?.gender,
      active_only: params?.activeOnly,
    },
    signal,
  );
  setCached(key, res as ApiResponse<unknown>);
  return res;
}

export async function fetchModelDetail(
  modelId: string,
  signal?: AbortSignal,
): Promise<ApiResponse<ModelRunItem>> {
  const key = `model-detail:${modelId}`;
  const hit = getCached(key);
  if (hit) return hit as ApiResponse<ModelRunItem>;
  const res = await apiGet<ModelRunItem>(`/models/${encodeURIComponent(modelId)}`, undefined, signal);
  setCached(key, res as ApiResponse<unknown>);
  return res;
}

export async function runWhatIfSimulation(
  payload: WhatIfSimulationRequest,
  signal?: AbortSignal,
): Promise<ApiResponse<WhatIfSimulationResponse>> {
  const clientErr = validateSimulationRequestClient(payload);
  if (clientErr) {
    throw new ApiClientError(400, 'CLIENT_VALIDATION_ERROR', clientErr);
  }
  const key = `what-if:${JSON.stringify(payload)}`;
  const hit = getCached(key);
  if (hit) return hit as ApiResponse<WhatIfSimulationResponse>;
  const res = await apiPost<WhatIfSimulationResponse, WhatIfSimulationRequest>(
    '/simulations/what-if',
    payload,
    signal,
  );
  setCached(key, res as ApiResponse<unknown>);
  return res;
}

export async function compareWhatIfScenarios(
  payload: CompareScenariosRequest,
  signal?: AbortSignal,
): Promise<ApiResponse<CompareScenariosResponse>> {
  const baseErr = validateSimulationRequestClient(payload.baseline);
  if (baseErr) {
    throw new ApiClientError(400, 'CLIENT_VALIDATION_ERROR', baseErr);
  }
  if (payload.scenarios.length === 0) {
    throw new ApiClientError(400, 'EMPTY_SCENARIOS', 'Add at least 1 counterfactual scenario.');
  }
  if (payload.scenarios.length > MAX_COMPARE_SCENARIOS) {
    throw new ApiClientError(
      400,
      'SCENARIO_LIMIT_EXCEEDED',
      `At most ${MAX_COMPARE_SCENARIOS} counterfactual scenarios can be compared.`,
    );
  }
  const seen = new Set<string>();
  for (const s of payload.scenarios) {
    const clean = s.name.trim().toLowerCase();
    if (!clean) {
      throw new ApiClientError(400, 'INVALID_SCENARIO_NAME', 'Every scenario requires a non-empty name.');
    }
    if (seen.has(clean)) {
      throw new ApiClientError(
        400,
        'DUPLICATE_SCENARIO',
        `Duplicate scenario name "${s.name.trim()}". Use unique names for each counterfactual.`,
      );
    }
    seen.add(clean);
  }

  const key = `compare:${JSON.stringify(payload)}`;
  const hit = getCached(key);
  if (hit) return hit as ApiResponse<CompareScenariosResponse>;
  const res = await apiPost<CompareScenariosResponse, CompareScenariosRequest>(
    '/simulations/compare',
    payload,
    signal,
  );
  setCached(key, res as ApiResponse<unknown>);
  return res;
}

export async function fetchChaseSensitivityGrid(
  payload: ChaseGridRequest,
  signal?: AbortSignal,
): Promise<ApiResponse<ChaseGridResponse>> {
  const baseErr = validateSimulationRequestClient(payload.baseline);
  if (baseErr) {
    throw new ApiClientError(400, 'CLIENT_VALIDATION_ERROR', baseErr);
  }
  const fg = FORMAT_GROUP_MAP[payload.baseline.canonical_format];
  if (fg === 'Test_FC') {
    throw new ApiClientError(
      400,
      'CHASE_GRID_UNSUPPORTED_FORMAT',
      'Chase sensitivity grid supports limited-overs formats only (not Test or First-Class).',
    );
  }
  if (payload.baseline.innings_number !== 2) {
    throw new ApiClientError(
      400,
      'CHASE_GRID_REQUIRES_INNINGS_2',
      'Switch to Innings 2 with a Target Score to compute the chase sensitivity grid.',
    );
  }
  const tCount = payload.target_values ? new Set(payload.target_values).size : 5;
  const bCount = payload.remaining_balls_values ? new Set(payload.remaining_balls_values).size : 5;
  if (tCount * bCount > MAX_CHASE_GRID_CELLS) {
    throw new ApiClientError(
      400,
      'CHASE_GRID_LIMIT_EXCEEDED',
      `Grid size ${tCount} × ${bCount} = ${tCount * bCount} exceeds the ${MAX_CHASE_GRID_CELLS}-cell limit.`,
    );
  }

  const key = `chase-grid:${JSON.stringify(payload)}`;
  const hit = getCached(key);
  if (hit) return hit as ApiResponse<ChaseGridResponse>;
  const res = await apiPost<ChaseGridResponse, ChaseGridRequest>(
    '/simulations/chase-grid',
    payload,
    signal,
  );
  setCached(key, res as ApiResponse<unknown>);
  return res;
}

export async function evaluateTacticalImpact(
  payload: TacticalImpactRequest,
  signal?: AbortSignal,
): Promise<ApiResponse<TacticalImpactResponse>> {
  const baseErr = validateSimulationRequestClient(payload.baseline);
  if (baseErr) {
    throw new ApiClientError(400, 'CLIENT_VALIDATION_ERROR', baseErr);
  }
  const key = `tactical-impact:${JSON.stringify(payload)}`;
  const hit = getCached(key);
  if (hit) return hit as ApiResponse<TacticalImpactResponse>;
  const res = await apiPost<TacticalImpactResponse, TacticalImpactRequest>(
    '/simulations/tactical-impact',
    payload,
    signal,
  );
  setCached(key, res as ApiResponse<unknown>);
  return res;
}

export async function fetchMatchSimulationPreset(
  matchId: string,
  params?: { inningsNumber?: number; oversCheckpoint?: number },
  signal?: AbortSignal,
): Promise<ApiResponse<MatchSimulationPresetResponse>> {
  const cleanId = matchId.trim();
  if (!cleanId) {
    throw new ApiClientError(400, 'INVALID_MATCH_ID', 'Provide a valid match ID.');
  }
  const key = `preset:${cleanId}:${params?.inningsNumber ?? ''}:${params?.oversCheckpoint ?? ''}`;
  const hit = getCached(key);
  if (hit) return hit as ApiResponse<MatchSimulationPresetResponse>;
  const res = await apiGet<MatchSimulationPresetResponse>(
    `/simulations/presets/${encodeURIComponent(cleanId)}`,
    {
      innings_number: params?.inningsNumber,
      overs_checkpoint: params?.oversCheckpoint,
    },
    signal,
  );
  setCached(key, res as ApiResponse<unknown>);
  return res;
}

export interface SimulatorCatalogBundle {
  competitions: CompetitionCoverageItem[];
  teams: TeamRecordItem[];
  venues: VenueStatsItem[];
}

export async function fetchSimulatorCatalogs(
  canonicalFormat: CanonicalFormat,
  gender: GenderParam,
  signal?: AbortSignal,
): Promise<SimulatorCatalogBundle> {
  const key = `sim-catalogs:${canonicalFormat}:${gender}`;
  const hit = getCached(key);
  if (hit) return hit.data as SimulatorCatalogBundle;

  const includeDomestic = canonicalFormat === 'First-Class' || canonicalFormat === 'List-A' || canonicalFormat === 'T20';
  const [compsRes, teamsRes, venuesRes] = await Promise.all([
    fetchCompetitions({ canonicalFormat, gender, includeDomestic, pageSize: 50 }, signal),
    fetchTeamsCatalog({ scope: 'universal', canonicalFormat, gender, includeDomestic }, signal),
    fetchVenuesCatalog({ scope: 'universal', canonicalFormat, gender, includeDomestic }, signal),
  ]);

  const bundle: SimulatorCatalogBundle = {
    competitions: compsRes.data,
    teams: teamsRes.data,
    venues: venuesRes.data,
  };
  setCached(key, { data: bundle, meta: null, provenance: compsRes.provenance });
  return bundle;
}

export function formatMatchTeamsLabel(teams: MatchSummary['teams'] | undefined): string {
  if (!teams || teams.length === 0) return 'Unknown Matchup';
  return teams
    .map((t) =>
      typeof t === 'string'
        ? t
        : t.canonical_team_name || t.raw_team_name || t.team_id,
    )
    .join(' vs ');
}

export async function fetchHistoricalMatchesForPreset(
  params: {
    canonicalFormat: CanonicalFormat;
    gender: GenderParam;
    search?: string;
    pageSize?: number;
  },
  signal?: AbortSignal,
): Promise<ApiResponse<MatchSummary[], PaginationMeta>> {
  const includeDomestic =
    params.canonicalFormat === 'First-Class' ||
    params.canonicalFormat === 'List-A' ||
    params.canonicalFormat === 'T20';
  const res = await fetchMatchCentreMatches(
    {
      scope: 'universal',
      canonicalFormat: params.canonicalFormat,
      gender: params.gender,
      includeDomestic,
      sortOrder: 'newest',
      page: 1,
      pageSize: params.pageSize ?? 24,
    },
    signal,
  );
  const q = params.search?.trim().toLowerCase();
  if (!q) return res;
  return {
    ...res,
    data: res.data.filter(
      (m) =>
        m.match_id.toLowerCase().includes(q) ||
        formatMatchTeamsLabel(m.teams).toLowerCase().includes(q) ||
        (m.competition ?? '').toLowerCase().includes(q) ||
        (m.canonical_venue_name ?? '').toLowerCase().includes(q),
    ),
  };
}

export function searchSimulatorPlayers(
  q: string,
  gender?: GenderParam,
  signal?: AbortSignal,
): Promise<ApiResponse<PlayerSummary[], PaginationMeta>> {
  return fetchPlayers({ q, scope: 'universal', gender, page: 1, pageSize: 12 }, signal);
}
