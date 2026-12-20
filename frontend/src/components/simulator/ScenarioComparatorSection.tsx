import { useState } from 'react';
import { GitCompare, Play, Plus, Trash2 } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  MAX_COMPARE_SCENARIOS,
  compareWhatIfScenarios,
} from '../../api/simulationApi';
import type {
  CompareScenariosResponse,
  NamedScenarioInput,
  WhatIfSimulationRequest,
} from '../../types/api';
import {
  SimulatorErrorAlert,
  SimulatorEstimateBadge,
  SimulatorNoticeList,
  formatProbDeltaPts,
  formatProbPct,
  formatScoreDelta,
} from './SimulatorShared';

interface ScenarioComparatorSectionProps {
  baseline: WhatIfSimulationRequest;
  cohortSupported: boolean;
}

export function ScenarioComparatorSection({
  baseline,
  cohortSupported,
}: ScenarioComparatorSectionProps) {
  const isHundred = baseline.canonical_format === 'Hundred';
  const [scenarios, setScenarios] = useState<NamedScenarioInput[]>([
    {
      name: 'Accelerate Scoring',
      overrides: {
        additional_runs: 18,
        overs_delta: isHundred ? 1.4 : 2.0,
        wickets_lost_delta: 0,
        scoring_approach: 'aggressive',
      },
    },
    {
      name: 'Two Quick Wickets',
      overrides: {
        additional_runs: 6,
        overs_delta: 1.0,
        wickets_lost_delta: 2,
        scoring_approach: 'defensive',
      },
    },
  ]);

  const [result, setResult] = useState<CompareScenariosResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const atLimit = scenarios.length >= MAX_COMPARE_SCENARIOS;

  function addScenario(template?: NamedScenarioInput) {
    if (atLimit) return;
    const baseName = template?.name || `Scenario ${scenarios.length + 1}`;
    const used = new Set(scenarios.map((s) => s.name.trim().toLowerCase()));
    let uniqueName = baseName;
    let idx = 2;
    while (used.has(uniqueName.toLowerCase())) {
      uniqueName = `${baseName} ${idx}`;
      idx += 1;
    }
    setScenarios((prev) => [
      ...prev,
      template
        ? { ...template, name: uniqueName }
        : {
            name: uniqueName,
            overrides: {
              additional_runs: 10,
              overs_delta: 1.0,
              wickets_lost_delta: 0,
            },
          },
    ]);
  }

  function updateScenario(index: number, patch: Partial<NamedScenarioInput>) {
    setScenarios((prev) => prev.map((item, i) => (i === index ? { ...item, ...patch } : item)));
  }

  function updateOverride(
    index: number,
    patch: Partial<NamedScenarioInput['overrides']>,
  ) {
    setScenarios((prev) =>
      prev.map((item, i) =>
        i === index ? { ...item, overrides: { ...item.overrides, ...patch } } : item,
      ),
    );
  }

  function removeScenario(index: number) {
    setScenarios((prev) => prev.filter((_, i) => i !== index));
  }

  async function handleRunComparison() {
    setLoading(true);
    setError(null);
    try {
      const res = await compareWhatIfScenarios({ baseline, scenarios });
      setResult(res.data);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }

  const chartData =
    result != null
      ? [
          {
            name: 'Baseline',
            winPct: Number(((result.baseline_prediction.batting_team_win_probability ?? 0) * 100).toFixed(1)),
            isBaseline: true,
          },
          ...result.scenarios
            .filter((s) => s.status === 'supported' && s.scenario_prediction)
            .map((s) => ({
              name: s.name,
              winPct: Number(
                ((s.scenario_prediction?.batting_team_win_probability ?? 0) * 100).toFixed(1),
              ),
              isBaseline: false,
            })),
        ]
      : [];

  return (
    <section aria-label="Multi-Scenario Comparison" className="space-y-4">
      <div className="cric-card p-5 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 border-b border-sky-400/10 pb-3.5">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <GitCompare className="h-4 w-4 text-electric-400" />
              <h2 className="text-base font-semibold text-white">
                Multi-Scenario Comparison (Max {MAX_COMPARE_SCENARIOS})
              </h2>
              <SimulatorEstimateBadge label="Vectorized Batch Estimate" />
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Compare the baseline match state against up to 5 editable counterfactuals simultaneously.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={atLimit}
              onClick={() =>
                addScenario({
                  name: 'Run Burst +15',
                  overrides: {
                    additional_runs: 15,
                    overs_delta: isHundred ? 0.4 : 1.0,
                    wickets_lost_delta: 0,
                    scoring_approach: 'aggressive',
                  },
                })
              }
              className="rounded-lg border border-sky-400/20 bg-navy-900 px-2.5 py-1.5 text-[11px] text-sky-200 hover:bg-navy-800 disabled:opacity-40"
            >
              + Burst Chip
            </button>
            <button
              type="button"
              disabled={atLimit}
              onClick={() => addScenario()}
              className="inline-flex items-center gap-1 rounded-xl border border-sky-400/25 bg-navy-800 px-3 py-1.5 text-xs font-medium text-sky-200 hover:bg-navy-700 disabled:opacity-40"
            >
              <Plus className="h-3.5 w-3.5" />
              Add Scenario ({scenarios.length}/{MAX_COMPARE_SCENARIOS})
            </button>
            <button
              type="button"
              onClick={handleRunComparison}
              disabled={loading || !cohortSupported || scenarios.length === 0}
              className="inline-flex items-center gap-1.5 rounded-xl bg-electric-500 px-4 py-2 text-xs font-semibold text-white shadow-blue-glow hover:bg-electric-400 disabled:opacity-45 transition"
            >
              <Play className="h-3.5 w-3.5 fill-current" />
              {loading ? 'Comparing…' : 'Compare Scenarios'}
            </button>
          </div>
        </div>

        {/* Editable Counterfactual Cards */}
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
          {scenarios.map((sc, idx) => (
            <div key={idx} className="cric-panel p-3.5 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <input
                  aria-label={`Scenario ${idx + 1} name`}
                  type="text"
                  maxLength={80}
                  value={sc.name}
                  onChange={(e) => updateScenario(idx, { name: e.target.value })}
                  className="cric-input py-1 px-2 text-xs font-semibold w-full"
                />
                <button
                  type="button"
                  onClick={() => removeScenario(idx)}
                  disabled={scenarios.length <= 1}
                  aria-label={`Remove ${sc.name}`}
                  className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-500/15 hover:text-rose-300 disabled:opacity-30 transition"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>

              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="block text-[10px] text-slate-400 mb-0.5">+/- Runs</label>
                  <input
                    aria-label={`${sc.name} additional runs`}
                    type="number"
                    min={-200}
                    max={300}
                    value={sc.overrides.additional_runs ?? 0}
                    onChange={(e) =>
                      updateOverride(idx, { additional_runs: Number(e.target.value) || 0 })
                    }
                    className="cric-input w-full py-1 px-2 text-xs tabular-nums-mono"
                  />
                </div>
                <div>
                  <label className="block text-[10px] text-slate-400 mb-0.5">+/- Wkts</label>
                  <input
                    aria-label={`${sc.name} wickets delta`}
                    type="number"
                    min={-9}
                    max={9}
                    value={sc.overrides.wickets_lost_delta ?? 0}
                    onChange={(e) =>
                      updateOverride(idx, { wickets_lost_delta: Number(e.target.value) || 0 })
                    }
                    className="cric-input w-full py-1 px-2 text-xs tabular-nums-mono"
                  />
                </div>
                <div>
                  <label className="block text-[10px] text-slate-400 mb-0.5">
                    {isHundred ? '+/- Balls' : '+/- Overs'}
                  </label>
                  {isHundred ? (
                    <input
                      aria-label={`${sc.name} balls delta`}
                      type="number"
                      min={-99}
                      max={99}
                      value={sc.overrides.balls_delta ?? 0}
                      onChange={(e) =>
                        updateOverride(idx, {
                          balls_delta: Number(e.target.value) || 0,
                          overs_delta: 0,
                        })
                      }
                      className="cric-input w-full py-1 px-2 text-xs tabular-nums-mono"
                    />
                  ) : (
                    <input
                      aria-label={`${sc.name} overs delta`}
                      type="number"
                      step="0.1"
                      min={-50}
                      max={50}
                      value={sc.overrides.overs_delta ?? 0}
                      onChange={(e) =>
                        updateOverride(idx, { overs_delta: Number(e.target.value) || 0 })
                      }
                      className="cric-input w-full py-1 px-2 text-xs tabular-nums-mono"
                    />
                  )}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[10px] text-slate-400 mb-0.5">Approach</label>
                  <select
                    aria-label={`${sc.name} scoring approach`}
                    value={sc.overrides.scoring_approach ?? ''}
                    onChange={(e) =>
                      updateOverride(idx, {
                        scoring_approach: (e.target.value || null) as NamedScenarioInput['overrides']['scoring_approach'],
                      })
                    }
                    className="cric-select w-full py-1 text-[11px]"
                  >
                    <option value="">Neutral</option>
                    <option value="aggressive">Aggressive</option>
                    <option value="balanced">Balanced</option>
                    <option value="defensive">Defensive</option>
                  </select>
                </div>
                {baseline.innings_number === 2 && baseline.canonical_format !== 'Test' && baseline.canonical_format !== 'First-Class' && (
                  <div>
                    <label className="block text-[10px] text-slate-400 mb-0.5">Target Override</label>
                    <input
                      aria-label={`${sc.name} target override`}
                      type="number"
                      min={1}
                      max={1000}
                      placeholder="Same"
                      value={sc.overrides.target_runs_override ?? ''}
                      onChange={(e) =>
                        updateOverride(idx, {
                          target_runs_override: e.target.value ? Number(e.target.value) : null,
                        })
                      }
                      className="cric-input w-full py-1 px-2 text-xs tabular-nums-mono"
                    />
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>

        {error != null && <SimulatorErrorAlert error={error} onRetry={handleRunComparison} />}
      </div>

      {/* Results Table + Recharts Visualization */}
      {result && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="cric-card p-5 lg:col-span-7 overflow-x-auto space-y-3">
            <h3 className="text-sm font-semibold text-white">Side-by-Side Outcome Deltas</h3>
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-sky-400/15 text-slate-400">
                  <th className="py-2 pr-3 font-medium">Scenario</th>
                  <th className="py-2 pr-3 font-medium">Status</th>
                  <th className="py-2 pr-3 font-medium">Win Prob</th>
                  <th className="py-2 pr-3 font-medium">Win Δ</th>
                  <th className="py-2 pr-3 font-medium">Score (Mean)</th>
                  <th className="py-2 font-medium">Score Δ</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-sky-400/10">
                <tr className="bg-navy-950/60">
                  <td className="py-2.5 pr-3 font-semibold text-white">Baseline</td>
                  <td className="py-2.5 pr-3">
                    <span className="rounded-full border border-sky-400/25 bg-sky-500/10 px-2 py-0.5 text-[10px] text-sky-300">
                      baseline
                    </span>
                  </td>
                  <td className="py-2.5 pr-3 tabular-nums-mono text-sky-300 font-semibold">
                    {formatProbPct(result.baseline_prediction.batting_team_win_probability)}
                  </td>
                  <td className="py-2.5 pr-3 text-slate-500">—</td>
                  <td className="py-2.5 pr-3 tabular-nums-mono text-slate-200">
                    {result.baseline_prediction.projected_score_mean ?? '—'}
                  </td>
                  <td className="py-2.5 text-slate-500">—</td>
                </tr>
                {result.scenarios.map((s) => (
                  <tr key={s.name}>
                    <td className="py-2.5 pr-3">
                      <div className="font-medium text-slate-100">{s.name}</div>
                      <div className="text-[10px] text-slate-400">{s.description}</div>
                    </td>
                    <td className="py-2.5 pr-3">
                      {s.status === 'supported' ? (
                        <span className="rounded-full border border-emerald-400/25 bg-emerald-500/10 px-2 py-0.5 text-[10px] text-emerald-300">
                          supported
                        </span>
                      ) : (
                        <span
                          title={s.error_message || s.error_code || 'Unsupported scenario'}
                          className="rounded-full border border-rose-400/30 bg-rose-500/15 px-2 py-0.5 text-[10px] text-rose-200"
                        >
                          unsupported ({s.error_code})
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums-mono text-slate-100">
                      {s.status === 'supported'
                        ? formatProbPct(s.scenario_prediction?.batting_team_win_probability)
                        : '—'}
                    </td>
                    <td
                      className={`py-2.5 pr-3 tabular-nums-mono font-medium ${
                        (s.batting_team_win_prob_delta ?? 0) > 0
                          ? 'text-emerald-300'
                          : (s.batting_team_win_prob_delta ?? 0) < 0
                            ? 'text-rose-300'
                            : 'text-slate-400'
                      }`}
                    >
                      {s.status === 'supported' ? formatProbDeltaPts(s.batting_team_win_prob_delta) : '—'}
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums-mono text-slate-200">
                      {s.scenario_prediction?.projected_score_mean ?? '—'}
                    </td>
                    <td className="py-2.5 tabular-nums-mono text-slate-200">
                      {s.status === 'supported' ? formatScoreDelta(s.projected_score_delta) : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="cric-card p-5 lg:col-span-5 flex flex-col justify-between space-y-3">
            <h3 className="text-sm font-semibold text-white">Win Probability Comparison (%)</h3>
            {chartData.length > 0 ? (
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 8, right: 12, left: -12, bottom: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(56,189,248,0.12)" />
                    <XAxis dataKey="name" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                    <YAxis domain={[0, 100]} tick={{ fill: '#94a3b8', fontSize: 11 }} unit="%" />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#070d1f',
                        borderColor: 'rgba(56,189,248,0.3)',
                        borderRadius: '0.75rem',
                        fontSize: '12px',
                      }}
                    />
                    <Bar dataKey="winPct" radius={[6, 6, 0, 0]}>
                      {chartData.map((entry, idx) => (
                        <Cell
                          key={idx}
                          fill={entry.isBaseline ? '#38bdf8' : '#2563eb'}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="text-xs text-slate-400">No supported counterfactual bars to plot.</p>
            )}
          </div>

          <div className="lg:col-span-12">
            <SimulatorNoticeList fallbacks={result.feature_fallbacks} warnings={result.warnings} />
          </div>
        </div>
      )}
    </section>
  );
}
