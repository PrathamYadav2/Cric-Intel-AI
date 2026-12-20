import { useEffect, useState } from 'react';
import {
  Activity,
  History,
  Play,
  RotateCcw,
  Search,
  Sliders,
  Sparkles,
  Target,
} from 'lucide-react';
import {
  FORMAT_GROUP_MAP,
  type SimulatorCatalogBundle,
  ballsPerOverFor,
  fetchHistoricalMatchesForPreset,
  fetchMatchSimulationPreset,
  formatLegalBallsAsOvers,
  formatMatchTeamsLabel,
  legalBallsToOversNumber,
  oversToLegalBalls,
  standardMaxOversFor,
} from '../../api/simulationApi';
import type {
  MatchSimulationPresetResponse,
  MatchSummary,
  ModelRunItem,
  WhatIfSimulationRequest,
  WhatIfSimulationResponse,
} from '../../types/api';
import {
  CohortModelPill,
  SimulatorErrorAlert,
  SimulatorEstimateBadge,
  SimulatorNoticeList,
  formatProbPct,
} from './SimulatorShared';

interface MatchSituationSectionProps {
  request: WhatIfSimulationRequest;
  onChangeRequest: (next: WhatIfSimulationRequest) => void;
  onRunSimulation: () => void;
  simulation: WhatIfSimulationResponse | null;
  loading: boolean;
  error: unknown;
  validationError: string | null;
  cohortSupported: boolean;
  catalogs: SimulatorCatalogBundle;
  activeModels: ModelRunItem[];
  onPresetLoaded: (preset: MatchSimulationPresetResponse) => void;
}

export function MatchSituationSection({
  request,
  onChangeRequest,
  onRunSimulation,
  simulation,
  loading,
  error,
  validationError,
  cohortSupported,
  catalogs,
  activeModels,
  onPresetLoaded,
}: MatchSituationSectionProps) {
  const fmt = request.canonical_format;
  const fg = FORMAT_GROUP_MAP[fmt];
  const bpo = ballsPerOverFor(fmt);
  const stdMaxOvers = standardMaxOversFor(fmt);
  const isHundred = fmt === 'Hundred';
  const isTestFc = fg === 'Test_FC';

  // Historical match preset loader state
  const [presetOpen, setPresetOpen] = useState(false);
  const [matchQuery, setMatchQuery] = useState('');
  const [matchList, setMatchList] = useState<MatchSummary[]>([]);
  const [matchesLoading, setMatchesLoading] = useState(false);
  const [manualMatchId, setManualMatchId] = useState('');
  const [presetCheckpointOvers, setPresetCheckpointOvers] = useState<string>('');
  const [presetInnings, setPresetInnings] = useState<string>('');
  const [presetLoading, setPresetLoading] = useState(false);
  const [presetError, setPresetError] = useState<unknown>(null);
  const [loadedPresetMeta, setLoadedPresetMeta] = useState<MatchSimulationPresetResponse | null>(null);

  useEffect(() => {
    if (!presetOpen) return;
    const ac = new AbortController();
    setMatchesLoading(true);
    fetchHistoricalMatchesForPreset(
      { canonicalFormat: fmt, gender: request.gender, search: matchQuery.trim(), pageSize: 10 },
      ac.signal,
    )
      .then((res) => {
        if (!ac.signal.aborted) setMatchList(res.data);
      })
      .catch(() => {
        // Keep silent if aborted
      })
      .finally(() => {
        if (!ac.signal.aborted) setMatchesLoading(false);
      });
    return () => ac.abort();
  }, [presetOpen, fmt, request.gender, matchQuery]);

  async function handleLoadPreset(matchId: string) {
    setPresetLoading(true);
    setPresetError(null);
    try {
      const ovNum = presetCheckpointOvers.trim() ? Number(presetCheckpointOvers) : undefined;
      const innNum = presetInnings.trim() ? Number(presetInnings) : undefined;
      const res = await fetchMatchSimulationPreset(matchId, {
        inningsNumber: Number.isFinite(innNum) ? innNum : undefined,
        oversCheckpoint: Number.isFinite(ovNum) ? ovNum : undefined,
      });
      setLoadedPresetMeta(res.data);
      onPresetLoaded(res.data);
      setPresetOpen(false);
    } catch (err) {
      setPresetError(err);
    } finally {
      setPresetLoading(false);
    }
  }

  function updateField<K extends keyof WhatIfSimulationRequest>(
    key: K,
    value: WhatIfSimulationRequest[K],
  ) {
    onChangeRequest({ ...request, [key]: value });
  }

  // Current legal balls safely computed for Hundred direct slider/progress
  let safeCurrentBalls = 0;
  try {
    safeCurrentBalls =
      request.balls_completed_override !== undefined && request.balls_completed_override !== null
        ? request.balls_completed_override
        : oversToLegalBalls(request.overs_completed, bpo);
  } catch {
    safeCurrentBalls = 0;
  }

  const maxBallsDisplay = (() => {
    if (isTestFc) return null;
    if (request.scheduled_overs && request.scheduled_overs > 0) {
      try {
        return oversToLegalBalls(request.scheduled_overs, bpo);
      } catch {
        return isHundred ? 100 : fg === 'ODI_LA' ? 300 : 120;
      }
    }
    return isHundred ? 100 : fg === 'ODI_LA' ? 300 : 120;
  })();

  const pred = simulation?.baseline_prediction;
  const diag = pred?.diagnostics ?? {};
  const leadRaw =
    isTestFc
      ? (request.prior_team1_runs ?? 0) +
        (request.is_team1_batting ? request.current_score : 0) -
        ((request.prior_team2_runs ?? 0) + (request.is_team1_batting ? 0 : request.current_score))
      : null;

  return (
    <section aria-label="Match Situation Simulator" className="space-y-4">
      {/* Top Action Bar & Preset Drawer Trigger */}
      <div className="cric-card p-5 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 border-b border-sky-400/10 pb-3.5">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Activity className="h-4 w-4 text-electric-400" />
              <h2 className="text-base font-semibold text-white">
                Match Situation Configurator
              </h2>
              <SimulatorEstimateBadge />
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Enter a live or hypothetical match state, or load a leakage-safe historical match checkpoint.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setPresetOpen((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-sky-400/25 bg-navy-800/80 px-3 py-2 text-xs font-medium text-sky-200 hover:bg-navy-800 transition"
            >
              <History className="h-3.5 w-3.5 text-sky-400" />
              {presetOpen ? 'Hide Match Presets' : 'Load Historical Preset'}
            </button>
            {loadedPresetMeta && (
              <button
                type="button"
                onClick={() => {
                  setLoadedPresetMeta(null);
                  onChangeRequest({
                    ...request,
                    reference_date: null,
                    exclude_match_id: null,
                  });
                }}
                className="inline-flex items-center gap-1 rounded-xl border border-slate-600/40 bg-navy-950 px-2.5 py-2 text-[11px] text-slate-300 hover:text-white transition"
                title="Clear preset date guard"
              >
                <RotateCcw className="h-3 w-3" />
                Clear Preset
              </button>
            )}
            <button
              type="button"
              onClick={onRunSimulation}
              disabled={loading || !cohortSupported || Boolean(validationError)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-electric-500 px-4 py-2 text-xs font-semibold text-white shadow-blue-glow hover:bg-electric-400 disabled:opacity-45 disabled:cursor-not-allowed transition"
            >
              <Play className="h-3.5 w-3.5 fill-current" />
              {loading ? 'Simulating…' : 'Run Simulation'}
            </button>
          </div>
        </div>

        {/* Historical Preset Picker Drawer */}
        {presetOpen && (
          <div className="rounded-xl border border-sky-400/20 bg-navy-950/90 p-4 space-y-3">
            <div className="flex flex-col md:flex-row md:items-end justify-between gap-3">
              <div className="flex-1 space-y-1">
                <label className="text-[11px] font-medium text-slate-300" htmlFor="preset-search">
                  Search {fmt} ({request.gender}) Archive or Enter Match ID
                </label>
                <div className="relative">
                  <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    id="preset-search"
                    type="text"
                    value={matchQuery}
                    onChange={(e) => setMatchQuery(e.target.value)}
                    placeholder="Filter by team, competition or venue…"
                    className="cric-input w-full pl-8 text-xs py-1.5"
                  />
                </div>
              </div>
              <div className="flex flex-wrap items-end gap-2">
                <div>
                  <label className="block text-[10px] text-slate-400 mb-1" htmlFor="preset-id-direct">
                    Match ID
                  </label>
                  <input
                    id="preset-id-direct"
                    type="text"
                    value={manualMatchId}
                    onChange={(e) => setManualMatchId(e.target.value)}
                    placeholder="e.g. 995469"
                    className="cric-input w-28 text-xs py-1.5"
                  />
                </div>
                <div>
                  <label className="block text-[10px] text-slate-400 mb-1" htmlFor="preset-inn">
                    Innings
                  </label>
                  <input
                    id="preset-inn"
                    type="number"
                    min={1}
                    max={4}
                    value={presetInnings}
                    onChange={(e) => setPresetInnings(e.target.value)}
                    placeholder="Auto"
                    className="cric-input w-16 text-xs py-1.5"
                  />
                </div>
                <div>
                  <label className="block text-[10px] text-slate-400 mb-1" htmlFor="preset-ov">
                    Checkpoint Ov
                  </label>
                  <input
                    id="preset-ov"
                    type="number"
                    step="0.1"
                    min={0.1}
                    value={presetCheckpointOvers}
                    onChange={(e) => setPresetCheckpointOvers(e.target.value)}
                    placeholder="Mid"
                    className="cric-input w-20 text-xs py-1.5"
                  />
                </div>
                <button
                  type="button"
                  disabled={presetLoading || !manualMatchId.trim()}
                  onClick={() => handleLoadPreset(manualMatchId)}
                  className="rounded-xl border border-electric-400/40 bg-electric-500/20 px-3 py-1.5 text-xs font-medium text-sky-200 hover:bg-electric-500/30 disabled:opacity-40"
                >
                  {presetLoading ? 'Loading…' : 'Load ID'}
                </button>
              </div>
            </div>

            {presetError != null && <SimulatorErrorAlert error={presetError} />}

            {matchesLoading ? (
              <p className="text-xs text-slate-400 py-2">Loading verified {fmt} matches…</p>
            ) : matchList.length === 0 ? (
              <p className="text-xs text-slate-400 py-2">
                No historical matches found for {fmt} ({request.gender}) matching your search.
              </p>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 max-h-48 overflow-y-auto pr-1">
                {matchList.map((m) => (
                  <button
                    key={m.match_id}
                    type="button"
                    disabled={presetLoading}
                    onClick={() => handleLoadPreset(m.match_id)}
                    className="text-left rounded-lg border border-sky-400/15 bg-navy-900/90 p-2.5 hover:border-electric-400/45 transition space-y-1"
                  >
                    <div className="flex items-center justify-between gap-1 text-xs font-medium text-slate-100">
                      <span className="truncate">{formatMatchTeamsLabel(m.teams)}</span>
                      <span className="text-[10px] font-mono text-sky-300 shrink-0">{m.match_id}</span>
                    </div>
                    <div className="text-[11px] text-slate-400 truncate">
                      {m.match_date} · {m.competition || m.canonical_format}
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {loadedPresetMeta && (
          <div className="rounded-xl border border-emerald-400/25 bg-emerald-950/15 px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="text-emerald-200">
              Loaded checkpoint from <strong className="font-semibold">{loadedPresetMeta.batting_team_name}</strong> vs{' '}
              <strong className="font-semibold">{loadedPresetMeta.bowling_team_name}</strong> ({loadedPresetMeta.match_date} ·{' '}
              {loadedPresetMeta.checkpoint_overs} ov / {loadedPresetMeta.checkpoint_balls} legal balls)
            </span>
            <span className="text-[11px] text-emerald-300/80 font-mono">
              Zero-leakage cutoff &lt; {loadedPresetMeta.match_date}
            </span>
          </div>
        )}

        {/* Primary Match State Inputs */}
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          <div>
            <label className="block text-[11px] font-medium text-slate-300 mb-1" htmlFor="sim-innings">
              Innings
            </label>
            <select
              id="sim-innings"
              value={request.innings_number}
              onChange={(e) => {
                const inn = Number(e.target.value);
                onChangeRequest({
                  ...request,
                  innings_number: inn,
                  target_runs:
                    !isTestFc && inn === 2
                      ? request.target_runs ?? Math.max(request.current_score + 40, 165)
                      : null,
                });
              }}
              className="cric-select w-full"
            >
              <option value={1}>1st Innings</option>
              <option value={2}>2nd Innings</option>
              {isTestFc && <option value={3}>3rd Innings</option>}
              {isTestFc && <option value={4}>4th Innings</option>}
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-medium text-slate-300 mb-1" htmlFor="sim-score">
              Current Runs
            </label>
            <input
              id="sim-score"
              type="number"
              min={0}
              max={1500}
              value={request.current_score}
              onChange={(e) => updateField('current_score', Math.max(0, Number(e.target.value) || 0))}
              className="cric-input w-full py-1.5 text-xs tabular-nums-mono"
            />
          </div>

          <div>
            <label className="block text-[11px] font-medium text-slate-300 mb-1" htmlFor="sim-wickets">
              Wickets Lost (0–9)
            </label>
            <input
              id="sim-wickets"
              type="number"
              min={0}
              max={9}
              value={request.wickets_lost}
              onChange={(e) =>
                updateField('wickets_lost', Math.min(9, Math.max(0, Math.round(Number(e.target.value) || 0))))
              }
              className="cric-input w-full py-1.5 text-xs tabular-nums-mono"
            />
          </div>

          <div>
            <label className="block text-[11px] font-medium text-slate-300 mb-1" htmlFor="sim-overs">
              Overs ({isHundred ? '.0–.4 (5b)' : '.0–.5 (6b)'})
            </label>
            <input
              id="sim-overs"
              type="number"
              step="0.1"
              min={0}
              max={stdMaxOvers ? stdMaxOvers - 0.1 : 300}
              value={request.overs_completed}
              onChange={(e) => {
                const raw = Number(e.target.value);
                onChangeRequest({
                  ...request,
                  overs_completed: Number.isFinite(raw) ? raw : 0,
                  balls_completed_override: null,
                });
              }}
              className="cric-input w-full py-1.5 text-xs tabular-nums-mono"
            />
          </div>

          {!isTestFc && request.innings_number === 2 ? (
            <div>
              <label className="block text-[11px] font-medium text-slate-300 mb-1" htmlFor="sim-target">
                Target Runs
              </label>
              <input
                id="sim-target"
                type="number"
                min={1}
                max={1500}
                value={request.target_runs ?? ''}
                onChange={(e) =>
                  updateField('target_runs', e.target.value ? Math.max(1, Number(e.target.value)) : null)
                }
                className="cric-input w-full py-1.5 text-xs tabular-nums-mono"
              />
            </div>
          ) : (
            <div>
              <label className="block text-[11px] font-medium text-slate-300 mb-1" htmlFor="sim-w5">
                Wkts Last 5 Ov (Opt)
              </label>
              <input
                id="sim-w5"
                type="number"
                min={0}
                max={9}
                placeholder="Median"
                value={request.wickets_last_5_overs ?? ''}
                onChange={(e) =>
                  updateField(
                    'wickets_last_5_overs',
                    e.target.value === '' ? null : Math.min(9, Math.max(0, Number(e.target.value))),
                  )
                }
                className="cric-input w-full py-1.5 text-xs tabular-nums-mono"
              />
            </div>
          )}

          {!isTestFc ? (
            <div>
              <label className="block text-[11px] font-medium text-slate-300 mb-1" htmlFor="sim-sched-overs">
                Scheduled Ov (Opt)
              </label>
              <input
                id="sim-sched-overs"
                type="number"
                step="0.1"
                min={1}
                max={stdMaxOvers ?? 50}
                placeholder={String(stdMaxOvers ?? 20)}
                value={request.scheduled_overs ?? ''}
                onChange={(e) =>
                  updateField('scheduled_overs', e.target.value ? Number(e.target.value) : null)
                }
                className="cric-input w-full py-1.5 text-xs tabular-nums-mono"
              />
            </div>
          ) : (
            <div>
              <label className="block text-[11px] font-medium text-slate-300 mb-1" htmlFor="sim-toss">
                Toss Decision
              </label>
              <select
                id="sim-toss"
                value={request.toss_decision ?? 'field'}
                onChange={(e) => updateField('toss_decision', e.target.value as 'bat' | 'field')}
                className="cric-select w-full"
              >
                <option value="bat">Bat</option>
                <option value="field">Field</option>
              </select>
            </div>
          )}
        </div>

        {/* Team, Competition & Venue Context Row */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-1">
          <div>
            <label className="block text-[11px] text-slate-400 mb-1" htmlFor="sim-bat-team">
              Batting Team (Causal Priors)
            </label>
            <select
              id="sim-bat-team"
              value={request.batting_team_id ?? ''}
              onChange={(e) => updateField('batting_team_id', e.target.value || null)}
              className="cric-select w-full"
            >
              <option value="">Cohort Neutral (0.50)</option>
              {catalogs.teams.map((t) => (
                <option key={t.team_id} value={t.team_id}>
                  {t.canonical_team_name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[11px] text-slate-400 mb-1" htmlFor="sim-bowl-team">
              Bowling Team (Causal Priors)
            </label>
            <select
              id="sim-bowl-team"
              value={request.bowling_team_id ?? ''}
              onChange={(e) => updateField('bowling_team_id', e.target.value || null)}
              className="cric-select w-full"
            >
              <option value="">Cohort Neutral (0.50)</option>
              {catalogs.teams.map((t) => (
                <option key={t.team_id} value={t.team_id}>
                  {t.canonical_team_name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[11px] text-slate-400 mb-1" htmlFor="sim-venue">
              Venue (Par &amp; Bias Priors)
            </label>
            <select
              id="sim-venue"
              value={request.venue_id ?? ''}
              onChange={(e) => updateField('venue_id', e.target.value || null)}
              className="cric-select w-full"
            >
              <option value="">Format Global Baseline</option>
              {catalogs.venues.map((v) => (
                <option key={v.venue_id} value={v.venue_id}>
                  {v.canonical_venue_name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[11px] text-slate-400 mb-1" htmlFor="sim-competition">
              Competition Tier Inference
            </label>
            <select
              id="sim-competition"
              value={request.competition ?? ''}
              onChange={(e) => {
                const compName = e.target.value || null;
                const matched = catalogs.competitions.find((c) => c.competition === compName);
                onChangeRequest({
                  ...request,
                  competition: compName,
                  competition_tier: (matched?.competition_tier as WhatIfSimulationRequest['competition_tier']) ?? null,
                });
              }}
              className="cric-select w-full"
            >
              <option value="">Auto-Infer from Format ({fmt})</option>
              {catalogs.competitions.map((c) => (
                <option key={c.competition} value={c.competition}>
                  {c.competition} ({c.competition_tier})
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Section E: Dedicated Hundred 5-Ball Over & Direct Ball Control Panel */}
        {isHundred && (
          <div
            data-testid="hundred-simulator-panel"
            className="rounded-xl border border-electric-400/25 bg-electric-500/5 p-4 space-y-2.5"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-electric-400" />
                <h3 className="text-xs font-semibold uppercase tracking-wider text-electric-200">
                  Hundred 100-Ball Engine (5 Balls / Over)
                </h3>
              </div>
              <span className="text-xs font-mono text-sky-200">
                {safeCurrentBalls} / {maxBallsDisplay ?? 100} legal balls ({formatLegalBallsAsOvers(safeCurrentBalls, 5)} sets)
              </span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 items-center">
              <div className="space-y-1">
                <label className="text-[11px] text-slate-300" htmlFor="hundred-balls-override">
                  Direct Balls Completed Override (0–99)
                </label>
                <div className="flex items-center gap-3">
                  <input
                    id="hundred-balls-override"
                    type="range"
                    min={0}
                    max={(maxBallsDisplay ?? 100) - 1}
                    value={Math.min((maxBallsDisplay ?? 100) - 1, safeCurrentBalls)}
                    onChange={(e) => {
                      const b = Number(e.target.value);
                      onChangeRequest({
                        ...request,
                        balls_completed_override: b,
                        overs_completed: legalBallsToOversNumber(b, 5),
                      });
                    }}
                    className="w-full accent-sky-400"
                  />
                  <input
                    aria-label="Hundred direct balls numeric input"
                    type="number"
                    min={0}
                    max={99}
                    value={request.balls_completed_override ?? safeCurrentBalls}
                    onChange={(e) => {
                      const b = Math.max(0, Math.round(Number(e.target.value) || 0));
                      onChangeRequest({
                        ...request,
                        balls_completed_override: b,
                        overs_completed: legalBallsToOversNumber(b, 5),
                      });
                    }}
                    className="cric-input w-20 py-1 text-xs tabular-nums-mono"
                  />
                </div>
              </div>
              <div className="text-[11px] text-slate-400 leading-relaxed">
                Uses 5-ball overs (fractional digits <span className="font-mono text-slate-200">.0–.4</span>). Fractional digits <span className="font-mono text-rose-300">.5–.9</span> are rejected cleanly with <span className="font-mono text-slate-200">INVALID_OVERS</span>.
              </div>
            </div>
          </div>
        )}

        {/* Section D: Dedicated Test / First-Class Multi-Innings Context Panel */}
        {isTestFc && (
          <div
            data-testid="test-match-simulator-panel"
            className="rounded-xl border border-sky-400/20 bg-navy-950/85 p-4 space-y-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Sliders className="h-4 w-4 text-sky-400" />
                <h3 className="text-xs font-semibold uppercase tracking-wider text-sky-200">
                  Red-Ball Multi-Innings State ({fmt})
                </h3>
              </div>
              {leadRaw !== null && (
                <span className="rounded-full border border-sky-400/25 bg-navy-800 px-2.5 py-0.5 text-xs font-medium text-sky-200">
                  Live Team 1 Margin: {leadRaw >= 0 ? `+${leadRaw} lead` : `${leadRaw} deficit`}
                </span>
              )}
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div>
                <label className="block text-[11px] text-slate-300 mb-1" htmlFor="test-side">
                  Batting Side
                </label>
                <select
                  id="test-side"
                  value={request.is_team1_batting ? 'team1' : 'team2'}
                  onChange={(e) => updateField('is_team1_batting', e.target.value === 'team1')}
                  className="cric-select w-full"
                >
                  <option value="team1">Team 1 (1st-Inn Order)</option>
                  <option value="team2">Team 2 (Follow-on/Chasing)</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] text-slate-300 mb-1" htmlFor="test-p1">
                  Prior Team 1 Runs
                </label>
                <input
                  id="test-p1"
                  type="number"
                  min={0}
                  max={2000}
                  value={request.prior_team1_runs ?? 0}
                  onChange={(e) => updateField('prior_team1_runs', Math.max(0, Number(e.target.value) || 0))}
                  className="cric-input w-full py-1.5 text-xs tabular-nums-mono"
                />
              </div>
              <div>
                <label className="block text-[11px] text-slate-300 mb-1" htmlFor="test-p2">
                  Prior Team 2 Runs
                </label>
                <input
                  id="test-p2"
                  type="number"
                  min={0}
                  max={2000}
                  value={request.prior_team2_runs ?? 0}
                  onChange={(e) => updateField('prior_team2_runs', Math.max(0, Number(e.target.value) || 0))}
                  className="cric-input w-full py-1.5 text-xs tabular-nums-mono"
                />
              </div>
              <div>
                <label className="block text-[11px] text-slate-300 mb-1" htmlFor="test-pov">
                  Prior Match Overs
                </label>
                <input
                  id="test-pov"
                  type="number"
                  step="0.1"
                  min={0}
                  max={450}
                  value={request.prior_match_overs ?? 0}
                  onChange={(e) => updateField('prior_match_overs', Math.max(0, Number(e.target.value) || 0))}
                  className="cric-input w-full py-1.5 text-xs tabular-nums-mono"
                />
              </div>
            </div>
          </div>
        )}

        {validationError && (
          <div role="alert" className="rounded-xl border border-amber-400/30 bg-amber-950/20 px-3.5 py-2 text-xs text-amber-200">
            {validationError}
          </div>
        )}
        {error != null && <SimulatorErrorAlert error={error} onRetry={onRunSimulation} />}
      </div>

      {/* Baseline Prediction Results Deck */}
      {pred && simulation && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          {/* Win Probability Panel */}
          <div className="cric-card p-5 lg:col-span-7 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold text-white">
                  {isTestFc ? 'Test / Multi-Innings Three-Way Outcome' : 'Win Probability Split'}
                </h3>
                <p className="text-[11px] text-slate-400 mt-0.5">
                  Calibrated statistical estimate ({simulation.canonical_format} · Innings {simulation.innings_number})
                </p>
              </div>
              <CohortModelPill
                modelId={simulation.models_used[simulation.models_used.length - 1]?.model_id ?? activeModels[0]?.model_id}
                tier={simulation.competition_tier}
                bpo={simulation.balls_per_over}
              />
            </div>

            {isTestFc ? (
              <div className="space-y-3">
                <div className="h-4 w-full rounded-full overflow-hidden flex bg-navy-950 border border-sky-400/15">
                  <div
                    style={{ width: `${(pred.team1_win_probability ?? 0) * 100}%` }}
                    className="bg-electric-500 transition-all duration-300"
                    title={`Team 1 Win ${formatProbPct(pred.team1_win_probability)}`}
                  />
                  <div
                    style={{ width: `${(pred.draw_probability ?? 0) * 100}%` }}
                    className="bg-slate-400 transition-all duration-300"
                    title={`Draw ${formatProbPct(pred.draw_probability)}`}
                  />
                  <div
                    style={{ width: `${(pred.team2_win_probability ?? 0) * 100}%` }}
                    className="bg-amber-400 transition-all duration-300"
                    title={`Team 2 Win ${formatProbPct(pred.team2_win_probability)}`}
                  />
                </div>
                <div className="grid grid-cols-3 gap-3">
                  <div className="cric-panel p-3">
                    <div className="text-[11px] text-slate-400">Team 1 Win</div>
                    <div className="text-xl font-bold text-electric-300 tabular-nums-mono mt-0.5">
                      {formatProbPct(pred.team1_win_probability)}
                    </div>
                  </div>
                  <div className="cric-panel p-3">
                    <div className="text-[11px] text-slate-400">Draw / Tie</div>
                    <div className="text-xl font-bold text-slate-200 tabular-nums-mono mt-0.5">
                      {formatProbPct(pred.draw_probability)}
                    </div>
                  </div>
                  <div className="cric-panel p-3">
                    <div className="text-[11px] text-slate-400">Team 2 Win</div>
                    <div className="text-xl font-bold text-amber-300 tabular-nums-mono mt-0.5">
                      {formatProbPct(pred.team2_win_probability)}
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <div className="space-y-3">
                <div className="h-4 w-full rounded-full overflow-hidden flex bg-navy-950 border border-sky-400/15">
                  <div
                    style={{ width: `${(pred.batting_team_win_probability ?? 0) * 100}%` }}
                    className="bg-gradient-to-r from-electric-500 to-sky-400 transition-all duration-300"
                  />
                  <div
                    style={{ width: `${(pred.bowling_team_win_probability ?? 0) * 100}%` }}
                    className="bg-slate-700 transition-all duration-300"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div className="cric-panel p-3.5">
                    <div className="text-[11px] text-slate-400">Batting Side Win Probability</div>
                    <div className="text-2xl font-bold text-sky-300 tabular-nums-mono mt-0.5">
                      {formatProbPct(pred.batting_team_win_probability)}
                    </div>
                  </div>
                  <div className="cric-panel p-3.5">
                    <div className="text-[11px] text-slate-400">Bowling Side Win Probability</div>
                    <div className="text-2xl font-bold text-slate-200 tabular-nums-mono mt-0.5">
                      {formatProbPct(pred.bowling_team_win_probability)}
                    </div>
                  </div>
                </div>
              </div>
            )}

            <p className="text-[11px] text-slate-400 leading-relaxed">{simulation.disclaimer}</p>
          </div>

          {/* Projected Score OR Chase Diagnostics Card */}
          <div className="cric-card p-5 lg:col-span-5 flex flex-col justify-between space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Target className="h-4 w-4 text-sky-400" />
                <h3 className="text-sm font-semibold text-white">
                  {pred.projected_score_mean != null
                    ? '1st-Innings Score Projection'
                    : isTestFc
                      ? 'Multi-Innings Match Diagnostics'
                      : '2nd-Innings Chase State'}
                </h3>
              </div>
              <span className="text-[11px] text-slate-400 font-mono">
                CRR {String(diag.current_run_rate ?? '—')}
              </span>
            </div>

            {pred.projected_score_mean != null ? (
              <div className="grid grid-cols-3 gap-2.5">
                <div className="cric-panel p-3">
                  <div className="text-[10px] uppercase tracking-wide text-slate-400">P25 Low</div>
                  <div className="text-lg font-semibold text-slate-200 tabular-nums-mono mt-0.5">
                    {pred.projected_score_p25}
                  </div>
                </div>
                <div className="rounded-xl border border-electric-400/35 bg-electric-500/10 p-3">
                  <div className="text-[10px] uppercase tracking-wide text-sky-300">Projected</div>
                  <div className="text-xl font-bold text-white tabular-nums-mono mt-0.5">
                    {pred.projected_score_mean}
                  </div>
                </div>
                <div className="cric-panel p-3">
                  <div className="text-[10px] uppercase tracking-wide text-slate-400">P75 High</div>
                  <div className="text-lg font-semibold text-slate-200 tabular-nums-mono mt-0.5">
                    {pred.projected_score_p75}
                  </div>
                </div>
              </div>
            ) : !isTestFc ? (
              <div className="grid grid-cols-3 gap-2.5">
                <div className="cric-panel p-3">
                  <div className="text-[10px] uppercase tracking-wide text-slate-400">Runs Needed</div>
                  <div className="text-lg font-bold text-white tabular-nums-mono mt-0.5">
                    {String(diag.runs_remaining ?? '—')}
                  </div>
                </div>
                <div className="cric-panel p-3">
                  <div className="text-[10px] uppercase tracking-wide text-slate-400">Balls Left</div>
                  <div className="text-lg font-bold text-sky-300 tabular-nums-mono mt-0.5">
                    {String(diag.balls_remaining ?? '—')}
                  </div>
                </div>
                <div className="cric-panel p-3">
                  <div className="text-[10px] uppercase tracking-wide text-slate-400">Req Rate</div>
                  <div className="text-lg font-bold text-amber-300 tabular-nums-mono mt-0.5">
                    {String(diag.required_run_rate ?? '—')}
                  </div>
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-2 gap-2.5">
                <div className="cric-panel p-3">
                  <div className="text-[10px] uppercase tracking-wide text-slate-400">Match Balls Elapsed</div>
                  <div className="text-lg font-bold text-white tabular-nums-mono mt-0.5">
                    {String(diag.match_balls_elapsed ?? '—')}
                  </div>
                </div>
                <div className="cric-panel p-3">
                  <div className="text-[10px] uppercase tracking-wide text-slate-400">Team 1 Lead</div>
                  <div className="text-lg font-bold text-sky-300 tabular-nums-mono mt-0.5">
                    {String(diag.team1_lead ?? '—')}
                  </div>
                </div>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400 border-t border-sky-400/10 pt-2">
              <span>Venue Causal Par: {String(diag.venue_par_score ?? '—')}</span>
              <span>Observed State: {request.current_score}/{request.wickets_lost} ({request.overs_completed} ov)</span>
            </div>
          </div>

          <div className="lg:col-span-12">
            <SimulatorNoticeList fallbacks={simulation.feature_fallbacks} warnings={simulation.warnings} />
          </div>
        </div>
      )}
    </section>
  );
}
