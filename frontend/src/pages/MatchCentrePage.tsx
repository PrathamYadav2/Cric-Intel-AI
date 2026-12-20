import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Archive,
  CalendarClock,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Radio,
  Trophy,
} from 'lucide-react';
import { Navigate, useSearchParams } from 'react-router-dom';
import {
  fetchCompetitions,
  fetchFormats,
  fetchSeasons,
} from '../api/dashboardApi';
import {
  fetchLiveMatches,
  fetchLiveStatus,
  type LiveFeedStatusParam,
} from '../api/liveApi';
import {
  fetchMatchCentreMatches,
  fetchTeamsCatalog,
  fetchVenuesCatalog,
} from '../api/matchCentreApi';
import { CardSkeleton, EmptyStateCard, ErrorStateCard } from '../components/common/StateCards';
import {
  type LiveFilterState,
  LiveFiltersBar,
} from '../components/matchCentre/LiveFiltersBar';
import { LiveMatchListCard } from '../components/matchCentre/LiveMatchListCard';
import {
  type MatchCentreFilterState,
  MatchFiltersPanel,
} from '../components/matchCentre/MatchFiltersPanel';
import { MatchListCard } from '../components/matchCentre/MatchListCard';
import { useGlobalFilters } from '../context/FiltersContext';
import { DEFAULT_LIVE_POLL_INTERVAL_MS, useLivePolling } from '../hooks/useLivePolling';
import type {
  CompetitionCoverageItem,
  FormatCoverageItem,
  LiveFreshnessInfo,
  LiveMatchSummary,
  LiveStatusData,
  MatchCentreTab,
  MatchSummary,
  SeasonCoverageItem,
  TeamRecordItem,
  VenueStatsItem,
} from '../types/api';
import { formatCompactNumber, formatUtcTimestamp } from '../utils/formatters';

const PAGE_SIZE = 12;

interface CachedTabData {
  items: LiveMatchSummary[];
  freshness: LiveFreshnessInfo;
  fetchedAtMs: number;
}

const VALID_TABS: readonly MatchCentreTab[] = ['live', 'recent', 'upcoming', 'historical'];

function parseTabParam(raw: string | null): MatchCentreTab {
  if (raw && (VALID_TABS as readonly string[]).includes(raw)) {
    return raw as MatchCentreTab;
  }
  return 'live';
}

export function MatchCentrePage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const legacyMatchId = searchParams.get('match');
  const activeTab = parseTabParam(searchParams.get('tab'));
  const { filters: globalFilters } = useGlobalFilters();

  // Live / Recent / Upcoming tab state & tab-level memory cache (avoids repeat fetches on tab switch)
  const [liveStatus, setLiveStatus] = useState<LiveStatusData | null>(null);
  const tabCacheRef = useRef<Partial<Record<LiveFeedStatusParam, CachedTabData>>>({});
  const [liveItems, setLiveItems] = useState<LiveMatchSummary[]>([]);
  const [liveFreshness, setLiveFreshness] = useState<LiveFreshnessInfo | null>(null);
  const [liveLoading, setLiveLoading] = useState<boolean>(activeTab !== 'historical');
  const [liveError, setLiveError] = useState<string | null>(null);
  const [livePage, setLivePage] = useState(1);
  const [liveFilters, setLiveFilters] = useState<LiveFilterState>({
    searchText: '',
  });

  // Historical Cricsheet Archive state
  const [mcFilters, setMcFilters] = useState<MatchCentreFilterState>(() => ({
    canonicalFormat: globalFilters.canonicalFormat,
    gender: globalFilters.gender,
    competition: globalFilters.competition,
    season: globalFilters.season,
    includeDomestic: globalFilters.includeDomestic,
    sortOrder: 'newest',
    searchText: '',
  }));
  const [histPage, setHistPage] = useState(1);
  const [histMatches, setHistMatches] = useState<MatchSummary[]>([]);
  const [histTotalMatches, setHistTotalMatches] = useState(0);
  const [histLoading, setHistLoading] = useState(activeTab === 'historical');
  const [histError, setHistError] = useState<string | null>(null);
  const [histReloadNonce, setHistReloadNonce] = useState(0);

  const [formats, setFormats] = useState<FormatCoverageItem[]>([]);
  const [competitions, setCompetitions] = useState<CompetitionCoverageItem[]>([]);
  const [seasons, setSeasons] = useState<SeasonCoverageItem[]>([]);
  const [teams, setTeams] = useState<TeamRecordItem[]>([]);
  const [venues, setVenues] = useState<VenueStatsItem[]>([]);

  const loadLiveTab = useCallback(
    async (
      tab: LiveFeedStatusParam,
      { forceNetwork = false, silent = false }: { forceNetwork?: boolean; silent?: boolean } = {},
      signal?: AbortSignal,
    ) => {
      const existing = tabCacheRef.current[tab];
      const ageMs = existing ? Date.now() - existing.fetchedAtMs : Number.POSITIVE_INFINITY;
      if (!forceNetwork && existing && ageMs < DEFAULT_LIVE_POLL_INTERVAL_MS) {
        setLiveItems(existing.items);
        setLiveFreshness(existing.freshness);
        setLiveError(null);
        setLiveLoading(false);
        return;
      }

      if (!silent) {
        setLiveLoading(true);
      }
      setLiveError(null);

      try {
        const res = await fetchLiveMatches(
          {
            status: tab,
            forceRefresh: forceNetwork,
            page: 1,
            pageSize: 100,
          },
          signal,
        );
        const freshness = res.meta.freshness;
        tabCacheRef.current[tab] = {
          items: res.data,
          freshness,
          fetchedAtMs: Date.now(),
        };
        setLiveItems(res.data);
        setLiveFreshness(freshness);
      } catch (err: unknown) {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setLiveError(err instanceof Error ? err.message : 'Unable to fetch live cricket feed.');
      } finally {
        if (!signal?.aborted) {
          setLiveLoading(false);
        }
      }
    },
    [],
  );

  // Load provider status once when visiting live/recent/upcoming tabs
  useEffect(() => {
    if (activeTab === 'historical' || liveStatus !== null) return undefined;
    const controller = new AbortController();
    fetchLiveStatus(controller.signal)
      .then((res) => setLiveStatus(res.data))
      .catch(() => {
        // Non-fatal: tab fetch still reports actual provider status/error cleanly
      });
    return () => controller.abort();
  }, [activeTab, liveStatus]);

  // Fetch active live/recent/upcoming tab dataset (uses client tab cache to avoid redundant fetches)
  useEffect(() => {
    if (activeTab === 'historical') return undefined;
    const controller = new AbortController();
    setLivePage(1);
    void loadLiveTab(activeTab, { forceNetwork: false }, controller.signal);
    return () => controller.abort();
  }, [activeTab, loadLiveTab]);

  // Visibility-aware 300s polling ONLY on LIVE tab
  const { isPollingActive } = useLivePolling(
    () => {
      if (activeTab === 'live') {
        void loadLiveTab('live', { forceNetwork: false, silent: true });
      }
    },
    {
      enabled: activeTab === 'live',
      intervalMs: DEFAULT_LIVE_POLL_INTERVAL_MS,
    },
  );

  // Historical catalog discovery: load ONLY when HISTORICAL tab is active
  useEffect(() => {
    if (activeTab !== 'historical') return undefined;
    const controller = new AbortController();
    Promise.all([
      fetchFormats(mcFilters.includeDomestic, mcFilters.gender, controller.signal),
      fetchCompetitions(
        {
          canonicalFormat: mcFilters.canonicalFormat,
          gender: mcFilters.gender,
          includeDomestic: mcFilters.includeDomestic,
          page: 1,
          pageSize: 200,
        },
        controller.signal,
      ),
      fetchSeasons(
        {
          scope: 'universal',
          canonicalFormat: mcFilters.canonicalFormat,
          gender: mcFilters.gender,
          competition: mcFilters.competition,
          includeDomestic: mcFilters.includeDomestic,
        },
        controller.signal,
      ),
      fetchTeamsCatalog(
        {
          scope: 'universal',
          canonicalFormat: mcFilters.canonicalFormat,
          gender: mcFilters.gender,
          includeDomestic: mcFilters.includeDomestic,
        },
        controller.signal,
      ),
      fetchVenuesCatalog(
        {
          scope: 'universal',
          canonicalFormat: mcFilters.canonicalFormat,
          gender: mcFilters.gender,
          includeDomestic: mcFilters.includeDomestic,
        },
        controller.signal,
      ),
    ])
      .then(([fRes, cRes, sRes, tRes, vRes]) => {
        setFormats(fRes.data);
        setCompetitions(cRes.data);
        setSeasons(sRes.data);
        setTeams(tRes.data);
        setVenues(vRes.data);
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
      });

    return () => controller.abort();
  }, [
    activeTab,
    mcFilters.canonicalFormat,
    mcFilters.gender,
    mcFilters.competition,
    mcFilters.includeDomestic,
  ]);

  // Fetch Historical paginated matches ONLY when HISTORICAL tab is active
  useEffect(() => {
    if (activeTab !== 'historical') return undefined;
    const controller = new AbortController();
    setHistLoading(true);
    setHistError(null);

    fetchMatchCentreMatches(
      {
        scope: 'universal',
        canonicalFormat: mcFilters.canonicalFormat,
        gender: mcFilters.gender,
        competition: mcFilters.competition,
        competitionTier: mcFilters.competitionTier,
        includeDomestic: mcFilters.includeDomestic,
        season: mcFilters.season,
        teamId: mcFilters.teamId,
        venueId: mcFilters.venueId,
        outcomeMethod: mcFilters.outcomeMethod,
        dateFrom: mcFilters.dateFrom,
        dateTo: mcFilters.dateTo,
        sortOrder: mcFilters.sortOrder,
        page: histPage,
        pageSize: PAGE_SIZE,
      },
      controller.signal,
    )
      .then((res) => {
        setHistMatches(res.data);
        setHistTotalMatches(res.meta.total);
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setHistError(err instanceof Error ? err.message : 'Unable to fetch matches');
      })
      .finally(() => {
        if (!controller.signal.aborted) setHistLoading(false);
      });

    return () => controller.abort();
  }, [activeTab, mcFilters, histPage, histReloadNonce]);

  const filteredLiveMatches = useMemo(() => {
    const needle = liveFilters.searchText.trim().toLowerCase();
    return liveItems.filter((m) => {
      if (liveFilters.canonicalFormat && m.canonical_format !== liveFilters.canonicalFormat) {
        return false;
      }
      if (liveFilters.gender && m.gender !== liveFilters.gender) {
        return false;
      }
      if (liveFilters.competitionTier && m.competition_tier !== liveFilters.competitionTier) {
        return false;
      }
      if (liveFilters.competition && m.competition !== liveFilters.competition) {
        return false;
      }
      if (liveFilters.venue && m.venue_name !== liveFilters.venue) {
        return false;
      }
      if (liveFilters.season && m.season !== liveFilters.season) {
        return false;
      }
      if (liveFilters.date && m.match_date !== liveFilters.date) {
        return false;
      }
      if (needle) {
        const haystack = [
          m.competition,
          m.venue_name,
          m.city,
          m.status_detail,
          m.team1.canonical_team_name,
          m.team1.raw_team_name,
          m.team1.short_name,
          m.team2.canonical_team_name,
          m.team2.raw_team_name,
          m.team2.short_name,
        ]
          .filter(Boolean)
          .join(' ')
          .toLowerCase();
        if (!haystack.includes(needle)) return false;
      }
      return true;
    });
  }, [liveItems, liveFilters]);

  const displayedHistMatches = useMemo(() => {
    const needle = mcFilters.searchText.trim().toLowerCase();
    if (!needle || mcFilters.teamId || mcFilters.venueId || mcFilters.competition) {
      return histMatches;
    }
    return histMatches.filter(
      (m) =>
        m.teams.some((t) => t.canonical_team_name.toLowerCase().includes(needle)) ||
        (m.competition ?? '').toLowerCase().includes(needle) ||
        m.canonical_venue_name.toLowerCase().includes(needle),
    );
  }, [histMatches, mcFilters.searchText, mcFilters.teamId, mcFilters.venueId, mcFilters.competition]);

  // Redirect legacy `/match-centre?match=<id>` links cleanly to dedicated Match Detail page
  if (legacyMatchId) {
    return <Navigate to={`/match-centre/${encodeURIComponent(legacyMatchId)}`} replace />;
  }

  const switchTab = (nextTab: MatchCentreTab) => {
    const next = new URLSearchParams(searchParams);
    next.set('tab', nextTab);
    setSearchParams(next, { replace: true });
  };

  const updateLiveFilters = (patch: Partial<LiveFilterState>) => {
    setLivePage(1);
    setLiveFilters((prev) => ({ ...prev, ...patch }));
  };

  const resetLiveFilters = () => {
    setLivePage(1);
    setLiveFilters({ searchText: '' });
  };

  const updateHistFilters = (patch: Partial<MatchCentreFilterState>) => {
    setHistPage(1);
    setMcFilters((prev) => ({ ...prev, ...patch }));
  };

  const resetHistFilters = () => {
    setHistPage(1);
    setMcFilters({
      canonicalFormat: undefined,
      gender: undefined,
      competitionTier: undefined,
      includeDomestic: true,
      competition: undefined,
      season: undefined,
      teamId: undefined,
      venueId: undefined,
      outcomeMethod: undefined,
      dateFrom: undefined,
      dateTo: undefined,
      sortOrder: 'newest',
      searchText: '',
    });
  };

  const isMockMode = Boolean(
    liveFreshness?.is_mock || liveStatus?.is_mock || liveItems.some((m) => m.is_mock),
  );
  const liveTotalPages = Math.max(1, Math.ceil(filteredLiveMatches.length / PAGE_SIZE));
  const pagedLiveMatches = filteredLiveMatches.slice(
    (livePage - 1) * PAGE_SIZE,
    livePage * PAGE_SIZE,
  );
  const histTotalPages = Math.max(1, Math.ceil(histTotalMatches / PAGE_SIZE));

  const tabMeta = {
    live: { label: 'LIVE', icon: Radio, subtitle: 'Active matches & 5-minute innings state' },
    recent: { label: 'RECENT', icon: CheckCircle2, subtitle: 'Latest completed matches & results' },
    upcoming: { label: 'UPCOMING', icon: CalendarClock, subtitle: 'Scheduled international & league fixtures' },
    historical: { label: 'HISTORICAL', icon: Archive, subtitle: 'Validated Cricsheet ball-by-ball archive' },
  } as const;

  return (
    <div className="space-y-5">
      {/* Header + Primary KPI */}
      <section className="cric-card p-5 sm:p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="cric-pill border-sky-400/35 bg-sky-500/15 text-sky-200">
                <Trophy className="h-3.5 w-3.5 text-sky-400" />
                Universal Match Centre
              </span>
              {activeTab === 'historical' ? (
                <span className="cric-pill">Cricsheet Archive</span>
              ) : (
                <span className="cric-pill border-sky-400/25 bg-navy-950 text-sky-200">
                  {liveStatus?.provider_name === 'bigballs' || liveFreshness?.provider === 'bigballs'
                    ? 'Big Balls Free Feed'
                    : isMockMode
                      ? 'MOCK DATA MODE'
                      : 'Live Cricket Feed'}
                </span>
              )}
            </div>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-white">
              Multi-Format Match Centre
            </h1>
            <p className="text-xs sm:text-sm text-slate-300">
              {tabMeta[activeTab].subtitle} across Men’s & Women’s Test, ODI, T20I, T20, The Hundred,
              First-Class & List-A cricket.
            </p>
          </div>

          <div className="rounded-2xl border border-sky-400/20 bg-navy-950/80 px-5 py-3 text-right shrink-0">
            <div className="text-[11px] uppercase tracking-wider text-slate-400">
              {activeTab === 'historical' ? 'Archive Fixtures' : `${tabMeta[activeTab].label} Fixtures`}
            </div>
            <div className="text-2xl font-extrabold text-white tabular-nums-mono">
              {activeTab === 'historical'
                ? histLoading
                  ? '—'
                  : formatCompactNumber(histTotalMatches)
                : liveLoading
                  ? '—'
                  : formatCompactNumber(filteredLiveMatches.length)}
            </div>
            <div className="text-[11px] text-sky-300">
              {activeTab === 'historical'
                ? `Page ${histPage} of ${histTotalPages}`
                : `Page ${livePage} of ${liveTotalPages}`}
            </div>
          </div>
        </div>

        {/* 4 Match Centre Mode Tabs */}
        <div
          role="tablist"
          aria-label="Match Centre feeds"
          className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-2 border-t border-sky-400/15"
        >
          {(
            [
              { id: 'live', label: 'LIVE', icon: Radio },
              { id: 'recent', label: 'RECENT', icon: CheckCircle2 },
              { id: 'upcoming', label: 'UPCOMING', icon: CalendarClock },
              { id: 'historical', label: 'HISTORICAL', icon: Archive },
            ] as const
          ).map((t) => {
            const Icon = t.icon;
            const active = activeTab === t.id;
            const cachedCount = t.id !== 'historical' ? tabCacheRef.current[t.id]?.items.length : undefined;
            return (
              <button
                key={t.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => switchTab(t.id)}
                className={`rounded-xl px-3.5 py-2.5 text-xs sm:text-sm font-bold tracking-wide border flex items-center justify-center gap-2 transition ${
                  active
                    ? 'border-sky-400/60 bg-gradient-to-r from-electric-600/35 to-sky-500/20 text-white shadow-[0_0_16px_rgba(56,189,248,0.18)]'
                    : 'border-sky-400/15 bg-navy-950/75 text-slate-400 hover:text-slate-100 hover:border-sky-400/35'
                }`}
              >
                <Icon
                  className={`h-4 w-4 ${
                    t.id === 'live' && active ? 'text-emerald-300 animate-pulse' : 'text-sky-400'
                  }`}
                />
                <span>{t.label}</span>
                {cachedCount !== undefined && (
                  <span className="rounded-md bg-navy-950/90 border border-sky-400/20 px-1.5 py-0.5 text-[10px] font-mono text-sky-300">
                    {cachedCount}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </section>

      {/* Live/Recent/Upcoming Content */}
      {activeTab !== 'historical' ? (
        <div className="space-y-4">
          {/* Unmistakable Mock Notice (only if mock data active) */}
          {isMockMode && (
            <div
              role="alert"
              className="rounded-2xl border border-amber-400/45 bg-amber-500/10 px-4 py-3 flex items-start gap-3 text-xs text-amber-100"
            >
              <AlertTriangle className="h-4 w-4 text-amber-300 shrink-0 mt-0.5" />
              <div>
                <strong className="font-bold">MOCK DATA:</strong>{' '}
                {liveFreshness?.mock_notice ||
                  liveStatus?.mock_notice ||
                  'Showing deterministic synthetic fixtures from MockFixtureProvider; not real match data.'}
              </div>
            </div>
          )}

          {/* Stale Cache Banner */}
          {liveFreshness?.is_stale && (
            <div
              role="status"
              className="rounded-2xl border border-amber-400/35 bg-amber-500/10 px-4 py-3 flex items-start gap-3 text-xs text-amber-100"
            >
              <AlertTriangle className="h-4 w-4 text-amber-300 shrink-0 mt-0.5" />
              <div>
                <strong className="font-semibold">Stale Cached Data:</strong>{' '}
                {liveFreshness.warning || 'Serving cached snapshot while upstream refresh is paused.'}
              </div>
            </div>
          )}

          {/* Freshness & Quota Strip */}
          {liveFreshness && (
            <div className="rounded-2xl border border-sky-400/15 bg-navy-950/75 px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-300">
              <div className="flex flex-wrap items-center gap-3">
                <span className="inline-flex items-center gap-1.5 text-sky-200 font-medium">
                  <Clock className="h-3.5 w-3.5 text-sky-400" />
                  Last updated: {formatUtcTimestamp(liveFreshness.fetched_at_utc)}
                </span>
                <span className="text-slate-400">
                  {liveFreshness.cache_hit ? 'Served from SQLite cache (120s TTL)' : 'Fresh provider sync'}
                </span>
                {activeTab === 'live' && (
                  <span className="text-emerald-300 font-mono">
                    {isPollingActive ? 'Auto-poll: 2m (active)' : 'Auto-poll: paused while tab hidden'}
                  </span>
                )}
              </div>
              <div className="text-slate-400 font-mono">
                Quota today: {liveFreshness.quota_used_today}/{liveFreshness.quota_limit_daily}
              </div>
            </div>
          )}

          {/* Dynamic Filters */}
          <LiveFiltersBar
            filters={liveFilters}
            matches={liveItems}
            loading={liveLoading}
            onChange={updateLiveFilters}
            onReset={resetLiveFilters}
            onRefresh={() => void loadLiveTab(activeTab, { forceNetwork: true })}
          />

          {/* Grid */}
          {liveLoading ? (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              {Array.from({ length: 6 }).map((_, idx) => (
                <CardSkeleton key={idx} rows={4} heightClass="h-60" />
              ))}
            </div>
          ) : liveError ? (
            <ErrorStateCard
              title="Live cricket feed unavailable"
              message={liveError}
              onRetry={() => void loadLiveTab(activeTab, { forceNetwork: true })}
            />
          ) : pagedLiveMatches.length === 0 ? (
            <EmptyStateCard
              title={
                liveItems.length === 0
                  ? `No ${tabMeta[activeTab].label.toLowerCase()} matches returned`
                  : 'No matches matched your filters'
              }
              message={
                liveItems.length === 0
                  ? 'The provider currently lists no fixtures in this status window.'
                  : 'Try clearing your search query or resetting format/gender/competition filters.'
              }
              actionLabel={liveItems.length === 0 ? 'Refresh Feed' : 'Reset Filters'}
              onAction={() =>
                liveItems.length === 0
                  ? void loadLiveTab(activeTab, { forceNetwork: true })
                  : resetLiveFilters()
              }
            />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              {pagedLiveMatches.map((m) => (
                <LiveMatchListCard
                  key={m.live_match_id}
                  match={m}
                  activeTab={activeTab}
                  fetchedAtUtc={liveFreshness?.fetched_at_utc}
                />
              ))}
            </div>
          )}

          {/* Pagination */}
          {!liveLoading && !liveError && filteredLiveMatches.length > PAGE_SIZE && (
            <div className="cric-card px-5 py-3 flex flex-wrap items-center justify-between gap-3">
              <span className="text-xs text-slate-400">
                Showing page <strong className="text-slate-200">{livePage}</strong> of{' '}
                <strong className="text-slate-200">{liveTotalPages}</strong> (
                {formatCompactNumber(filteredLiveMatches.length)} fixtures)
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={livePage <= 1}
                  onClick={() => setLivePage((p) => Math.max(1, p - 1))}
                  className="inline-flex items-center gap-1 rounded-xl border border-sky-400/20 bg-navy-950 px-3 py-1.5 text-xs font-medium text-slate-200 disabled:opacity-40 hover:border-sky-400/45"
                >
                  <ChevronLeft className="h-4 w-4" />
                  Previous
                </button>
                <button
                  type="button"
                  disabled={livePage >= liveTotalPages}
                  onClick={() => setLivePage((p) => Math.min(liveTotalPages, p + 1))}
                  className="inline-flex items-center gap-1 rounded-xl border border-sky-400/20 bg-navy-950 px-3 py-1.5 text-xs font-medium text-slate-200 disabled:opacity-40 hover:border-sky-400/45"
                >
                  Next
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          )}
        </div>
      ) : (
        /* Preserved Historical Cricsheet Archive */
        <div className="space-y-5">
          <MatchFiltersPanel
            filters={mcFilters}
            formats={formats}
            competitions={competitions}
            seasons={seasons}
            teams={teams}
            venues={venues}
            onChange={updateHistFilters}
            onReset={resetHistFilters}
          />

          {histLoading ? (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              {Array.from({ length: 6 }).map((_, idx) => (
                <CardSkeleton key={idx} rows={4} heightClass="h-60" />
              ))}
            </div>
          ) : histError ? (
            <ErrorStateCard
              title="Unable to load historical matches"
              message={histError}
              onRetry={() => setHistReloadNonce((n) => n + 1)}
            />
          ) : displayedHistMatches.length === 0 ? (
            <EmptyStateCard
              title="No historical matches matched your filters"
              message="Try clearing search text, switching format/gender, or enabling Include Domestic."
              actionLabel="Reset all filters"
              onAction={resetHistFilters}
            />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              {displayedHistMatches.map((m) => (
                <MatchListCard key={m.match_id} match={m} scope="universal" />
              ))}
            </div>
          )}

          {!histLoading && !histError && histTotalMatches > PAGE_SIZE && (
            <div className="cric-card px-5 py-3 flex flex-wrap items-center justify-between gap-3">
              <span className="text-xs text-slate-400">
                Showing page <strong className="text-slate-200">{histPage}</strong> of{' '}
                <strong className="text-slate-200">{histTotalPages}</strong> (
                {formatCompactNumber(histTotalMatches)} total fixtures)
              </span>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={histPage <= 1}
                  onClick={() => setHistPage((p) => Math.max(1, p - 1))}
                  className="inline-flex items-center gap-1 rounded-xl border border-sky-400/20 bg-navy-950 px-3 py-1.5 text-xs font-medium text-slate-200 disabled:opacity-40 hover:border-sky-400/45"
                >
                  <ChevronLeft className="h-4 w-4" />
                  Previous
                </button>
                <button
                  type="button"
                  disabled={histPage >= histTotalPages}
                  onClick={() => setHistPage((p) => Math.min(histTotalPages, p + 1))}
                  className="inline-flex items-center gap-1 rounded-xl border border-sky-400/20 bg-navy-950 px-3 py-1.5 text-xs font-medium text-slate-200 disabled:opacity-40 hover:border-sky-400/45"
                >
                  Next
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
