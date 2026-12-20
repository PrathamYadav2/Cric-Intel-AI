import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { BarChart3, Lightbulb, ShieldAlert, Swords, Users } from 'lucide-react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import {
  type ExploitationCatalogs,
  type ExploitationFilterState,
  fetchExploitationCatalogs,
  fetchMatchupBrief,
  fetchPlayerExploitation,
  fetchTeamExploitationProfile,
  fetchTeamRecommendations,
  fetchTeamVulnerabilities,
  fetchVenueExploitation,
} from '../api/exploitationApi';
import { EmptyStateCard } from '../components/common/StateCards';
import {
  ExploitationErrorCard,
  ExploitationLoadingGrid,
  RecommendationsSection,
  UnsupportedNoticesPanel,
} from '../components/exploitation/ExploitationShared';
import {
  HeadToHeadPanel,
  VenueExploitationCard,
} from '../components/exploitation/HeadToHeadAndVenuePanel';
import { SquadAndMatchupsPanel } from '../components/exploitation/SquadAndMatchupsPanel';
import { TeamIntelligenceHeader } from '../components/exploitation/TeamIntelligenceHeader';
import { TeamOverviewAndPhasesPanel } from '../components/exploitation/TeamOverviewAndPhasesPanel';
import { TeamSearchPanel } from '../components/exploitation/TeamSearchPanel';
import type {
  CanonicalFormat,
  GenderParam,
  PlayerExploitationBundleResponse,
  TacticalMatchupBriefResponse,
  TeamExploitationProfile,
  TeamRecommendationsResponse,
  TeamVenueExploitationProfile,
  TeamVulnerabilitiesProfile,
} from '../types/api';

type TeamTabId = 'overview' | 'vulnerabilities' | 'recommendations' | 'h2h-venue';

const TEAM_TABS: Array<{
  id: TeamTabId;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}> = [
  { id: 'overview', label: 'Overview & Phases', icon: BarChart3 },
  { id: 'vulnerabilities', label: 'Player Vulnerabilities', icon: Users },
  { id: 'recommendations', label: 'Tactical Recommendations', icon: Lightbulb },
  { id: 'h2h-venue', label: 'Head-to-Head & Venue', icon: Swords },
];

const EMPTY_CATALOGS: ExploitationCatalogs = {
  teams: [],
  venues: [],
  competitions: [],
  seasons: [],
};

function filtersFromSearchParams(sp: URLSearchParams): ExploitationFilterState {
  const fmt = (sp.get('format') || undefined) as CanonicalFormat | undefined;
  const gender = (sp.get('gender') || undefined) as GenderParam | undefined;
  const comp = sp.get('competition') || undefined;
  const season = sp.get('season') || undefined;
  const venueId = sp.get('venue') || undefined;
  const opponentTeamId = sp.get('opponent') || undefined;
  const includeDomestic =
    sp.get('include_domestic') === 'true' || fmt === 'First-Class' || fmt === 'List-A';
  return {
    scope: 'universal',
    canonicalFormat: fmt || 'T20I',
    gender,
    competition: comp,
    season,
    venueId,
    opponentTeamId,
    includeDomestic,
    includeSuperOver: false,
  };
}

export function TeamIntelligencePage() {
  const navigate = useNavigate();
  const { teamId: routeTeamId } = useParams<{ teamId?: string }>();
  const [searchParams, setSearchParams] = useSearchParams();

  const activeTeamId = useMemo(
    () => (routeTeamId || searchParams.get('team') || '').trim() || null,
    [routeTeamId, searchParams],
  );

  const [activeTab, setActiveTab] = useState<TeamTabId>('overview');
  const [filters, setFilters] = useState<ExploitationFilterState>(() =>
    filtersFromSearchParams(searchParams),
  );
  const [catalogs, setCatalogs] = useState<ExploitationCatalogs>(EMPTY_CATALOGS);
  const [catalogsLoading, setCatalogsLoading] = useState(false);

  const [profile, setProfile] = useState<TeamExploitationProfile | null>(null);
  const [profileLoading, setProfileLoading] = useState(false);
  const [profileError, setProfileError] = useState<unknown>(null);

  const [vulns, setVulns] = useState<TeamVulnerabilitiesProfile | null>(null);
  const [vulnsLoading, setVulnsLoading] = useState(false);
  const [vulnsError, setVulnsError] = useState<unknown>(null);

  const [recs, setRecs] = useState<TeamRecommendationsResponse | null>(null);
  const [recsLoading, setRecsLoading] = useState(false);
  const [recsError, setRecsError] = useState<unknown>(null);

  const [selectedPlayerId, setSelectedPlayerId] = useState<string | null>(null);
  const [playerBundle, setPlayerBundle] = useState<PlayerExploitationBundleResponse | null>(null);
  const [playerLoading, setPlayerLoading] = useState(false);
  const [playerError, setPlayerError] = useState<unknown>(null);

  const [h2hBrief, setH2hBrief] = useState<TacticalMatchupBriefResponse | null>(null);
  const [venueOnly, setVenueOnly] = useState<TeamVenueExploitationProfile | null>(null);
  const [h2hLoading, setH2hLoading] = useState(false);
  const [h2hError, setH2hError] = useState<unknown>(null);

  const [reloadNonce, setReloadNonce] = useState(0);
  const vulnsLoadedKeyRef = useRef<string | null>(null);
  const recsLoadedKeyRef = useRef<string | null>(null);
  const cohortRequestKey = useMemo(
    () => `${activeTeamId || ''}:${JSON.stringify(filters)}:${reloadNonce}`,
    [activeTeamId, filters, reloadNonce],
  );

  // Sync URL query params cleanly when team / cohort filters change
  useEffect(() => {
    const next = new URLSearchParams();
    if (activeTeamId && !routeTeamId) next.set('team', activeTeamId);
    if (filters.canonicalFormat) next.set('format', filters.canonicalFormat);
    if (filters.gender) next.set('gender', filters.gender);
    if (filters.competition) next.set('competition', filters.competition);
    if (filters.season) next.set('season', filters.season);
    if (filters.venueId) next.set('venue', filters.venueId);
    if (filters.opponentTeamId) next.set('opponent', filters.opponentTeamId);
    if (filters.includeDomestic) next.set('include_domestic', 'true');
    if (next.toString() !== searchParams.toString()) {
      setSearchParams(next, { replace: true });
    }
  }, [activeTeamId, routeTeamId, filters, searchParams, setSearchParams]);

  // Load filter catalogs (teams, venues, competitions, seasons)
  useEffect(() => {
    const controller = new AbortController();
    setCatalogsLoading(true);
    fetchExploitationCatalogs(filters, controller.signal)
      .then((res) => setCatalogs(res))
      .catch((err) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
      })
      .finally(() => {
        if (!controller.signal.aborted) setCatalogsLoading(false);
      });
    return () => controller.abort();
  }, [
    filters.scope,
    filters.canonicalFormat,
    filters.gender,
    filters.competition,
    filters.includeDomestic,
  ]);

  // Clear per-team sub-data on team/filter change
  useEffect(() => {
    vulnsLoadedKeyRef.current = null;
    recsLoadedKeyRef.current = null;
    setProfile(null);
    setProfileError(null);
    setVulns(null);
    setVulnsError(null);
    setRecs(null);
    setRecsError(null);
    setSelectedPlayerId(null);
    setPlayerBundle(null);
    setH2hBrief(null);
    setVenueOnly(null);
    setH2hError(null);
  }, [activeTeamId, filters, reloadNonce]);

  // Primary Team Exploitation Profile loader
  useEffect(() => {
    if (!activeTeamId) return;
    const controller = new AbortController();
    setProfileLoading(true);
    setProfileError(null);
    fetchTeamExploitationProfile(activeTeamId, filters, controller.signal)
      .then((res) => setProfile(res.data))
      .catch((err) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setProfileError(err);
      })
      .finally(() => {
        if (!controller.signal.aborted) setProfileLoading(false);
      });
    return () => controller.abort();
  }, [activeTeamId, filters, reloadNonce]);

  // Lazy-load Squad Vulnerabilities tab
  useEffect(() => {
    if (!activeTeamId || activeTab !== 'vulnerabilities') return;
    if (vulnsLoadedKeyRef.current === cohortRequestKey) return;
    const controller = new AbortController();
    setVulnsLoading(true);
    setVulnsError(null);
    fetchTeamVulnerabilities(activeTeamId, filters, 15, controller.signal)
      .then((res) => {
        vulnsLoadedKeyRef.current = cohortRequestKey;
        setVulns(res.data);
      })
      .catch((err) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setVulnsError(err);
      })
      .finally(() => {
        if (!controller.signal.aborted) setVulnsLoading(false);
      });
    return () => controller.abort();
  }, [activeTeamId, activeTab, filters, cohortRequestKey]);

  // Lazy-load Recommendations tab
  useEffect(() => {
    if (!activeTeamId || activeTab !== 'recommendations') return;
    if (recsLoadedKeyRef.current === cohortRequestKey) return;
    const controller = new AbortController();
    setRecsLoading(true);
    setRecsError(null);
    fetchTeamRecommendations(activeTeamId, filters, controller.signal)
      .then((res) => {
        recsLoadedKeyRef.current = cohortRequestKey;
        setRecs(res.data);
      })
      .catch((err) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setRecsError(err);
      })
      .finally(() => {
        if (!controller.signal.aborted) setRecsLoading(false);
      });
    return () => controller.abort();
  }, [activeTeamId, activeTab, filters, cohortRequestKey]);

  // Lazy-load Player Vulnerability Dossier when a player row is clicked
  useEffect(() => {
    if (!selectedPlayerId) {
      setPlayerBundle(null);
      return;
    }
    const controller = new AbortController();
    setPlayerLoading(true);
    setPlayerError(null);
    fetchPlayerExploitation(selectedPlayerId, filters, 8, controller.signal)
      .then((res) => setPlayerBundle(res.data))
      .catch((err) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setPlayerError(err);
      })
      .finally(() => {
        if (!controller.signal.aborted) setPlayerLoading(false);
      });
    return () => controller.abort();
  }, [selectedPlayerId, filters]);

  // Lazy-load H2H & Venue tab
  useEffect(() => {
    if (!activeTeamId || activeTab !== 'h2h-venue') return;
    if (!filters.opponentTeamId && !filters.venueId) return;

    const controller = new AbortController();
    setH2hLoading(true);
    setH2hError(null);

    if (filters.opponentTeamId && filters.opponentTeamId !== activeTeamId) {
      fetchMatchupBrief(filters.opponentTeamId, activeTeamId, filters, controller.signal)
        .then((res) => {
          setH2hBrief(res.data);
          setVenueOnly(null);
        })
        .catch((err) => {
          if ((err as { name?: string })?.name === 'AbortError') return;
          setH2hError(err);
        })
        .finally(() => {
          if (!controller.signal.aborted) setH2hLoading(false);
        });
    } else if (filters.venueId) {
      fetchVenueExploitation(filters.venueId, activeTeamId, filters, controller.signal)
        .then((res) => {
          setVenueOnly(res.data);
          setH2hBrief(null);
        })
        .catch((err) => {
          if ((err as { name?: string })?.name === 'AbortError') return;
          setH2hError(err);
        })
        .finally(() => {
          if (!controller.signal.aborted) setH2hLoading(false);
        });
    } else {
      setH2hLoading(false);
    }

    return () => controller.abort();
  }, [activeTeamId, activeTab, filters, reloadNonce]);

  const handleSelectTeam = useCallback(
    (teamId: string) => {
      setActiveTab('overview');
      navigate(`/team-intelligence/${encodeURIComponent(teamId)}`);
    },
    [navigate],
  );

  const handleOpenTacticalLab = useCallback(
    (opponentId: string) => {
      const qs = new URLSearchParams();
      qs.set('opponent', opponentId);
      if (filters.canonicalFormat) qs.set('format', filters.canonicalFormat);
      if (filters.gender) qs.set('gender', filters.gender);
      if (filters.venueId) qs.set('venue', filters.venueId);
      navigate(`/tactical-lab?${qs.toString()}`);
    },
    [filters, navigate],
  );

  const handleResetFilters = useCallback(() => {
    setFilters({
      scope: 'universal',
      canonicalFormat: 'T20I',
      gender: undefined,
      competition: undefined,
      season: undefined,
      venueId: undefined,
      opponentTeamId: undefined,
      includeDomestic: false,
      includeSuperOver: false,
    });
  }, []);

  if (!activeTeamId) {
    return (
      <div className="max-w-[1440px] mx-auto px-4 sm:px-6 lg:px-8 py-6">
        <TeamSearchPanel
          teams={catalogs.teams}
          loading={catalogsLoading}
          filters={filters}
          onChangeFilters={setFilters}
          onSelectTeam={handleSelectTeam}
          onOpenInTacticalLab={handleOpenTacticalLab}
        />
      </div>
    );
  }

  return (
    <div className="max-w-[1440px] mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-5">
      <TeamIntelligenceHeader
        teamId={activeTeamId}
        profile={profile}
        filters={filters}
        competitions={catalogs.competitions}
        seasons={catalogs.seasons}
        venues={catalogs.venues}
        teams={catalogs.teams}
        onChangeFilters={setFilters}
        onResetFilters={handleResetFilters}
        onClearTeam={() => navigate('/team-intelligence')}
        onOpenTacticalLab={() => handleOpenTacticalLab(activeTeamId)}
      />

      {/* Section Tabs */}
      <nav
        aria-label="Team Intelligence sections"
        className="flex items-center gap-1.5 overflow-x-auto border-b border-sky-400/15 pb-2"
      >
        {TEAM_TABS.map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-xs font-medium whitespace-nowrap border transition ${
                active
                  ? 'border-electric-400/45 bg-electric-500/20 text-white shadow-blue-glow'
                  : 'border-transparent text-slate-400 hover:bg-navy-900 hover:text-slate-100'
              }`}
            >
              <Icon className="h-3.5 w-3.5 text-sky-400" />
              {tab.label}
            </button>
          );
        })}
      </nav>

      {/* Main Content */}
      {Boolean(profileError) && (
        <ExploitationErrorCard
          error={profileError}
          onRetry={() => setReloadNonce((n) => n + 1)}
          onSelectFormat={(fmt) =>
            setFilters((prev) => ({ ...prev, scope: 'universal', canonicalFormat: fmt }))
          }
          onSelectGender={(g) => setFilters((prev) => ({ ...prev, scope: 'universal', gender: g }))}
        />
      )}

      {!profileError && activeTab === 'overview' && (
        <>
          {profileLoading || !profile ? (
            <ExploitationLoadingGrid />
          ) : profile.data_status === 'insufficient_data' ? (
            <div className="space-y-4">
              <EmptyStateCard
                title={`No ${filters.canonicalFormat || ''} match data for ${profile.team_name}`}
                message={`This canonical team has no recorded matches under ${filters.canonicalFormat || 'the current format'} / ${filters.gender || 'selected'} filters. Try choosing a format or gender where this team participates.`}
                actionLabel="Reset Cohort Filters"
                onAction={handleResetFilters}
              />
              <UnsupportedNoticesPanel unsupportedMetrics={profile.unsupported_metrics} />
            </div>
          ) : (
            <div className="space-y-5">
              <TeamOverviewAndPhasesPanel profile={profile} />
              <UnsupportedNoticesPanel unsupportedMetrics={profile.unsupported_metrics} />
            </div>
          )}
        </>
      )}

      {!profileError && activeTab === 'vulnerabilities' && (
        <>
          {Boolean(vulnsError) ? (
            <ExploitationErrorCard error={vulnsError} onRetry={() => setReloadNonce((n) => n + 1)} />
          ) : vulnsLoading || !vulns ? (
            <ExploitationLoadingGrid />
          ) : (
            <SquadAndMatchupsPanel
              vulnerabilities={vulns}
              selectedPlayerId={selectedPlayerId}
              playerBundle={playerBundle}
              playerLoading={playerLoading}
              playerError={playerError}
              onSelectPlayer={setSelectedPlayerId}
              onClearPlayer={() => setSelectedPlayerId(null)}
            />
          )}
        </>
      )}

      {!profileError && activeTab === 'recommendations' && (
        <>
          {Boolean(recsError) ? (
            <ExploitationErrorCard error={recsError} onRetry={() => setReloadNonce((n) => n + 1)} />
          ) : recsLoading || !recs ? (
            <ExploitationLoadingGrid />
          ) : recs.data_status === 'insufficient_data' ? (
            <div className="space-y-4">
              <EmptyStateCard
                title="Insufficient data for tactical recommendations"
                message={`Observed matches in ${recs.canonical_format || recs.format_group} did not provide sample-sufficient signals for ${recs.team_name}.`}
              />
              <UnsupportedNoticesPanel
                unsupportedGaps={recs.unsupported_gaps}
                unsupportedMetrics={recs.unsupported_metrics}
              />
            </div>
          ) : (
            <RecommendationsSection
              recommendations={recs.recommendations}
              suppressedRecommendations={recs.suppressed_recommendations}
              unsupportedGaps={recs.unsupported_gaps}
              unsupportedMetrics={recs.unsupported_metrics}
              correlationDisclaimer={recs.correlation_disclaimer}
              groupedByCategory
            />
          )}
        </>
      )}

      {!profileError && activeTab === 'h2h-venue' && (
        <>
          {!filters.opponentTeamId && !filters.venueId ? (
            <div className="cric-card p-6 space-y-4">
              <div className="flex items-start gap-3">
                <ShieldAlert className="h-5 w-5 text-sky-400 shrink-0 mt-0.5" />
                <div>
                  <h3 className="text-sm font-semibold text-slate-100">
                    Select an Opponent or Venue Above
                  </h3>
                  <p className="text-xs text-slate-400 mt-1 leading-relaxed">
                    Choose an Opponent team from the filter bar above to view full historical
                    Head-to-Head series splits, phase comparisons, and batter-vs-bowler H2H edges—or
                    select a Venue to inspect scoring priors and team ground performance.
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                {catalogs.teams
                  .filter((t) => t.team_id !== activeTeamId)
                  .slice(0, 6)
                  .map((opp) => (
                    <button
                      key={`${opp.team_id}-${opp.gender || 'x'}`}
                      type="button"
                      onClick={() =>
                        setFilters((prev) => ({ ...prev, opponentTeamId: opp.team_id }))
                      }
                      className="rounded-full border border-sky-400/20 bg-navy-950 px-3 py-1 text-xs text-sky-200 hover:border-electric-400 transition"
                    >
                      vs {opp.canonical_team_name}
                    </button>
                  ))}
              </div>
            </div>
          ) : Boolean(h2hError) ? (
            <ExploitationErrorCard error={h2hError} onRetry={() => setReloadNonce((n) => n + 1)} />
          ) : h2hLoading ? (
            <ExploitationLoadingGrid />
          ) : (
            <div className="space-y-5">
              {h2hBrief?.head_to_head && <HeadToHeadPanel h2h={h2hBrief.head_to_head} />}
              {(h2hBrief?.venue_exploitation || venueOnly) && (
                <VenueExploitationCard
                  venue={(h2hBrief?.venue_exploitation || venueOnly)!}
                />
              )}
              {h2hBrief && h2hBrief.unsupported_metrics.length > 0 && (
                <UnsupportedNoticesPanel
                  unsupportedGaps={h2hBrief.unsupported_gaps}
                  unsupportedMetrics={h2hBrief.unsupported_metrics}
                />
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
