import { useCallback, useEffect, useState } from 'react';
import { BrainCircuit, Play, RotateCcw } from 'lucide-react';
import { explainPredictionDecision } from '../../api/explainerApi';
import {
  FORMAT_GROUP_MAP,
  SUPPORTED_FORMATS,
  ballsPerOverFor,
  checkCohortAvailability,
  validateSimulationRequestClient,
  type SimulatorCatalogBundle,
} from '../../api/simulationApi';
import type {
  CanonicalFormat,
  GenderParam,
  ModelRunItem,
  PredictionExplainResponse,
  WhatIfScenarioOverrides,
  WhatIfSimulationRequest,
} from '../../types/api';
import { CardSkeleton, EmptyStateCard } from '../common/StateCards';
import { CohortModelPill, UnsupportedCohortCard, formatProbDeltaPts, formatProbPct, formatScoreDelta } from '../simulator/SimulatorShared';
import {
  BulletNarrativeCard,
  ConfidenceProvenanceBar,
  ContributionWaterfallChart,
  CounterfactualDeltaCard,
  ExplainerErrorCard,
  LimitationsAndGapsPanel,
  SimulatorEstimateBadge,
} from './ExplainerShared';

function buildDefaultState(fmt: CanonicalFormat, gender: GenderParam): WhatIfSimulationRequest {
  const fg = FORMAT_GROUP_MAP[fmt];
  if (fg === 'Test_FC') {
    return {
      canonical_format: fmt,
      gender,
      innings_number: 3,
      current_score: 180,
      overs_completed: 52.0,
      wickets_lost: 4,
      is_team1_batting: true,
      prior_team1_runs: 340,
      prior_team2_runs: 310,
      prior_match_overs: 180.0,
      toss_decision: 'bat',
    };
  }
  if (fmt === 'Hundred') {
    return {
      canonical_format: fmt,
      gender,
      innings_number: 2,
      current_score: 84,
      overs_completed: 12.3,
      balls_completed_override: 63,
      wickets_lost: 3,
      target_runs: 135,
      toss_decision: 'field',
    };
  }
  if (fg === 'ODI_LA') {
    return {
      canonical_format: fmt,
      gender,
      innings_number: 2,
      current_score: 162,
      overs_completed: 31.2,
      wickets_lost: 3,
      target_runs: 278,
      toss_decision: 'field',
    };
  }
  return {
    canonical_format: fmt,
    gender,
    innings_number: 2,
    current_score: 112,
    overs_completed: 14.2,
    wickets_lost: 3,
    target_runs: 168,
    toss_decision: 'field',
  };
}

export function PredictionExplainPanel({
  catalogs,
  models,
  initialFormat = 'T20I',
  initialGender = 'male',
}: {
  catalogs: SimulatorCatalogBundle;
  models: ModelRunItem[];
  initialFormat?: CanonicalFormat;
  initialGender?: GenderParam;
}) {
  const [simReq, setSimReq] = useState<WhatIfSimulationRequest>(() =>
    buildDefaultState(initialFormat, initialGender),
  );
  const [enableCounterfactual, setEnableCounterfactual] = useState(true);
  const [scenario, setScenario] = useState<WhatIfScenarioOverrides>({
    additional_runs: 18,
    wickets_lost_delta: -1,
    overs_delta: 0,
  });
  const [targetClass, setTargetClass] = useState<string>('');
  const [question, setQuestion] = useState<string>('');
  const [data, setData] = useState<PredictionExplainResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [validationMsg, setValidationMsg] = useState<string | null>(null);

  const cohort = checkCohortAvailability(simReq.canonical_format, simReq.gender, models);
  const bpo = ballsPerOverFor(simReq.canonical_format);
  const isTestFc = FORMAT_GROUP_MAP[simReq.canonical_format] === 'Test_FC';
  const genderTeams = catalogs.teams.filter((t) => !t.gender || t.gender === simReq.gender).slice(0, 120);

  const executeExplain = useCallback(
    async (reqToRun: WhatIfSimulationRequest, sc: WhatIfScenarioOverrides | undefined, tCls: string, q: string) => {
      const check = checkCohortAvailability(reqToRun.canonical_format, reqToRun.gender, models);
      if (!check.supported) {
        setData(null);
        setError(null);
        return;
      }
      const clientErr = validateSimulationRequestClient(reqToRun);
      if (clientErr) {
        setValidationMsg(clientErr);
        return;
      }
      setValidationMsg(null);
      setLoading(true);
      setError(null);
      try {
        const res = await explainPredictionDecision({
          simulation: {
            ...reqToRun,
            scenario: sc,
          },
          target_class: tCls.trim() || undefined,
          question: q.trim() || undefined,
        });
        setData(res.data);
      } catch (err) {
        setError(err);
      } finally {
        setLoading(false);
      }
    },
    [models],
  );

  useEffect(() => {
    void executeExplain(
      simReq,
      enableCounterfactual ? scenario : undefined,
      isTestFc ? targetClass : '',
      question,
    );
    // Only auto-trigger on initial mount or format/gender switch; interactive edits use button for batch control
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [simReq.canonical_format, simReq.gender]);

  const handleCohortChange = (fmt: CanonicalFormat, gender: GenderParam) => {
    const next = buildDefaultState(fmt, gender);
    setSimReq(next);
    setTargetClass('');
  };

  return (
    <section aria-label="Prediction Explanation" className="space-y-4">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void executeExplain(
            simReq,
            enableCounterfactual ? scenario : undefined,
            isTestFc ? targetClass : '',
            question,
          );
        }}
        className="cric-card p-5 space-y-4"
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-sky-400/10 pb-3">
          <div className="flex items-center gap-2">
            <BrainCircuit className="h-4 w-4 text-sky-400" />
            <h2 className="text-base font-semibold text-white">Model Prediction &amp; Feature Attribution</h2>
          </div>
          <CohortModelPill modelId={cohort.relevantModels[0]?.model_id} tier={simReq.competition_tier || undefined} bpo={bpo} />
        </div>

        {/* Universal Format & Scoreboard Controls */}
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3">
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Format</span>
            <select
              aria-label="Prediction Format"
              value={simReq.canonical_format}
              onChange={(e) => handleCohortChange(e.target.value as CanonicalFormat, simReq.gender)}
              className="cric-select w-full"
            >
              {SUPPORTED_FORMATS.map((f) => (
                <option key={f} value={f}>{f}</option>
              ))}
            </select>
          </label>

          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Gender</span>
            <select
              aria-label="Prediction Gender"
              value={simReq.gender}
              onChange={(e) => handleCohortChange(simReq.canonical_format, e.target.value as GenderParam)}
              className="cric-select w-full"
            >
              <option value="male">Men&apos;s (male)</option>
              <option value="female">Women&apos;s (female)</option>
            </select>
          </label>

          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Innings</span>
            <input
              type="number"
              min={1}
              max={isTestFc ? 4 : 2}
              value={simReq.innings_number}
              onChange={(e) => setSimReq({ ...simReq, innings_number: Number(e.target.value) || 1 })}
              className="cric-input w-full py-1.5 text-xs"
            />
          </label>

          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Score</span>
            <input
              type="number"
              min={0}
              max={1500}
              value={simReq.current_score}
              onChange={(e) => setSimReq({ ...simReq, current_score: Number(e.target.value) || 0 })}
              className="cric-input w-full py-1.5 text-xs"
            />
          </label>

          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Wickets</span>
            <input
              type="number"
              min={0}
              max={9}
              value={simReq.wickets_lost}
              onChange={(e) => setSimReq({ ...simReq, wickets_lost: Number(e.target.value) || 0 })}
              className="cric-input w-full py-1.5 text-xs"
            />
          </label>

          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Overs ({bpo}b/ov)</span>
            <input
              type="number"
              step="0.1"
              min={0}
              value={simReq.overs_completed}
              onChange={(e) =>
                setSimReq({
                  ...simReq,
                  overs_completed: Number(e.target.value) || 0,
                  balls_completed_override: undefined,
                })
              }
              className="cric-input w-full py-1.5 text-xs"
            />
          </label>
        </div>

        {/* Context & Optional Counterfactual Row */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {!isTestFc && simReq.innings_number === 2 && (
            <label className="space-y-1 text-xs">
              <span className="text-slate-400">Target Runs</span>
              <input
                type="number"
                min={1}
                value={simReq.target_runs ?? ''}
                onChange={(e) =>
                  setSimReq({ ...simReq, target_runs: e.target.value ? Number(e.target.value) : null })
                }
                className="cric-input w-full py-1.5 text-xs"
              />
            </label>
          )}

          {isTestFc && (
            <label className="space-y-1 text-xs">
              <span className="text-slate-400">Attribution Target Outcome</span>
              <select
                value={targetClass}
                onChange={(e) => setTargetClass(e.target.value)}
                className="cric-select w-full"
              >
                <option value="">Default (Batting Side Win)</option>
                <option value="team1_win">team1_win</option>
                <option value="team2_win">team2_win</option>
                <option value="draw">draw</option>
              </select>
            </label>
          )}

          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Batting Team (optional prior)</span>
            <select
              value={simReq.batting_team_id ?? ''}
              onChange={(e) => setSimReq({ ...simReq, batting_team_id: e.target.value || null })}
              className="cric-select w-full"
            >
              <option value="">Neutral Cohort Prior</option>
              {genderTeams.map((t) => (
                <option key={t.team_id} value={t.team_id}>{t.canonical_team_name}</option>
              ))}
            </select>
          </label>

          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Venue (optional prior)</span>
            <select
              value={simReq.venue_id ?? ''}
              onChange={(e) => setSimReq({ ...simReq, venue_id: e.target.value || null })}
              className="cric-select w-full"
            >
              <option value="">Neutral Venue Prior</option>
              {catalogs.venues.slice(0, 120).map((v) => (
                <option key={v.venue_id} value={v.venue_id}>{v.canonical_venue_name}</option>
              ))}
            </select>
          </label>

          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Question Label (optional)</span>
            <input
              type="text"
              placeholder="e.g. Why did chase win prob drop?"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              className="cric-input w-full py-1.5 text-xs"
            />
          </label>
        </div>

        {/* Counterfactual scenario box */}
        <div className="cric-panel p-3.5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-200 cursor-pointer">
              <input
                type="checkbox"
                checked={enableCounterfactual}
                onChange={(e) => setEnableCounterfactual(e.target.checked)}
                className="rounded border-sky-400/30 bg-navy-900 text-electric-500"
              />
              Compare Counterfactual What-If Scenario
            </label>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => handleCohortChange(simReq.canonical_format, simReq.gender)}
                className="inline-flex items-center gap-1 rounded-lg border border-sky-400/20 bg-navy-900 px-2.5 py-1.5 text-xs text-slate-300 hover:text-white"
              >
                <RotateCcw className="h-3 w-3" />
                Reset State
              </button>
              <button
                type="submit"
                disabled={loading || !cohort.supported}
                className="inline-flex items-center gap-1.5 rounded-xl bg-electric-500 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-electric-400 disabled:opacity-50 transition shadow-blue-glow"
              >
                <Play className="h-3.5 w-3.5" />
                Explain Prediction
              </button>
            </div>
          </div>

          {enableCounterfactual && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <label className="space-y-1 text-xs">
                <span className="text-slate-400">Runs Delta (+/-)</span>
                <input
                  type="number"
                  value={scenario.additional_runs ?? 0}
                  onChange={(e) => setScenario({ ...scenario, additional_runs: Number(e.target.value) || 0 })}
                  className="cric-input w-full py-1.5 text-xs"
                />
              </label>
              <label className="space-y-1 text-xs">
                <span className="text-slate-400">Wickets Delta (+/-)</span>
                <input
                  type="number"
                  min={-9}
                  max={9}
                  value={scenario.wickets_lost_delta ?? 0}
                  onChange={(e) => setScenario({ ...scenario, wickets_lost_delta: Number(e.target.value) || 0 })}
                  className="cric-input w-full py-1.5 text-xs"
                />
              </label>
              <label className="space-y-1 text-xs">
                <span className="text-slate-400">Overs Delta (+/-)</span>
                <input
                  type="number"
                  step="0.1"
                  value={scenario.overs_delta ?? 0}
                  onChange={(e) => setScenario({ ...scenario, overs_delta: Number(e.target.value) || 0 })}
                  className="cric-input w-full py-1.5 text-xs"
                />
              </label>
            </div>
          )}
        </div>

        {validationMsg && (
          <p role="alert" className="text-xs text-rose-300 bg-rose-950/30 border border-rose-400/30 rounded-lg px-3 py-2">
            {validationMsg}
          </p>
        )}
      </form>

      {!cohort.supported && (
        <UnsupportedCohortCard
          canonicalFormat={simReq.canonical_format}
          gender={simReq.gender}
          reason={cohort.reason || 'Insufficient historical matches for predictive ML.'}
        />
      )}

      {cohort.supported && loading && <CardSkeleton rows={5} heightClass="h-64" />}

      {cohort.supported && !loading && error !== null && (
        <ExplainerErrorCard
          error={error}
          canonicalFormat={simReq.canonical_format}
          gender={simReq.gender}
          onRetry={() =>
            void executeExplain(
              simReq,
              enableCounterfactual ? scenario : undefined,
              isTestFc ? targetClass : '',
              question,
            )
          }
        />
      )}

      {cohort.supported && !loading && !error && !data && (
        <EmptyStateCard
          title="No Prediction Explanation Loaded"
          message="Submit a match state to compute closed-form feature attributions."
        />
      )}

      {cohort.supported && !loading && !error && data && (
        <div className="space-y-4">
          <BulletNarrativeCard
            title="Prediction Explanation Summary"
            summary={data.summary}
            bullets={data.bullet_points}
            badges={<SimulatorEstimateBadge label="Statistical Model Estimate" />}
          />

          {/* Baseline vs Counterfactual headline metrics */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {data.simulation_result.baseline_prediction.team1_win_probability !== null &&
            data.simulation_result.baseline_prediction.team1_win_probability !== undefined ? (
              <>
                <div className="cric-card p-4">
                  <div className="text-[11px] text-slate-400 uppercase tracking-wider">Team 1 Win Est.</div>
                  <div className="mt-1 text-2xl font-bold text-white tabular-nums-mono">
                    {formatProbPct(data.simulation_result.baseline_prediction.team1_win_probability)}
                  </div>
                </div>
                <div className="cric-card p-4">
                  <div className="text-[11px] text-slate-400 uppercase tracking-wider">Team 2 Win Est.</div>
                  <div className="mt-1 text-2xl font-bold text-white tabular-nums-mono">
                    {formatProbPct(data.simulation_result.baseline_prediction.team2_win_probability)}
                  </div>
                </div>
                <div className="cric-card p-4">
                  <div className="text-[11px] text-slate-400 uppercase tracking-wider">Draw Probability Est.</div>
                  <div className="mt-1 text-2xl font-bold text-sky-300 tabular-nums-mono">
                    {formatProbPct(data.simulation_result.baseline_prediction.draw_probability)}
                  </div>
                </div>
              </>
            ) : (
              <>
                <div className="cric-card p-4">
                  <div className="text-[11px] text-slate-400 uppercase tracking-wider">Batting Win Prob Est.</div>
                  <div className="mt-1 text-2xl font-bold text-white tabular-nums-mono">
                    {formatProbPct(data.simulation_result.baseline_prediction.batting_team_win_probability)}
                  </div>
                  {data.simulation_result.scenario_comparison?.batting_team_win_prob_delta !== null &&
                    data.simulation_result.scenario_comparison?.batting_team_win_prob_delta !== undefined && (
                      <div className="text-xs text-sky-300 mt-1 tabular-nums-mono">
                        Counterfactual:{' '}
                        {formatProbDeltaPts(data.simulation_result.scenario_comparison.batting_team_win_prob_delta)}
                      </div>
                    )}
                </div>

                <div className="cric-card p-4">
                  <div className="text-[11px] text-slate-400 uppercase tracking-wider">Projected Score (Mean)</div>
                  <div className="mt-1 text-2xl font-bold text-white tabular-nums-mono">
                    {data.simulation_result.baseline_prediction.projected_score_mean !== null &&
                    data.simulation_result.baseline_prediction.projected_score_mean !== undefined
                      ? data.simulation_result.baseline_prediction.projected_score_mean.toFixed(1)
                      : 'N/A (2nd Inn Chase)'}
                  </div>
                  {data.simulation_result.scenario_comparison?.projected_score_delta !== null &&
                    data.simulation_result.scenario_comparison?.projected_score_delta !== undefined && (
                      <div className="text-xs text-sky-300 mt-1 tabular-nums-mono">
                        Delta: {formatScoreDelta(data.simulation_result.scenario_comparison.projected_score_delta)} runs
                      </div>
                    )}
                </div>

                <div className="cric-card p-4">
                  <div className="text-[11px] text-slate-400 uppercase tracking-wider">Uncertainty Interval (P25–P75)</div>
                  <div className="mt-1 text-lg font-bold text-sky-200 tabular-nums-mono">
                    {data.simulation_result.baseline_prediction.projected_score_p25 !== null &&
                    data.simulation_result.baseline_prediction.projected_score_p25 !== undefined
                      ? `${data.simulation_result.baseline_prediction.projected_score_p25.toFixed(0)} – ${data.simulation_result.baseline_prediction.projected_score_p75?.toFixed(0)}`
                      : 'Calibrated Classifier'}
                  </div>
                  <div className="text-[11px] text-slate-400 mt-1">
                    {data.attribution_result.feature_fallbacks.length > 0
                      ? `${data.attribution_result.feature_fallbacks.length} fallback notice(s)`
                      : 'Causal priors hydrated'}
                  </div>
                </div>
              </>
            )}
          </div>

          {/* Exact attribution charts per active model */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
            {data.attribution_result.model_explanations.map((me) => (
              <ContributionWaterfallChart key={`${me.model_id}-${me.target_class || 'main'}`} explanation={me} />
            ))}
          </div>

          {/* Counterfactual diffs if present */}
          {data.attribution_result.counterfactual_explanations.map((cf) => (
            <CounterfactualDeltaCard key={`cf-${cf.model_id}-${cf.target_class || 'main'}`} counterfactual={cf} />
          ))}

          {/* Model metadata & fallbacks */}
          {data.model_metadata.length > 0 && (
            <div className="cric-card p-5 space-y-3">
              <h4 className="text-sm font-semibold text-white">Active Registered Model Metadata &amp; Splits</h4>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                {data.model_metadata.map((m, idx) => (
                  <div key={String(m.model_id || idx)} className="cric-panel p-3.5 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-sky-300">{String(m.model_id)}</span>
                      <span className="rounded-full bg-navy-900 px-2 py-0.5 text-[10px] text-slate-300">
                        v{String(m.model_version || '1.0')}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-400">
                      Train: {String(m.train_period || '—')} · Val: {String(m.val_period || '—')} · Test: {String(m.test_period || '—')}
                    </div>
                    {typeof m.limitations === 'string' && (
                      <p className="text-[11px] text-slate-400 leading-relaxed">{m.limitations}</p>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          <ConfidenceProvenanceBar provenance={data.provenance} sampleLabel={`${data.attribution_result.balls_per_over}-ball overs`} />
          <LimitationsAndGapsPanel limitations={data.limitations} unsupportedGaps={data.unsupported_gaps} />
        </div>
      )}
    </section>
  );
}
