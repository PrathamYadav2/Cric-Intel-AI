import { useEffect, useState } from 'react';
import { FlaskConical, Play, Search, ShieldAlert } from 'lucide-react';
import {
  type SimulatorCatalogBundle,
  evaluateTacticalImpact,
  searchSimulatorPlayers,
} from '../../api/simulationApi';
import type {
  PlayerSummary,
  TacticalImpactResponse,
  WhatIfSimulationRequest,
} from '../../types/api';
import {
  HeuristicProxyBadge,
  SimulatorErrorAlert,
  formatProbDeltaPts,
  formatProbPct,
  formatScoreDelta,
} from './SimulatorShared';

export function TacticalImpactSection({
  baseline,
  cohortSupported,
  catalogs,
}: {
  baseline: WhatIfSimulationRequest;
  cohortSupported: boolean;
  catalogs: SimulatorCatalogBundle;
}) {
  const [mode, setMode] = useState<'bowling_strategy' | 'batting_order'>('bowling_strategy');
  const [playerQuery, setPlayerQuery] = useState('');
  const [playerResults, setPlayerResults] = useState<PlayerSummary[]>([]);
  const [selectedBowler, setSelectedBowler] = useState<PlayerSummary | null>(null);
  const [selectedBatter, setSelectedBatter] = useState<PlayerSummary | null>(null);
  const [targetTeamId, setTargetTeamId] = useState<string>(baseline.batting_team_id ?? '');
  const [allocatedOvers, setAllocatedOvers] = useState<number>(2.0);
  const [horizonOvers, setHorizonOvers] = useState<number>(4.0);
  const [phase, setPhase] = useState<string>('');

  const [result, setResult] = useState<TacticalImpactResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (baseline.batting_team_id && !targetTeamId) {
      setTargetTeamId(baseline.batting_team_id);
    }
  }, [baseline.batting_team_id, targetTeamId]);

  useEffect(() => {
    const q = playerQuery.trim();
    if (q.length < 2) {
      setPlayerResults([]);
      return;
    }
    const ac = new AbortController();
    const timer = window.setTimeout(() => {
      searchSimulatorPlayers(q, baseline.gender, ac.signal)
        .then((res) => {
          if (!ac.signal.aborted) setPlayerResults(res.data);
        })
        .catch(() => {
          // ignore abort
        });
    }, 180);
    return () => {
      window.clearTimeout(timer);
      ac.abort();
    };
  }, [playerQuery, baseline.gender]);

  async function handleRunProxy() {
    setLoading(true);
    setError(null);
    try {
      const payload =
        mode === 'bowling_strategy'
          ? {
              baseline,
              mode,
              bowler_id: selectedBowler?.player_id ?? null,
              batting_team_id: targetTeamId || baseline.batting_team_id || null,
              allocated_overs: allocatedOvers,
              phase: phase || null,
            }
          : {
              baseline,
              mode,
              promoted_batter_id: selectedBatter?.player_id ?? null,
              horizon_overs: horizonOvers,
            };
      const res = await evaluateTacticalImpact(payload);
      setResult(res.data);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }

  const canSubmit =
    cohortSupported &&
    !loading &&
    (mode === 'bowling_strategy'
      ? Boolean(selectedBowler && (targetTeamId || baseline.batting_team_id))
      : Boolean(selectedBatter));

  return (
    <section aria-label="Tactical Impact Proxy" className="space-y-4">
      <div className="cric-card p-5 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 border-b border-sky-400/10 pb-3.5">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <FlaskConical className="h-4 w-4 text-amber-300" />
              <h2 className="text-base font-semibold text-white">
                Tactical Impact Explorer
              </h2>
              <HeuristicProxyBadge />
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Translates historical Module 4 matchup economy or Cricket DNA batting strike rates into transparent state-delta proxies. Approved Phase 5 models do not consume player-level features directly.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                setMode('bowling_strategy');
                setError(null);
              }}
              className={`rounded-xl px-3 py-1.5 text-xs font-medium border transition ${
                mode === 'bowling_strategy'
                  ? 'border-electric-400/50 bg-electric-500/20 text-white'
                  : 'border-sky-400/15 bg-navy-950 text-slate-300'
              }`}
            >
              Bowling Strategy
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('batting_order');
                setError(null);
              }}
              className={`rounded-xl px-3 py-1.5 text-xs font-medium border transition ${
                mode === 'batting_order'
                  ? 'border-electric-400/50 bg-electric-500/20 text-white'
                  : 'border-sky-400/15 bg-navy-950 text-slate-300'
              }`}
            >
              Batting Order Shift
            </button>
          </div>
        </div>

        {/* Player Search + Controls */}
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-start">
          <div className="md:col-span-5 space-y-1.5">
            <label className="block text-[11px] text-slate-300" htmlFor="tactical-player-search">
              {mode === 'bowling_strategy'
                ? `Search ${baseline.gender} Bowler`
                : `Search ${baseline.gender} Promoted Batter`}
            </label>
            <div className="relative">
              <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                id="tactical-player-search"
                type="text"
                value={playerQuery}
                onChange={(e) => setPlayerQuery(e.target.value)}
                placeholder="Type player name (min 2 chars)…"
                className="cric-input w-full pl-8 py-1.5 text-xs"
              />
            </div>

            {(mode === 'bowling_strategy' ? selectedBowler : selectedBatter) && (
              <div className="rounded-lg border border-electric-400/30 bg-electric-500/10 px-2.5 py-1.5 text-xs text-sky-200 flex items-center justify-between">
                <span>
                  Selected:{' '}
                  <strong>
                    {(mode === 'bowling_strategy' ? selectedBowler : selectedBatter)?.name}
                  </strong>
                </span>
                <span className="font-mono text-[10px]">
                  {(mode === 'bowling_strategy' ? selectedBowler : selectedBatter)?.player_id}
                </span>
              </div>
            )}

            {playerResults.length > 0 && (
              <div className="rounded-xl border border-sky-400/20 bg-navy-950 p-1.5 max-h-40 overflow-y-auto space-y-1">
                {playerResults.map((p) => (
                  <button
                    key={p.player_id}
                    type="button"
                    onClick={() => {
                      if (mode === 'bowling_strategy') setSelectedBowler(p);
                      else setSelectedBatter(p);
                      setPlayerQuery(p.name);
                      setPlayerResults([]);
                    }}
                    className="w-full text-left rounded-lg px-2.5 py-1.5 text-xs text-slate-200 hover:bg-navy-800 flex items-center justify-between"
                  >
                    <span>{p.name}</span>
                    <span className="text-[10px] font-mono text-slate-400">{p.player_id}</span>
                  </button>
                ))}
              </div>
            )}
          </div>

          {mode === 'bowling_strategy' ? (
            <>
              <div className="md:col-span-3">
                <label className="block text-[11px] text-slate-300 mb-1" htmlFor="tac-opp-team">
                  Opposing Batting Team
                </label>
                <select
                  id="tac-opp-team"
                  value={targetTeamId}
                  onChange={(e) => setTargetTeamId(e.target.value)}
                  className="cric-select w-full"
                >
                  <option value="">Select batting team…</option>
                  {catalogs.teams.map((t) => (
                    <option key={t.team_id} value={t.team_id}>
                      {t.canonical_team_name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="md:col-span-2">
                <label className="block text-[11px] text-slate-300 mb-1" htmlFor="tac-alloc-ov">
                  Allocated Overs
                </label>
                <input
                  id="tac-alloc-ov"
                  type="number"
                  step="1"
                  min={1}
                  max={10}
                  value={allocatedOvers}
                  onChange={(e) => setAllocatedOvers(Math.max(0.1, Number(e.target.value) || 2))}
                  className="cric-input w-full py-1.5 text-xs tabular-nums-mono"
                />
              </div>
              <div className="md:col-span-2">
                <label className="block text-[11px] text-slate-300 mb-1" htmlFor="tac-phase">
                  Phase Filter
                </label>
                <select
                  id="tac-phase"
                  value={phase}
                  onChange={(e) => setPhase(e.target.value)}
                  className="cric-select w-full"
                >
                  <option value="">All Phases</option>
                  <option value="powerplay">Powerplay</option>
                  <option value="middle">Middle</option>
                  <option value="death">Death</option>
                </select>
              </div>
            </>
          ) : (
            <div className="md:col-span-4">
              <label className="block text-[11px] text-slate-300 mb-1" htmlFor="tac-horizon-ov">
                Batting Horizon (Overs)
              </label>
              <input
                id="tac-horizon-ov"
                type="number"
                step="1"
                min={1}
                max={20}
                value={horizonOvers}
                onChange={(e) => setHorizonOvers(Math.max(0.1, Number(e.target.value) || 4))}
                className="cric-input w-full py-1.5 text-xs tabular-nums-mono"
              />
            </div>
          )}
        </div>

        <div className="flex justify-end">
          <button
            type="button"
            disabled={!canSubmit}
            onClick={handleRunProxy}
            className="inline-flex items-center gap-1.5 rounded-xl bg-electric-500 px-4 py-2 text-xs font-semibold text-white shadow-blue-glow hover:bg-electric-400 disabled:opacity-45 transition"
          >
            <Play className="h-3.5 w-3.5 fill-current" />
            {loading ? 'Evaluating Proxy…' : 'Evaluate Heuristic Proxy'}
          </button>
        </div>

        {error != null && <SimulatorErrorAlert error={error} onRetry={handleRunProxy} />}
      </div>

      {result && (
        <div className="space-y-4">
          <div className="rounded-xl border border-amber-400/30 bg-amber-950/20 p-4 flex items-start gap-3 text-xs text-amber-100">
            <FlaskConical className="h-4 w-4 text-amber-300 shrink-0 mt-0.5" />
            <div className="space-y-1">
              <div className="font-semibold text-amber-200">
                Heuristic Proxy Output · Uses Native Player ML: {String(result.uses_native_player_ml)}
              </div>
              <p className="leading-relaxed opacity-90">{result.heuristic_notice}</p>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            {/* Supporting Historical Evidence */}
            <div className="cric-card p-5 lg:col-span-6 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">
                  Supporting Evidence ({result.supporting_evidence.source_module})
                </h3>
                <span className="rounded-full border border-sky-400/20 bg-navy-800 px-2.5 py-0.5 text-[10px] text-sky-200">
                  {result.supporting_evidence.sample_balls} legal balls ({result.supporting_evidence.data_status})
                </span>
              </div>
              <div className="text-xs font-medium text-sky-300">
                {result.supporting_evidence.subject_label}
              </div>

              <div className="grid grid-cols-3 gap-2.5 text-xs">
                <div className="cric-panel p-3">
                  <div className="text-[10px] text-slate-400">Observed ({result.supporting_evidence.observed_rate_unit})</div>
                  <div className="text-base font-bold text-white tabular-nums-mono mt-0.5">
                    {result.supporting_evidence.observed_rate ?? '—'}
                  </div>
                </div>
                <div className="cric-panel p-3">
                  <div className="text-[10px] text-slate-400">Shrunk Est ({result.supporting_evidence.observed_rate_unit})</div>
                  <div className="text-base font-bold text-sky-300 tabular-nums-mono mt-0.5">
                    {result.supporting_evidence.shrunk_estimate_rate ?? '—'}
                  </div>
                </div>
                <div className="cric-panel p-3">
                  <div className="text-[10px] text-slate-400">Cohort Baseline</div>
                  <div className="text-base font-bold text-slate-200 tabular-nums-mono mt-0.5">
                    {result.supporting_evidence.baseline_rate ?? '—'}
                  </div>
                </div>
              </div>

              <ul className="space-y-1 text-[11px] text-slate-300">
                {result.proxy_assumptions.map((a, i) => (
                  <li key={i} className="leading-relaxed">• {a}</li>
                ))}
              </ul>
            </div>

            {/* Counterfactual Proxy Delta */}
            <div className="cric-card p-5 lg:col-span-6 space-y-3">
              <h3 className="text-sm font-semibold text-white">Proxy State Shift</h3>
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="cric-panel p-3.5">
                  <div className="text-[11px] text-slate-400">Baseline Win Prob</div>
                  <div className="text-xl font-bold text-slate-100 tabular-nums-mono mt-0.5">
                    {formatProbPct(result.baseline_prediction.batting_team_win_probability)}
                  </div>
                </div>
                <div className="cric-panel p-3.5">
                  <div className="text-[11px] text-slate-400">Tactical Proxy Win Prob</div>
                  <div className="text-xl font-bold text-sky-300 tabular-nums-mono mt-0.5">
                    {formatProbPct(result.tactical_prediction.batting_team_win_probability)}
                  </div>
                </div>
                <div className="cric-panel p-3">
                  <div className="text-[10px] text-slate-400">Win Probability Delta</div>
                  <div className="text-sm font-bold text-white tabular-nums-mono mt-0.5">
                    {formatProbDeltaPts(result.batting_team_win_prob_delta)}
                  </div>
                </div>
                <div className="cric-panel p-3">
                  <div className="text-[10px] text-slate-400">Projected Score Delta</div>
                  <div className="text-sm font-bold text-white tabular-nums-mono mt-0.5">
                    {formatScoreDelta(result.projected_score_delta)}
                  </div>
                </div>
              </div>

              <div className="rounded-xl border border-rose-400/20 bg-rose-950/15 p-3 space-y-1.5">
                <div className="flex items-center gap-1.5 text-[11px] font-semibold text-rose-200">
                  <ShieldAlert className="h-3.5 w-3.5 text-rose-400" />
                  Unsupported Attributes &amp; Model Boundaries ({result.unsupported_gaps.length})
                </div>
                <ul className="space-y-1 text-[11px] text-rose-100/80">
                  {result.unsupported_gaps.map((g) => (
                    <li key={g.recommendation_id}>
                      <strong>{g.title}:</strong> {g.reason}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
