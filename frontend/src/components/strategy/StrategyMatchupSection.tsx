import { BookmarkCheck, BookmarkPlus, Search, Swords } from 'lucide-react';
import { useEffect, useState } from 'react';
import {
  fetchAlternativeMatchups,
  fetchBatterVsAttack,
  fetchBowlerVsLineup,
  fetchMatchupDuel,
  fetchMatchupMatrix,
  searchMatchupPlayers,
  type MatchupFinderFilterState,
} from '../../api/matchupFinderApi';
import type { PinnedMatchupNote } from '../../api/strategyApi';
import type {
  AlternativeMatchupsResponse,
  AttackIntelligenceResponse,
  CanonicalFormat,
  DuelIntelligenceResponse,
  GenderParam,
  LineupIntelligenceResponse,
  MatrixIntelligenceResponse,
  PlayerSummary,
} from '../../types/api';

type MatchupSubMode = 'duel' | 'bowler_lineup' | 'batter_attack' | 'matrix' | 'alternatives';

const DEFAULT_PLAYERS: Record<GenderParam, { batterId: string; batterName: string; bowlerId: string; bowlerName: string }> = {
  male: { batterId: 'ba607b88', batterName: 'V Kohli', bowlerId: '14f96089', bowlerName: 'A Zampa' },
  female: { batterId: '52d1dbc8', batterName: 'BL Mooney', bowlerId: 'be150fc8', bowlerName: 'EA Perry' },
};

export function StrategyMatchupSection({
  canonicalFormat,
  gender,
  competition,
  venueId,
  includeDomestic,
  includeSuperOver,
  ourTeamId,
  opponentTeamId,
  pinnedMatchups,
  onPinMatchup,
}: {
  canonicalFormat: CanonicalFormat;
  gender: GenderParam;
  competition?: string;
  venueId?: string;
  includeDomestic: boolean;
  includeSuperOver: boolean;
  ourTeamId?: string;
  opponentTeamId?: string;
  pinnedMatchups: PinnedMatchupNote[];
  onPinMatchup: (note: PinnedMatchupNote) => void;
}) {
  const [mode, setMode] = useState<MatchupSubMode>('duel');
  const [batterId, setBatterId] = useState(DEFAULT_PLAYERS[gender].batterId);
  const [bowlerId, setBowlerId] = useState(DEFAULT_PLAYERS[gender].bowlerId);
  const [batterQuery, setBatterQuery] = useState('');
  const [bowlerQuery, setBowlerQuery] = useState('');
  const [batterChoices, setBatterChoices] = useState<PlayerSummary[]>([]);
  const [bowlerChoices, setBowlerChoices] = useState<PlayerSummary[]>([]);

  const [duel, setDuel] = useState<DuelIntelligenceResponse | null>(null);
  const [lineup, setLineup] = useState<LineupIntelligenceResponse | null>(null);
  const [attack, setAttack] = useState<AttackIntelligenceResponse | null>(null);
  const [matrix, setMatrix] = useState<MatrixIntelligenceResponse | null>(null);
  const [alternatives, setAlternatives] = useState<AlternativeMatchupsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    const def = DEFAULT_PLAYERS[gender];
    setBatterId(def.batterId);
    setBowlerId(def.bowlerId);
  }, [gender]);

  const filters: MatchupFinderFilterState = {
    scope: 'universal',
    canonicalFormat,
    gender,
    competition,
    venueId,
    includeDomestic,
    includeSuperOver,
  };

  const handlePlayerSearch = async (role: 'batter' | 'bowler', q: string) => {
    if (role === 'batter') setBatterQuery(q);
    else setBowlerQuery(q);
    if (q.trim().length < 2) {
      if (role === 'batter') setBatterChoices([]);
      else setBowlerChoices([]);
      return;
    }
    try {
      const res = await searchMatchupPlayers({ q: q.trim(), gender, pageSize: 6 });
      if (role === 'batter') setBatterChoices(res.data.slice(0, 6));
      else setBowlerChoices(res.data.slice(0, 6));
    } catch {
      if (role === 'batter') setBatterChoices([]);
      else setBowlerChoices([]);
    }
  };

  const runAnalysis = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      if (mode === 'duel') {
        const res = await fetchMatchupDuel(batterId, bowlerId, filters, 20);
        setDuel(res.data);
      } else if (mode === 'bowler_lineup') {
        const res = await fetchBowlerVsLineup(
          bowlerId,
          { battingTeamId: opponentTeamId || undefined, batterIds: opponentTeamId ? undefined : [batterId] },
          filters,
        );
        setLineup(res.data);
      } else if (mode === 'batter_attack') {
        const res = await fetchBatterVsAttack(
          batterId,
          { bowlingTeamId: opponentTeamId || undefined, bowlerIds: opponentTeamId ? undefined : [bowlerId] },
          filters,
        );
        setAttack(res.data);
      } else if (mode === 'matrix') {
        const res = await fetchMatchupMatrix(
          {
            battingTeamId: ourTeamId || undefined,
            bowlingTeamId: opponentTeamId || undefined,
            batterIds: ourTeamId ? undefined : [batterId],
            bowlerIds: opponentTeamId ? undefined : [bowlerId],
          },
          filters,
        );
        setMatrix(res.data);
      } else {
        const res = await fetchAlternativeMatchups(
          batterId,
          { role: 'find_bowlers_for_batter', candidateTeamId: ourTeamId || undefined, limit: 6 },
          filters,
        );
        setAlternatives(res.data);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to evaluate matchup.');
    } finally {
      setLoading(false);
    }
  };

  const isPinned = (key: string) => pinnedMatchups.some((m) => m.key === key);

  return (
    <section id="strategy-matchups-section" className="cric-card p-5 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-sky-400/10 pb-3">
        <div>
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <Swords className="h-4 w-4 text-sky-400" />
            Matchup Explorer &amp; Plan References (Module 4 Integration)
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Evaluate batter vs bowler, lineup, attack, alternatives &amp; 11×11 matrix under {canonicalFormat} (
            {canonicalFormat === 'Hundred' ? '5-ball overs' : '6-ball overs'}). Pin matchups straight into your tactical plan.
          </p>
        </div>

        <div className="flex flex-wrap gap-1">
          {(
            [
              ['duel', 'Direct Duel'],
              ['bowler_lineup', 'Bowler vs Lineup'],
              ['batter_attack', 'Batter vs Attack'],
              ['matrix', '11×11 Matrix'],
              ['alternatives', 'Alternatives'],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setMode(id)}
              className={`rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                mode === id
                  ? 'border-electric-400/50 bg-electric-500/20 text-white'
                  : 'border-sky-400/15 bg-navy-900 text-slate-300 hover:text-white'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {/* Player Selectors & Evaluate Trigger */}
      <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-start">
        <div className="md:col-span-5 space-y-1.5">
          <label className="text-[11px] text-slate-400 block">Batter (Canonical ID or Search)</label>
          <div className="flex gap-2">
            <div className="relative flex-1">
              <Search className="h-3.5 w-3.5 text-slate-500 absolute left-2.5 top-2.5" />
              <input
                type="search"
                aria-label="Search strategy batter"
                placeholder="Search batter name..."
                value={batterQuery}
                onChange={(e) => void handlePlayerSearch('batter', e.target.value)}
                className="cric-input w-full pl-8 text-xs"
              />
            </div>
            <input
              type="text"
              aria-label="Strategy batter ID"
              value={batterId}
              onChange={(e) => setBatterId(e.target.value)}
              className="cric-input w-28 font-mono text-xs"
            />
          </div>
          {batterChoices.length > 0 && (
            <div className="rounded-lg border border-sky-400/20 bg-navy-950 divide-y divide-sky-400/10 max-h-32 overflow-y-auto">
              {batterChoices.map((p) => (
                <button
                  key={p.player_id}
                  type="button"
                  onClick={() => {
                    setBatterId(p.player_id);
                    setBatterQuery(p.name);
                    setBatterChoices([]);
                  }}
                  className="w-full px-2.5 py-1 text-left text-xs text-slate-200 hover:bg-sky-500/15 flex justify-between"
                >
                  <span>{p.name}</span>
                  <span className="font-mono text-[10px] text-slate-400">{p.player_id}</span>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="md:col-span-5 space-y-1.5">
          <label className="text-[11px] text-slate-400 block">Bowler (Canonical ID or Search)</label>
          <div className="flex gap-2">
            <div className="relative flex-1">
              <Search className="h-3.5 w-3.5 text-slate-500 absolute left-2.5 top-2.5" />
              <input
                type="search"
                aria-label="Search strategy bowler"
                placeholder="Search bowler name..."
                value={bowlerQuery}
                onChange={(e) => void handlePlayerSearch('bowler', e.target.value)}
                className="cric-input w-full pl-8 text-xs"
              />
            </div>
            <input
              type="text"
              aria-label="Strategy bowler ID"
              value={bowlerId}
              onChange={(e) => setBowlerId(e.target.value)}
              className="cric-input w-28 font-mono text-xs"
            />
          </div>
          {bowlerChoices.length > 0 && (
            <div className="rounded-lg border border-sky-400/20 bg-navy-950 divide-y divide-sky-400/10 max-h-32 overflow-y-auto">
              {bowlerChoices.map((p) => (
                <button
                  key={p.player_id}
                  type="button"
                  onClick={() => {
                    setBowlerId(p.player_id);
                    setBowlerQuery(p.name);
                    setBowlerChoices([]);
                  }}
                  className="w-full px-2.5 py-1 text-left text-xs text-slate-200 hover:bg-sky-500/15 flex justify-between"
                >
                  <span>{p.name}</span>
                  <span className="font-mono text-[10px] text-slate-400">{p.player_id}</span>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="md:col-span-2 pt-5">
          <button
            type="button"
            disabled={loading}
            onClick={() => void runAnalysis()}
            className="w-full rounded-xl bg-electric-500 px-3 py-2 text-xs font-semibold text-white hover:bg-electric-400 disabled:opacity-50"
          >
            {loading ? 'Loading...' : 'Analyze Matchup'}
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="rounded-lg border border-amber-400/30 bg-amber-950/20 px-3 py-2 text-xs text-amber-200">
          {errorMsg}
        </div>
      )}

      {/* Results View */}
      {mode === 'duel' && duel && (
        <div className="cric-panel p-4 space-y-3 border border-sky-400/15">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-white">
                Observed H2H: {duel.batter_name} vs {duel.bowler_name} ({duel.summary.overs} ov @ {duel.balls_per_over ?? 6}b/ov)
              </h3>
              <p className="text-[11px] text-slate-400">{duel.correlation_note}</p>
            </div>
            <button
              type="button"
              onClick={() => {
                const key = `duel:${duel.batter_id}:${duel.bowler_id}:${duel.canonical_format || canonicalFormat}`;
                onPinMatchup({
                  key,
                  label: `${duel.batter_name} vs ${duel.bowler_name}`,
                  format: duel.canonical_format || canonicalFormat,
                  balls: duel.summary.legal_balls,
                  runs: duel.summary.batter_runs,
                  wickets_or_outs: duel.summary.bowler_credited_wickets,
                  observed_sr_or_econ: `SR ${duel.summary.strike_rate?.toFixed(1) ?? '—'} · Econ ${duel.summary.economy_rate?.toFixed(2) ?? '—'}`,
                  estimated_sr: duel.shrinkage_estimate?.shrunk_sr ?? null,
                  shrinkage_status: duel.shrinkage_estimate?.shrinkage_policy_status,
                  edge_summary: duel.verdict.headline,
                });
              }}
              className="inline-flex items-center gap-1 rounded-lg border border-sky-400/30 bg-sky-500/15 px-2.5 py-1 text-[11px] text-sky-200 hover:bg-sky-500/25"
            >
              {isPinned(`duel:${duel.batter_id}:${duel.bowler_id}:${duel.canonical_format || canonicalFormat}`) ? (
                <>
                  <BookmarkCheck className="h-3.5 w-3.5 text-emerald-300" /> Pinned to Plan
                </>
              ) : (
                <>
                  <BookmarkPlus className="h-3.5 w-3.5" /> Pin Matchup to Plan
                </>
              )}
            </button>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5 tabular-nums-mono text-xs">
            <div className="rounded-lg bg-navy-950/70 p-2.5 border border-sky-400/10">
              <div className="text-[10px] text-slate-400 uppercase">Observed Ground Truth</div>
              <div className="font-bold text-white">{duel.summary.batter_runs} runs ({duel.summary.legal_balls}b)</div>
            </div>
            <div className="rounded-lg bg-navy-950/70 p-2.5 border border-sky-400/10">
              <div className="text-[10px] text-slate-400 uppercase">Bowler Wkts / Team Outs</div>
              <div className="font-bold text-amber-200">{duel.summary.bowler_credited_wickets} / {duel.summary.non_bowler_team_outs}</div>
            </div>
            <div className="rounded-lg bg-navy-950/70 p-2.5 border border-sky-400/10">
              <div className="text-[10px] text-slate-400 uppercase">Observed SR / Econ</div>
              <div className="font-bold text-sky-200">
                {duel.summary.strike_rate?.toFixed(1) ?? '—'} / {duel.summary.economy_rate?.toFixed(2) ?? '—'}
              </div>
            </div>
            <div className="rounded-lg bg-navy-950/70 p-2.5 border border-sky-400/10">
              <div className="text-[10px] text-slate-400 uppercase">EB Shrunk SR (Estimate)</div>
              <div className="font-bold text-emerald-200">
                {duel.shrinkage_estimate?.shrunk_sr != null
                  ? duel.shrinkage_estimate.shrunk_sr.toFixed(1)
                  : 'Disabled'}
              </div>
            </div>
            <div className="rounded-lg bg-navy-950/70 p-2.5 border border-sky-400/10">
              <div className="text-[10px] text-slate-400 uppercase">Edge / Gate</div>
              <div className="font-bold text-white capitalize">{duel.verdict.tactical_edge.replace(/_/g, ' ')}</div>
            </div>
          </div>
          <p className="text-xs text-slate-300">{duel.verdict.tactical_suggestion}</p>
        </div>
      )}

      {mode === 'bowler_lineup' && lineup && (
        <div className="cric-panel p-4 space-y-2.5 text-xs">
          <div className="font-semibold text-white">
            {lineup.bowler_name} vs {lineup.matchups.length} Target Batters ({lineup.format_group})
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
            {lineup.matchups.slice(0, 6).map((c) => (
              <div key={c.batter_id} className="rounded-lg border border-sky-400/15 bg-navy-950/70 p-2.5 flex justify-between items-center gap-2">
                <div>
                  <div className="font-medium text-white">{c.batter_name}</div>
                  <div className="text-[11px] text-slate-400 tabular-nums-mono">
                    {c.legal_balls}b · {c.batter_runs}r · {c.bowler_wickets}w · SR {c.strike_rate?.toFixed(1) ?? '—'}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    onPinMatchup({
                      key: `lineup:${c.batter_id}:${lineup.bowler_id}:${canonicalFormat}`,
                      label: `${c.batter_name} vs ${lineup.bowler_name}`,
                      format: canonicalFormat,
                      balls: c.legal_balls,
                      runs: c.batter_runs,
                      wickets_or_outs: c.bowler_wickets,
                      observed_sr_or_econ: `SR ${c.strike_rate?.toFixed(1) ?? '—'}`,
                      estimated_sr: c.shrunk_sr ?? null,
                      edge_summary: `${c.data_status} (${c.legal_balls}b)`,
                    })
                  }
                  className="rounded border border-sky-400/30 px-2 py-1 text-[11px] text-sky-200 hover:text-white"
                >
                  Pin
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {mode === 'batter_attack' && attack && (
        <div className="cric-panel p-4 space-y-2.5 text-xs">
          <div className="font-semibold text-white">
            {attack.batter_name} vs {attack.matchups.length} Attack Bowlers
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
            {attack.matchups.slice(0, 6).map((c) => (
              <div key={c.bowler_id} className="rounded-lg border border-sky-400/15 bg-navy-950/70 p-2.5 flex justify-between items-center gap-2">
                <div>
                  <div className="font-medium text-white">{c.bowler_name}</div>
                  <div className="text-[11px] text-slate-400 tabular-nums-mono">
                    {c.legal_balls}b · {c.batter_runs}r · {c.bowler_wickets}w · SR {c.strike_rate?.toFixed(1) ?? '—'}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    onPinMatchup({
                      key: `attack:${attack.batter_id}:${c.bowler_id}:${canonicalFormat}`,
                      label: `${attack.batter_name} vs ${c.bowler_name}`,
                      format: canonicalFormat,
                      balls: c.legal_balls,
                      runs: c.batter_runs,
                      wickets_or_outs: c.bowler_wickets,
                      observed_sr_or_econ: `SR ${c.strike_rate?.toFixed(1) ?? '—'}`,
                      estimated_sr: c.shrunk_sr ?? null,
                      edge_summary: `${c.data_status} (${c.legal_balls}b)`,
                    })
                  }
                  className="rounded border border-sky-400/30 px-2 py-1 text-[11px] text-sky-200 hover:text-white"
                >
                  Pin
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {mode === 'matrix' && matrix && (
        <div className="cric-panel p-4 space-y-2 text-xs overflow-x-auto">
          <div className="font-semibold text-white">
            Matchup Matrix: {matrix.batters.length} batters × {matrix.bowlers.length} bowlers ({matrix.balls_per_over}b/ov)
          </div>
          <table className="w-full text-[11px] border-collapse">
            <thead>
              <tr className="border-b border-sky-400/15 text-slate-400">
                <th className="py-1.5 pr-2 text-left">Batter</th>
                {matrix.bowlers.slice(0, 6).map((bw) => (
                  <th key={bw.player_id} className="py-1.5 px-2 text-center">
                    {bw.name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {matrix.batters.slice(0, 6).map((bt) => (
                <tr key={bt.player_id} className="border-b border-sky-400/10">
                  <td className="py-1.5 pr-2 font-medium text-white">{bt.name}</td>
                  {matrix.bowlers.slice(0, 6).map((bw) => {
                    const cell = matrix.cells.find((x) => x.batter_id === bt.player_id && x.bowler_id === bw.player_id);
                    return (
                      <td key={`${bt.player_id}-${bw.player_id}`} className="py-1.5 px-2 text-center tabular-nums-mono text-slate-300">
                        {cell && cell.legal_balls > 0
                          ? `${cell.batter_runs}/${cell.bowler_wickets} (${cell.legal_balls}b)`
                          : 'No sample'}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {mode === 'alternatives' && alternatives && (
        <div className="cric-panel p-4 space-y-2 text-xs">
          <div className="font-semibold text-white">
            Alternative Options vs {alternatives.target_player_name} ({alternatives.alternatives.length} qualified,{' '}
            {alternatives.suppressed_alternatives.length} suppressed)
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
            {alternatives.alternatives.slice(0, 4).map((alt) => (
              <div key={alt.player_id} className="rounded-lg border border-sky-400/15 bg-navy-950/70 p-2.5 flex justify-between items-center">
                <div>
                  <div className="font-medium text-white">{alt.player_name}</div>
                  <div className="text-[11px] text-slate-400">
                    Conf {alt.confidence_score.toFixed(0)} · {alt.legal_balls}b · SR {alt.observed_strike_rate?.toFixed(1) ?? '—'}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    onPinMatchup({
                      key: `alt:${alternatives.target_player_id}:${alt.player_id}:${canonicalFormat}`,
                      label: `${alternatives.target_player_name} vs ${alt.player_name}`,
                      format: canonicalFormat,
                      balls: alt.legal_balls,
                      runs: alt.batter_runs,
                      wickets_or_outs: alt.bowler_wickets,
                      observed_sr_or_econ: `SR ${alt.observed_strike_rate?.toFixed(1) ?? '—'}`,
                      estimated_sr: alt.shrunk_sr_estimate ?? null,
                      edge_summary: alt.rationale,
                    })
                  }
                  className="rounded border border-sky-400/30 px-2 py-1 text-[11px] text-sky-200 hover:text-white"
                >
                  Pin
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
