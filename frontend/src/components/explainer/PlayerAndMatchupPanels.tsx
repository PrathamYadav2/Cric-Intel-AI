import { useEffect, useState } from 'react';
import { Play, Search, Swords, UserSquare2 } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { explainMatchupDecision, explainPlayerDecision } from '../../api/explainerApi';
import {
  SUPPORTED_FORMATS,
  searchSimulatorPlayers,
  type SimulatorCatalogBundle,
} from '../../api/simulationApi';
import type {
  CanonicalFormat,
  DecisionExplanation,
  GenderParam,
  PlayerSummary,
} from '../../types/api';
import { CardSkeleton, EmptyStateCard } from '../common/StateCards';
import {
  BulletNarrativeCard,
  ConfidenceProvenanceBar,
  ExplainerErrorCard,
  LimitationsAndGapsPanel,
  ObservedBadge,
  SimulatorEstimateBadge,
} from './ExplainerShared';

const PLAYER_QUICK_SEEDS: Array<{
  id: string;
  label: string;
  format: CanonicalFormat | '';
  gender: GenderParam | '';
  role: 'auto' | 'batting' | 'bowling';
}> = [
  { id: 'ba607b88', label: 'V Kohli (Men ODI)', format: 'ODI', gender: 'male', role: 'batting' },
  { id: '52d1dbc8', label: 'BL Mooney (Women Hundred 5b)', format: 'Hundred', gender: 'female', role: 'batting' },
  { id: '14f96089', label: 'A Zampa (Men T20I)', format: 'T20I', gender: 'male', role: 'bowling' },
];

export function PlayerExplainPanel({
  catalogs,
  seasons,
}: {
  catalogs: SimulatorCatalogBundle;
  seasons: string[];
}) {
  const [playerId, setPlayerId] = useState('ba607b88');
  const [role, setRole] = useState<'auto' | 'batting' | 'bowling'>('batting');
  const [canonicalFormat, setCanonicalFormat] = useState<CanonicalFormat | ''>('ODI');
  const [gender, setGender] = useState<GenderParam | ''>('male');
  const [competition, setCompetition] = useState('');
  const [season, setSeason] = useState('');
  const [venueId, setVenueId] = useState('');
  const [includeSuperOver, setIncludeSuperOver] = useState(false);

  const [query, setQuery] = useState('');
  const [results, setResults] = useState<PlayerSummary[]>([]);
  const [data, setData] = useState<DecisionExplanation | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) {
      setResults([]);
      return;
    }
    const timer = setTimeout(() => {
      searchSimulatorPlayers(q)
        .then((res) => setResults(res.data || []))
        .catch(() => setResults([]));
    }, 220);
    return () => clearTimeout(timer);
  }, [query]);

  const runPlayer = async (
    pid = playerId,
    r = role,
    fmt = canonicalFormat,
    g = gender,
    comp = competition,
    seas = season,
    ven = venueId,
    so = includeSuperOver,
  ) => {
    if (!pid.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await explainPlayerDecision({
        player_id: pid.trim(),
        role: r,
        scope: fmt || g || comp ? 'universal' : undefined,
        canonical_format: fmt || undefined,
        gender: g || undefined,
        competition: comp || undefined,
        season: seas || undefined,
        venue_id: ven || undefined,
        include_super_over: so,
      });
      setData(res.data);
    } catch (err) {
      setData(null);
      setError(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void runPlayer();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const ev = data?.statistical_evidence || {};
  const bat = (ev.batting as Record<string, unknown> | undefined) || null;
  const bowl = (ev.bowling as Record<string, unknown> | undefined) || null;

  return (
    <section aria-label="Player Explanation" className="space-y-4">
      <div className="cric-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-sky-400/10 pb-3">
          <div className="flex items-center gap-2">
            <UserSquare2 className="h-4 w-4 text-sky-400" />
            <h2 className="text-base font-semibold text-white">Player Decision &amp; Performance Diagnosis</h2>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {PLAYER_QUICK_SEEDS.map((s) => (
              <button
                key={s.id}
                type="button"
                onClick={() => {
                  setPlayerId(s.id);
                  setCanonicalFormat(s.format);
                  setGender(s.gender);
                  setRole(s.role);
                  void runPlayer(s.id, s.role, s.format, s.gender, competition, season, venueId, includeSuperOver);
                }}
                className={`rounded-lg px-2.5 py-1 text-[11px] border transition ${
                  playerId === s.id
                    ? 'border-sky-400/50 bg-sky-500/15 text-sky-200'
                    : 'border-sky-400/15 bg-navy-950/75 text-slate-400 hover:text-white'
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3">
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Player ID</span>
            <input
              type="text"
              value={playerId}
              onChange={(e) => setPlayerId(e.target.value)}
              className="cric-input w-full py-1.5 text-xs font-mono"
            />
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Role</span>
            <select value={role} onChange={(e) => setRole(e.target.value as 'auto' | 'batting' | 'bowling')} className="cric-select w-full">
              <option value="auto">Auto</option>
              <option value="batting">Batting</option>
              <option value="bowling">Bowling</option>
            </select>
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Format</span>
            <select value={canonicalFormat} onChange={(e) => setCanonicalFormat(e.target.value as CanonicalFormat | '')} className="cric-select w-full">
              <option value="">All Formats (Cohort Guard)</option>
              {SUPPORTED_FORMATS.map((f) => (
                <option key={f} value={f}>{f}</option>
              ))}
            </select>
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Gender</span>
            <select value={gender} onChange={(e) => setGender(e.target.value as GenderParam | '')} className="cric-select w-full">
              <option value="">All</option>
              <option value="male">Men&apos;s (male)</option>
              <option value="female">Women&apos;s (female)</option>
            </select>
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Competition</span>
            <select value={competition} onChange={(e) => setCompetition(e.target.value)} className="cric-select w-full">
              <option value="">All Competitions</option>
              {catalogs.competitions.map((c) => (
                <option key={c.competition} value={c.competition}>{c.competition}</option>
              ))}
            </select>
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Season</span>
            <select value={season} onChange={(e) => setSeason(e.target.value)} className="cric-select w-full">
              <option value="">All Seasons</option>
              {seasons.slice(0, 25).map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 flex-1 min-w-[220px]">
            <Search className="h-3.5 w-3.5 text-sky-400 shrink-0" />
            <input
              type="text"
              placeholder="Search universal player directory by name..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="cric-input w-full py-1.5 text-xs"
            />
          </div>
          <select value={venueId} onChange={(e) => setVenueId(e.target.value)} className="cric-select max-w-[220px]">
            <option value="">All Venues</option>
            {catalogs.venues.slice(0, 100).map((v) => (
              <option key={v.venue_id} value={v.venue_id}>{v.canonical_venue_name}</option>
            ))}
          </select>
          <label className="inline-flex items-center gap-1.5 text-xs text-slate-300 cursor-pointer">
            <input type="checkbox" checked={includeSuperOver} onChange={(e) => setIncludeSuperOver(e.target.checked)} />
            Include Super Overs
          </label>
          <button
            type="button"
            disabled={loading}
            onClick={() => void runPlayer()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-electric-500 px-4 py-1.5 text-xs font-semibold text-white hover:bg-electric-400 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            Explain Player
          </button>
        </div>

        {results.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {results.slice(0, 8).map((p) => (
              <button
                key={p.player_id}
                type="button"
                onClick={() => {
                  setPlayerId(p.player_id);
                  setQuery('');
                  setResults([]);
                  void runPlayer(p.player_id);
                }}
                className="rounded-lg border border-sky-400/20 bg-navy-900 px-2.5 py-1 text-[11px] text-sky-200 hover:border-sky-400/50"
              >
                {p.name} ({p.player_id})
              </button>
            ))}
          </div>
        )}
      </div>

      {loading && <CardSkeleton rows={5} heightClass="h-56" />}
      {!loading && error !== null && <ExplainerErrorCard error={error} onRetry={() => void runPlayer()} />}
      {!loading && !error && !data && (
        <EmptyStateCard title="No Player Explanation Loaded" message="Select a player and format to inspect Cricket DNA drivers." />
      )}

      {!loading && !error && data && (
        <div className="space-y-4">
          <BulletNarrativeCard
            title={`Player Evidence · ${String(ev.player_name || playerId)}`}
            summary={data.summary}
            bullets={data.bullet_points}
            badges={<ObservedBadge label="Module 2 Cricket DNA Evidence" />}
          />

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {bat && (
              <div className="cric-card p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="text-sm font-semibold text-white">Batting Evidence ({String(bat.balls_per_over ?? 6)}b/ov)</h4>
                  <ObservedBadge />
                </div>
                <div className="grid grid-cols-3 gap-2.5 text-xs">
                  <div className="cric-panel p-2.5">
                    <div className="text-slate-400">Runs (Balls)</div>
                    <div className="font-bold text-white tabular-nums-mono">{String(bat.runs)} ({String(bat.balls_faced)})</div>
                  </div>
                  <div className="cric-panel p-2.5">
                    <div className="text-slate-400">Strike Rate / Avg</div>
                    <div className="font-bold text-sky-300 tabular-nums-mono">{String(bat.strike_rate ?? '—')} / {String(bat.average ?? '—')}</div>
                  </div>
                  <div className="cric-panel p-2.5">
                    <div className="text-slate-400">Boundary Runs %</div>
                    <div className="font-bold text-white tabular-nums-mono">{String(bat.boundary_runs_pct ?? '—')}%</div>
                  </div>
                </div>
              </div>
            )}

            {bowl && (
              <div className="cric-card p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="text-sm font-semibold text-white">Bowling Evidence ({String(bowl.balls_per_over ?? 6)}b/ov)</h4>
                  <ObservedBadge />
                </div>
                <div className="grid grid-cols-3 gap-2.5 text-xs">
                  <div className="cric-panel p-2.5">
                    <div className="text-slate-400">Wickets (Overs)</div>
                    <div className="font-bold text-white tabular-nums-mono">{String(bowl.wickets)} ({String(bowl.overs)})</div>
                  </div>
                  <div className="cric-panel p-2.5">
                    <div className="text-slate-400">Economy / SR</div>
                    <div className="font-bold text-sky-300 tabular-nums-mono">{String(bowl.economy ?? '—')} / {String(bowl.bowling_strike_rate ?? '—')}</div>
                  </div>
                  <div className="cric-panel p-2.5">
                    <div className="text-slate-400">Dot Ball %</div>
                    <div className="font-bold text-white tabular-nums-mono">{String(bowl.dot_pct ?? '—')}%</div>
                  </div>
                </div>
              </div>
            )}
          </div>

          <ConfidenceProvenanceBar isLowSample={data.is_low_sample} provenance={data.provenance} />
          <LimitationsAndGapsPanel limitations={data.limitations} unsupportedGaps={data.unsupported_gaps} />
        </div>
      )}
    </section>
  );
}

export function MatchupExplainPanel({
  catalogs,
  seasons,
}: {
  catalogs: SimulatorCatalogBundle;
  seasons: string[];
}) {
  const [batterId, setBatterId] = useState('ba607b88');
  const [bowlerId, setBowlerId] = useState('14f96089');
  const [canonicalFormat, setCanonicalFormat] = useState<CanonicalFormat | ''>('ODI');
  const [gender, setGender] = useState<GenderParam | ''>('male');
  const [season, setSeason] = useState('');
  const [venueId, setVenueId] = useState('');

  const [data, setData] = useState<DecisionExplanation | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const runMatchup = async (
    bat = batterId,
    bowl = bowlerId,
    fmt = canonicalFormat,
    g = gender,
    seas = season,
    ven = venueId,
  ) => {
    setLoading(true);
    setError(null);
    try {
      const res = await explainMatchupDecision({
        batter_id: bat.trim(),
        bowler_id: bowl.trim(),
        scope: fmt || g ? 'universal' : 'ipl',
        canonical_format: fmt || undefined,
        gender: g || undefined,
        season: seas || undefined,
        venue_id: ven || undefined,
      });
      setData(res.data);
    } catch (err) {
      setData(null);
      setError(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void runMatchup();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const ev = data?.statistical_evidence || {};
  const phaseSplits = (ev.phase_splits as Array<Record<string, unknown>> | undefined) || [];
  const dismissals = (ev.dismissal_modes as Array<Record<string, unknown>> | undefined) || [];

  return (
    <section aria-label="Matchup Explanation" className="space-y-4">
      <div className="cric-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-sky-400/10 pb-3">
          <div className="flex items-center gap-2">
            <Swords className="h-4 w-4 text-sky-400" />
            <h2 className="text-base font-semibold text-white">Batter vs Bowler Matchup Explanation</h2>
          </div>
          <div className="flex flex-wrap gap-1.5">
            <button
              type="button"
              onClick={() => {
                setBatterId('ba607b88');
                setBowlerId('14f96089');
                setCanonicalFormat('ODI');
                setGender('male');
                void runMatchup('ba607b88', '14f96089', 'ODI', 'male', season, venueId);
              }}
              className="rounded-lg border border-sky-400/25 bg-navy-950/75 px-2.5 py-1 text-[11px] text-slate-300 hover:text-white"
            >
              Kohli vs Zampa (ODI · Shrinkage Disabled)
            </button>
            <button
              type="button"
              onClick={() => {
                setBatterId('ba607b88');
                setBowlerId('14f96089');
                setCanonicalFormat('T20');
                setGender('male');
                void runMatchup('ba607b88', '14f96089', 'T20', 'male', season, venueId);
              }}
              className="rounded-lg border border-sky-400/25 bg-navy-950/75 px-2.5 py-1 text-[11px] text-slate-300 hover:text-white"
            >
              Kohli vs Zampa (T20 · EB Shrinkage Enabled)
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 items-end">
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Batter ID</span>
            <input type="text" value={batterId} onChange={(e) => setBatterId(e.target.value)} className="cric-input w-full py-1.5 text-xs font-mono" />
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Bowler ID</span>
            <input type="text" value={bowlerId} onChange={(e) => setBowlerId(e.target.value)} className="cric-input w-full py-1.5 text-xs font-mono" />
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Format</span>
            <select value={canonicalFormat} onChange={(e) => setCanonicalFormat(e.target.value as CanonicalFormat | '')} className="cric-select w-full">
              <option value="">IPL Default</option>
              {SUPPORTED_FORMATS.map((f) => (
                <option key={f} value={f}>{f}</option>
              ))}
            </select>
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Gender</span>
            <select value={gender} onChange={(e) => setGender(e.target.value as GenderParam | '')} className="cric-select w-full">
              <option value="male">male</option>
              <option value="female">female</option>
            </select>
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Season</span>
            <select value={season} onChange={(e) => setSeason(e.target.value)} className="cric-select w-full">
              <option value="">All Seasons</option>
              {seasons.slice(0, 20).map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </label>
          <button
            type="button"
            disabled={loading}
            onClick={() => void runMatchup()}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-electric-500 px-3.5 py-2 text-xs font-semibold text-white hover:bg-electric-400 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            Explain Matchup
          </button>
        </div>
        <select value={venueId} onChange={(e) => setVenueId(e.target.value)} className="cric-select max-w-xs">
          <option value="">All Venues</option>
          {catalogs.venues.slice(0, 100).map((v) => (
            <option key={v.venue_id} value={v.venue_id}>{v.canonical_venue_name}</option>
          ))}
        </select>
      </div>

      {loading && <CardSkeleton rows={5} heightClass="h-56" />}
      {!loading && error !== null && <ExplainerErrorCard error={error} onRetry={() => void runMatchup()} />}
      {!loading && !error && !data && (
        <EmptyStateCard title="No Matchup Loaded" message="Select batter, bowler, and format to inspect observed vs estimated statistics." />
      )}

      {!loading && !error && data && (
        <div className="space-y-4">
          <BulletNarrativeCard
            title={`${String(ev.batter_name || batterId)} vs ${String(ev.bowler_name || bowlerId)} (${String(ev.canonical_format || ev.format_group || 'T20')})`}
            summary={data.summary}
            bullets={data.bullet_points}
            badges={
              <>
                <ObservedBadge label={`Observed ${String(ev.balls_faced ?? 0)} balls`} />
                {ev.shrunk_sr_estimate !== null && ev.shrunk_sr_estimate !== undefined ? (
                  <SimulatorEstimateBadge label={`Shrunk SR Est. ${Number(ev.shrunk_sr_estimate).toFixed(1)}`} />
                ) : (
                  <span className="rounded-full border border-slate-600/40 bg-navy-900 px-2.5 py-0.5 text-[11px] text-slate-300">
                    Shrinkage: {String(ev.shrinkage_policy_status || 'disabled')}
                  </span>
                )}
              </>
            }
          />

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* Observed vs Estimated side by side */}
            <div className="cric-card p-5 space-y-3">
              <h4 className="text-sm font-semibold text-white">Observed H2H vs Estimated SR</h4>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs">
                <div className="cric-panel p-2.5">
                  <div className="text-slate-400">Runs / Balls</div>
                  <div className="font-bold text-white tabular-nums-mono">{String(ev.runs_scored ?? 0)} / {String(ev.balls_faced ?? 0)}</div>
                </div>
                <div className="cric-panel p-2.5">
                  <div className="text-slate-400">Observed SR</div>
                  <div className="font-bold text-emerald-300 tabular-nums-mono">{String(ev.strike_rate ?? '—')}</div>
                </div>
                <div className="cric-panel p-2.5">
                  <div className="text-slate-400">Wickets (Credited)</div>
                  <div className="font-bold text-white tabular-nums-mono">{String(ev.dismissals ?? 0)}</div>
                </div>
                <div className="cric-panel p-2.5">
                  <div className="text-slate-400">EB Shrunk SR (Est.)</div>
                  <div className="font-bold text-sky-300 tabular-nums-mono">
                    {ev.shrunk_sr_estimate !== null && ev.shrunk_sr_estimate !== undefined
                      ? Number(ev.shrunk_sr_estimate).toFixed(1)
                      : 'Disabled'}
                  </div>
                </div>
              </div>
              {dismissals.length > 0 && (
                <div className="space-y-1.5 pt-1">
                  <div className="text-xs font-medium text-slate-300">Dismissal Modes</div>
                  <div className="flex flex-wrap gap-1.5">
                    {dismissals.map((dm, idx) => (
                      <span key={idx} className="cric-pill text-[11px] tabular-nums-mono">
                        {String(dm.mode)}: {String(dm.count)} ({String(dm.pct ?? 0)}%)
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {phaseSplits.length > 0 && (
              <div className="cric-card p-5 space-y-2">
                <h4 className="text-sm font-semibold text-white">Phase-Wise Strike Rate Breakdown</h4>
                <div className="h-[180px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={phaseSplits}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                      <XAxis dataKey="phase" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                      <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} />
                      <Tooltip
                        contentStyle={{ backgroundColor: '#070c1b', borderColor: 'rgba(56,189,248,0.35)', fontSize: '12px' }}
                      />
                      <Bar dataKey="sr" fill="#38bdf8" radius={[4, 4, 0, 0]} name="Observed SR" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}
          </div>

          <ConfidenceProvenanceBar confidence={data.confidence} isLowSample={data.is_low_sample} provenance={data.provenance} />
          <LimitationsAndGapsPanel limitations={data.limitations} unsupportedGaps={data.unsupported_gaps} />
        </div>
      )}
    </section>
  );
}
