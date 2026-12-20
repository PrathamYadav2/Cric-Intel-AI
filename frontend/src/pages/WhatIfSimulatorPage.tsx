import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  BookOpen,
  FlaskConical,
  GitCompare,
  Grid3X3,
  SlidersHorizontal,
} from 'lucide-react';
import {
  FORMAT_GROUP_MAP,
  SUPPORTED_FORMATS,
  type SimulatorCatalogBundle,
  checkCohortAvailability,
  fetchRegisteredModels,
  fetchSimulatorCatalogs,
  legalBallsToOversNumber,
  runWhatIfSimulation,
  validateSimulationRequestClient,
} from '../api/simulationApi';
import { ChaseSensitivityGridSection } from '../components/simulator/ChaseSensitivityGridSection';
import { MatchSituationSection } from '../components/simulator/MatchSituationSection';
import { ModelEvidenceSection } from '../components/simulator/ModelEvidenceSection';
import { ScenarioComparatorSection } from '../components/simulator/ScenarioComparatorSection';
import {
  CohortModelPill,
  SimulatorEstimateBadge,
  SimulatorLoadingGrid,
  UnsupportedCohortCard,
} from '../components/simulator/SimulatorShared';
import { TacticalImpactSection } from '../components/simulator/TacticalImpactSection';
import type {
  CanonicalFormat,
  GenderParam,
  MatchSimulationPresetResponse,
  ModelRunItem,
  WhatIfSimulationRequest,
  WhatIfSimulationResponse,
} from '../types/api';

type SimulatorTabId = 'compare' | 'chase-grid' | 'tactical' | 'evidence';

const EMPTY_CATALOGS: SimulatorCatalogBundle = {
  competitions: [],
  teams: [],
  venues: [],
};

function defaultStateForCohort(
  canonical_format: CanonicalFormat,
  gender: GenderParam,
): WhatIfSimulationRequest {
  const fg = FORMAT_GROUP_MAP[canonical_format];
  if (fg === 'Test_FC') {
    return {
      canonical_format,
      gender,
      innings_number: 3,
      current_score: 165,
      overs_completed: 48.0,
      wickets_lost: 4,
      is_team1_batting: true,
      prior_team1_runs: 310,
      prior_team2_runs: 280,
      prior_match_overs: 175.0,
      toss_decision: 'bat',
    };
  }
  if (canonical_format === 'Hundred') {
    return {
      canonical_format,
      gender,
      innings_number: 2,
      current_score: 68,
      overs_completed: 10.2,
      balls_completed_override: 52,
      wickets_lost: 3,
      target_runs: 140,
      toss_decision: 'field',
    };
  }
  if (fg === 'ODI_LA') {
    return {
      canonical_format,
      gender,
      innings_number: 2,
      current_score: 145,
      overs_completed: 27.3,
      wickets_lost: 3,
      target_runs: 275,
      toss_decision: 'field',
    };
  }
  return {
    canonical_format,
    gender,
    innings_number: 2,
    current_score: 95,
    overs_completed: 11.3,
    wickets_lost: 3,
    target_runs: 175,
    toss_decision: 'field',
  };
}

export function WhatIfSimulatorPage() {
  const [request, setRequest] = useState<WhatIfSimulationRequest>(() =>
    defaultStateForCohort('T20I', 'male'),
  );
  const [activeTab, setActiveTab] = useState<SimulatorTabId>('compare');

  const [models, setModels] = useState<ModelRunItem[]>([]);
  const [catalogs, setCatalogs] = useState<SimulatorCatalogBundle>(EMPTY_CATALOGS);
  const [simulation, setSimulation] = useState<WhatIfSimulationResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<unknown>(null);

  const cohortCheck = useMemo(
    () => checkCohortAvailability(request.canonical_format, request.gender, models),
    [request.canonical_format, request.gender, models],
  );

  const validationError = useMemo(
    () => validateSimulationRequestClient(request),
    [request],
  );

  // Load model registry once on mount
  useEffect(() => {
    const ac = new AbortController();
    fetchRegisteredModels(undefined, ac.signal)
      .then((res) => {
        if (!ac.signal.aborted) setModels(res.data);
      })
      .catch(() => {
        // Handled cleanly via subsequent API errors if backend unreachable
      });
    return () => ac.abort();
  }, []);

  // Load dynamic format/gender catalogs whenever cohort changes
  useEffect(() => {
    const ac = new AbortController();
    fetchSimulatorCatalogs(request.canonical_format, request.gender, ac.signal)
      .then((bundle) => {
        if (!ac.signal.aborted) setCatalogs(bundle);
      })
      .catch(() => {
        if (!ac.signal.aborted) setCatalogs(EMPTY_CATALOGS);
      });
    return () => ac.abort();
  }, [request.canonical_format, request.gender]);

  const executeBaseline = useCallback(
    async (reqPayload: WhatIfSimulationRequest, signal?: AbortSignal) => {
      const cohort = checkCohortAvailability(reqPayload.canonical_format, reqPayload.gender, models);
      if (!cohort.supported) {
        setSimulation(null);
        setError(null);
        return;
      }
      const vErr = validateSimulationRequestClient(reqPayload);
      if (vErr) return;

      setLoading(true);
      setError(null);
      try {
        const res = await runWhatIfSimulation(reqPayload, signal);
        if (!signal?.aborted) setSimulation(res.data);
      } catch (err) {
        if (!signal?.aborted) setError(err);
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [models],
  );

  // Run initial baseline simulation cleanly on initial mount & cohort change only
  useEffect(() => {
    const ac = new AbortController();
    void executeBaseline(request, ac.signal);
    return () => ac.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [request.canonical_format, request.gender, cohortCheck.supported]);

  function handleSelectCohort(nextFmt: CanonicalFormat, nextGender: GenderParam) {
    setError(null);
    setSimulation(null);
    setRequest(defaultStateForCohort(nextFmt, nextGender));
  }

  function handlePresetLoaded(preset: MatchSimulationPresetResponse) {
    setRequest(preset.simulation_request);
    void executeBaseline(preset.simulation_request);
  }

  function handleSwitchToChase() {
    const next: WhatIfSimulationRequest = {
      ...request,
      innings_number: 2,
      target_runs: request.target_runs ?? Math.max(request.current_score + 45, 170),
      overs_completed:
        request.canonical_format === 'Hundred' && request.balls_completed_override != null
          ? legalBallsToOversNumber(request.balls_completed_override, 5)
          : request.overs_completed,
    };
    setRequest(next);
    void executeBaseline(next);
  }

  const tabs: Array<{
    id: SimulatorTabId;
    label: string;
    icon: React.ComponentType<{ className?: string }>;
  }> = [
    { id: 'compare', label: 'Scenario Comparison', icon: GitCompare },
    { id: 'chase-grid', label: 'Chase Sensitivity Grid', icon: Grid3X3 },
    { id: 'tactical', label: 'Tactical Impact (Proxy)', icon: FlaskConical },
    { id: 'evidence', label: 'Model Evidence & Registry', icon: BookOpen },
  ];

  return (
    <div className="space-y-5">
      {/* Universal Header + Cohort Controls */}
      <header className="cric-card p-5 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <SlidersHorizontal className="h-5 w-5 text-electric-400" />
              <h1 className="text-xl font-bold tracking-tight text-white">
                What-If Simulator
              </h1>
              <SimulatorEstimateBadge label="Universal Match Simulator · ML" />
            </div>
            <p className="text-xs text-slate-400 max-w-3xl leading-relaxed">
              Multi-format scenario analysis across Men&apos;s and Women&apos;s international, franchise, and domestic cricket using ball-accurate overs arithmetic and calibrated Phase 5 models.
            </p>
          </div>

          <CohortModelPill
            modelId={cohortCheck.relevantModels[0]?.model_id}
            tier={simulation?.competition_tier}
            bpo={request.canonical_format === 'Hundred' ? 5 : 6}
          />
        </div>

        {/* Dynamic Format & Gender Bar */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 border-t border-sky-400/10 pt-3.5">
          <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Cricket Format Selector">
            {SUPPORTED_FORMATS.map((fmt) => {
              const active = request.canonical_format === fmt;
              return (
                <button
                  key={fmt}
                  type="button"
                  onClick={() => handleSelectCohort(fmt, request.gender)}
                  className={`rounded-lg px-3 py-1.5 text-xs font-medium border transition ${
                    active
                      ? 'border-electric-400/60 bg-electric-500/20 text-white shadow-blue-glow'
                      : 'border-sky-400/15 bg-navy-950 text-slate-300 hover:border-sky-400/35 hover:text-white'
                  }`}
                >
                  {fmt}
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-1.5" role="group" aria-label="Gender Selector">
            {(['male', 'female'] as GenderParam[]).map((g) => {
              const active = request.gender === g;
              return (
                <button
                  key={g}
                  type="button"
                  onClick={() => handleSelectCohort(request.canonical_format, g)}
                  className={`rounded-lg px-3 py-1.5 text-xs font-medium border capitalize transition ${
                    active
                      ? 'border-sky-400/50 bg-sky-500/20 text-sky-100'
                      : 'border-sky-400/15 bg-navy-950 text-slate-300 hover:text-white'
                  }`}
                >
                  {g === 'male' ? "Men's" : "Women's"}
                </button>
              );
            })}
          </div>
        </div>
      </header>

      {/* Unsupported Cohort Blocker (e.g. Women's Test / First-Class) */}
      {!cohortCheck.supported && (
        <UnsupportedCohortCard
          canonicalFormat={request.canonical_format}
          gender={request.gender}
          reason={
            cohortCheck.reason ||
            'Insufficient training volume for predictive simulation in this cohort.'
          }
        />
      )}

      {/* Sections A + D (Test) + E (Hundred) */}
      <MatchSituationSection
        request={request}
        onChangeRequest={setRequest}
        onRunSimulation={() => void executeBaseline(request)}
        simulation={simulation}
        loading={loading}
        error={error}
        validationError={validationError}
        cohortSupported={cohortCheck.supported}
        catalogs={catalogs}
        activeModels={cohortCheck.relevantModels}
        onPresetLoaded={handlePresetLoaded}
      />

      {loading && !simulation && cohortCheck.supported && <SimulatorLoadingGrid />}

      {/* Sub-module Tabs: B (Compare) · C (Chase Grid) · F (Tactical Proxy) · G (Model Evidence) */}
      <nav aria-label="What-If Simulator Analysis Modules" className="flex flex-wrap gap-2">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`inline-flex items-center gap-2 rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
                isActive
                  ? 'border-electric-400/55 bg-electric-500/20 text-white shadow-blue-glow'
                  : 'border-sky-400/15 bg-navy-900/75 text-slate-300 hover:border-sky-400/35 hover:text-white'
              }`}
            >
              <Icon className="h-3.5 w-3.5 text-sky-400" />
              {tab.label}
            </button>
          );
        })}
      </nav>

      {activeTab === 'compare' && (
        <ScenarioComparatorSection
          baseline={request}
          cohortSupported={cohortCheck.supported}
        />
      )}

      {activeTab === 'chase-grid' && (
        <ChaseSensitivityGridSection
          baseline={request}
          cohortSupported={cohortCheck.supported}
          onSwitchToChase={handleSwitchToChase}
        />
      )}

      {activeTab === 'tactical' && (
        <TacticalImpactSection
          baseline={request}
          cohortSupported={cohortCheck.supported}
          catalogs={catalogs}
        />
      )}

      {activeTab === 'evidence' && (
        <ModelEvidenceSection
          models={models}
          activeCohortModels={cohortCheck.relevantModels}
          lastSimulation={simulation}
          cohortSupported={cohortCheck.supported}
          cohortReason={cohortCheck.reason}
        />
      )}
    </div>
  );
}
