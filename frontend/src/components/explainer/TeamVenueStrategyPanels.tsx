import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowUpRight, Compass, MapPin, Play, Shield } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  explainStrategyDecision,
  explainTeamDecision,
  explainVenueDecision,
} from '../../api/explainerApi';
import { listTacticalPlans } from '../../api/exploitationApi';
import { SUPPORTED_FORMATS, type SimulatorCatalogBundle } from '../../api/simulationApi';
import type {
  CanonicalFormat,
  DecisionExplanation,
  GenderParam,
  TacticalPlanOut,
} from '../../types/api';
import { CardSkeleton, EmptyStateCard } from '../common/StateCards';
import {
  BulletNarrativeCard,
  ConfidenceProvenanceBar,
  ExplainerErrorCard,
  LimitationsAndGapsPanel,
  ObservedBadge,
} from './ExplainerShared';

export function TeamExplainPanel({
  catalogs,
  seasons,
}: {
  catalogs: SimulatorCatalogBundle;
  seasons: string[];
}) {
  const [teamId, setTeamId] = useState('male_intl_india');
  const [canonicalFormat, setCanonicalFormat] = useState<CanonicalFormat | ''>('ODI');
  const [gender, setGender] = useState<GenderParam | ''>('male');
  const [season, setSeason] = useState('');

  const [data, setData] = useState<DecisionExplanation | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const filteredTeams = catalogs.teams.filter((t) => !gender || !t.gender || t.gender === gender).slice(0, 140);

  const runTeam = async (tid = teamId, fmt = canonicalFormat, g = gender, seas = season) => {
    if (!tid) return;
    setLoading(true);
    setError(null);
    try {
      const res = await explainTeamDecision({
        team_id: tid,
        scope: fmt || g || tid.includes('_') ? 'universal' : 'ipl',
        canonical_format: fmt || undefined,
        gender: g || undefined,
        season: seas || undefined,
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
    void runTeam();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const ev = data?.statistical_evidence || {};
  const split = (ev.chasing_vs_setting as Record<string, unknown> | undefined) || null;
  const topRecs = (ev.top_recommendations as Array<Record<string, unknown>> | undefined) || [];
  const phases = (ev.phases as Array<Record<string, unknown>> | undefined) || [];

  return (
    <section aria-label="Team Explanation" className="space-y-4">
      <div className="cric-card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-sky-400/10 pb-3">
          <div className="flex items-center gap-2">
            <Shield className="h-4 w-4 text-sky-400" />
            <h2 className="text-base font-semibold text-white">Team Exploitation &amp; Vulnerability Explanation</h2>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 items-end">
          <label className="space-y-1 text-xs col-span-2 sm:col-span-2">
            <span className="text-slate-400">Team</span>
            <select value={teamId} onChange={(e) => setTeamId(e.target.value)} className="cric-select w-full">
              <option value="mi">Mumbai Indians (mi)</option>
              <option value="male_intl_india">India (male_intl_india)</option>
              <option value="male_intl_australia">Australia (male_intl_australia)</option>
              {filteredTeams.map((t) => (
                <option key={t.team_id} value={t.team_id}>{t.canonical_team_name} ({t.team_id})</option>
              ))}
            </select>
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Format</span>
            <select value={canonicalFormat} onChange={(e) => setCanonicalFormat(e.target.value as CanonicalFormat | '')} className="cric-select w-full">
              <option value="">All / IPL</option>
              {SUPPORTED_FORMATS.map((f) => (
                <option key={f} value={f}>{f}</option>
              ))}
            </select>
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-400">Gender</span>
            <select value={gender} onChange={(e) => setGender(e.target.value as GenderParam | '')} className="cric-select w-full">
              <option value="">All</option>
              <option value="male">male</option>
              <option value="female">female</option>
            </select>
          </label>
          <button
            type="button"
            disabled={loading}
            onClick={() => void runTeam()}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-electric-500 px-3.5 py-2 text-xs font-semibold text-white hover:bg-electric-400 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            Explain Team
          </button>
        </div>
        <select value={season} onChange={(e) => setSeason(e.target.value)} className="cric-select max-w-xs">
          <option value="">All Seasons</option>
          {seasons.slice(0, 20).map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
      </div>

      {loading && <CardSkeleton rows={5} heightClass="h-56" />}
      {!loading && error !== null && <ExplainerErrorCard error={error} onRetry={() => void runTeam()} />}
      {!loading && !error && !data && (
        <EmptyStateCard title="No Team Explanation Loaded" message="Choose a team and format to inspect vulnerability drivers." />
      )}

      {!loading && !error && data && (
        <div className="space-y-4">
          <BulletNarrativeCard
            title={`Team Intelligence · ${String(ev.team_name || teamId)}`}
            summary={data.summary}
            bullets={data.bullet_points}
            badges={<ObservedBadge label="Module 3 Exploitation Evidence" />}
          />

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="cric-card p-5 space-y-3">
              <h4 className="text-sm font-semibold text-white">Overall Record &amp; Chasing vs Setting</h4>
              <div className="grid grid-cols-3 gap-2.5 text-xs">
                <div className="cric-panel p-2.5">
                  <div className="text-slate-400">Matches</div>
                  <div className="font-bold text-white tabular-nums-mono">{String(ev.matches_played ?? 0)}</div>
                </div>
                <div className="cric-panel p-2.5">
                  <div className="text-slate-400">Normal Win %</div>
                  <div className="font-bold text-sky-300 tabular-nums-mono">{String(ev.normal_win_pct ?? '—')}%</div>
                </div>
                <div className="cric-panel p-2.5">
                  <div className="text-slate-400">Chasing / Setting %</div>
                  <div className="font-bold text-white tabular-nums-mono">
                    {split ? `${String(split.chasing_win_pct ?? '—')}% / ${String(split.setting_win_pct ?? '—')}%` : '—'}
                  </div>
                </div>
              </div>
              {topRecs.length > 0 && (
                <div className="space-y-2 pt-1">
                  <div className="text-xs font-semibold text-slate-300">Top Module 3 Tactical Recommendations</div>
                  {topRecs.map((rec, i) => (
                    <div key={i} className="cric-panel p-3 text-xs flex items-center justify-between gap-2">
                      <div>
                        <div className="font-medium text-sky-200">{String(rec.title)}</div>
                        <div className="text-[11px] text-slate-400">Category: {String(rec.category)} · n={String(rec.sample_size)}</div>
                      </div>
                      <span className="cric-pill tabular-nums-mono shrink-0">{String(rec.confidence_score)}/100</span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {phases.length > 0 && (
              <div className="cric-card p-5 space-y-2">
                <h4 className="text-sm font-semibold text-white">Phase Run Rate Comparison</h4>
                <div className="h-[200px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={phases}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                      <XAxis dataKey="phase" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                      <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} />
                      <Tooltip contentStyle={{ backgroundColor: '#070c1b', borderColor: 'rgba(56,189,248,0.35)', fontSize: '12px' }} />
                      <Bar dataKey="run_rate" fill="#38bdf8" radius={[4, 4, 0, 0]} name="Batting Run Rate" />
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

export function VenueExplainPanel({
  catalogs,
  seasons,
}: {
  catalogs: SimulatorCatalogBundle;
  seasons: string[];
}) {
  const [venueId, setVenueId] = useState('351ac0b1');
  const [canonicalFormat, setCanonicalFormat] = useState<CanonicalFormat | ''>('');
  const [season, setSeason] = useState('');

  const [data, setData] = useState<DecisionExplanation | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const runVenue = async (vid = venueId, fmt = canonicalFormat, seas = season) => {
    if (!vid) return;
    setLoading(true);
    setError(null);
    try {
      const res = await explainVenueDecision({
        venue_id: vid,
        scope: fmt ? 'universal' : undefined,
        canonical_format: fmt || undefined,
        season: seas || undefined,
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
    void runVenue();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const ev = data?.statistical_evidence || {};
  const phases = (ev.phases as Array<Record<string, unknown>> | undefined) || [];

  return (
    <section aria-label="Venue Explanation" className="space-y-4">
      <div className="cric-card p-5 space-y-3">
        <div className="flex items-center gap-2 border-b border-sky-400/10 pb-3">
          <MapPin className="h-4 w-4 text-sky-400" />
          <h2 className="text-base font-semibold text-white">Venue Scoring, Toss &amp; Phase Benchmark</h2>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
          <label className="space-y-1 text-xs sm:col-span-2">
            <span className="text-slate-400">Venue</span>
            <select value={venueId} onChange={(e) => setVenueId(e.target.value)} className="cric-select w-full">
              <option value="351ac0b1">M Chinnaswamy Stadium (351ac0b1)</option>
              <option value="c6e9ea3f">Lord&apos;s (c6e9ea3f)</option>
              <option value="146a8a08">R Premadasa Stadium, Colombo (146a8a08)</option>
              {catalogs.venues.slice(0, 120).map((v) => (
                <option key={v.venue_id} value={v.venue_id}>{v.canonical_venue_name} ({v.venue_id})</option>
              ))}
            </select>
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
          <button
            type="button"
            disabled={loading}
            onClick={() => void runVenue()}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-electric-500 px-3.5 py-2 text-xs font-semibold text-white hover:bg-electric-400 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            Explain Venue
          </button>
        </div>
        <select value={season} onChange={(e) => setSeason(e.target.value)} className="cric-select max-w-xs">
          <option value="">All Seasons</option>
          {seasons.slice(0, 20).map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
      </div>

      {loading && <CardSkeleton rows={5} heightClass="h-56" />}
      {!loading && error !== null && <ExplainerErrorCard error={error} onRetry={() => void runVenue()} />}
      {!loading && !error && !data && (
        <EmptyStateCard title="No Venue Loaded" message="Select a cricket ground to inspect observed scoring and toss rates." />
      )}

      {!loading && !error && data && (
        <div className="space-y-4">
          <BulletNarrativeCard
            title={`Venue Profile · ${String(ev.venue_name || venueId)}`}
            summary={data.summary}
            bullets={data.bullet_points}
            badges={<ObservedBadge label="Observed Ground History" />}
          />

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="cric-card p-4">
              <div className="text-slate-400">Completed Normal</div>
              <div className="mt-1 text-xl font-bold text-white tabular-nums-mono">{String(ev.completed_normal_matches ?? 0)}</div>
            </div>
            <div className="cric-card p-4">
              <div className="text-slate-400">Avg 1st / 2nd Inn</div>
              <div className="mt-1 text-xl font-bold text-white tabular-nums-mono">
                {String(ev.avg_1st_innings_score ?? '—')} / {String(ev.avg_2nd_innings_score ?? '—')}
              </div>
            </div>
            <div className="cric-card p-4">
              <div className="text-slate-400">Bat 1st vs Chase Win %</div>
              <div className="mt-1 text-xl font-bold text-sky-300 tabular-nums-mono">
                {String(ev.bat_first_win_pct ?? '—')}% / {String(ev.chase_win_pct ?? '—')}%
              </div>
            </div>
            <div className="cric-card p-4">
              <div className="text-slate-400">Toss Elected Field %</div>
              <div className="mt-1 text-xl font-bold text-white tabular-nums-mono">{String(ev.toss_field_pct ?? '—')}%</div>
            </div>
          </div>

          {phases.length > 0 && (
            <div className="cric-card p-5 space-y-2">
              <h4 className="text-sm font-semibold text-white">Venue Phase Scoring Rates</h4>
              <div className="h-[190px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={phases}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                    <XAxis dataKey="phase" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                    <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} />
                    <Tooltip contentStyle={{ backgroundColor: '#070c1b', borderColor: 'rgba(56,189,248,0.35)', fontSize: '12px' }} />
                    <Bar dataKey="run_rate" fill="#38bdf8" radius={[4, 4, 0, 0]} name="Avg Run Rate" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          <ConfidenceProvenanceBar isLowSample={data.is_low_sample} provenance={data.provenance} />
          <LimitationsAndGapsPanel limitations={data.limitations} unsupportedGaps={data.unsupported_gaps} />
        </div>
      )}
    </section>
  );
}

export function StrategyExplainPanel() {
  const [plans, setPlans] = useState<TacticalPlanOut[]>([]);
  const [loadingPlans, setLoadingPlans] = useState(true);
  const [selectedPlanId, setSelectedPlanId] = useState<number | null>(null);
  const [question, setQuestion] = useState('');

  const [data, setData] = useState<DecisionExplanation | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const runStrategy = async (pid: number, q = question) => {
    setLoading(true);
    setError(null);
    try {
      const res = await explainStrategyDecision({ plan_id: pid, question: q.trim() || undefined });
      setData(res.data);
    } catch (err) {
      setData(null);
      setError(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setLoadingPlans(true);
    listTacticalPlans()
      .then((res) => {
        const list = res.data || [];
        setPlans(list);
        if (list.length > 0) {
          setSelectedPlanId(list[0].id);
          void runStrategy(list[0].id);
        }
      })
      .catch(() => setPlans([]))
      .finally(() => setLoadingPlans(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const ev = data?.statistical_evidence || {};
  const h2h = (ev.head_to_head as Record<string, unknown> | undefined) || null;
  const venueCtx = (ev.venue_context as Record<string, unknown> | undefined) || null;
  const recs = (ev.tactical_recommendations as Array<Record<string, unknown>> | undefined) || [];

  return (
    <section aria-label="Strategy Plan Explanation" className="space-y-4">
      <div className="cric-card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-sky-400/10 pb-3">
          <div className="flex items-center gap-2">
            <Compass className="h-4 w-4 text-sky-400" />
            <h2 className="text-base font-semibold text-white">Saved Tactical Plan Evidence &amp; Venue Context</h2>
          </div>
          <Link
            to="/tactical-lab"
            className="inline-flex items-center gap-1 text-xs font-medium text-sky-300 hover:text-sky-200"
          >
            Manage Plans in Tactical Lab
            <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {loadingPlans ? (
          <CardSkeleton rows={2} heightClass="h-24" />
        ) : plans.length === 0 ? (
          <EmptyStateCard
            title="No Saved Tactical Plans Yet"
            message="Create a tactical plan in Tactical Lab linking teams and a stadium, then inspect its linked historical evidence here."
          />
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
            <label className="space-y-1 text-xs">
              <span className="text-slate-400">Saved Tactical Plan</span>
              <select
                value={selectedPlanId ?? ''}
                onChange={(e) => {
                  const id = Number(e.target.value);
                  setSelectedPlanId(id);
                  void runStrategy(id);
                }}
                className="cric-select w-full"
              >
                {plans.map((p) => (
                  <option key={p.id} value={p.id}>
                    #{p.id} · {p.title} ({p.match_format})
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-xs">
              <span className="text-slate-400">Focus Question (optional)</span>
              <input
                type="text"
                placeholder="e.g. Does venue favor chasing?"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                className="cric-input w-full py-1.5 text-xs"
              />
            </label>
            <button
              type="button"
              disabled={loading || !selectedPlanId}
              onClick={() => selectedPlanId && void runStrategy(selectedPlanId)}
              className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-electric-500 px-3.5 py-2 text-xs font-semibold text-white hover:bg-electric-400 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              Explain Strategy Plan
            </button>
          </div>
        )}
      </div>

      {loading && <CardSkeleton rows={4} heightClass="h-48" />}
      {!loading && error !== null && selectedPlanId && (
        <ExplainerErrorCard error={error} onRetry={() => void runStrategy(selectedPlanId)} />
      )}

      {!loading && !error && data && (
        <div className="space-y-4">
          <BulletNarrativeCard
            title={`Strategy Brief · ${String(ev.title || 'Tactical Plan')}`}
            summary={data.summary}
            bullets={data.bullet_points}
            badges={<ObservedBadge label={`Scope: ${String(ev.scope || 'ipl')}`} />}
          />

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {h2h && (
              <div className="cric-card p-5 space-y-2 text-xs">
                <h4 className="text-sm font-semibold text-white">Linked Head-to-Head Evidence</h4>
                <div className="cric-panel p-3 flex items-center justify-between">
                  <span className="text-slate-300">{String(h2h.team_a_name)} vs {String(h2h.team_b_name)}</span>
                  <span className="font-bold text-sky-300 tabular-nums-mono">
                    {String(h2h.team_a_wins)} – {String(h2h.team_b_wins)} ({String(h2h.matches_played)} matches)
                  </span>
                </div>
              </div>
            )}

            {venueCtx && (
              <div className="cric-card p-5 space-y-2 text-xs">
                <h4 className="text-sm font-semibold text-white">Linked Venue Context · {String(venueCtx.canonical_venue_name)}</h4>
                <div className="grid grid-cols-2 gap-2.5">
                  <div className="cric-panel p-3">
                    <div className="text-slate-400">Avg 1st Inn</div>
                    <div className="font-bold text-white tabular-nums-mono">{String(venueCtx.avg_1st_innings_score ?? '—')}</div>
                  </div>
                  <div className="cric-panel p-3">
                    <div className="text-slate-400">Chase Win %</div>
                    <div className="font-bold text-sky-300 tabular-nums-mono">{String(venueCtx.chase_win_pct ?? '—')}%</div>
                  </div>
                </div>
              </div>
            )}
          </div>

          {recs.length > 0 && (
            <div className="cric-card p-5 space-y-2">
              <h4 className="text-sm font-semibold text-white">Linked Module 3 Tactical Brief Drivers</h4>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
                {recs.map((r, i) => (
                  <div key={i} className="cric-panel p-3 text-xs space-y-1">
                    <div className="font-semibold text-sky-200">{String(r.title)}</div>
                    <div className="text-[11px] text-slate-400">
                      Confidence {String(r.confidence_score)}/100 ({String(r.evidence_strength)})
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <ConfidenceProvenanceBar confidence={data.confidence} isLowSample={data.is_low_sample} provenance={data.provenance} />
          <LimitationsAndGapsPanel limitations={data.limitations} unsupportedGaps={data.unsupported_gaps} />
        </div>
      )}
    </section>
  );
}
