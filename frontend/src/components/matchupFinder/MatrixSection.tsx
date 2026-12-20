import { useMemo, useState } from 'react';
import { ArrowUpRight, Grid3X3, Info, ShieldCheck, Sparkles, X } from 'lucide-react';
import type { MatrixIntelligenceResponse, MatchupMatrixCell } from '../../types/api';
import { EmptyStateCard } from '../common/StateCards';
import { ExploitStatusBadge, UnsupportedNoticesPanel } from '../exploitation/ExploitationShared';

function getMatrixCellClasses(cell: MatchupMatrixCell | undefined, isSelected: boolean): string {
  const ring = isSelected ? 'ring-2 ring-electric-400 border-electric-400' : '';
  if (!cell || cell.balls_faced === 0) {
    return `border-slate-800/80 bg-navy-950/60 text-slate-500 ${ring}`;
  }
  if (cell.is_low_sample) {
    return `border-amber-400/30 bg-amber-950/20 text-amber-100 hover:border-amber-300/60 ${ring}`;
  }
  if (cell.bowler_wickets >= 2 || (cell.strike_rate !== null && cell.strike_rate !== undefined && cell.strike_rate < 110)) {
    return `border-rose-400/35 bg-rose-500/15 text-rose-100 hover:border-rose-300 ${ring}`;
  }
  if (cell.strike_rate !== null && cell.strike_rate !== undefined && cell.strike_rate >= 140 && cell.bowler_wickets === 0) {
    return `border-emerald-400/35 bg-emerald-500/15 text-emerald-100 hover:border-emerald-300 ${ring}`;
  }
  return `border-sky-400/30 bg-electric-500/15 text-sky-100 hover:border-sky-300 ${ring}`;
}

export function MatrixSection({
  matrix,
  onSelectDuel,
}: {
  matrix: MatrixIntelligenceResponse;
  onSelectDuel: (batterId: string, bowlerId: string) => void;
}) {
  const [selectedKey, setSelectedKey] = useState<string | null>(null);

  const cellMap = useMemo(() => {
    const map = new Map<string, MatchupMatrixCell>();
    for (const c of matrix.cells) {
      map.set(`${c.batter_id}::${c.bowler_id}`, c);
    }
    return map;
  }, [matrix.cells]);

  const selectedCell = useMemo(() => {
    if (selectedKey && cellMap.has(selectedKey)) {
      return cellMap.get(selectedKey) || null;
    }
    return matrix.cells.find((c) => c.balls_faced > 0) || matrix.cells[0] || null;
  }, [selectedKey, cellMap, matrix.cells]);

  if (matrix.data_status === 'insufficient_data' || matrix.batters.length === 0 || matrix.bowlers.length === 0) {
    return (
      <div className="space-y-4">
        <EmptyStateCard
          title="Insufficient Data for Squad Matrix"
          message="No matchup deliveries matched the selected squads and cohort filters (e.g., Women's First-Class has zero records in the archive)."
        />
        <UnsupportedNoticesPanel
          unsupportedGaps={matrix.unsupported_gaps}
          unsupportedMetrics={matrix.unsupported_metrics}
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="cric-card p-5 space-y-3 border-sky-400/25">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-slate-50 flex items-center gap-2">
              <Grid3X3 className="h-4.5 w-4.5 text-electric-400" />
              Lineup vs Attack Matrix ({matrix.batters.length} × {matrix.bowlers.length})
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Max 11 batters × 11 bowlers. Verified threshold: {matrix.cell_confidence_threshold_balls}+ balls
              {matrix.balls_per_over === 5 ? ' · 5-ball Hundred overs' : ''}.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-[10px]">
            <span className="inline-flex items-center gap-1 rounded border border-slate-700 bg-navy-950 px-2 py-0.5 text-slate-400">
              No Data (0b)
            </span>
            <span className="inline-flex items-center gap-1 rounded border border-amber-400/35 bg-amber-950/30 px-2 py-0.5 text-amber-200">
              Low Sample (&lt; {matrix.cell_confidence_threshold_balls}b)
            </span>
            <span className="inline-flex items-center gap-1 rounded border border-rose-400/35 bg-rose-500/15 px-2 py-0.5 text-rose-200">
              Bowler Edge
            </span>
            <span className="inline-flex items-center gap-1 rounded border border-emerald-400/35 bg-emerald-500/15 px-2 py-0.5 text-emerald-200">
              Batter Edge
            </span>
          </div>
        </div>

        {/* Highlights row */}
        {(matrix.top_bowler_favorable_cells.length > 0 || matrix.top_batter_favorable_cells.length > 0) && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
            <div className="rounded-xl border border-rose-400/20 bg-navy-950/75 p-3 space-y-1.5">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-rose-300">
                Top Qualified Bowler Edges
              </div>
              {matrix.top_bowler_favorable_cells.length === 0 ? (
                <p className="text-[11px] text-slate-400">No cells reached qualification threshold.</p>
              ) : (
                <div className="flex flex-wrap gap-1.5">
                  {matrix.top_bowler_favorable_cells.slice(0, 3).map((c) => (
                    <button
                      key={`tb-${c.batter_id}-${c.bowler_id}`}
                      type="button"
                      onClick={() => setSelectedKey(`${c.batter_id}::${c.bowler_id}`)}
                      className="rounded-lg border border-rose-400/30 bg-rose-500/10 px-2 py-1 text-[11px] text-rose-100 hover:bg-rose-500/20 transition"
                    >
                      {c.bowler_name} vs {c.batter_name}: {c.bowler_wickets}w / SR{' '}
                      {c.strike_rate !== null && c.strike_rate !== undefined
                        ? c.strike_rate.toFixed(0)
                        : '—'}
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-xl border border-emerald-400/20 bg-navy-950/75 p-3 space-y-1.5">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-emerald-300">
                Top Qualified Batter Edges
              </div>
              {matrix.top_batter_favorable_cells.length === 0 ? (
                <p className="text-[11px] text-slate-400">No cells reached qualification threshold.</p>
              ) : (
                <div className="flex flex-wrap gap-1.5">
                  {matrix.top_batter_favorable_cells.slice(0, 3).map((c) => (
                    <button
                      key={`ta-${c.batter_id}-${c.bowler_id}`}
                      type="button"
                      onClick={() => setSelectedKey(`${c.batter_id}::${c.bowler_id}`)}
                      className="rounded-lg border border-emerald-400/30 bg-emerald-500/10 px-2 py-1 text-[11px] text-emerald-100 hover:bg-emerald-500/20 transition"
                    >
                      {c.batter_name} vs {c.bowler_name}: SR{' '}
                      {c.strike_rate !== null && c.strike_rate !== undefined
                        ? c.strike_rate.toFixed(0)
                        : '—'}{' '}
                      ({c.balls_faced}b)
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Interactive Matrix Grid + Selected Cell Details */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
        <div className="xl:col-span-8 cric-card p-4 overflow-x-auto">
          <table className="border-separate border-spacing-1.5 w-full min-w-[640px]">
            <thead>
              <tr>
                <th className="text-left text-[10px] uppercase tracking-wider text-slate-400 p-2 min-w-[130px]">
                  Batter \ Bowler
                </th>
                {matrix.bowlers.map((bowl) => (
                  <th
                    key={bowl.player_id}
                    scope="col"
                    className="text-center text-[11px] font-semibold text-sky-200 px-1.5 py-2 min-w-[84px]"
                  >
                    {bowl.name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {matrix.batters.map((bat) => (
                <tr key={bat.player_id}>
                  <th
                    scope="row"
                    className="text-left text-xs font-semibold text-slate-100 pr-2 py-1.5 whitespace-nowrap"
                  >
                    {bat.name}
                  </th>
                  {matrix.bowlers.map((bowl) => {
                    const key = `${bat.player_id}::${bowl.player_id}`;
                    const cell = cellMap.get(key);
                    const isSelected =
                      selectedCell?.batter_id === bat.player_id &&
                      selectedCell?.bowler_id === bowl.player_id;
                    const noData = !cell || cell.balls_faced === 0;
                    return (
                      <td key={key} className="p-0">
                        <button
                          type="button"
                          onClick={() => setSelectedKey(key)}
                          aria-label={`Matrix cell ${bat.name} vs ${bowl.name}`}
                          className={`w-full rounded-lg border px-2 py-2 text-center transition ${getMatrixCellClasses(
                            cell,
                            isSelected,
                          )}`}
                        >
                          {noData ? (
                            <div className="text-[10px] text-slate-500">
                              <div>No Data</div>
                              <div className="text-[9px]">0b</div>
                            </div>
                          ) : (
                            <div className="space-y-0.5 tabular-nums">
                              <div className="text-xs font-bold leading-none">
                                {cell.strike_rate !== null && cell.strike_rate !== undefined
                                  ? `${cell.strike_rate.toFixed(0)}`
                                  : '—'}
                                <span className="text-[10px] font-normal ml-1">
                                  · {cell.bowler_wickets}w
                                </span>
                              </div>
                              <div className="text-[9px] opacity-80">
                                {cell.balls_faced}b{cell.is_low_sample ? ' · Low' : ''}
                              </div>
                            </div>
                          )}
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Selected Cell Details Card */}
        <section
          aria-label="Selected Matrix Cell Details"
          className="xl:col-span-4 cric-card p-5 space-y-4 border-sky-400/30"
        >
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-slate-100">Cell Inspection</h3>
            {selectedCell && (
              <button
                type="button"
                onClick={() => setSelectedKey(null)}
                aria-label="Reset selected cell"
                className="text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            )}
          </div>

          {selectedCell ? (
            <div className="space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-sm font-bold text-slate-50">
                    {selectedCell.batter_name} vs {selectedCell.bowler_name}
                  </div>
                  <div className="text-[11px] text-slate-400 mt-0.5">
                    {selectedCell.balls_faced} balls · {selectedCell.overs} overs
                  </div>
                </div>
                <ExploitStatusBadge status={selectedCell.data_status} />
              </div>

              {selectedCell.balls_faced === 0 ? (
                <div className="rounded-xl border border-slate-700/60 bg-navy-950/75 p-3 text-xs text-slate-300">
                  <strong>No Historical Encounters (0 balls):</strong> These players have never
                  faced each other in the active filter slice. Zero balls is distinct from poor
                  performance.
                </div>
              ) : (
                <div className="grid grid-cols-2 gap-2.5">
                  <div className="cric-metric-box">
                    <div className="cric-kpi-label flex items-center gap-1">
                      <ShieldCheck className="h-3 w-3 text-emerald-400" />
                      Observed SR
                    </div>
                    <div className="text-base font-bold text-sky-200 mt-1 tabular-nums">
                      {selectedCell.strike_rate !== null &&
                      selectedCell.strike_rate !== undefined
                        ? selectedCell.strike_rate.toFixed(1)
                        : '—'}
                    </div>
                    <div className="text-[10px] text-slate-400">
                      {selectedCell.batter_runs}r / {selectedCell.balls_faced}b
                    </div>
                  </div>

                  <div className="cric-metric-box">
                    <div className="cric-kpi-label flex items-center gap-1">
                      <Sparkles className="h-3 w-3 text-violet-400" />
                      Shrunk SR (Est.)
                    </div>
                    <div className="text-base font-bold text-violet-200 mt-1 tabular-nums">
                      {selectedCell.shrunk_sr !== null && selectedCell.shrunk_sr !== undefined
                        ? selectedCell.shrunk_sr.toFixed(1)
                        : 'Disabled'}
                    </div>
                    <div className="text-[10px] text-slate-400">
                      Econ:{' '}
                      {selectedCell.economy_rate !== null &&
                      selectedCell.economy_rate !== undefined
                        ? selectedCell.economy_rate.toFixed(2)
                        : '—'}
                    </div>
                  </div>
                </div>
              )}

              {selectedCell.is_low_sample && selectedCell.balls_faced > 0 && (
                <div className="text-[11px] text-amber-200 flex items-start gap-1.5">
                  <Info className="h-3.5 w-3.5 text-amber-400 shrink-0 mt-0.5" />
                  <span>
                    Below the {matrix.cell_confidence_threshold_balls}-ball sample gate; avoid
                    relying on raw strike rate alone.
                  </span>
                </div>
              )}

              <button
                type="button"
                onClick={() => onSelectDuel(selectedCell.batter_id, selectedCell.bowler_id)}
                className="w-full inline-flex items-center justify-center gap-1.5 rounded-xl border border-electric-400/40 bg-electric-500/20 px-3 py-2 text-xs font-semibold text-sky-100 hover:bg-electric-500/30 transition"
              >
                Open Full Direct Duel
                <ArrowUpRight className="h-3.5 w-3.5" />
              </button>
            </div>
          ) : (
            <p className="text-xs text-slate-400">Select any matrix cell to inspect details.</p>
          )}
        </section>
      </div>

      <UnsupportedNoticesPanel
        unsupportedGaps={matrix.unsupported_gaps}
        unsupportedMetrics={matrix.unsupported_metrics}
      />
    </div>
  );
}
