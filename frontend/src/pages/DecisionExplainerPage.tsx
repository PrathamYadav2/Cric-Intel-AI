import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  BrainCircuit,
  Compass,
  FlaskConical,
  History,
  MapPin,
  Shield,
  Swords,
  UserSquare2,
} from 'lucide-react';
import { fetchSeasons } from '../api/dashboardApi';
import {
  fetchRegisteredModels,
  fetchSimulatorCatalogs,
  type SimulatorCatalogBundle,
} from '../api/simulationApi';
import {
  ExactAttributionBadge,
  HeuristicProxyBadge,
  ObservedBadge,
  SimulatorEstimateBadge,
} from '../components/explainer/ExplainerShared';
import { HistoricalReviewPanel } from '../components/explainer/HistoricalReviewPanel';
import { MatchDecisionPanel } from '../components/explainer/MatchDecisionPanel';
import {
  MatchupExplainPanel,
  PlayerExplainPanel,
} from '../components/explainer/PlayerAndMatchupPanels';
import { PredictionExplainPanel } from '../components/explainer/PredictionExplainPanel';
import {
  StrategyExplainPanel,
  TeamExplainPanel,
  VenueExplainPanel,
} from '../components/explainer/TeamVenueStrategyPanels';
import { ErrorStateCard } from '../components/common/StateCards';
import { useGlobalFilters } from '../context/FiltersContext';
import type { ModelRunItem } from '../types/api';

type ExplainerTabId =
  | 'prediction'
  | 'match-decision'
  | 'historical-review'
  | 'player'
  | 'matchup'
  | 'team'
  | 'venue'
  | 'strategy';

const EXPLAINER_TABS: Array<{ id: ExplainerTabId; label: string; icon: typeof BrainCircuit }> = [
  { id: 'prediction', label: 'Prediction', icon: BrainCircuit },
  { id: 'match-decision', label: 'Match Decision', icon: FlaskConical },
  { id: 'historical-review', label: 'Historical Review', icon: History },
  { id: 'player', label: 'Player', icon: UserSquare2 },
  { id: 'matchup', label: 'Matchup', icon: Swords },
  { id: 'team', label: 'Team', icon: Shield },
  { id: 'venue', label: 'Venue', icon: MapPin },
  { id: 'strategy', label: 'Strategy', icon: Compass },
];

const EMPTY_CATALOGS: SimulatorCatalogBundle = {
  competitions: [],
  teams: [],
  venues: [],
};

export function DecisionExplainerPage() {
  const { filters } = useGlobalFilters();
  const [searchParams, setSearchParams] = useSearchParams();

  const rawTab = searchParams.get('tab') as ExplainerTabId | null;
  const activeTab: ExplainerTabId =
    rawTab && EXPLAINER_TABS.some((t) => t.id === rawTab) ? rawTab : 'prediction';

  const [catalogs, setCatalogs] = useState<SimulatorCatalogBundle>(EMPTY_CATALOGS);
  const [models, setModels] = useState<ModelRunItem[]>([]);
  const [seasons, setSeasons] = useState<string[]>([]);
  const [bootError, setBootError] = useState<string | null>(null);
  const [bootNonce, setBootNonce] = useState(0);

  useEffect(() => {
    const ac = new AbortController();
    setBootError(null);
    const initFormat = filters.canonicalFormat || 'T20I';
    const initGender = filters.gender || 'male';
    Promise.all([
      fetchSimulatorCatalogs(initFormat, initGender, ac.signal),
      fetchRegisteredModels(undefined, ac.signal),
      fetchSeasons({ scope: 'universal', includeDomestic: true }, ac.signal).catch(() => ({ data: [] })),
    ])
      .then(([catRes, modRes, seasRes]) => {
        if (ac.signal.aborted) return;
        setCatalogs(catRes);
        setModels(modRes.data || []);
        setSeasons((seasRes.data || []).map((s) => s.season));
      })
      .catch((err) => {
        if (!ac.signal.aborted) {
          setBootError(err instanceof Error ? err.message : 'Unable to load explainer metadata catalogs.');
        }
      });
    return () => ac.abort();
  }, [bootNonce, filters.canonicalFormat, filters.gender]);

  const setActiveTab = (tabId: ExplainerTabId) => {
    const next = new URLSearchParams(searchParams);
    next.set('tab', tabId);
    setSearchParams(next, { replace: true });
  };

  return (
    <div className="space-y-5 max-w-[1480px] mx-auto">
      {/* Header Card */}
      <header className="cric-card p-5 sm:p-6 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="space-y-1.5">
            <div className="inline-flex items-center gap-2 rounded-full border border-sky-400/30 bg-sky-500/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-sky-300">
              <BrainCircuit className="h-3.5 w-3.5" />
              Module 6 · AI Cricket Decision Explainer
            </div>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-white">
              AI Decision Explainer &amp; Evidence Attribution
            </h1>
            <p className="text-xs sm:text-sm text-slate-400 max-w-3xl leading-relaxed">
              Transparent mathematical feature attribution for Phase 5 predictive models paired with universal Modules 2–5
              analytical evidence across Men&apos;s and Women&apos;s Test, First-Class, ODI, List-A, T20I, T20, and 5-ball Hundred cricket.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <ObservedBadge />
            <SimulatorEstimateBadge />
            <ExactAttributionBadge />
            <HeuristicProxyBadge />
          </div>
        </div>

        {/* 8-Section Navigation Tabs */}
        <div
          role="tablist"
          aria-label="Decision Explainer sections"
          className="flex flex-wrap gap-1.5 pt-2 border-t border-sky-400/10"
        >
          {EXPLAINER_TABS.map((tab) => {
            const Icon = tab.icon;
            const selected = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => setActiveTab(tab.id)}
                className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold transition border ${
                  selected
                    ? 'border-electric-400 bg-electric-500/20 text-white shadow-blue-glow'
                    : 'border-sky-400/15 bg-navy-950/75 text-slate-400 hover:border-sky-400/35 hover:text-slate-100'
                }`}
              >
                <Icon className={`h-3.5 w-3.5 ${selected ? 'text-sky-300' : 'text-slate-500'}`} />
                {tab.label}
              </button>
            );
          })}
        </div>
      </header>

      {bootError && (
        <ErrorStateCard
          title="Metadata catalog warning"
          message={bootError}
          onRetry={() => setBootNonce((n) => n + 1)}
        />
      )}

      {/* Active Section Panel */}
      {activeTab === 'prediction' && (
        <PredictionExplainPanel
          catalogs={catalogs}
          models={models}
          initialFormat={filters.canonicalFormat || 'T20I'}
          initialGender={filters.gender || 'male'}
        />
      )}
      {activeTab === 'match-decision' && (
        <MatchDecisionPanel catalogs={catalogs} models={models} />
      )}
      {activeTab === 'historical-review' && <HistoricalReviewPanel />}
      {activeTab === 'player' && <PlayerExplainPanel catalogs={catalogs} seasons={seasons} />}
      {activeTab === 'matchup' && <MatchupExplainPanel catalogs={catalogs} seasons={seasons} />}
      {activeTab === 'team' && <TeamExplainPanel catalogs={catalogs} seasons={seasons} />}
      {activeTab === 'venue' && <VenueExplainPanel catalogs={catalogs} seasons={seasons} />}
      {activeTab === 'strategy' && <StrategyExplainPanel />}
    </div>
  );
}
