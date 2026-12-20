import { useCallback, useEffect, useState } from 'react';
import { History, Lock, Play, Search } from 'lucide-react';
import { explainHistoricalReview } from '../../api/explainerApi';
import {
  SUPPORTED_FORMATS,
  fetchHistoricalMatchesForPreset,
  formatMatchTeamsLabel,
} from '../../api/simulationApi';
import type {
  CanonicalFormat,
  GenderParam,
  HistoricalReviewResponse,
  MatchSummary,
  WhatIfScenarioOverrides,
} from '../../types/api';
import { CardSkeleton, EmptyStateCard } from '../common/StateCards';
import { formatProbPct } from '../simulator/SimulatorShared';
import {
  BulletNarrativeCard,
  ConfidenceProvenanceBar,
  ContributionWaterfallChart,
  CounterfactualDeltaCard,
  ExplainerErrorCard,
  LimitationsAndGapsPanel,
  ObservedBadge,
  SimulatorEstimateBadge,
} from './ExplainerShared';

const FEATURED_SEED_MATCHES: Array<{ id: string; label: string; format: CanonicalFormat; gender: GenderParam }> = [
  { id: '995469', label: 'AUS vs SL · Men\'s T20I Colombo (2016-09-09)', format: 'T20I', gender: 'male' },
  { id: '1521230', label: 'Women\'s Hundred · Lord\'s 5-ball (2026-08-16)', format: 'Hundred', gender: 'female' },
  { id: '995455', label: 'SL vs AUS · Men\'s Test SSC Colombo (2016-08-13)', format: 'Test', gender: 'male' },
  { id: '955069', label: 'UP vs Baroda · Domestic T20 SMAT (2016-01-20)', format: 'T20', gender: 'male' },
  { id: '979845', label: 'Men\'s List-A International (WCL)', format: 'List-A', gender: 'male' },
  { id: '798375', label: 'Women\'s Ashes Test (Blocked Cohort Test)', format: 'Test', gender: 'female' },
];

export function HistoricalReviewPanel() {
  const [matchId, setMatchId] = useState<string>('995469');
  const [inningsNumber, setInningsNumber] = useState<string>('');
  const [oversCheckpoint, setOversCheckpoint] = useState<string>('10.0');
  const [enableAlternative, setEnableAlternative] = useState<boolean>(true);
  const [altScenario, setAltScenario] = useState<WhatIfScenarioOverrides>({
    additional_runs: 12,
    wickets_lost_delta: -1,
    overs_delta: 0,
  });

  // Match search browser
  const [filterFmt, setFilterFmt] = useState<CanonicalFormat>('T20I');
  const [filterGender, setFilterGender] = useState<GenderParam>('male');
  const [matchQuery, setMatchQuery] = useState<string>('');
  const [matchesList, setMatchesList] = useState<MatchSummary[]>([]);
  const [loadingMatches, setLoadingMatches] = useState(false);

  const [data, setData] = useState<HistoricalReviewResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      setLoadingMatches(true);
      fetchHistoricalMatchesForPreset({
        canonicalFormat: filterFmt,
        gender: filterGender,
        search: matchQuery.trim() || undefined,
        pageSize: 12,
      })
        .then((res) => setMatchesList(res.data || []))
        .catch(() => setMatchesList([]))
        .finally(() => setLoadingMatches(false));
    }, 220);
    return () => clearTimeout(timer);
  }, [filterFmt, filterGender, matchQuery]);

  const runReview = useCallback(
    async (targetMatchId: string, innStr: string, ovStr: string, useAlt: boolean, sc: WhatIfScenarioOverrides) => {
      if (!targetMatchId.trim()) return;
      setLoading(true);
      setError(null);
      try {
        const res = await explainHistoricalReview({
          match_id: targetMatchId.trim(),
          innings_number: innStr ? Number(innStr) : undefined,
          overs_checkpoint: ovStr ? Number(ovStr) : undefined,
          alternative_scenario: useAlt ? sc : undefined,
        });
        setData(res.data);
      } catch (err) {
        setData(null);
        setError(err);
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  useEffect(() => {
    void runReview(matchId, inningsNumber, oversCheckpoint, enableAlternative, altScenario);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <section aria-label="Historical Match Review" className="space-y-4">
      <div className="cric-card p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-sky-400/10 pb-3">
          <div className="flex items-center gap-2">
            <History className="h-4 w-4 text-sky-400" />
            <h2 className="text-base font-semibold text-white">Historical Match Decision Review (Zero-Leakage Checkpoint)</h2>
          </div>
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-400/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-200">
            <Lock className="h-3 w-3" />
            Strict Cutoff &lt; Match Date &amp; &le; Checkpoint Balls
          </span>
        </div>

        {/* Quick universal preset matches */}
        <div className="flex flex-wrap gap-1.5">
          {FEATURED_SEED_MATCHES.map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => {
                setMatchId(m.id);
                const cp = m.format === 'Hundred' ? '5.0' : m.format === 'Test' ? '' : '10.0';
                setOversCheckpoint(cp);
                setInningsNumber('');
                void runReview(m.id, '', cp, enableAlternative, altScenario);
              }}
              className={`rounded-lg px-2.5 py-1 text-[11px] border transition ${
                matchId === m.id
                  ? 'border-sky-400/50 bg-sky-500/15 text-sky-200'
                  : 'border-sky-400/15 bg-navy-950/75 text-slate-400 hover:text-white'
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>

        {/* Search historical catalog */}
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5">
          <select value={filterFmt} onChange={(e) => setFilterFmt(e.target.value as CanonicalFormat)} className="cric-select">
            {SUPPORTED_FORMATS.map((f) => (
              <option key={f} value={f}>{f}</option>
            ))}
          </select>
          <select value={filterGender} onChange={(e) => setFilterGender(e.target.value as GenderParam)} className="cric-select">
            <option value="male">Men&apos;s (male)</option>
            <option value="female">Women&apos;s (female)</option>
          </select>
          <div className="sm:col-span-2 flex items-center gap-2">
            <Search className="h-3.5 w-3.5 text-sky-400 shrink-0" />
            <input
              type="text"
              placeholder="Search historical match (team, venue, competition)..."
              value={matchQuery}
              onChange={(e) => setMatchQuery(e.target.value)}
              className="cric-input w-full py-1.5 text-xs"
            />
          </div>
        </div>

        {!loadingMatches && matchesList.length > 0 && (
          <div className="flex gap-2 overflow-x-auto pb-1">
            {matchesList.slice(0, 8).map((m) => (
              <button
                key={m.match_id}
                type="button"
                onClick={() => {
                  setMatchId(m.match_id);
                  setOversCheckpoint('');
                  setInningsNumber('');
                  void runReview(m.match_id, '', '', enableAlternative, altScenario);
                }}
                className="shrink-0 rounded-xl border border-sky-400/15 bg-navy-950/80 px-3 py-1.5 text-left text-[11px] hover:border-sky-400/45 transition"
              >
                <div className="font-semibold text-slate-200">{formatMatchTeamsLabel(m.teams)}</div>
                <div className="text-slate-400">
                  {m.canonical_format || m.format_group} · {m.match_date}
                </div>
              </button>
            ))}
          </div>
        )}

        {/* Checkpoint & Alternative controls */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void runReview(matchId, inningsNumber, oversCheckpoint, enableAlternative, altScenario);
          }}
          className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 items-end"
        >
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Match ID</span>
            <input
              type="text"
              value={matchId}
              onChange={(e) => setMatchId(e.target.value)}
              className="cric-input w-full py-1.5 text-xs font-mono"
            />
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Innings (blank=auto)</span>
            <input
              type="number"
              min={1}
              max={4}
              placeholder="Auto"
              value={inningsNumber}
              onChange={(e) => setInningsNumber(e.target.value)}
              className="cric-input w-full py-1.5 text-xs"
            />
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Overs Checkpoint</span>
            <input
              type="number"
              step="0.1"
              min={0}
              placeholder="Mid-innings"
              value={oversCheckpoint}
              onChange={(e) => setOversCheckpoint(e.target.value)}
              className="cric-input w-full py-1.5 text-xs"
            />
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Alt Runs Delta</span>
            <input
              type="number"
              disabled={!enableAlternative}
              value={altScenario.additional_runs ?? 0}
              onChange={(e) => setAltScenario({ ...altScenario, additional_runs: Number(e.target.value) || 0 })}
              className="cric-input w-full py-1.5 text-xs disabled:opacity-45"
            />
          </label>
          <div className="flex items-center pb-1.5">
            <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={enableAlternative}
                onChange={(e) => setEnableAlternative(e.target.checked)}
                className="rounded border-sky-400/30 bg-navy-900"
              />
              Alternative Scenario
            </label>
          </div>
          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-electric-500 px-3.5 py-2 text-xs font-semibold text-white hover:bg-electric-400 disabled:opacity-50 transition shadow-blue-glow"
          >
            <Play className="h-3.5 w-3.5" />
            Replay Review
          </button>
        </form>
      </div>

      {loading && <CardSkeleton rows={5} heightClass="h-64" />}

      {!loading && error !== null && (
        <ExplainerErrorCard error={error} onRetry={() => void runReview(matchId, inningsNumber, oversCheckpoint, enableAlternative, altScenario)} />
      )}

      {!loading && !error && !data && (
        <EmptyStateCard title="Select a Match for Review" message="Choose any historical match above to inspect pre-outcome checkpoint attribution." />
      )}

      {!loading && !error && data && (
        <div className="space-y-4">
          <BulletNarrativeCard
            title={`Historical Review · ${data.canonical_format} (${data.gender}) · ${data.match_date}`}
            summary={data.summary}
            bullets={data.bullet_points}
            badges={
              <>
                <SimulatorEstimateBadge label="Pre-Outcome Checkpoint Model" />
                <ObservedBadge label="Observed Post-Hoc Outcome Separated" />
              </>
            }
          />

          {/* Separated Causal Checkpoint vs Observed Outcome */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="cric-card p-5 space-y-2 border-sky-400/25">
              <div className="flex items-center justify-between">
                <h4 className="text-sm font-semibold text-white">Pre-Outcome Checkpoint State</h4>
                <span className="text-[11px] font-mono text-sky-300">{data.balls_per_over}-ball overs</span>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
                <div className="cric-panel p-2.5">
                  <div className="text-slate-400">Batting</div>
                  <div className="font-semibold text-slate-100">{data.checkpoint_state.batting_team_name || '—'}</div>
                </div>
                <div className="cric-panel p-2.5">
                  <div className="text-slate-400">Score</div>
                  <div className="font-bold text-white tabular-nums-mono">
                    {data.checkpoint_state.current_score}/{data.checkpoint_state.wickets_lost} ({data.checkpoint_state.checkpoint_overs} ov)
                  </div>
                </div>
                <div className="cric-panel p-2.5">
                  <div className="text-slate-400">Win Estimate</div>
                  <div className="font-bold text-sky-300 tabular-nums-mono">
                    {data.simulation_result.baseline_prediction.team1_win_probability !== null &&
                    data.simulation_result.baseline_prediction.team1_win_probability !== undefined
                      ? formatProbPct(data.simulation_result.baseline_prediction.team1_win_probability)
                      : formatProbPct(data.simulation_result.baseline_prediction.batting_team_win_probability)}
                  </div>
                </div>
              </div>
              <p className="text-[11px] text-emerald-300/90 leading-relaxed">{data.causal_guard.note}</p>
            </div>

            <div className="cric-card p-5 space-y-2 border-emerald-400/25">
              <div className="flex items-center justify-between">
                <h4 className="text-sm font-semibold text-white">Observed Post-Hoc Outcome (Excluded From Inputs)</h4>
                <ObservedBadge label="Actual Result" />
              </div>
              <div className="cric-panel p-3 text-xs space-y-1">
                <div className="text-sm font-semibold text-emerald-200">
                  {data.observed_match_outcome.winner_team_name
                    ? `${data.observed_match_outcome.winner_team_name} won`
                    : data.observed_match_outcome.outcome_result || 'Recorded Outcome'}
                  {data.observed_match_outcome.win_by_runs ? ` by ${data.observed_match_outcome.win_by_runs} runs` : ''}
                  {data.observed_match_outcome.win_by_wickets ? ` by ${data.observed_match_outcome.win_by_wickets} wickets` : ''}
                </div>
                <div className="text-[11px] text-slate-400">
                  Toss: {data.observed_match_outcome.toss_winner_team_name || '—'} ({data.observed_match_outcome.toss_decision || '—'})
                </div>
              </div>
              <p className="text-[11px] text-amber-200/90 leading-relaxed">{data.counterfactual_disclaimer}</p>
            </div>
          </div>

          {data.attribution_result.model_explanations[0] && (
            <ContributionWaterfallChart explanation={data.attribution_result.model_explanations[0]} />
          )}

          {data.attribution_result.counterfactual_explanations.map((cf) => (
            <CounterfactualDeltaCard key={`hcf-${cf.model_id}-${cf.target_class || 'main'}`} counterfactual={cf} />
          ))}

          <ConfidenceProvenanceBar
            provenance={data.provenance}
            sampleLabel={`Cutoff ${data.causal_guard.checkpoint_balls}/${data.causal_guard.total_innings_legal_balls} legal balls`}
          />
          <LimitationsAndGapsPanel limitations={data.limitations} unsupportedGaps={data.unsupported_gaps} />
        </div>
      )}
    </section>
  );
}
