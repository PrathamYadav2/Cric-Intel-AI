import type { InningsScorecard } from '../../types/api';
import { oversStringToFloat } from '../../utils/formatters';
import { PlayerAvatar } from '../common/PlayerAvatar';
import { EmptyStateCard } from '../common/StateCards';

interface InningsScorecardViewProps {
  innings: InningsScorecard;
  ballsPerOver: number;
}

export function InningsScorecardView({ innings, ballsPerOver }: InningsScorecardViewProps) {
  const ovFloat = oversStringToFloat(innings.overs, ballsPerOver);
  const runRate =
    innings.legal_balls > 0 && ovFloat > 0
      ? ((innings.total_runs * ballsPerOver) / innings.legal_balls).toFixed(2)
      : '—';

  const extras = innings.extras;
  const fow = innings.fall_of_wickets ?? [];

  return (
    <div className="space-y-5">
      {/* Innings Banner */}
      <div className="cric-panel p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-xs font-semibold uppercase tracking-wider text-sky-300">
            {innings.is_super_over ? 'Super Over' : `Innings ${innings.innings_number}`} ·{' '}
            {innings.batting_team_name}
          </div>
          <div className="text-xs text-slate-400 mt-0.5">
            Bowling: {innings.bowling_team_name}
            {innings.target_runs ? ` · Target: ${innings.target_runs}` : ''}
            {innings.is_declared ? ' · Declared' : ''}
            {innings.is_forfeited ? ' · Forfeited' : ''}
          </div>
        </div>

        <div className="text-right tabular-nums-mono">
          <div className="text-xl font-extrabold text-white">
            {innings.total_runs}/{innings.total_wickets}
            {innings.is_declared ? 'd' : ''}{' '}
            <span className="text-sm font-semibold text-sky-300">({innings.overs} ov)</span>
          </div>
          <div className="text-[11px] text-slate-400">
            Run Rate: {runRate} · {ballsPerOver} balls/over
          </div>
        </div>
      </div>

      {/* Batting Table */}
      <div className="cric-card p-4 sm:p-5 space-y-3">
        <h3 className="text-sm font-semibold text-white">Batting Scorecard</h3>
        {innings.batting.length === 0 ? (
          <EmptyStateCard
            title="No batting entries recorded"
            message="This innings has no recorded batting deliveries (for example, forfeited innings)."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-sky-400/15 text-[11px] uppercase tracking-wider text-slate-400">
                  <th className="py-2 pr-3">#</th>
                  <th className="py-2 pr-4">Batter</th>
                  <th className="py-2 px-3">Dismissal</th>
                  <th className="py-2 px-3 text-right">R</th>
                  <th className="py-2 px-3 text-right">B</th>
                  <th className="py-2 px-3 text-right">4s</th>
                  <th className="py-2 px-3 text-right">6s</th>
                  <th className="py-2 pl-3 text-right">SR</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-sky-400/10 text-xs">
                {innings.batting.map((b) => {
                  const isNotOut = b.dismissal_status === 'not out';
                  return (
                    <tr key={b.player_id} className="hover:bg-navy-850/50 transition">
                      <td className="py-2.5 pr-3 text-slate-500 font-mono">{b.batting_position}</td>
                      <td className="py-2.5 pr-4">
                        <div className="flex items-center gap-2.5">
                          <PlayerAvatar playerId={b.player_id} name={b.name} size="sm" />
                          <span className="font-semibold text-slate-100 whitespace-nowrap">
                            {b.name}
                            {isNotOut ? '*' : ''}
                          </span>
                        </div>
                      </td>
                      <td
                        className={`py-2.5 px-3 ${
                          isNotOut ? 'text-emerald-300 font-medium' : 'text-slate-400'
                        }`}
                      >
                        {b.dismissal_text}
                      </td>
                      <td className="py-2.5 px-3 text-right font-bold text-white tabular-nums-mono">
                        {b.runs}
                      </td>
                      <td className="py-2.5 px-3 text-right text-slate-300 tabular-nums-mono">
                        {b.balls_faced}
                      </td>
                      <td className="py-2.5 px-3 text-right text-slate-300 tabular-nums-mono">
                        {b.fours}
                      </td>
                      <td className="py-2.5 px-3 text-right text-slate-300 tabular-nums-mono">
                        {b.sixes}
                      </td>
                      <td className="py-2.5 pl-3 text-right font-mono text-sky-300 tabular-nums-mono">
                        {b.strike_rate !== null && b.strike_rate !== undefined
                          ? b.strike_rate.toFixed(1)
                          : '—'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* Extras & Penalty Summary */}
        {extras && (
          <div className="pt-3 border-t border-sky-400/10 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-300">
            <div>
              <strong className="text-slate-100">Extras: {extras.total}</strong>{' '}
              <span className="text-slate-400 font-mono">
                (wd {extras.wides}, nb {extras.noballs}, b {extras.byes}, lb {extras.legbyes}
                {extras.penalty > 0 ? `, pen ${extras.penalty}` : ''})
              </span>
              {((innings.penalty_runs_pre ?? 0) > 0 || (innings.penalty_runs_post ?? 0) > 0) && (
                <span className="ml-2 text-amber-300 font-mono">
                  · Penalty runs: pre {innings.penalty_runs_pre ?? 0}, post{' '}
                  {innings.penalty_runs_post ?? 0}
                </span>
              )}
            </div>
            <div className="font-bold text-white tabular-nums-mono">
              Total: {innings.total_runs}/{innings.total_wickets} ({innings.overs} ov, RR {runRate})
            </div>
          </div>
        )}
      </div>

      {/* Fall of Wickets */}
      {fow.length > 0 && (
        <div className="cric-card p-4 sm:p-5 space-y-3">
          <h3 className="text-sm font-semibold text-white">Fall of Wickets</h3>
          <div className="flex flex-wrap gap-2">
            {fow.map((w) => (
              <div
                key={`${w.wicket_number}-${w.delivery_seq}`}
                className="rounded-xl border border-sky-400/15 bg-navy-950/85 px-3 py-1.5 text-xs"
              >
                <span className="font-bold text-sky-300 tabular-nums-mono">
                  {w.wicket_number}-{w.score_at_fall}
                </span>{' '}
                <span className="text-slate-200">{w.player_out_name}</span>{' '}
                <span className="text-slate-400 font-mono text-[11px]">({w.over_ball} ov)</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Bowling Table */}
      <div className="cric-card p-4 sm:p-5 space-y-3">
        <h3 className="text-sm font-semibold text-white">Bowling Scorecard</h3>
        {innings.bowling.length === 0 ? (
          <EmptyStateCard
            title="No bowling entries recorded"
            message="This innings has no recorded bowling deliveries."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-sky-400/15 text-[11px] uppercase tracking-wider text-slate-400">
                  <th className="py-2 pr-4">Bowler</th>
                  <th className="py-2 px-3 text-right">O</th>
                  <th className="py-2 px-3 text-right">M</th>
                  <th className="py-2 px-3 text-right">R</th>
                  <th className="py-2 px-3 text-right">W</th>
                  <th className="py-2 px-3 text-right">Econ</th>
                  <th className="py-2 px-3 text-right">WD</th>
                  <th className="py-2 pl-3 text-right">NB</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-sky-400/10 text-xs">
                {innings.bowling.map((bw) => (
                  <tr key={bw.player_id} className="hover:bg-navy-850/50 transition">
                    <td className="py-2.5 pr-4">
                      <div className="flex items-center gap-2.5">
                        <PlayerAvatar playerId={bw.player_id} name={bw.name} size="sm" />
                        <span className="font-semibold text-slate-100 whitespace-nowrap">
                          {bw.name}
                        </span>
                      </div>
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono text-slate-200 tabular-nums-mono">
                      {bw.overs}
                    </td>
                    <td className="py-2.5 px-3 text-right text-slate-300 tabular-nums-mono">
                      {bw.maidens}
                    </td>
                    <td className="py-2.5 px-3 text-right text-slate-200 tabular-nums-mono">
                      {bw.runs_conceded}
                    </td>
                    <td className="py-2.5 px-3 text-right font-bold text-sky-300 tabular-nums-mono">
                      {bw.wickets}
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono text-sky-300 tabular-nums-mono">
                      {bw.economy !== null && bw.economy !== undefined ? bw.economy.toFixed(2) : '—'}
                    </td>
                    <td className="py-2.5 px-3 text-right text-slate-400 tabular-nums-mono">
                      {bw.wides}
                    </td>
                    <td className="py-2.5 pl-3 text-right text-slate-400 tabular-nums-mono">
                      {bw.noballs}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
