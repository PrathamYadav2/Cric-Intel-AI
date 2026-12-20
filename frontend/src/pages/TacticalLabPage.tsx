import { useCallback, useEffect, useState } from 'react';
import {
  ArrowLeftRight,
  FlaskConical,
  Lightbulb,
  Swords,
} from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import {
  type ExploitationCatalogs,
  type ExploitationFilterState,
  fetchExploitationCatalogs,
  fetchMatchupBrief,
} from '../api/exploitationApi';
import {
  computeClientFormatCapabilities,
  type PinnedDecisionNote,
  type PinnedMatchupNote,
  type PinnedSimulationSnapshot,
} from '../api/strategyApi';
import { EmptyStateCard } from '../components/common/StateCards';
import { TeamBadge } from '../components/common/TeamBadge';
import {
  ExploitationErrorCard,
  ExploitationLoadingGrid,
  ExploitMetricCard,
  RecommendationsSection,
  formatPhaseOrInnings,
} from '../components/exploitation/ExploitationShared';
import {
  HeadToHeadPanel,
  VenueExploitationCard,
} from '../components/exploitation/HeadToHeadAndVenuePanel';
import { TacticalPlanWorkspace } from '../components/exploitation/TacticalPlanWorkspace';
import { StrategyDecisionIntelSection } from '../components/strategy/StrategyDecisionIntelSection';
import { StrategyMatchupSection } from '../components/strategy/StrategyMatchupSection';
import { StrategyScenarioSection } from '../components/strategy/StrategyScenarioSection';
import type {
  CanonicalFormat,
  GenderParam,
  TacticalMatchupBriefResponse,
  TacticalRecommendation,
} from '../types/api';

const FORMAT_OPTIONS: CanonicalFormat[] = [
  'Test',
  'ODI',
  'T20I',
  'T20',
  'Hundred',
  'First-Class',
  'List-A',
];

const EMPTY_CATALOGS: ExploitationCatalogs = {
  teams: [],
  venues: [],
  competitions: [],
  seasons: [],
};

export function TacticalLabPage() {
  const [searchParams, setSearchParams] = useSearchParams();

  const [teamAId, setTeamAId] = useState<string>(() => searchParams.get('team') || 'male_intl_india');
  const [teamBId, setTeamBId] = useState<string>(
    () => searchParams.get('opponent') || 'male_intl_australia',
  );

  const [filters, setFilters] = useState<ExploitationFilterState>(() => {
    const fmt = (searchParams.get('format') || 'T20I') as CanonicalFormat;
    const g = (searchParams.get('gender') || undefined) as GenderParam | undefined;
    return {
      scope: 'universal',
      canonicalFormat: fmt,
      gender: g || 'male',
      competition: searchParams.get('competition') || undefined,
      venueId: searchParams.get('venue') || undefined,
      season: searchParams.get('season') || undefined,
      includeDomestic:
        searchParams.get('include_domestic') === 'true' ||
        fmt === 'First-Class' ||
        fmt === 'List-A',
      includeSuperOver: false,
    };
  });

  const [catalogs, setCatalogs] = useState<ExploitationCatalogs>(EMPTY_CATALOGS);
  const [catalogsLoading, setCatalogsLoading] = useState(false);

  const [brief, setBrief] = useState<TacticalMatchupBriefResponse | null>(null);
  const [briefLoading, setBriefLoading] = useState(false);
  const [briefError, setBriefError] = useState<unknown>(null);

  const [pinnedRecs, setPinnedRecs] = useState<TacticalRecommendation[]>([]);
  const [pinnedMatchups, setPinnedMatchups] = useState<PinnedMatchupNote[]>([]);
  const [pinnedSimulations, setPinnedSimulations] = useState<PinnedSimulationSnapshot[]>([]);
  const [pinnedDecisions, setPinnedDecisions] = useState<PinnedDecisionNote[]>([]);
  const pinnedRecIds = new Set(pinnedRecs.map((r) => r.recommendation_id));
  const capabilities = computeClientFormatCapabilities(
    (filters.canonicalFormat || 'T20I') as CanonicalFormat,
    (filters.gender || 'male') as GenderParam,
  );

  // Keep URL parameters in sync
  useEffect(() => {
    const next = new URLSearchParams();
    if (teamAId) next.set('team', teamAId);
    if (teamBId) next.set('opponent', teamBId);
    if (filters.canonicalFormat) next.set('format', filters.canonicalFormat);
    if (filters.gender) next.set('gender', filters.gender);
    if (filters.competition) next.set('competition', filters.competition);
    if (filters.venueId) next.set('venue', filters.venueId);
    if (filters.season) next.set('season', filters.season);
    if (filters.includeDomestic) next.set('include_domestic', 'true');
    if (next.toString() !== searchParams.toString()) {
      setSearchParams(next, { replace: true });
    }
  }, [teamAId, teamBId, filters, searchParams, setSearchParams]);

  // Load cohorts catalog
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

  const generateBrief = useCallback(
    async (signal?: AbortSignal) => {
      if (!teamBId) return;
      setBriefLoading(true);
      setBriefError(null);
      try {
        const res = await fetchMatchupBrief(
          teamBId,
          teamAId || undefined,
          filters,
          signal,
        );
        setBrief(res.data);
      } catch (err) {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setBriefError(err);
      } finally {
        if (!signal?.aborted) setBriefLoading(false);
      }
    },
    [teamAId, teamBId, filters],
  );

  // Auto-generate when cohort & teams are mounted or swapped
  useEffect(() => {
    if (!teamBId) return;
    const controller = new AbortController();
    generateBrief(controller.signal);
    return () => controller.abort();
  }, [generateBrief, teamBId]);

  const handleSwapTeams = () => {
    if (!teamAId || !teamBId) return;
    setTeamAId(teamBId);
    setTeamBId(teamAId);
  };

  const handleAddToPlan = (rec: TacticalRecommendation) => {
    setPinnedRecs((prev) =>
      prev.some((x) => x.recommendation_id === rec.recommendation_id) ? prev : [...prev, rec],
    );
  };

  const handlePinMatchup = (note: PinnedMatchupNote) => {
    setPinnedMatchups((prev) => (prev.some((x) => x.key === note.key) ? prev : [...prev, note]));
  };

  const handlePinSimulation = (snap: PinnedSimulationSnapshot) => {
    setPinnedSimulations((prev) => (prev.some((x) => x.key === snap.key) ? prev : [...prev, snap]));
  };

  const handlePinDecision = (note: PinnedDecisionNote) => {
    setPinnedDecisions((prev) => (prev.some((x) => x.key === note.key) ? prev : [...prev, note]));
  };

  const teamAName =
    catalogs.teams.find((t) => t.team_id === teamAId)?.canonical_team_name ||
    brief?.our_team_name ||
    undefined;
  const teamBName =
    catalogs.teams.find((t) => t.team_id === teamBId)?.canonical_team_name ||
    brief?.opponent_team_name ||
    teamBId;

  return (
    <div className="max-w-[1440px] mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-6">
      {/* Header & Brief Configurator */}
      <section className="cric-card p-5 space-y-4 border-sky-400/25">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-electric-400/30 bg-electric-500/10 px-2.5 py-0.5 text-[11px] font-medium text-sky-300">
              <FlaskConical className="h-3.5 w-3.5" />
              Pre-Match Tactical Lab
            </span>
            <h1 className="text-2xl font-bold text-slate-50 mt-2 tracking-tight">
              Matchup Brief Generator &amp; Strategy Planner
            </h1>
            <p className="text-xs text-slate-400 mt-1 max-w-3xl">
              Configure a matchup between your side (Team A) and a target opponent (Team B), overlay
              optional ground priors, inspect evidence-scored recommendations, and persist tactical game
              plans in local SQLite.
            </p>
          </div>
          <button
            type="button"
            onClick={() => generateBrief()}
            disabled={!teamBId || briefLoading}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-electric-400/50 bg-electric-500/25 px-4 py-2.5 text-xs font-semibold text-white hover:bg-electric-500/35 disabled:opacity-50 transition shrink-0"
          >
            <Swords className="h-4 w-4 text-sky-300" />
            {briefLoading ? 'Generating Brief...' : 'Generate Matchup Brief'}
          </button>
        </div>

        {/* Selectors Row */}
        <div className="grid grid-cols-1 md:grid-cols-12 gap-2.5 items-end">
          <div className="md:col-span-3">
            <label htmlFor="lab-team-a" className="block text-[11px] text-slate-400 mb-1">
              Team A (Our Side · Optional)
            </label>
            <select
              id="lab-team-a"
              value={teamAId}
              onChange={(e) => setTeamAId(e.target.value)}
              disabled={catalogsLoading && catalogs.teams.length === 0}
              className="cric-select w-full h-10"
            >
              <option value="">Opponent Only (No Team A)</option>
              {catalogs.teams.map((t) => (
                <option key={`a-${t.team_id}-${t.gender || 'x'}`} value={t.team_id}>
                  {t.canonical_team_name} ({t.matches_played}M)
                </option>
              ))}
              {teamAId && !catalogs.teams.some((t) => t.team_id === teamAId) && (
                <option value={teamAId}>{teamAId}</option>
              )}
            </select>
          </div>

          <div className="md:col-span-1 flex justify-center">
            <button
              type="button"
              onClick={handleSwapTeams}
              disabled={!teamAId || !teamBId}
              title="Swap Team A and Team B"
              aria-label="Swap Team A and Team B"
              className="rounded-xl border border-sky-400/25 bg-navy-950 h-10 w-10 flex items-center justify-center text-sky-300 hover:border-electric-400 disabled:opacity-40 transition"
            >
              <ArrowLeftRight className="h-4 w-4" />
            </button>
          </div>

          <div className="md:col-span-3">
            <label htmlFor="lab-team-b" className="block text-[11px] text-slate-400 mb-1">
              Team B (Target Opponent)
            </label>
            <select
              id="lab-team-b"
              value={teamBId}
              onChange={(e) => setTeamBId(e.target.value)}
              className="cric-select w-full h-10"
            >
              <option value="">Select Opponent Team...</option>
              {catalogs.teams
                .filter((t) => t.team_id !== teamAId)
                .map((t) => (
                  <option key={`b-${t.team_id}-${t.gender || 'x'}`} value={t.team_id}>
                    {t.canonical_team_name} ({t.matches_played}M)
                  </option>
                ))}
              {teamBId && !catalogs.teams.some((t) => t.team_id === teamBId) && (
                <option value={teamBId}>{teamBId}</option>
              )}
            </select>
          </div>

          <div className="md:col-span-2">
            <label htmlFor="lab-format" className="block text-[11px] text-slate-400 mb-1">
              Format
            </label>
            <select
              id="lab-format"
              value={filters.canonicalFormat || 'T20I'}
              onChange={(e) => {
                const fmt = e.target.value as CanonicalFormat;
                setFilters((prev) => ({
                  ...prev,
                  scope: 'universal',
                  canonicalFormat: fmt,
                  includeDomestic:
                    fmt === 'First-Class' || fmt === 'List-A' ? true : prev.includeDomestic,
                }));
              }}
              className="cric-select w-full h-10"
            >
              {FORMAT_OPTIONS.map((fmt) => (
                <option key={fmt} value={fmt}>
                  {fmt}
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-1">
            <label htmlFor="lab-gender" className="block text-[11px] text-slate-400 mb-1">
              Gender
            </label>
            <select
              id="lab-gender"
              value={filters.gender || 'male'}
              onChange={(e) =>
                setFilters((prev) => ({
                  ...prev,
                  scope: 'universal',
                  gender: (e.target.value as GenderParam) || undefined,
                }))
              }
              className="cric-select w-full h-10"
            >
              <option value="male">Men&apos;s</option>
              <option value="female">Women&apos;s</option>
            </select>
          </div>

          <div className="md:col-span-2">
            <label htmlFor="lab-venue" className="block text-[11px] text-slate-400 mb-1">
              Venue (Optional)
            </label>
            <select
              id="lab-venue"
              value={filters.venueId || ''}
              onChange={(e) =>
                setFilters((prev) => ({ ...prev, venueId: e.target.value || undefined }))
              }
              className="cric-select w-full h-10"
            >
              <option value="">All Venues</option>
              {catalogs.venues.map((v) => (
                <option key={v.venue_id} value={v.venue_id}>
                  {v.canonical_venue_name} ({v.total_matches})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5 items-center pt-1">
          <select
            aria-label="Filter matchup brief by competition"
            value={filters.competition || ''}
            onChange={(e) =>
              setFilters((prev) => ({ ...prev, competition: e.target.value || undefined }))
            }
            className="cric-select"
          >
            <option value="">Competition: All in Cohort</option>
            {catalogs.competitions.map((c) => (
              <option key={c.competition} value={c.competition}>
                {c.competition} ({c.matches_count})
              </option>
            ))}
          </select>

          <select
            aria-label="Filter matchup brief by season"
            value={filters.season || ''}
            onChange={(e) =>
              setFilters((prev) => ({ ...prev, season: e.target.value || undefined }))
            }
            className="cric-select"
          >
            <option value="">Season: All Seasons</option>
            {catalogs.seasons.map((s) => (
              <option key={s.season} value={s.season}>
                Season {s.season} ({s.matches_count})
              </option>
            ))}
          </select>

          <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={filters.includeDomestic}
              onChange={(e) =>
                setFilters((prev) => ({ ...prev, includeDomestic: e.target.checked }))
              }
              className="rounded border-sky-400/30 bg-navy-900 text-electric-500"
            />
            Include Domestic Competitions
          </label>

          <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={filters.includeSuperOver}
              onChange={(e) =>
                setFilters((prev) => ({ ...prev, includeSuperOver: e.target.checked }))
              }
              className="rounded border-sky-400/30 bg-navy-900 text-electric-500"
            />
            Include Super Overs
          </label>
        </div>

        {/* Workspace Navigation & Format Capabilities Strip */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-sky-400/10 text-[11px]">
          <nav aria-label="Strategy lab sections" className="flex flex-wrap items-center gap-1.5">
            <a href="#strategy-matchups-section" className="cric-pill hover:border-sky-400/40">
              Matchups (M4)
            </a>
            <a href="#strategy-scenarios-section" className="cric-pill hover:border-sky-400/40">
              Scenarios (M5)
            </a>
            <a href="#strategy-decision-intel-section" className="cric-pill hover:border-sky-400/40">
              Decision Intel (M6)
            </a>
            <a href="#strategy-plans-section" className="cric-pill hover:border-sky-400/40">
              Plans, Revisions &amp; Compare
            </a>
          </nav>
          <span className="text-slate-400">
            Rules: <strong className="text-sky-200">{capabilities.canonical_format}</strong> ·{' '}
            {capabilities.balls_per_over}-ball overs ·{' '}
            {capabilities.is_multi_innings ? 'Multi-innings (1st–4th)' : 'Limited overs'}
          </span>
        </div>
      </section>

      {/* Brief Content */}
      {Boolean(briefError) && (
        <ExploitationErrorCard
          error={briefError}
          onRetry={() => generateBrief()}
          onSelectFormat={(fmt) =>
            setFilters((prev) => ({ ...prev, scope: 'universal', canonicalFormat: fmt }))
          }
          onSelectGender={(g) => setFilters((prev) => ({ ...prev, scope: 'universal', gender: g }))}
        />
      )}

      {!briefError && !teamBId && (
        <EmptyStateCard
          title="Select an Opponent Team"
          message="Choose Team B above and click Generate Matchup Brief to inspect head-to-head trends, matchup edges, and venue priors."
        />
      )}

      {!briefError && teamBId && (briefLoading || !brief) && <ExploitationLoadingGrid />}

      {!briefError && brief && !briefLoading && (
        <div className="space-y-6">
          {/* Opponent Executive Snapshot */}
          <section className="cric-card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                {brief.our_team_name && <TeamBadge teamName={brief.our_team_name} size="md" />}
                <TeamBadge teamName={brief.opponent_team_name} size="md" />
                <div>
                  <h2 className="text-base font-semibold text-slate-50">
                    {brief.our_team_name
                      ? `${brief.our_team_name} vs ${brief.opponent_team_name}`
                      : `Scouting ${brief.opponent_team_name}`}
                  </h2>
                  <p className="text-xs text-slate-400">
                    {brief.canonical_format || brief.format_group} ·{' '}
                    <span className="capitalize">{brief.gender || 'all'}</span>
                    {brief.venue_name ? ` · ${brief.venue_name}` : ''}
                  </p>
                </div>
              </div>
              <div className="text-xs text-slate-400">
                Active Recommendations:{' '}
                <strong className="text-sky-300 tabular-nums-mono">
                  {brief.recommendations.length}
                </strong>
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <ExploitMetricCard
                label="Opponent Win %"
                metric={brief.opponent_profile.record_summary.normal_win_pct}
              />
              <ExploitMetricCard
                label="Opponent Bat RR"
                metric={brief.opponent_profile.batting_profile.run_rate}
              />
              <ExploitMetricCard
                label="Opponent Bowl Econ"
                metric={brief.opponent_profile.bowling_profile.economy_rate}
              />
              <ExploitMetricCard
                label="Opening Collapse %"
                metric={brief.opponent_profile.batting_profile.opening_collapse_rate_pct}
                accentClass="text-amber-200"
              />
            </div>
          </section>

          {/* Head-to-Head + Venue */}
          {brief.head_to_head && <HeadToHeadPanel h2h={brief.head_to_head} />}
          {brief.venue_exploitation && <VenueExploitationCard venue={brief.venue_exploitation} />}

          {/* Batting & Bowling Matchup Opportunities from Opponent Squad */}
          <section className="cric-card p-5 space-y-4">
            <h3 className="text-sm font-semibold text-slate-100">
              Opponent Batting &amp; Bowling Matchup Targets ({brief.opponent_team_name})
            </h3>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="cric-panel p-4 space-y-2.5">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-sky-300">
                  Target Vulnerable Batters
                </h4>
                {brief.opponent_vulnerabilities.batting_vulnerabilities.length === 0 ? (
                  <p className="text-xs text-slate-400">No qualified squad batters in filter.</p>
                ) : (
                  <div className="space-y-2">
                    {brief.opponent_vulnerabilities.batting_vulnerabilities.slice(0, 5).map((b) => (
                      <div
                        key={b.player_id}
                        className="flex items-center justify-between text-xs border-b border-sky-400/10 pb-1.5 last:border-none"
                      >
                        <div>
                          <div className="font-medium text-slate-100">{b.name}</div>
                          <div className="text-[11px] text-slate-400">
                            {b.innings_batted} inns · Weakest:{' '}
                            {b.weakest_phase ? formatPhaseOrInnings(b.weakest_phase) : '—'}
                          </div>
                        </div>
                        <div className="text-right tabular-nums-mono">
                          <div className="text-amber-200 font-semibold">
                            {b.early_entry_dismissal_pct?.toFixed(1) ?? '—'}% early outs
                          </div>
                          <div className="text-[11px] text-slate-400">
                            SR {b.strike_rate?.toFixed(1) ?? '—'}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="cric-panel p-4 space-y-2.5">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-sky-300">
                  Attackable Opponent Bowlers
                </h4>
                {brief.opponent_vulnerabilities.bowling_vulnerabilities.length === 0 ? (
                  <p className="text-xs text-slate-400">No qualified squad bowlers in filter.</p>
                ) : (
                  <div className="space-y-2">
                    {brief.opponent_vulnerabilities.bowling_vulnerabilities.slice(0, 5).map((bw) => (
                      <div
                        key={bw.player_id}
                        className="flex items-center justify-between text-xs border-b border-sky-400/10 pb-1.5 last:border-none"
                      >
                        <div>
                          <div className="font-medium text-slate-100">{bw.name}</div>
                          <div className="text-[11px] text-slate-400">
                            {bw.overs} ov · Weakest:{' '}
                            {bw.weakest_phase ? formatPhaseOrInnings(bw.weakest_phase) : '—'}
                          </div>
                        </div>
                        <div className="text-right tabular-nums-mono">
                          <div className="text-sky-300 font-semibold">
                            Econ {bw.economy?.toFixed(2) ?? '—'}
                          </div>
                          <div className="text-[11px] text-slate-400">
                            {bw.wickets} wkts
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </section>

          {/* Evidence-Backed Recommendations Grouped by Category */}
          <section className="cric-card p-5 space-y-4">
            <h3 className="text-base font-semibold text-slate-50 flex items-center gap-2">
              <Lightbulb className="h-4 w-4 text-sky-400" />
              Grouped Tactical Recommendations
            </h3>
            <RecommendationsSection
              recommendations={brief.recommendations}
              suppressedRecommendations={brief.suppressed_recommendations}
              unsupportedGaps={brief.unsupported_gaps}
              unsupportedMetrics={brief.unsupported_metrics}
              correlationDisclaimer={brief.correlation_disclaimer}
              groupedByCategory
              onAddToPlan={handleAddToPlan}
              selectedRecIds={pinnedRecIds}
            />
          </section>
        </div>
      )}

      {/* Module 4 Matchup Planning */}
      <StrategyMatchupSection
        canonicalFormat={(filters.canonicalFormat || 'T20I') as CanonicalFormat}
        gender={(filters.gender || 'male') as GenderParam}
        competition={filters.competition}
        venueId={filters.venueId}
        includeDomestic={filters.includeDomestic}
        includeSuperOver={filters.includeSuperOver}
        ourTeamId={teamAId || undefined}
        opponentTeamId={teamBId || undefined}
        pinnedMatchups={pinnedMatchups}
        onPinMatchup={handlePinMatchup}
      />

      {/* Module 5 Scenario Comparison */}
      <StrategyScenarioSection
        capabilities={capabilities}
        ourTeamId={teamAId || undefined}
        opponentTeamId={teamBId || undefined}
        venueId={filters.venueId}
        competition={filters.competition}
        pinnedSimulations={pinnedSimulations}
        onPinSimulation={handlePinSimulation}
      />

      {/* Module 6 Decision Intelligence */}
      <StrategyDecisionIntelSection
        capabilities={capabilities}
        ourTeamId={teamAId || undefined}
        opponentTeamId={teamBId || undefined}
        venueId={filters.venueId}
        pinnedDecisions={pinnedDecisions}
        onPinDecision={handlePinDecision}
      />

      {/* Strategy Lab SQLite Plan CRUD, Revisions & Comparison */}
      <TacticalPlanWorkspace
        opponentTeamId={teamBId || undefined}
        opponentTeamName={teamBName}
        ourTeamId={teamAId || undefined}
        ourTeamName={teamAName}
        venueId={filters.venueId}
        matchFormat={filters.canonicalFormat || 'T20I'}
        gender={(filters.gender || 'male') as GenderParam}
        competition={filters.competition}
        season={filters.season}
        pinnedRecommendations={pinnedRecs}
        pinnedMatchups={pinnedMatchups}
        pinnedSimulations={pinnedSimulations}
        pinnedDecisions={pinnedDecisions}
        onRemovePinnedRec={(id) =>
          setPinnedRecs((prev) => prev.filter((r) => r.recommendation_id !== id))
        }
        onClearPinnedRecs={() => setPinnedRecs([])}
        onRemovePinnedMatchup={(key) =>
          setPinnedMatchups((prev) => prev.filter((m) => m.key !== key))
        }
        onRemovePinnedSimulation={(key) =>
          setPinnedSimulations((prev) => prev.filter((s) => s.key !== key))
        }
        onRemovePinnedDecision={(key) =>
          setPinnedDecisions((prev) => prev.filter((d) => d.key !== key))
        }
        onClearAllPinned={() => {
          setPinnedMatchups([]);
          setPinnedSimulations([]);
          setPinnedDecisions([]);
        }}
      />
    </div>
  );
}
