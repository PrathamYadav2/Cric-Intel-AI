import { useState } from 'react';
import { Grid3X3, Play } from 'lucide-react';
import {
  FORMAT_GROUP_MAP,
  MAX_CHASE_GRID_CELLS,
  ballsPerOverFor,
  fetchChaseSensitivityGrid,
  standardMaxBallsFor,
} from '../../api/simulationApi';
import type {
  ChaseGridCell,
  ChaseGridResponse,
  WhatIfSimulationRequest,
} from '../../types/api';
import {
  SimulatorErrorAlert,
  SimulatorEstimateBadge,
  SimulatorNoticeList,
  formatProbPct,
} from './SimulatorShared';

function parseIntList(raw: string): number[] | undefined {
  const parts = raw
    .split(',')
    .map((p) => p.trim())
    .filter(Boolean);
  if (parts.length === 0) return undefined;
  return parts.map((p) => Math.round(Number(p))).filter((n) => Number.isFinite(n));
}

function cellHeatClass(prob: number): string {
  if (prob >= 0.72) return 'border-emerald-400/35 bg-emerald-500/20 text-emerald-100';
  if (prob >= 0.5) return 'border-sky-400/35 bg-sky-500/20 text-sky-100';
  if (prob >= 0.3) return 'border-amber-400/30 bg-amber-500/15 text-amber-100';
  return 'border-rose-400/30 bg-rose-500/15 text-rose-100';
}

export function ChaseSensitivityGridSection({
  baseline,
  cohortSupported,
  onSwitchToChase,
}: {
  baseline: WhatIfSimulationRequest;
  cohortSupported: boolean;
  onSwitchToChase: () => void;
}) {
  const fg = FORMAT_GROUP_MAP[baseline.canonical_format];
  const bpo = ballsPerOverFor(baseline.canonical_format);
  const stdBalls = standardMaxBallsFor(baseline.canonical_format) ?? 120;
  const isRedBall = fg === 'Test_FC';
  const isChaseReady = !isRedBall && baseline.innings_number === 2 && Boolean(baseline.target_runs);

  const [targetsRaw, setTargetsRaw] = useState('');
  const [ballsRaw, setBallsRaw] = useState('');
  const [wicketsOverride, setWicketsOverride] = useState<string>('');
  const [grid, setGrid] = useState<ChaseGridResponse | null>(null);
  const [selectedCell, setSelectedCell] = useState<ChaseGridCell | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const parsedTargets = parseIntList(targetsRaw);
  const parsedBalls = parseIntList(ballsRaw);
  const plannedCells =
    (parsedTargets ? new Set(parsedTargets).size : 5) *
    (parsedBalls ? new Set(parsedBalls).size : 5);
  const exceedsCellLimit = plannedCells > MAX_CHASE_GRID_CELLS;

  async function handleRunGrid() {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchChaseSensitivityGrid({
        baseline,
        target_values: parsedTargets ?? null,
        remaining_balls_values: parsedBalls ?? null,
        wickets_lost_override: wicketsOverride ? Number(wicketsOverride) : null,
      });
      setGrid(res.data);
      setSelectedCell(res.data.cells[0] ?? null);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }

  return (
    <section aria-label="Chase Sensitivity Grid" className="space-y-4">
      <div className="cric-card p-5 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 border-b border-sky-400/10 pb-3.5">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Grid3X3 className="h-4 w-4 text-electric-400" />
              <h2 className="text-base font-semibold text-white">
                Chase Sensitivity Grid (Target × Remaining Balls · Max {MAX_CHASE_GRID_CELLS})
              </h2>
              <SimulatorEstimateBadge label={`${bpo}-ball Overs`} />
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Sweep target runs and remaining legal balls to inspect win probability contours ({baseline.canonical_format}).
            </p>
          </div>

          <button
            type="button"
            onClick={handleRunGrid}
            disabled={loading || !cohortSupported || !isChaseReady || exceedsCellLimit}
            className="inline-flex items-center gap-1.5 rounded-xl bg-electric-500 px-4 py-2 text-xs font-semibold text-white shadow-blue-glow hover:bg-electric-400 disabled:opacity-45 transition"
          >
            <Play className="h-3.5 w-3.5 fill-current" />
            {loading ? 'Computing Grid…' : `Compute Grid (${plannedCells} cells)`}
          </button>
        </div>

        {isRedBall ? (
          <div className="rounded-xl border border-amber-400/25 bg-amber-950/20 p-4 text-xs text-amber-200">
            Chase sensitivity grid supports limited-overs cricket only (T20I, T20, Hundred, ODI, List-A). Switch away from {baseline.canonical_format} to compute a target × balls sweep.
          </div>
        ) : !isChaseReady ? (
          <div className="rounded-xl border border-sky-400/20 bg-navy-950/80 p-4 flex flex-wrap items-center justify-between gap-3 text-xs text-slate-200">
            <span>
              Chase Sensitivity Grid requires a <strong>2nd-Innings chase</strong> with a target score.
            </span>
            <button
              type="button"
              onClick={onSwitchToChase}
              className="rounded-lg border border-electric-400/35 bg-electric-500/15 px-3 py-1.5 text-xs font-medium text-sky-200 hover:bg-electric-500/25 transition"
            >
              Switch to 2nd-Innings Chase
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div>
              <label className="block text-[11px] text-slate-300 mb-1" htmlFor="grid-targets">
                Custom Targets (comma-separated, opt)
              </label>
              <input
                id="grid-targets"
                type="text"
                placeholder="Auto ±20 around target"
                value={targetsRaw}
                onChange={(e) => setTargetsRaw(e.target.value)}
                className="cric-input w-full py-1.5 text-xs tabular-nums-mono"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-300 mb-1" htmlFor="grid-balls">
                Remaining Legal Balls (1–{stdBalls}, opt)
              </label>
              <input
                id="grid-balls"
                type="text"
                placeholder={`Auto (${bpo * 2}b steps)`}
                value={ballsRaw}
                onChange={(e) => setBallsRaw(e.target.value)}
                className="cric-input w-full py-1.5 text-xs tabular-nums-mono"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-300 mb-1" htmlFor="grid-wkts">
                Wickets Override (0–9, opt)
              </label>
              <input
                id="grid-wkts"
                type="number"
                min={0}
                max={9}
                placeholder={`Use baseline (${baseline.wickets_lost})`}
                value={wicketsOverride}
                onChange={(e) => setWicketsOverride(e.target.value)}
                className="cric-input w-full py-1.5 text-xs tabular-nums-mono"
              />
            </div>
          </div>
        )}

        {exceedsCellLimit && (
          <div role="alert" className="rounded-xl border border-rose-400/30 bg-rose-950/20 px-3.5 py-2 text-xs text-rose-200">
            Selected grid size ({plannedCells} cells) exceeds the maximum {MAX_CHASE_GRID_CELLS} cells (6 × 6). Reduce custom axes.
          </div>
        )}

        {error != null && <SimulatorErrorAlert error={error} onRetry={handleRunGrid} />}
      </div>

      {grid && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="cric-card p-5 lg:col-span-8 overflow-x-auto space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-white">
                Chase Win Probability Surface ({grid.cells.length} cells · {grid.balls_per_over} balls/over)
              </h3>
              <span className="text-[11px] text-slate-400">
                Score {grid.current_score}/{grid.wickets_lost} · Click any cell to inspect
              </span>
            </div>

            <table className="w-full text-center text-xs border-separate border-spacing-1.5">
              <thead>
                <tr>
                  <th className="py-1.5 px-2 text-left text-[11px] text-slate-400">Target \ Rem Balls</th>
                  {grid.remaining_balls_axis.map((rb) => (
                    <th key={rb} className="py-1.5 px-2 text-[11px] text-slate-300 font-mono">
                      {rb}b ({Math.floor(rb / grid.balls_per_over)}.{rb % grid.balls_per_over} ov)
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {grid.target_axis.map((tgt) => (
                  <tr key={tgt}>
                    <td className="py-1.5 px-2 text-left font-semibold font-mono text-slate-200">
                      Target {tgt}
                    </td>
                    {grid.remaining_balls_axis.map((rb) => {
                      const cell = grid.cells.find(
                        (c) => c.target_runs === tgt && c.remaining_balls === rb,
                      );
                      if (!cell) return <td key={rb}>—</td>;
                      const isSel =
                        selectedCell?.target_runs === tgt && selectedCell?.remaining_balls === rb;
                      return (
                        <td key={rb}>
                          <button
                            type="button"
                            onClick={() => setSelectedCell(cell)}
                            className={`w-full rounded-lg border px-2 py-2 transition tabular-nums-mono ${cellHeatClass(
                              cell.batting_team_win_probability,
                            )} ${isSel ? 'ring-2 ring-white' : ''}`}
                          >
                            <div className="font-bold">
                              {formatProbPct(cell.batting_team_win_probability)}
                            </div>
                            <div className="text-[10px] opacity-80">RRR {cell.required_run_rate}</div>
                          </button>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="cric-card p-5 lg:col-span-4 space-y-3">
            <h3 className="text-sm font-semibold text-white">Selected Cell Details</h3>
            {selectedCell ? (
              <div className="space-y-2.5 text-xs">
                <div className="cric-panel p-3 flex items-center justify-between">
                  <span className="text-slate-400">Target</span>
                  <span className="font-bold text-white tabular-nums-mono">{selectedCell.target_runs}</span>
                </div>
                <div className="cric-panel p-3 flex items-center justify-between">
                  <span className="text-slate-400">Runs Remaining</span>
                  <span className="font-semibold text-sky-200 tabular-nums-mono">{selectedCell.runs_remaining}</span>
                </div>
                <div className="cric-panel p-3 flex items-center justify-between">
                  <span className="text-slate-400">Remaining Balls / Overs</span>
                  <span className="font-semibold text-slate-100 tabular-nums-mono">
                    {selectedCell.remaining_balls}b ({selectedCell.overs_remaining_display} sets)
                  </span>
                </div>
                <div className="cric-panel p-3 flex items-center justify-between">
                  <span className="text-slate-400">Required Run Rate</span>
                  <span className="font-semibold text-amber-300 tabular-nums-mono">
                    {selectedCell.required_run_rate}
                  </span>
                </div>
                <div className="rounded-xl border border-electric-400/30 bg-electric-500/10 p-3 flex items-center justify-between">
                  <span className="text-sky-200">Chase Win Probability</span>
                  <span className="text-base font-bold text-white tabular-nums-mono">
                    {formatProbPct(selectedCell.batting_team_win_probability)}
                  </span>
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-400">Select a cell from the grid to inspect metrics.</p>
            )}
          </div>

          <div className="lg:col-span-12">
            <SimulatorNoticeList fallbacks={grid.feature_fallbacks} warnings={grid.warnings} />
          </div>
        </div>
      )}
    </section>
  );
}
