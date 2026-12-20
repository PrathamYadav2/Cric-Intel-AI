import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity,
  BrainCircuit,
  CalendarRange,
  Flame,
  Gauge,
  MapPin,
  UserSquare2,
} from 'lucide-react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import {
  type PlayerDnaFilterState,
  fetchDnaFilterCatalogs,
  fetchPlayerArchetypesDna,
  fetchPlayerBattingDna,
  fetchPlayerBowlingDna,
  fetchPlayerEvolutionDna,
  fetchPlayerOppositionDna,
  fetchPlayerOverview,
  fetchPlayerPressureDna,
  fetchPlayerSimilarityDna,
  fetchPlayerVenueDna,
} from '../api/playerDnaApi';
import { ArchetypesSimilarityTab } from '../components/dna/ArchetypesSimilarityTab';
import { BattingDnaTab } from '../components/dna/BattingDnaTab';
import { BowlingDnaTab } from '../components/dna/BowlingDnaTab';
import { EvolutionTab } from '../components/dna/EvolutionTab';
import { OppositionVenueTab } from '../components/dna/OppositionVenueTab';
import { OverviewTab } from '../components/dna/OverviewTab';
import { PlayerDnaHeaderAndFilters } from '../components/dna/PlayerDnaHeaderAndFilters';
import { PlayerSearchPanel } from '../components/dna/PlayerSearchPanel';
import { PressureDnaTab } from '../components/dna/PressureDnaTab';
import type {
  BattingDNAProfile,
  BowlingDNAProfile,
  CanonicalFormat,
  CareerEvolutionProfile,
  CompetitionCoverageItem,
  GenderParam,
  OppositionDNAProfile,
  PlayerArchetypesProfile,
  PlayerDNAProfile,
  PlayerSimilarityProfile,
  PressureDNAProfile,
  SeasonCoverageItem,
  TeamRecordItem,
  VenueDNAProfile,
  VenueStatsItem,
} from '../types/api';

type DnaTabId =
  | 'overview'
  | 'batting'
  | 'bowling'
  | 'pressure'
  | 'opposition-venues'
  | 'evolution'
  | 'archetypes';

const DNA_TABS: Array<{
  id: DnaTabId;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}> = [
  { id: 'overview', label: 'Overview', icon: UserSquare2 },
  { id: 'batting', label: 'Batting DNA', icon: Flame },
  { id: 'bowling', label: 'Bowling DNA', icon: Activity },
  { id: 'pressure', label: 'Pressure Analysis', icon: Gauge },
  { id: 'opposition-venues', label: 'Opposition & Venues', icon: MapPin },
  { id: 'evolution', label: 'Career Evolution', icon: CalendarRange },
  { id: 'archetypes', label: 'Archetypes & Similar Players', icon: BrainCircuit },
];

const INITIAL_DNA_FILTERS: PlayerDnaFilterState = {
  scope: 'universal',
  canonicalFormat: undefined,
  formatGroup: undefined,
  gender: undefined,
  competition: undefined,
  competitionTier: undefined,
  includeDomestic: false,
  season: undefined,
  venueId: undefined,
  opponentTeamId: undefined,
  includeSuperOver: false,
};

interface AsyncSectionState<T> {
  data: T | null;
  loading: boolean;
  error: unknown;
}

function emptySection<T>(): AsyncSectionState<T> {
  return { data: null, loading: false, error: null };
}

export function PlayerIntelligencePage() {
  const navigate = useNavigate();
  const { playerId: routePlayerId } = useParams<{ playerId?: string }>();
  const [searchParams] = useSearchParams();
  const activePlayerId = useMemo(
    () => (routePlayerId || searchParams.get('player') || '').trim() || null,
    [routePlayerId, searchParams],
  );

  const [activeTab, setActiveTab] = useState<DnaTabId>('overview');
  const [cohortFilterState, setCohortFilterState] = useState<{
    playerId: string | null;
    filters: PlayerDnaFilterState;
  }>({
    playerId: activePlayerId,
    filters: INITIAL_DNA_FILTERS,
  });
  const filters =
    cohortFilterState.playerId === activePlayerId
      ? cohortFilterState.filters
      : INITIAL_DNA_FILTERS;

  const setFilters = useCallback(
    (updater: React.SetStateAction<PlayerDnaFilterState>) => {
      setCohortFilterState((prev) => {
        const baseFilters =
          prev.playerId === activePlayerId ? prev.filters : INITIAL_DNA_FILTERS;
        const nextFilters =
          typeof updater === 'function' ? updater(baseFilters) : updater;
        return { playerId: activePlayerId, filters: nextFilters };
      });
    },
    [activePlayerId],
  );
  const [similarityRole, setSimilarityRole] = useState<'batting' | 'bowling'>('batting');
  const [retryNonce, setRetryNonce] = useState(0);

  // Reference catalogs for cohort dropdowns
  const [competitions, setCompetitions] = useState<CompetitionCoverageItem[]>([]);
  const [seasons, setSeasons] = useState<SeasonCoverageItem[]>([]);
  const [teams, setTeams] = useState<TeamRecordItem[]>([]);
  const [venues, setVenues] = useState<VenueStatsItem[]>([]);

  // Per-tab independent state
  const [overviewState, setOverviewState] = useState<AsyncSectionState<PlayerDNAProfile>>(
    emptySection,
  );
  const [battingState, setBattingState] = useState<AsyncSectionState<BattingDNAProfile>>(
    emptySection,
  );
  const [bowlingState, setBowlingState] = useState<AsyncSectionState<BowlingDNAProfile>>(
    emptySection,
  );
  const [pressureState, setPressureState] = useState<AsyncSectionState<PressureDNAProfile>>(
    emptySection,
  );
  const [oppositionState, setOppositionState] = useState<AsyncSectionState<OppositionDNAProfile>>(
    emptySection,
  );
  const [venueState, setVenueState] = useState<AsyncSectionState<VenueDNAProfile>>(emptySection);
  const [evolutionState, setEvolutionState] = useState<AsyncSectionState<CareerEvolutionProfile>>(
    emptySection,
  );
  const [archetypesState, setArchetypesState] = useState<AsyncSectionState<PlayerArchetypesProfile>>(
    emptySection,
  );
  const [similarityState, setSimilarityState] = useState<AsyncSectionState<PlayerSimilarityProfile>>(
    emptySection,
  );

  // Clear section state immediately on player or filter changes so stale numbers never linger
  useEffect(() => {
    setOverviewState(emptySection());
    setBattingState(emptySection());
    setBowlingState(emptySection());
    setPressureState(emptySection());
    setOppositionState(emptySection());
    setVenueState(emptySection());
    setEvolutionState(emptySection());
    setArchetypesState(emptySection());
    setSimilarityState(emptySection());
  }, [activePlayerId, filters]);

  // Load filter catalogs once Overview completes (cached per cohort so cold Overview runs uncontended)
  useEffect(() => {
    if (!activePlayerId || overviewState.loading) return;
    if (!overviewState.data && !overviewState.error) return;
    const controller = new AbortController();

    fetchDnaFilterCatalogs(
      {
        canonicalFormat: filters.canonicalFormat,
        gender: filters.gender,
        includeDomestic: filters.includeDomestic,
      },
      controller.signal,
    ).then((catalogs) => {
      if (controller.signal.aborted) return;
      setCompetitions(catalogs.competitions);
      setSeasons(catalogs.seasons);
      setTeams(catalogs.teams);
      setVenues(catalogs.venues);
    });

    return () => controller.abort();
  }, [
    activePlayerId,
    overviewState.loading,
    overviewState.data,
    overviewState.error,
    filters.canonicalFormat,
    filters.gender,
    filters.includeDomestic,
  ]);

  // Always load Overview for hero metadata & Overview tab when a player is selected
  useEffect(() => {
    if (!activePlayerId) return;
    const controller = new AbortController();
    setOverviewState((prev) => ({ ...prev, loading: true, error: null }));

    fetchPlayerOverview(activePlayerId, filters, controller.signal)
      .then((res) => {
        if (controller.signal.aborted) return;
        setOverviewState({ data: res.data, loading: false, error: null });
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setOverviewState({ data: null, loading: false, error: err });
      });

    return () => controller.abort();
  }, [activePlayerId, filters, retryNonce]);

  // Lazy-load Batting DNA ONLY when activeTab === 'batting'
  useEffect(() => {
    if (!activePlayerId || activeTab !== 'batting') return;
    const controller = new AbortController();
    setBattingState((prev) => ({ ...prev, loading: true, error: null }));

    fetchPlayerBattingDna(activePlayerId, filters, controller.signal)
      .then((res) => {
        if (controller.signal.aborted) return;
        setBattingState({ data: res.data, loading: false, error: null });
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setBattingState({ data: null, loading: false, error: err });
      });

    return () => controller.abort();
  }, [activePlayerId, activeTab, filters, retryNonce]);

  // Lazy-load Bowling DNA ONLY when activeTab === 'bowling'
  useEffect(() => {
    if (!activePlayerId || activeTab !== 'bowling') return;
    const controller = new AbortController();
    setBowlingState((prev) => ({ ...prev, loading: true, error: null }));

    fetchPlayerBowlingDna(activePlayerId, filters, controller.signal)
      .then((res) => {
        if (controller.signal.aborted) return;
        setBowlingState({ data: res.data, loading: false, error: null });
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setBowlingState({ data: null, loading: false, error: err });
      });

    return () => controller.abort();
  }, [activePlayerId, activeTab, filters, retryNonce]);

  // Lazy-load Pressure DNA ONLY when activeTab === 'pressure'
  useEffect(() => {
    if (!activePlayerId || activeTab !== 'pressure') return;
    const controller = new AbortController();
    setPressureState((prev) => ({ ...prev, loading: true, error: null }));

    fetchPlayerPressureDna(activePlayerId, filters, controller.signal)
      .then((res) => {
        if (controller.signal.aborted) return;
        setPressureState({ data: res.data, loading: false, error: null });
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setPressureState({ data: null, loading: false, error: err });
      });

    return () => controller.abort();
  }, [activePlayerId, activeTab, filters, retryNonce]);

  // Lazy-load Opposition & Venue DNA independently ONLY when activeTab === 'opposition-venues'
  useEffect(() => {
    if (!activePlayerId || activeTab !== 'opposition-venues') return;
    const controller = new AbortController();
    setOppositionState((prev) => ({ ...prev, loading: true, error: null }));
    setVenueState((prev) => ({ ...prev, loading: true, error: null }));

    fetchPlayerOppositionDna(activePlayerId, filters, controller.signal)
      .then((res) => {
        if (controller.signal.aborted) return;
        setOppositionState({ data: res.data, loading: false, error: null });
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setOppositionState({ data: null, loading: false, error: err });
      });

    fetchPlayerVenueDna(activePlayerId, filters, controller.signal)
      .then((res) => {
        if (controller.signal.aborted) return;
        setVenueState({ data: res.data, loading: false, error: null });
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setVenueState({ data: null, loading: false, error: err });
      });

    return () => controller.abort();
  }, [activePlayerId, activeTab, filters, retryNonce]);

  // Lazy-load Career Evolution ONLY when activeTab === 'evolution'
  useEffect(() => {
    if (!activePlayerId || activeTab !== 'evolution') return;
    const controller = new AbortController();
    setEvolutionState((prev) => ({ ...prev, loading: true, error: null }));

    fetchPlayerEvolutionDna(activePlayerId, filters, controller.signal)
      .then((res) => {
        if (controller.signal.aborted) return;
        setEvolutionState({ data: res.data, loading: false, error: null });
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setEvolutionState({ data: null, loading: false, error: err });
      });

    return () => controller.abort();
  }, [activePlayerId, activeTab, filters, retryNonce]);

  // Lazy-load Archetypes & Similarity independently ONLY when activeTab === 'archetypes'
  useEffect(() => {
    if (!activePlayerId || activeTab !== 'archetypes') return;
    const controller = new AbortController();
    setArchetypesState((prev) => ({ ...prev, loading: true, error: null }));

    fetchPlayerArchetypesDna(activePlayerId, filters, controller.signal)
      .then((res) => {
        if (controller.signal.aborted) return;
        setArchetypesState({ data: res.data, loading: false, error: null });
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setArchetypesState({ data: null, loading: false, error: err });
      });

    return () => controller.abort();
  }, [activePlayerId, activeTab, filters, retryNonce]);

  useEffect(() => {
    if (!activePlayerId || activeTab !== 'archetypes') return;
    const controller = new AbortController();
    setSimilarityState((prev) => ({ ...prev, loading: true, error: null }));

    fetchPlayerSimilarityDna(activePlayerId, similarityRole, 8, filters, controller.signal)
      .then((res) => {
        if (controller.signal.aborted) return;
        setSimilarityState({ data: res.data, loading: false, error: null });
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setSimilarityState({ data: null, loading: false, error: err });
      });

    return () => controller.abort();
  }, [activePlayerId, activeTab, filters, similarityRole, retryNonce]);

  const availableFormats = useMemo(
    () => overviewState.data?.format_breakdown?.map((f) => f.canonical_format) ?? [],
    [overviewState.data],
  );

  const handleSelectFormat = useCallback((fmt: CanonicalFormat) => {
    setFilters((prev) => ({
      ...prev,
      scope: 'universal',
      canonicalFormat: fmt,
      formatGroup: undefined,
    }));
  }, []);

  const handleSelectGender = useCallback((gender: GenderParam) => {
    setFilters((prev) => ({
      ...prev,
      scope: gender === 'female' ? 'universal' : prev.scope,
      gender,
    }));
  }, []);

  const handleOpenPlayer = useCallback(
    (pid: string, preserveCohort = false) => {
      setActiveTab('overview');
      setCohortFilterState((prev) => ({
        playerId: pid,
        filters: preserveCohort && prev.playerId === activePlayerId ? prev.filters : INITIAL_DNA_FILTERS,
      }));
      navigate(`/player-intelligence?player=${encodeURIComponent(pid)}`);
    },
    [activePlayerId, navigate],
  );

  const handleClearPlayer = useCallback(() => {
    setActiveTab('overview');
    setCohortFilterState({ playerId: null, filters: INITIAL_DNA_FILTERS });
    navigate('/player-intelligence');
  }, [navigate]);

  const handleResetFilters = useCallback(() => {
    setCohortFilterState({ playerId: activePlayerId, filters: INITIAL_DNA_FILTERS });
  }, [activePlayerId]);

  const triggerRetry = useCallback(() => {
    setRetryNonce((n) => n + 1);
  }, []);

  if (!activePlayerId) {
    return (
      <PlayerSearchPanel
        selectedPlayerId={null}
        onSelectPlayer={(player) => handleOpenPlayer(player.player_id)}
      />
    );
  }

  return (
    <div className="space-y-5">
      <PlayerDnaHeaderAndFilters
        overview={overviewState.data}
        playerId={activePlayerId}
        filters={filters}
        competitions={competitions}
        seasons={seasons}
        venues={venues}
        teams={teams}
        availableFormats={availableFormats}
        onChangeFilters={setFilters}
        onResetFilters={handleResetFilters}
        onClearPlayer={handleClearPlayer}
      />

      {/* Accessible 7-section tab rail */}
      <nav
        aria-label="Cricket DNA Sections"
        role="tablist"
        className="flex flex-wrap items-center gap-1.5 pb-1 border-b border-sky-400/15"
      >
        {DNA_TABS.map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setActiveTab(tab.id)}
              className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-t-xl px-3 py-2 text-xs font-semibold border-b-2 transition ${
                active
                  ? 'border-sky-400 bg-sky-500/10 text-white'
                  : 'border-transparent text-slate-400 hover:text-slate-100 hover:bg-navy-900/50'
              }`}
            >
              <Icon className={`h-3.5 w-3.5 ${active ? 'text-sky-400' : 'text-slate-500'}`} />
              {tab.label}
            </button>
          );
        })}
      </nav>

      {/* Active tab panel */}
      <div role="tabpanel">
        {activeTab === 'overview' && (
          <OverviewTab
            overview={overviewState.data}
            loading={overviewState.loading}
            error={overviewState.error}
            onRetry={triggerRetry}
            onSelectFormat={handleSelectFormat}
            onSelectGender={handleSelectGender}
          />
        )}

        {activeTab === 'batting' && (
          <BattingDnaTab
            data={battingState.data}
            loading={battingState.loading}
            error={battingState.error}
            onRetry={triggerRetry}
            onSelectFormat={handleSelectFormat}
            onSelectGender={handleSelectGender}
          />
        )}

        {activeTab === 'bowling' && (
          <BowlingDnaTab
            data={bowlingState.data}
            loading={bowlingState.loading}
            error={bowlingState.error}
            onRetry={triggerRetry}
            onSelectFormat={handleSelectFormat}
            onSelectGender={handleSelectGender}
          />
        )}

        {activeTab === 'pressure' && (
          <PressureDnaTab
            data={pressureState.data}
            loading={pressureState.loading}
            error={pressureState.error}
            onRetry={triggerRetry}
            onSelectFormat={handleSelectFormat}
            onSelectGender={handleSelectGender}
          />
        )}

        {activeTab === 'opposition-venues' && (
          <OppositionVenueTab
            oppositionData={oppositionState.data}
            oppositionLoading={oppositionState.loading}
            oppositionError={oppositionState.error}
            onRetryOpposition={triggerRetry}
            venueData={venueState.data}
            venueLoading={venueState.loading}
            venueError={venueState.error}
            onRetryVenue={triggerRetry}
            onSelectFormat={handleSelectFormat}
            onSelectGender={handleSelectGender}
            onFilterByOpponent={(oppId) =>
              setFilters((prev) => ({ ...prev, opponentTeamId: oppId }))
            }
            onFilterByVenue={(vid) => setFilters((prev) => ({ ...prev, venueId: vid }))}
          />
        )}

        {activeTab === 'evolution' && (
          <EvolutionTab
            data={evolutionState.data}
            loading={evolutionState.loading}
            error={evolutionState.error}
            onRetry={triggerRetry}
            onSelectFormat={handleSelectFormat}
            onSelectGender={handleSelectGender}
          />
        )}

        {activeTab === 'archetypes' && (
          <ArchetypesSimilarityTab
            archetypesData={archetypesState.data}
            archetypesLoading={archetypesState.loading}
            archetypesError={archetypesState.error}
            onRetryArchetypes={triggerRetry}
            similarityData={similarityState.data}
            similarityLoading={similarityState.loading}
            similarityError={similarityState.error}
            similarityRole={similarityRole}
            onChangeSimilarityRole={setSimilarityRole}
            onRetrySimilarity={triggerRetry}
            onSelectFormat={handleSelectFormat}
            onSelectGender={handleSelectGender}
            onInspectPlayer={(peerId) => handleOpenPlayer(peerId, true)}
          />
        )}
      </div>
    </div>
  );
}
