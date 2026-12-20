import { FeaturedMatchCard } from '../components/dashboard/FeaturedMatchCard';
import { FilterBar } from '../components/dashboard/FilterBar';
import { HeroBanner } from '../components/dashboard/HeroBanner';
import { KeyCricketOverview } from '../components/dashboard/KeyCricketOverview';
import { QuickToolsCard } from '../components/dashboard/QuickToolsCard';
import { RecentInsightsCard } from '../components/dashboard/RecentInsightsCard';
import { ScoreProjectionCard } from '../components/dashboard/ScoreProjectionCard';
import { TournamentExplorerCard } from '../components/dashboard/TournamentExplorerCard';
import { WinProbabilityCard } from '../components/dashboard/WinProbabilityCard';
import { ErrorStateCard } from '../components/common/StateCards';
import { useGlobalFilters } from '../context/FiltersContext';
import { useDashboardData } from '../hooks/useDashboardData';

export function DashboardPage() {
  const { healthError, refreshHealth } = useGlobalFilters();
  const data = useDashboardData();

  const featuredWinnerOrTeam =
    data.matchDetail?.outcome.canonical_winner_name ??
    data.matchDetail?.teams[0]?.canonical_team_name ??
    null;

  return (
    <div className="space-y-4">
      {healthError && (
        <ErrorStateCard
          title="FastAPI backend connection issue"
          message={`${healthError}. Ensure uvicorn src.api.main:app is running on http://127.0.0.1:8000.`}
          onRetry={() => {
            refreshHealth();
            data.retryAll();
          }}
        />
      )}

      {/* 1. Hero Banner */}
      <HeroBanner
        formats={data.formats}
        genders={data.genders}
        activeModelsCount={data.activeModelsCount}
        loading={data.discoveryLoading}
      />

      {/* 2. Global Scope & Format Filters */}
      <FilterBar
        formats={data.formats}
        competitions={data.filterCompetitions}
        seasons={data.seasons}
      />

      {/* 3. Main Analytics Row: Featured Match + Win Probability + Score Projection */}
      <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-[1.28fr_0.9fr_1.02fr] gap-4 items-stretch">
        <div className="lg:col-span-2 xl:col-span-1">
          <FeaturedMatchCard
            matches={data.matches}
            selectedMatchId={data.selectedMatchId}
            onSelectMatch={data.setSelectedMatchId}
            detail={data.matchDetail}
            scorecard={data.matchScorecard}
            loading={data.cohortLoading || data.matchLoading}
            error={data.cohortError || data.matchError}
            onRetry={data.retryAll}
          />
        </div>

        <div>
          <WinProbabilityCard
            simulation={data.simulation}
            battingTeamName={data.simMeta.battingTeamName}
            bowlingTeamName={data.simMeta.bowlingTeamName}
            stateSummary={data.simMeta.stateSummary}
            loading={data.cohortLoading || data.matchLoading}
            error={data.simError}
            unsupportedReason={data.simUnsupportedReason}
          />
        </div>

        <div>
          <ScoreProjectionCard
            inn1Simulation={data.simulation}
            actualInn1Score={data.simMeta.actualInn1Score}
            venuePhases={data.venuePhases}
            venueName={data.matchDetail?.venue.canonical_venue_name ?? null}
            loading={data.cohortLoading || data.matchLoading}
            unsupportedReason={data.simUnsupportedReason}
          />
        </div>
      </div>

      {/* 4. Key Cricket Overview (4 Compact KPI Cards + Teams / Venues / Players) */}
      <KeyCricketOverview
        formats={data.formats}
        totalCompetitionsCount={data.totalCompetitionsCount}
        totalPlayersCount={data.totalPlayersCount}
        teams={data.teams}
        venues={data.venues}
        players={data.players}
        loading={data.cohortLoading || data.discoveryLoading}
      />

      {/* 5. Recent Insights & Quick Tools */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-stretch">
        <div className="xl:col-span-7">
          <RecentInsightsCard
            featuredTeamName={featuredWinnerOrTeam}
            featuredVenueName={data.matchDetail?.venue.canonical_venue_name ?? null}
            teamInsight={data.teamInsight}
            venueInsight={data.venueInsight}
            practiceProgress={data.practiceProgress}
            tacticalPlans={data.tacticalPlans}
            loading={data.cohortLoading || data.matchLoading}
          />
        </div>
        <div className="xl:col-span-5">
          <QuickToolsCard
            activeModelsCount={data.activeModelsCount}
            totalCompetitions={data.totalCompetitionsCount}
          />
        </div>
      </div>

      {/* 6. Horizontal Tournament Explorer Strip */}
      <TournamentExplorerCard
        competitions={data.explorerComps}
        total={data.explorerTotal}
        page={data.compPage}
        pageSize={6}
        onPageChange={data.setCompPage}
        loading={data.compLoading}
      />
    </div>
  );
}
