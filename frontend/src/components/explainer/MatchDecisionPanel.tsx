import { useEffect, useState } from 'react';
import { FlaskConical, Play, Search } from 'lucide-react';
import { explainMatchDecision } from '../../api/explainerApi';
import {
  SUPPORTED_FORMATS,
  ballsPerOverFor,
  checkCohortAvailability,
  searchSimulatorPlayers,
  type SimulatorCatalogBundle,
} from '../../api/simulationApi';
import type {
  CanonicalFormat,
  GenderParam,
  MatchDecisionExplainResponse,
  MatchDecisionType,
  ModelRunItem,
  PlayerSummary,
} from '../../types/api';
import { CardSkeleton, EmptyStateCard } from '../common/StateCards';
import { HeuristicProxyBadge, UnsupportedCohortCard, formatProbDeltaPts, formatProbPct } from '../simulator/SimulatorShared';
import {
  BulletNarrativeCard,
  ConfidenceProvenanceBar,
  ContributionWaterfallChart,
  ExplainerErrorCard,
  LimitationsAndGapsPanel,
  ObservedBadge,
  SimulatorEstimateBadge,
} from './ExplainerShared';

const QUICK_DEFAULT_PLAYER_BY_DECISION: Record<
  MatchDecisionType,
  { bowlerId: string; batterId: string; promotedId: string; format: CanonicalFormat; gender: GenderParam }
> = {
  toss_venue_choice: {
    bowlerId: '14f96089',
    batterId: 'ba607b88',
    promotedId: '52d1dbc8',
    format: 'T20I',
    gender: 'male',
  },
  bowling_selection: {
    bowlerId: '14f96089',
    batterId: 'ba607b88',
    promotedId: 'ba607b88',
    format: 'ODI',
    gender: 'male',
  },
  batting_order_shift: {
    bowlerId: '14f96089',
    batterId: 'ba607b88',
    promotedId: '52d1dbc8',
    format: 'Hundred',
    gender: 'female',
  },
};

export function MatchDecisionPanel({
  catalogs,
  models,
}: {
  catalogs: SimulatorCatalogBundle;
  models: ModelRunItem[];
}) {
  const [decisionType, setDecisionType] = useState<MatchDecisionType>('toss_venue_choice');
  const [canonicalFormat, setCanonicalFormat] = useState<CanonicalFormat>('T20I');
  const [gender, setGender] = useState<GenderParam>('male');
  const [venueId, setVenueId] = useState<string>('146a8a08');
  const [battingTeamId, setBattingTeamId] = useState<string>('male_intl_australia');
  const [bowlingTeamId, setBowlingTeamId] = useState<string>('male_intl_sri_lanka');
  const [tossDecision, setTossDecision] = useState<'bat' | 'field'>('bat');
  const [inningsNumber, setInningsNumber] = useState<number>(1);
  const [currentScore, setCurrentScore] = useState<number>(0);
  const [oversCompleted, setOversCompleted] = useState<number>(0);
  const [wicketsLost, setWicketsLost] = useState<number>(0);
  const [targetRuns, setTargetRuns] = useState<number>(285);

  // Bowling selection & Batting order controls
  const [bowlerId, setBowlerId] = useState<string>('14f96089');
  const [batterId, setBatterId] = useState<string>('ba607b88');
  const [allocatedOvers, setAllocatedOvers] = useState<number>(3);
  const [includeAlternatives, setIncludeAlternatives] = useState<boolean>(true);
  const [promotedBatterId, setPromotedBatterId] = useState<string>('52d1dbc8');
  const [replacedBatterId, setReplacedBatterId] = useState<string>('');
  const [horizonOvers, setHorizonOvers] = useState<number>(4);

  // Player search helper
  const [playerQuery, setPlayerQuery] = useState('');
  const [playerResults, setPlayerResults] = useState<PlayerSummary[]>([]);
  const [searchingPlayers, setSearchingPlayers] = useState(false);

  const [data, setData] = useState<MatchDecisionExplainResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const cohort = checkCohortAvailability(canonicalFormat, gender, models);
  const bpo = ballsPerOverFor(canonicalFormat);
  const genderTeams = catalogs.teams.filter((t) => !t.gender || t.gender === gender).slice(0, 120);

  useEffect(() => {
    const q = playerQuery.trim();
    if (q.length < 2) {
      setPlayerResults([]);
      return;
    }
    const timer = setTimeout(() => {
      setSearchingPlayers(true);
      searchSimulatorPlayers(q)
        .then((res) => setPlayerResults(res.data || []))
        .catch(() => setPlayerResults([]))
        .finally(() => setSearchingPlayers(false));
    }, 220);
    return () => clearTimeout(timer);
  }, [playerQuery]);

  const runExplain = async (nextType: MatchDecisionType = decisionType) => {
    const check = checkCohortAvailability(canonicalFormat, gender, models);
    if (!check.supported) {
      setData(null);
      setError(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await explainMatchDecision({
        decision_type: nextType,
        simulation: {
          canonical_format: canonicalFormat,
          gender,
          innings_number: inningsNumber,
          current_score: currentScore,
          overs_completed: oversCompleted,
          wickets_lost: wicketsLost,
          target_runs: inningsNumber === 2 && canonicalFormat !== 'Test' && canonicalFormat !== 'First-Class' ? targetRuns : undefined,
          batting_team_id: battingTeamId || undefined,
          bowling_team_id: bowlingTeamId || undefined,
          venue_id: venueId || undefined,
          toss_decision: tossDecision,
        },
        bowler_id: nextType === 'bowling_selection' ? bowlerId.trim() : undefined,
        batter_ids: nextType === 'bowling_selection' && batterId.trim() ? [batterId.trim()] : undefined,
        allocated_overs: nextType === 'bowling_selection' ? allocatedOvers : undefined,
        include_alternatives: nextType === 'bowling_selection' ? includeAlternatives : true,
        promoted_batter_id: nextType === 'batting_order_shift' ? promotedBatterId.trim() : undefined,
        replaced_batter_id: nextType === 'batting_order_shift' && replacedBatterId.trim() ? replacedBatterId.trim() : undefined,
        horizon_overs: nextType === 'batting_order_shift' ? horizonOvers : undefined,
      });
      setData(res.data);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void runExplain(decisionType);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const switchMode = (mode: MatchDecisionType) => {
    setDecisionType(mode);
    const preset = QUICK_DEFAULT_PLAYER_BY_DECISION[mode];
    if (mode === 'toss_venue_choice') {
      setCanonicalFormat('T20I');
      setGender('male');
      setInningsNumber(1);
      setCurrentScore(0);
      setOversCompleted(0);
      setWicketsLost(0);
      setVenueId('146a8a08');
      setBattingTeamId('male_intl_australia');
      setBowlingTeamId('male_intl_sri_lanka');
    } else if (mode === 'bowling_selection') {
      setCanonicalFormat('ODI');
      setGender('male');
      setInningsNumber(2);
      setCurrentScore(150);
      setOversCompleted(26.0);
      setWicketsLost(2);
      setTargetRuns(285);
      setBowlerId(preset.bowlerId);
      setBatterId(preset.batterId);
      setBattingTeamId('male_intl_india');
      setBowlingTeamId('male_intl_australia');
    } else {
      setCanonicalFormat('Hundred');
      setGender('female');
      setInningsNumber(1);
      setCurrentScore(68);
      setOversCompleted(11.2);
      setWicketsLost(2);
      setPromotedBatterId(preset.promotedId);
      setBattingTeamId('');
      setBowlingTeamId('');
    }
  };

  const tacEv = data?.statistical_evidence || {};
  const tossCmp = (tacEv.model_toss_comparison as Record<string, unknown> | undefined) || null;
  const venueHist = (tacEv.venue_history as Record<string, unknown> | undefined) || null;
  const lineupMu = (tacEv.lineup_matchup as Record<string, unknown> | undefined) || null;
  const altBowlers = (tacEv.alternative_bowlers as Array<Record<string, unknown>> | undefined) || [];
  const promDna = (tacEv.promoted_batter_dna as Record<string, unknown> | undefined) || null;

  return (
    <section aria-label="Match Decision Explanation" className="space-y-4">
      <div className="cric-card p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-sky-400/10 pb-3">
          <div className="flex items-center gap-2">
            <FlaskConical className="h-4 w-4 text-amber-300" />
            <h2 className="text-base font-semibold text-white">Tactical Match Decision Explainer</h2>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {(
              [
                ['toss_venue_choice', 'Toss & Venue Choice'],
                ['bowling_selection', 'Bowling Selection (Proxy)'],
                ['batting_order_shift', 'Batting Order Shift (Proxy)'],
              ] as Array<[MatchDecisionType, string]>
            ).map(([mId, lbl]) => (
              <button
                key={mId}
                type="button"
                onClick={() => switchMode(mId)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition border ${
                  decisionType === mId
                    ? 'border-sky-400/50 bg-sky-500/15 text-sky-200'
                    : 'border-sky-400/15 bg-navy-950/70 text-slate-400 hover:text-white'
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>
        </div>

        {/* Common format/gender/context controls */}
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3">
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Format</span>
            <select
              value={canonicalFormat}
              onChange={(e) => setCanonicalFormat(e.target.value as CanonicalFormat)}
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
              value={gender}
              onChange={(e) => setGender(e.target.value as GenderParam)}
              className="cric-select w-full"
            >
              <option value="male">male</option>
              <option value="female">female</option>
            </select>
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Innings</span>
            <input
              type="number"
              min={1}
              max={4}
              value={inningsNumber}
              onChange={(e) => setInningsNumber(Number(e.target.value) || 1)}
              className="cric-input w-full py-1.5 text-xs"
            />
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Score</span>
            <input
              type="number"
              min={0}
              value={currentScore}
              onChange={(e) => setCurrentScore(Number(e.target.value) || 0)}
              className="cric-input w-full py-1.5 text-xs"
            />
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Overs ({bpo}b/ov)</span>
            <input
              type="number"
              step="0.1"
              min={0}
              value={oversCompleted}
              onChange={(e) => setOversCompleted(Number(e.target.value) || 0)}
              className="cric-input w-full py-1.5 text-xs"
            />
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Wickets</span>
            <input
              type="number"
              min={0}
              max={9}
              value={wicketsLost}
              onChange={(e) => setWicketsLost(Number(e.target.value) || 0)}
              className="cric-input w-full py-1.5 text-xs"
            />
          </label>
        </div>

        {/* Decision-specific inputs */}
        {decisionType === 'toss_venue_choice' && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <label className="space-y-1 text-xs">
              <span className="text-slate-400">Toss Choice</span>
              <select
                value={tossDecision}
                onChange={(e) => setTossDecision(e.target.value as 'bat' | 'field')}
                className="cric-select w-full"
              >
                <option value="bat">Bat First</option>
                <option value="field">Field / Chase First</option>
              </select>
            </label>
            <label className="space-y-1 text-xs">
              <span className="text-slate-400">Venue</span>
              <select value={venueId} onChange={(e) => setVenueId(e.target.value)} className="cric-select w-full">
                <option value="">Any Venue</option>
                {catalogs.venues.slice(0, 120).map((v) => (
                  <option key={v.venue_id} value={v.venue_id}>{v.canonical_venue_name}</option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-xs">
              <span className="text-slate-400">Batting Team</span>
              <select value={battingTeamId} onChange={(e) => setBattingTeamId(e.target.value)} className="cric-select w-full">
                <option value="">Neutral Team</option>
                {genderTeams.map((t) => (
                  <option key={t.team_id} value={t.team_id}>{t.canonical_team_name}</option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-xs">
              <span className="text-slate-400">Opposition Team</span>
              <select value={bowlingTeamId} onChange={(e) => setBowlingTeamId(e.target.value)} className="cric-select w-full">
                <option value="">Neutral Opponent</option>
                {genderTeams.map((t) => (
                  <option key={t.team_id} value={t.team_id}>{t.canonical_team_name}</option>
                ))}
              </select>
            </label>
          </div>
        )}

        {decisionType === 'bowling_selection' && (
          <div className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <label className="space-y-1 text-xs">
                <span className="text-slate-400">Bowler ID</span>
                <input
                  type="text"
                  value={bowlerId}
                  onChange={(e) => setBowlerId(e.target.value)}
                  className="cric-input w-full py-1.5 text-xs font-mono"
                />
              </label>
              <label className="space-y-1 text-xs">
                <span className="text-slate-400">Target Batter ID (or Team)</span>
                <input
                  type="text"
                  value={batterId}
                  onChange={(e) => setBatterId(e.target.value)}
                  className="cric-input w-full py-1.5 text-xs font-mono"
                />
              </label>
              <label className="space-y-1 text-xs">
                <span className="text-slate-400">Allocated Overs</span>
                <input
                  type="number"
                  step="0.5"
                  min={1}
                  max={10}
                  value={allocatedOvers}
                  onChange={(e) => setAllocatedOvers(Number(e.target.value) || 2)}
                  className="cric-input w-full py-1.5 text-xs"
                />
              </label>
              <div className="flex items-end pb-1">
                <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={includeAlternatives}
                    onChange={(e) => setIncludeAlternatives(e.target.checked)}
                    className="rounded border-sky-400/30 bg-navy-900"
                  />
                  Include Ranked Alternatives
                </label>
              </div>
            </div>
          </div>
        )}

        {decisionType === 'batting_order_shift' && (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <label className="space-y-1 text-xs">
              <span className="text-slate-400">Promoted Batter ID</span>
              <input
                type="text"
                value={promotedBatterId}
                onChange={(e) => setPromotedBatterId(e.target.value)}
                className="cric-input w-full py-1.5 text-xs font-mono"
              />
            </label>
            <label className="space-y-1 text-xs">
              <span className="text-slate-400">Replaced Batter ID (optional)</span>
              <input
                type="text"
                placeholder="Default: cohort average SR"
                value={replacedBatterId}
                onChange={(e) => setReplacedBatterId(e.target.value)}
                className="cric-input w-full py-1.5 text-xs font-mono"
              />
            </label>
            <label className="space-y-1 text-xs">
              <span className="text-slate-400">Horizon Overs ({bpo}b/ov)</span>
              <input
                type="number"
                min={1}
                max={20}
                value={horizonOvers}
                onChange={(e) => setHorizonOvers(Number(e.target.value) || 4)}
                className="cric-input w-full py-1.5 text-xs"
              />
            </label>
          </div>
        )}

        {/* Quick Player Lookup & Submit */}
        {decisionType !== 'toss_venue_choice' && (
          <div className="cric-panel p-3 space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <Search className="h-3.5 w-3.5 text-sky-400" />
              <input
                type="text"
                placeholder="Search player name to assign ID (e.g. Kohli, Zampa, Mooney)..."
                value={playerQuery}
                onChange={(e) => setPlayerQuery(e.target.value)}
                className="cric-input flex-1 min-w-[200px] py-1 text-xs"
              />
              {searchingPlayers && <span className="text-[11px] text-slate-400">Searching...</span>}
            </div>
            {playerResults.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {playerResults.slice(0, 8).map((p) => (
                  <button
                    key={p.player_id}
                    type="button"
                    onClick={() => {
                      if (decisionType === 'bowling_selection') setBowlerId(p.player_id);
                      else setPromotedBatterId(p.player_id);
                      setPlayerQuery('');
                      setPlayerResults([]);
                    }}
                    className="rounded-lg border border-sky-400/20 bg-navy-900 px-2.5 py-1 text-[11px] text-sky-200 hover:border-sky-400/50"
                  >
                    {p.name} <span className="font-mono text-slate-400">({p.player_id})</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        <div className="flex justify-end">
          <button
            type="button"
            disabled={loading || !cohort.supported}
            onClick={() => void runExplain(decisionType)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-electric-500 px-4 py-2 text-xs font-semibold text-white hover:bg-electric-400 disabled:opacity-50 transition shadow-blue-glow"
          >
            <Play className="h-3.5 w-3.5" />
            Evaluate Match Decision
          </button>
        </div>
      </div>

      {!cohort.supported && (
        <UnsupportedCohortCard
          canonicalFormat={canonicalFormat}
          gender={gender}
          reason={cohort.reason || 'Insufficient data for predictive models.'}
        />
      )}

      {cohort.supported && loading && <CardSkeleton rows={5} heightClass="h-60" />}

      {cohort.supported && !loading && error !== null && (
        <ExplainerErrorCard error={error} canonicalFormat={canonicalFormat} gender={gender} onRetry={() => void runExplain()} />
      )}

      {cohort.supported && !loading && !error && !data && (
        <EmptyStateCard title="No Decision Brief Loaded" message="Click Evaluate Match Decision to inspect model & historical evidence." />
      )}

      {cohort.supported && !loading && !error && data && (
        <div className="space-y-4">
          <BulletNarrativeCard
            title={`Match Decision Brief · ${data.decision_type.replace(/_/g, ' ')}`}
            summary={data.summary}
            bullets={data.bullet_points}
            badges={
              <>
                {data.is_heuristic_proxy ? <HeuristicProxyBadge /> : <SimulatorEstimateBadge label="Toss Model Sensitivity" />}
                <ObservedBadge label={data.evidence_modules_used.join(' · ')} />
              </>
            }
          />

          {/* Toss comparison card */}
          {tossCmp && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="cric-card p-4 space-y-2">
                <div className="text-xs font-semibold text-white">Model Toss Sensitivity</div>
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="cric-panel p-3">
                    <div className="text-slate-400">Bat First Win Est.</div>
                    <div className="text-lg font-bold text-white tabular-nums-mono">
                      {formatProbPct(tossCmp.bat_first_win_prob as number | null)}
                    </div>
                  </div>
                  <div className="cric-panel p-3">
                    <div className="text-slate-400">Field First Win Est.</div>
                    <div className="text-lg font-bold text-sky-300 tabular-nums-mono">
                      {formatProbPct(tossCmp.field_first_win_prob as number | null)}
                    </div>
                  </div>
                </div>
              </div>
              {venueHist && (
                <div className="cric-card p-4 space-y-2">
                  <div className="text-xs font-semibold text-white">
                    Observed Venue Baseline · {String(venueHist.venue_name)}
                  </div>
                  <div className="grid grid-cols-3 gap-2 text-xs">
                    <div className="cric-panel p-2.5">
                      <div className="text-slate-400">Matches</div>
                      <div className="font-bold text-white tabular-nums-mono">{String(venueHist.matches_played)}</div>
                    </div>
                    <div className="cric-panel p-2.5">
                      <div className="text-slate-400">Avg 1st Inn</div>
                      <div className="font-bold text-white tabular-nums-mono">{String(venueHist.avg_1st_innings_score ?? '—')}</div>
                    </div>
                    <div className="cric-panel p-2.5">
                      <div className="text-slate-400">Chase Win %</div>
                      <div className="font-bold text-sky-300 tabular-nums-mono">{String(venueHist.chase_win_pct ?? '—')}%</div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Heuristic Proxy Tactical Card */}
          {data.tactical_proxy_result && (
            <div className="cric-card p-5 space-y-3 border-amber-400/30">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="text-sm font-semibold text-white">
                  Heuristic Proxy Counterfactual ({data.tactical_proxy_result.supporting_evidence.subject_label})
                </h4>
                <HeuristicProxyBadge />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                <div className="cric-panel p-3">
                  <div className="text-slate-400">Observed Historical Rate</div>
                  <div className="text-lg font-bold text-white tabular-nums-mono">
                    {data.tactical_proxy_result.supporting_evidence.observed_rate ?? '—'}{' '}
                    {data.tactical_proxy_result.supporting_evidence.observed_rate_unit}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    {data.tactical_proxy_result.supporting_evidence.sample_balls} balls ({data.tactical_proxy_result.supporting_evidence.data_status})
                  </div>
                </div>
                <div className="cric-panel p-3">
                  <div className="text-slate-400">Win Prob Shift (Proxy)</div>
                  <div className="text-lg font-bold text-sky-300 tabular-nums-mono">
                    {formatProbDeltaPts(data.tactical_proxy_result.batting_team_win_prob_delta)}
                  </div>
                </div>
                <div className="cric-panel p-3">
                  <div className="text-slate-400">Projected Score Delta (Proxy)</div>
                  <div className="text-lg font-bold text-sky-200 tabular-nums-mono">
                    {data.tactical_proxy_result.projected_score_delta ?? '—'}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Candidate alternatives (bowling) or promoted batter DNA */}
          {lineupMu && altBowlers.length > 0 && (
            <div className="cric-card p-5 space-y-3">
              <h4 className="text-sm font-semibold text-white">Ranked Alternative Bowlers (Module 4)</h4>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                {altBowlers.map((alt) => (
                  <div key={String(alt.player_id)} className="cric-panel p-3.5 text-xs space-y-1">
                    <div className="flex items-center justify-between font-semibold text-sky-200">
                      <span>{String(alt.player_name)}</span>
                      <span className="tabular-nums-mono">{String(alt.confidence_score)}/100</span>
                    </div>
                    <p className="text-[11px] text-slate-400">{String(alt.rationale)}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {promDna && (
            <div className="cric-card p-4 flex flex-wrap items-center justify-between gap-3 text-xs">
              <span className="font-semibold text-white">
                Promoted Batter DNA: {String(promDna.name)}
              </span>
              <span className="tabular-nums-mono text-sky-300">
                {String(promDna.runs ?? 0)} runs ({String(promDna.balls_faced ?? 0)}b) · SR {String(promDna.strike_rate ?? '—')} · Boundary {String(promDna.boundary_pct ?? '—')}%
              </span>
            </div>
          )}

          {data.attribution_result?.model_explanations[0] && (
            <ContributionWaterfallChart explanation={data.attribution_result.model_explanations[0]} />
          )}

          <ConfidenceProvenanceBar confidence={data.confidence} provenance={data.provenance} sampleLabel={`${data.balls_per_over}-ball overs`} />
          <LimitationsAndGapsPanel
            limitations={data.limitations}
            unsupportedGaps={data.unsupported_gaps}
            unavailableSignals={data.unavailable_signals}
          />
        </div>
      )}
    </section>
  );
}
