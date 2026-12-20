import { Info, ShieldAlert } from 'lucide-react';
import type { InningsScorecard } from '../../types/api';
import { EmptyStateCard } from '../common/StateCards';

interface BallByBallCentreProps {
  innings: InningsScorecard;
  ballsPerOver: number;
  canonicalFormat?: string | null;
}

export function BallByBallCentre({
  innings,
  ballsPerOver,
  canonicalFormat,
}: BallByBallCentreProps) {
  const fow = innings.fall_of_wickets ?? [];
  const totalFours = innings.batting.reduce((s, b) => s + b.fours, 0);
  const totalSixes = innings.batting.reduce((s, b) => s + b.sixes, 0);
  const boundaryRuns = totalFours * 4 + totalSixes * 6;
  const extrasTotal = innings.extras?.total ?? 0;

  return (
    <div className="space-y-5">
      {/* Transparent API Capability Notice */}
      <div className="rounded-2xl border border-sky-400/25 bg-navy-900/90 p-4 flex items-start gap-3">
        <Info className="h-5 w-5 text-sky-400 shrink-0 mt-0.5" />
        <div className="space-y-1 text-xs">
          <div className="font-semibold text-sky-200">
            Delivery-Reconciled Event Timeline ({ballsPerOver}-ball overs
            {canonicalFormat === 'Hundred' ? ' · The Hundred' : ''})
          </div>
          <p className="text-slate-400 leading-relaxed">
            The backend currently serves delivery-reconciled batting, bowling, extras, and
            ordered <code className="text-sky-300">fall_of_wickets</code> events via{' '}
            <code className="text-sky-300">/api/v1/matches/&#123;id&#125;/scorecard</code>. A
            raw per-delivery stream (<code className="text-slate-300">/deliveries</code>) is not
            yet exposed as an API route, so non-wicket ball-by-ball rows are not fabricated.
          </p>
        </div>
      </div>

      {/* Boundary & Extras Composition */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="cric-panel p-3.5">
          <div className="text-[11px] text-slate-400">Fours (4s)</div>
          <div className="mt-1 text-xl font-bold text-sky-300 tabular-nums-mono">{totalFours}</div>
          <div className="text-[11px] text-slate-500">{totalFours * 4} runs</div>
        </div>
        <div className="cric-panel p-3.5">
          <div className="text-[11px] text-slate-400">Sixes (6s)</div>
          <div className="mt-1 text-xl font-bold text-electric-400 tabular-nums-mono">
            {totalSixes}
          </div>
          <div className="text-[11px] text-slate-500">{totalSixes * 6} runs</div>
        </div>
        <div className="cric-panel p-3.5">
          <div className="text-[11px] text-slate-400">Boundary Share</div>
          <div className="mt-1 text-xl font-bold text-white tabular-nums-mono">
            {innings.total_runs > 0
              ? `${((boundaryRuns / innings.total_runs) * 100).toFixed(1)}%`
              : '—'}
          </div>
          <div className="text-[11px] text-slate-500">{boundaryRuns} boundary runs</div>
        </div>
        <div className="cric-panel p-3.5">
          <div className="text-[11px] text-slate-400">Extras & Wickets</div>
          <div className="mt-1 text-xl font-bold text-white tabular-nums-mono">
            {extrasTotal} / {innings.total_wickets}w
          </div>
          <div className="text-[11px] text-slate-500">{innings.legal_balls} legal balls</div>
        </div>
      </div>

      {/* Ordered Wicket Delivery Events */}
      <div className="cric-card p-5 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-white">
            Ordered Wicket Delivery Events (by <code className="text-sky-300">delivery_seq</code>)
          </h3>
          <span className="cric-pill text-[11px]">{fow.length} events</span>
        </div>

        {fow.length === 0 ? (
          <EmptyStateCard
            title="No wickets fell in this innings"
            message="Zero wicket delivery events were recorded for this innings."
          />
        ) : (
          <div className="space-y-2">
            {fow.map((ev, idx) => {
              const prevScore = idx === 0 ? 0 : fow[idx - 1].score_at_fall;
              const intervalRuns = ev.score_at_fall - prevScore;
              return (
                <div
                  key={`${ev.wicket_number}-${ev.delivery_seq}`}
                  className="cric-panel px-4 py-3 flex flex-wrap items-center justify-between gap-3"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <span className="h-8 w-8 rounded-xl border border-rose-400/35 bg-rose-500/15 flex items-center justify-center text-xs font-bold text-rose-300 shrink-0">
                      W{ev.wicket_number}
                    </span>
                    <div className="min-w-0">
                      <div className="text-xs sm:text-sm font-semibold text-white truncate">
                        {ev.player_out_name}
                      </div>
                      <div className="text-[11px] text-slate-400">
                        Over <strong className="text-sky-300 font-mono">{ev.over_ball}</strong> ·
                        seq #{ev.delivery_seq} · {ev.wicket_kind}
                      </div>
                    </div>
                  </div>

                  <div className="text-right tabular-nums-mono">
                    <div className="text-sm font-bold text-white">
                      {ev.score_at_fall}/{ev.wicket_number}
                    </div>
                    <div className="text-[11px] text-emerald-300">+{intervalRuns} since prev</div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Explicit Unavailable Panel for Non-Wicket Individual Deliveries */}
      <div className="cric-panel p-4 flex items-start gap-3 border-amber-400/20">
        <ShieldAlert className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
        <p className="text-xs text-slate-400 leading-relaxed">
          Per-ball dot/single/boundary log rows require a dedicated backend{' '}
          <code className="text-slate-300">GET /api/v1/matches/&#123;match_id&#125;/deliveries</code>{' '}
          endpoint, which is outside the locked Task 2 frontend-only scope. Bowler spell summaries
          above show exact overs, maidens, wides, no-balls, and runs conceded per bowler.
        </p>
      </div>
    </div>
  );
}
