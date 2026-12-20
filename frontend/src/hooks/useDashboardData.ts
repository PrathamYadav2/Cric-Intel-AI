import { useCallback, useEffect, useState } from 'react';
import { ApiClientError } from '../api/client';
import {
  explainTeam,
  explainVenue,
  fetchCoachingProgress,
  fetchCompetitions,
  fetchFormats,
  fetchGenders,
  fetchLatestMatches,
  fetchMatchDetail,
  fetchMatchScorecard,
  fetchModels,
  fetchPlayers,
  fetchSeasons,
  fetchStrategyPlans,
  fetchTeams,
  fetchVenuePhases,
  fetchVenues,
  runWhatIfSimulation,
} from '../api/dashboardApi';
import { useGlobalFilters } from '../context/FiltersContext';
import type {
  CanonicalFormat,
  CompetitionCoverageItem,
  CompetitionTier,
  DecisionExplanation,
  FormatCoverageItem,
  GenderCoverageItem,
  GenderParam,
  MatchDetail,
  MatchScorecard,
  MatchSummary,
  ModelRunItem,
  PlayerSummary,
  PracticeProgressSummary,
  SeasonCoverageItem,
  TacticalPlanOut,
  TeamRecordItem,
  VenuePhaseItem,
  VenueStatsItem,
  WhatIfSimulationResponse,
} from '../types/api';
import { oversStringToFloat } from '../utils/formatters';

function buildMidInningsCheckpoint(
  scorecard: MatchScorecard,
  detail: MatchDetail,
): {
  inningsNumber: number;
  currentScore: number;
  oversCompleted: number;
  wicketsLost: number;
  battingTeamId: string;
  bowlingTeamId: string;
  battingTeamName: string;
  bowlingTeamName: string;
  stateSummary: string;
} | null {
  const inn1 = scorecard.innings.find((inn) => !inn.is_super_over && inn.innings_number === 1);
  if (!inn1 || inn1.legal_balls <= 0) return null;

  const ballsPerOver = detail.balls_per_over || scorecard.balls_per_over || 6;
  const totalOversFloat = oversStringToFloat(inn1.overs, ballsPerOver);
  const maxOversLimit =
    detail.overs_limit ??
    (detail.canonical_format === 'ODI' || detail.canonical_format === 'List-A'
      ? 50
      : detail.canonical_format === 'Hundred'
        ? 20
        : detail.format_group === 'T20'
          ? 20
          : null);

  // Sample a realistic 60% checkpoint strictly inside the completed 1st innings
  const wholeOvers = Math.max(1, Math.floor(totalOversFloat * 0.6));
  const cappedOvers =
    maxOversLimit !== null ? Math.min(wholeOvers, Math.max(1, maxOversLimit - 2)) : wholeOvers;
  const ratio = totalOversFloat > 0 ? Math.min(0.9, cappedOvers / totalOversFloat) : 0.6;
  const approxRuns = Math.max(0, Math.round(inn1.total_runs * ratio));
  const approxWickets = Math.min(9, Math.max(0, Math.round(inn1.total_wickets * ratio)));

  return {
    inningsNumber: 1,
    currentScore: approxRuns,
    oversCompleted: cappedOvers,
    wicketsLost: approxWickets,
    battingTeamId: inn1.batting_team_id,
    bowlingTeamId: inn1.bowling_team_id,
    battingTeamName: inn1.batting_team_name,
    bowlingTeamName: inn1.bowling_team_name,
    stateSummary: `1st Inn checkpoint (${cappedOvers}.0 ov · ${approxRuns}/${approxWickets}, final ${inn1.total_runs}/${inn1.total_wickets})`,
  };
}

export function useDashboardData() {
  const { filters } = useGlobalFilters();

  const [discoveryLoading, setDiscoveryLoading] = useState(true);
  const [formats, setFormats] = useState<FormatCoverageItem[]>([]);
  const [genders, setGenders] = useState<GenderCoverageItem[]>([]);
  const [seasons, setSeasons] = useState<SeasonCoverageItem[]>([]);
  const [filterCompetitions, setFilterCompetitions] = useState<CompetitionCoverageItem[]>([]);
  const [totalCompetitionsCount, setTotalCompetitionsCount] = useState<number | null>(null);
  const [totalPlayersCount, setTotalPlayersCount] = useState<number | null>(null);
  const [models, setModels] = useState<ModelRunItem[]>([]);

  const [compPage, setCompPage] = useState(1);
  const [compLoading, setCompLoading] = useState(true);
  const [explorerComps, setExplorerComps] = useState<CompetitionCoverageItem[]>([]);
  const [explorerTotal, setExplorerTotal] = useState(0);

  const [cohortLoading, setCohortLoading] = useState(true);
  const [cohortError, setCohortError] = useState<string | null>(null);
  const [matches, setMatches] = useState<MatchSummary[]>([]);
  const [selectedMatchId, setSelectedMatchId] = useState<string | null>(null);
  const [teams, setTeams] = useState<TeamRecordItem[]>([]);
  const [venues, setVenues] = useState<VenueStatsItem[]>([]);
  const [players, setPlayers] = useState<PlayerSummary[]>([]);
  const [practiceProgress, setPracticeProgress] = useState<PracticeProgressSummary | null>(null);
  const [tacticalPlans, setTacticalPlans] = useState<TacticalPlanOut[]>([]);

  const [matchLoading, setMatchLoading] = useState(false);
  const [matchError, setMatchError] = useState<string | null>(null);
  const [matchDetail, setMatchDetail] = useState<MatchDetail | null>(null);
  const [matchScorecard, setMatchScorecard] = useState<MatchScorecard | null>(null);
  const [venuePhases, setVenuePhases] = useState<VenuePhaseItem[]>([]);
  const [simulation, setSimulation] = useState<WhatIfSimulationResponse | null>(null);
  const [simError, setSimError] = useState<string | null>(null);
  const [simUnsupportedReason, setSimUnsupportedReason] = useState<string | null>(null);
  const [simMeta, setSimMeta] = useState<{
    battingTeamName: string;
    bowlingTeamName: string;
    stateSummary: string | null;
    actualInn1Score: number | null;
  }>({
    battingTeamName: 'Batting Team',
    bowlingTeamName: 'Bowling Team',
    stateSummary: null,
    actualInn1Score: null,
  });

  const [teamInsight, setTeamInsight] = useState<DecisionExplanation | null>(null);
  const [venueInsight, setVenueInsight] = useState<DecisionExplanation | null>(null);
  const [reloadNonce, setReloadNonce] = useState(0);

  const retryAll = useCallback(() => {
    setReloadNonce((n) => n + 1);
  }, []);

  // Reset tournament page when core filters change
  useEffect(() => {
    setCompPage(1);
  }, [filters.canonicalFormat, filters.gender, filters.includeDomestic]);

  // 1. Discovery metadata & registered models
  useEffect(() => {
    const controller = new AbortController();
    setDiscoveryLoading(true);
    Promise.all([
      fetchFormats(filters.includeDomestic, filters.gender, controller.signal),
      fetchGenders(filters.includeDomestic, undefined, controller.signal),
      fetchSeasons(filters, controller.signal),
      fetchCompetitions(
        {
          canonicalFormat: filters.canonicalFormat,
          gender: filters.gender,
          includeDomestic: filters.includeDomestic,
          page: 1,
          pageSize: 60,
        },
        controller.signal,
      ),
      fetchCompetitions(
        {
          includeDomestic: filters.includeDomestic,
          page: 1,
          pageSize: 1,
        },
        controller.signal,
      ),
      fetchModels(controller.signal),
    ])
      .then(([fmtRes, genRes, seaRes, compRes, allCompRes, modRes]) => {
        setFormats(fmtRes.data);
        setGenders(genRes.data);
        setSeasons(seaRes.data);
        setFilterCompetitions(compRes.data);
        setTotalCompetitionsCount(allCompRes.meta.total);
        setModels(modRes.data);
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
      })
      .finally(() => {
        if (!controller.signal.aborted) setDiscoveryLoading(false);
      });

    return () => controller.abort();
  }, [filters, reloadNonce]);

  // 2. Paginated Tournament Explorer
  useEffect(() => {
    const controller = new AbortController();
    setCompLoading(true);
    fetchCompetitions(
      {
        canonicalFormat: filters.canonicalFormat,
        gender: filters.gender,
        includeDomestic: filters.includeDomestic,
        page: compPage,
        pageSize: 6,
      },
      controller.signal,
    )
      .then((res) => {
        setExplorerComps(res.data);
        setExplorerTotal(res.meta.total);
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
      })
      .finally(() => {
        if (!controller.signal.aborted) setCompLoading(false);
      });

    return () => controller.abort();
  }, [
    filters.canonicalFormat,
    filters.gender,
    filters.includeDomestic,
    compPage,
    reloadNonce,
  ]);

  // 3. Cohort overview: latest matches, teams, venues, players, practice & plans
  useEffect(() => {
    const controller = new AbortController();
    setCohortLoading(true);
    setCohortError(null);

    Promise.all([
      fetchLatestMatches(filters, 8, controller.signal),
      fetchTeams(filters, 6, controller.signal),
      fetchVenues(filters, 5, controller.signal),
      fetchPlayers(
        {
          scope: filters.scope,
          gender: filters.gender,
          pageSize: 6,
        },
        controller.signal,
      ),
      fetchCoachingProgress(controller.signal).catch(() => null),
      fetchStrategyPlans(3, controller.signal).catch(() => null),
    ])
      .then(([mRes, tRes, vRes, pRes, pracRes, planRes]) => {
        setMatches(mRes.data);
        setSelectedMatchId(mRes.data[0]?.match_id ?? null);
        setTeams(tRes.data);
        setVenues(vRes.data);
        setPlayers(pRes.data);
        setTotalPlayersCount(pRes.meta.total);
        setPracticeProgress(pracRes ? pracRes.data : null);
        setTacticalPlans(planRes ? planRes.data : []);
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setCohortError(err instanceof Error ? err.message : 'Failed to load cricket data');
      })
      .finally(() => {
        if (!controller.signal.aborted) setCohortLoading(false);
      });

    return () => controller.abort();
  }, [filters, reloadNonce]);

  // 4. Featured Match detail, scorecard, phase benchmarks, simulation & explainers
  useEffect(() => {
    if (!selectedMatchId) {
      setMatchDetail(null);
      setMatchScorecard(null);
      setVenuePhases([]);
      setSimulation(null);
      setTeamInsight(null);
      setVenueInsight(null);
      return;
    }

    const controller = new AbortController();
    setMatchLoading(true);
    setMatchError(null);
    setSimError(null);
    setSimUnsupportedReason(null);

    Promise.all([
      fetchMatchDetail(selectedMatchId, filters.scope, controller.signal),
      fetchMatchScorecard(selectedMatchId, filters.scope, controller.signal),
    ])
      .then(async ([detailRes, cardRes]) => {
        const detail = detailRes.data;
        const card = cardRes.data;
        setMatchDetail(detail);
        setMatchScorecard(card);

        const inn1 = card.innings.find((i) => !i.is_super_over && i.innings_number === 1);
        const checkpoint = buildMidInningsCheckpoint(card, detail);

        setSimMeta({
          battingTeamName: checkpoint?.battingTeamName ?? detail.teams[0]?.canonical_team_name ?? 'Team 1',
          bowlingTeamName: checkpoint?.bowlingTeamName ?? detail.teams[1]?.canonical_team_name ?? 'Team 2',
          stateSummary: checkpoint?.stateSummary ?? null,
          actualInn1Score: inn1 ? inn1.total_runs : null,
        });

        const phaseFilters = {
          ...filters,
          canonicalFormat: (detail.canonical_format as CanonicalFormat) || filters.canonicalFormat,
          gender: (detail.gender as GenderParam) || filters.gender,
          competition: undefined,
          season: undefined,
        };

        const winnerTeamId = detail.outcome.winner_team_id || detail.teams[0]?.team_id;

        const [phasesRes, teamExpRes, venueExpRes] = await Promise.all([
          fetchVenuePhases(detail.venue.venue_id, phaseFilters, controller.signal).catch(() => null),
          winnerTeamId
            ? explainTeam(winnerTeamId, phaseFilters, controller.signal).catch(() => null)
            : Promise.resolve(null),
          explainVenue(detail.venue.venue_id, phaseFilters, controller.signal).catch(() => null),
        ]);

        if (!controller.signal.aborted) {
          setVenuePhases(phasesRes ? phasesRes.data : []);
          setTeamInsight(teamExpRes ? teamExpRes.data : null);
          setVenueInsight(venueExpRes ? venueExpRes.data : null);
        }

        if (checkpoint && detail.canonical_format && detail.gender) {
          try {
            const simRes = await runWhatIfSimulation(
              {
                canonical_format: detail.canonical_format as CanonicalFormat,
                gender: detail.gender as GenderParam,
                innings_number: checkpoint.inningsNumber,
                current_score: checkpoint.currentScore,
                overs_completed: checkpoint.oversCompleted,
                wickets_lost: checkpoint.wicketsLost,
                batting_team_id: checkpoint.battingTeamId,
                bowling_team_id: checkpoint.bowlingTeamId,
                venue_id: detail.venue.venue_id,
                competition_tier: (detail.competition_tier as CompetitionTier) || 'major_franchise',
                toss_decision: (detail.toss.decision as 'bat' | 'field') || 'field',
                scenario: { scoring_approach: 'aggressive' },
              },
              controller.signal,
            );
            if (!controller.signal.aborted) {
              setSimulation(simRes.data);
            }
          } catch (simErr: unknown) {
            if ((simErr as { name?: string })?.name === 'AbortError') return;
            if (
              simErr instanceof ApiClientError &&
              (simErr.code === 'UNSUPPORTED_MODEL_COHORT' || simErr.code === 'MODEL_NOT_AVAILABLE')
            ) {
              setSimUnsupportedReason(simErr.message);
              setSimulation(null);
            } else {
              setSimError(simErr instanceof Error ? simErr.message : 'Simulation failed');
              setSimulation(null);
            }
          }
        } else {
          setSimulation(null);
        }
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setMatchError(err instanceof Error ? err.message : 'Failed to load match details');
      })
      .finally(() => {
        if (!controller.signal.aborted) setMatchLoading(false);
      });

    return () => controller.abort();
  }, [selectedMatchId, filters, reloadNonce]);

  const activeModelsCount = models.length
    ? models.filter((m) => m.is_active || m.status === 'active').length
    : null;

  return {
    discoveryLoading,
    formats,
    genders,
    seasons,
    filterCompetitions,
    totalCompetitionsCount,
    totalPlayersCount,
    activeModelsCount,
    explorerComps,
    explorerTotal,
    compPage,
    setCompPage,
    compLoading,
    cohortLoading,
    cohortError,
    matches,
    selectedMatchId,
    setSelectedMatchId,
    teams,
    venues,
    players,
    practiceProgress,
    tacticalPlans,
    matchLoading,
    matchError,
    matchDetail,
    matchScorecard,
    venuePhases,
    simulation,
    simError,
    simUnsupportedReason,
    simMeta,
    teamInsight,
    venueInsight,
    retryAll,
  };
}
