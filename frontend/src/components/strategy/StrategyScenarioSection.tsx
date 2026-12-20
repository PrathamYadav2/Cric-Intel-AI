import { Activity, AlertTriangle, BookmarkCheck, BookmarkPlus } from 'lucide-react';
import { useState } from 'react';
import {
  ballsPerOverFor,
  compareWhatIfScenarios,
  evaluateTacticalImpact,
} from '../../api/simulationApi';
import type { FormatTacticalCapabilities, PinnedSimulationSnapshot } from '../../api/strategyApi';
import type {
  CanonicalFormat,
  CompareScenariosResponse,
  GenderParam,
  TacticalImpactResponse,
} from '../../types/api';

export function StrategyScenarioSection({
  capabilities,
  ourTeamId,
  opponentTeamId,
  venueId,
  competition,
  pinnedSimulations,
  onPinSimulation,
}: {
  capabilities: FormatTacticalCapabilities;
  ourTeamId?: string;
  opponentTeamId?: string;
  venueId?: string;
  competition?: string;
  pinnedSimulations: PinnedSimulationSnapshot[];
  onPinSimulation: (snap: PinnedSimulationSnapshot) => void;
}) {
  const fmt = capabilities.canonical_format as CanonicalFormat;
  const gender = capabilities.gender as GenderParam;
  const bpo = ballsPerOverFor(fmt);

  const [inningsNumber, setInningsNumber] = useState<number>(capabilities.is_multi_innings ? 3 : 2);
  const [score, setScore] = useState<number>(capabilities.is_multi_innings ? 130 : fmt === 'ODI' ? 145 : 88);
  const [wickets, setWickets] = useState<number>(3);
  const [overs, setOvers] = useState<number>(capabilities.is_multi_innings ? 40 : fmt === 'ODI' ? 25 : 10);
  const [target, setTarget] = useState<string>(capabilities.is_multi_innings ? '' : fmt === 'ODI' ? '275' : '175');

  const [compareRes, setCompareRes] = useState<CompareScenariosResponse | null>(null);
  const [proxyRes, setProxyRes] = useState<TacticalImpactResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const buildBaseReq = () => ({
    scope: 'universal' as const,
    canonical_format: fmt,
    gender,
    innings_number: inningsNumber,
    current_score: score,
    overs_completed: overs,
    wickets_lost: wickets,
    target_runs: target.trim() ? Number(target) : null,
    batting_team_id: ourTeamId || null,
    bowling_team_id: opponentTeamId || null,
    venue_id: venueId || null,
    competition: competition || null,
    prior_team1_runs: capabilities.is_multi_innings && inningsNumber >= 3 ? 290 : 0,
    prior_team2_runs: capabilities.is_multi_innings && inningsNumber >= 3 ? 265 : 0,
    prior_match_overs: capabilities.is_multi_innings && inningsNumber >= 3 ? 170 : 0,
  });

  const handleRunCompare = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await compareWhatIfScenarios({
        baseline: buildBaseReq(),
        scenarios: [
          {
            name: 'Attack Powerplay / Push Tempo (+16 runs, +1 wkt)',
            overrides: { additional_runs: 16, wickets_lost_delta: 1 },
          },
          {
            name: 'Bowling Squeeze (+0 runs, +2 wkts)',
            overrides: { additional_runs: 0, wickets_lost_delta: 2 },
          },
        ],
      });
      setCompareRes(res.data);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to evaluate scenarios.');
    } finally {
      setLoading(false);
    }
  };

  const handleRunProxy = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await evaluateTacticalImpact({
        mode: 'bowling_strategy',
        baseline: buildBaseReq(),
        bowler_id: gender === 'female' ? 'be150fc8' : '14f96089',
        allocated_overs: fmt === 'ODI' || fmt === 'List-A' ? 6 : 3,
      });
      setProxyRes(res.data);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to compute heuristic tactical impact.');
    } finally {
      setLoading(false);
    }
  };

  const snapKey = `sim:${fmt}:${gender}:${inningsNumber}:${score}:${wickets}:${overs}:${target}`;
  const pinnedAlready = pinnedSimulations.some((s) => s.key === snapKey);

  return (
    <section id="strategy-scenarios-section" className="cric-card p-5 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-sky-400/10 pb-3">
        <div>
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <Activity className="h-4 w-4 text-sky-400" />
            Scenario Comparison &amp; Score Projections (Module 5 Integration)
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Evaluate calibrated baseline vs counterfactual tactical scenarios ({fmt}, {bpo}-ball overs). Outputs remain calibrated estimates, never deterministic guarantees.
          </p>
        </div>
        <span className="inline-flex items-center rounded-full border border-sky-400/30 bg-sky-500/15 px-2.5 py-0.5 text-[10px] font-semibold uppercase text-sky-200">
          Model Estimates &amp; Heuristic Proxies
        </span>
      </div>

      {!capabilities.predictive_model_supported && (
        <div className="rounded-xl border border-amber-400/35 bg-amber-950/25 p-4 flex items-start gap-3">
          <AlertTriangle className="h-4 w-4 text-amber-300 shrink-0 mt-0.5" />
          <div className="space-y-1 text-xs">
            <div className="font-semibold text-amber-200">
              Predictive Cohort Blocked: UNSUPPORTED_MODEL_COHORT
            </div>
            <p className="text-amber-100/85 leading-relaxed">{capabilities.predictive_block_reason}</p>
          </div>
        </div>
      )}

      {/* Inputs */}
      <div className="grid grid-cols-2 sm:grid-cols-6 gap-2.5 items-end">
        <label className="space-y-1 text-[11px] text-slate-300">
          <span>Innings</span>
          <select
            value={inningsNumber}
            onChange={(e) => setInningsNumber(Number(e.target.value))}
            className="cric-select w-full text-xs"
          >
            {(capabilities.is_multi_innings ? [1, 2, 3, 4] : [1, 2]).map((n) => (
              <option key={n} value={n}>
                Innings {n}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-[11px] text-slate-300">
          <span>Runs</span>
          <input
            type="number"
            min={0}
            value={score}
            onChange={(e) => setScore(Number(e.target.value))}
            className="cric-input w-full text-xs tabular-nums-mono"
          />
        </label>
        <label className="space-y-1 text-[11px] text-slate-300">
          <span>Wickets</span>
          <input
            type="number"
            min={0}
            max={9}
            value={wickets}
            onChange={(e) => setWickets(Number(e.target.value))}
            className="cric-input w-full text-xs tabular-nums-mono"
          />
        </label>
        <label className="space-y-1 text-[11px] text-slate-300">
          <span>Overs ({bpo}b)</span>
          <input
            type="number"
            min={0}
            step="0.1"
            value={overs}
            onChange={(e) => setOvers(Number(e.target.value))}
            className="cric-input w-full text-xs tabular-nums-mono"
          />
        </label>
        <label className="space-y-1 text-[11px] text-slate-300">
          <span>Target (opt)</span>
          <input
            type="number"
            min={1}
            placeholder="Inn 2 target"
            value={target}
            onChange={(e) => setTarget(e.target.value)}
            className="cric-input w-full text-xs tabular-nums-mono"
          />
        </label>
        <div className="flex flex-col gap-1.5">
          <button
            type="button"
            disabled={!capabilities.predictive_model_supported || loading}
            onClick={() => void handleRunCompare()}
            className="rounded-xl bg-electric-500 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-electric-400 disabled:opacity-40"
          >
            Run Scenarios
          </button>
          <button
            type="button"
            disabled={!capabilities.predictive_model_supported || loading}
            onClick={() => void handleRunProxy()}
            className="rounded-xl border border-amber-400/30 bg-amber-500/10 px-3 py-1.5 text-[11px] font-medium text-amber-200 hover:bg-amber-500/20 disabled:opacity-40"
          >
            Heuristic Impact Proxy
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="rounded-lg border border-rose-400/30 bg-rose-500/15 px-3 py-2 text-xs text-rose-200">
          {errorMsg}
        </div>
      )}

      {compareRes && (
        <div className="cric-panel p-4 space-y-3 border border-sky-400/15">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs font-semibold text-white">
              Baseline vs Counterfactual Estimates ({compareRes.canonical_format}, {compareRes.balls_per_over}b/ov)
            </div>
            <button
              type="button"
              onClick={() => {
                const bWin =
                  compareRes.baseline_prediction.batting_team_win_probability ??
                  compareRes.baseline_prediction.team1_win_probability ??
                  null;
                const firstSc = compareRes.scenarios[0];
                const scWin =
                  firstSc?.scenario_prediction?.batting_team_win_probability ??
                  firstSc?.scenario_prediction?.team1_win_probability ??
                  null;
                onPinSimulation({
                  key: snapKey,
                  title: `${fmt} Scenario (${score}/${wickets} in ${overs} ov)`,
                  format: fmt,
                  gender,
                  baseline_win_pct: bWin != null ? Number((bWin * 100).toFixed(1)) : null,
                  scenario_win_pct: scWin != null ? Number((scWin * 100).toFixed(1)) : null,
                  score_delta: firstSc?.projected_score_delta ?? null,
                  draw_prob_pct:
                    compareRes.baseline_prediction.draw_probability != null
                      ? Number((compareRes.baseline_prediction.draw_probability * 100).toFixed(1))
                      : null,
                  is_heuristic: false,
                  summary: compareRes.disclaimer,
                });
              }}
              className="inline-flex items-center gap-1 rounded-lg border border-sky-400/30 bg-sky-500/15 px-2.5 py-1 text-[11px] text-sky-200 hover:bg-sky-500/25"
            >
              {pinnedAlready ? (
                <>
                  <BookmarkCheck className="h-3.5 w-3.5 text-emerald-300" /> Snapshot Pinned
                </>
              ) : (
                <>
                  <BookmarkPlus className="h-3.5 w-3.5" /> Pin Scenario to Plan
                </>
              )}
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 text-xs tabular-nums-mono">
            <div className="rounded-lg bg-navy-950/75 p-3 border border-sky-400/15">
              <div className="text-[10px] uppercase text-sky-300">Baseline State</div>
              <div className="font-bold text-white mt-0.5">
                {compareRes.baseline_prediction.team1_win_probability != null
                  ? `T1 ${(compareRes.baseline_prediction.team1_win_probability * 100).toFixed(1)}% · Draw ${((compareRes.baseline_prediction.draw_probability || 0) * 100).toFixed(1)}%`
                  : `Win ${((compareRes.baseline_prediction.batting_team_win_probability || 0) * 100).toFixed(1)}%`}
              </div>
              {compareRes.baseline_prediction.projected_score_mean != null && (
                <div className="text-[11px] text-slate-400">
                  Proj Score: {compareRes.baseline_prediction.projected_score_mean.toFixed(1)}
                </div>
              )}
            </div>

            {compareRes.scenarios.map((sc) => (
              <div key={sc.name} className="rounded-lg bg-navy-950/75 p-3 border border-sky-400/15">
                <div className="text-[10px] uppercase text-emerald-300 truncate">{sc.name}</div>
                <div className="font-bold text-white mt-0.5">
                  {sc.batting_team_win_prob_delta != null
                    ? `${sc.batting_team_win_prob_delta >= 0 ? '+' : ''}${(sc.batting_team_win_prob_delta * 100).toFixed(1)} pp win`
                    : sc.scenario_prediction?.team1_win_probability != null
                      ? `T1 ${(sc.scenario_prediction.team1_win_probability * 100).toFixed(1)}%`
                      : sc.error_message || 'Evaluated'}
                </div>
                {sc.projected_score_delta != null && (
                  <div className="text-[11px] text-slate-400">
                    Score delta: {sc.projected_score_delta >= 0 ? '+' : ''}
                    {sc.projected_score_delta.toFixed(1)} runs
                  </div>
                )}
              </div>
            ))}
          </div>
          <p className="text-[11px] text-slate-400">{compareRes.disclaimer}</p>
        </div>
      )}

      {proxyRes && (
        <div className="cric-panel p-4 space-y-1.5 border border-amber-400/25">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="rounded-full border border-amber-400/40 bg-amber-500/15 px-2 py-0.5 text-[10px] font-semibold text-amber-200 uppercase">
              Heuristic Proxy · Not Native Player ML
            </span>
            <span className="font-semibold text-white">{proxyRes.mode}</span>
          </div>
          <p className="text-[11px] text-slate-300">{proxyRes.heuristic_notice}</p>
        </div>
      )}
    </section>
  );
}
