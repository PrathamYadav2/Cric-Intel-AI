import { useState } from 'react';
import { AlertTriangle, ArrowUpRight, ShieldAlert, Sparkles, Swords } from 'lucide-react';
import type {
  AttackIntelligenceResponse,
  LineupIntelligenceResponse,
  MatchupCandidateItem,
} from '../../types/api';
import { EmptyStateCard } from '../common/StateCards';
import { formatPhaseLabel } from '../dna/DnaShared';
import {
  EvidenceStrengthBadge,
  ExploitStatusBadge,
  UnsupportedNoticesPanel,
} from '../exploitation/ExploitationShared';

function MatchupComparisonTable({
  rows,
  perspective,
  onSelectDuel,
}: {
  rows: MatchupCandidateItem[];
  perspective: 'bowler' | 'batter';
  onSelectDuel: (batterId: string, bowlerId: string) => void;
}) {
  if (rows.length === 0) {
    return (
      <EmptyStateCard
        title="No matchup deliveries found"
        message="No deliveries matched the selected player and lineup/attack filters."
      />
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-xs text-left">
        <thead className="text-[10px] uppercase text-slate-400 border-b border-sky-400/15">
          <tr>
            <th className="py-2 pr-3">
              {perspective === 'bowler' ? 'Opposing Batter' : 'Opposing Bowler'}
            </th>
            <th className="py-2 px-2 text-right">Sample (Balls)</th>
            <th className="py-2 px-2 text-right">Runs</th>
            <th className="py-2 px-2 text-right">Wkts</th>
            <th className="py-2 px-2 text-right">Observed SR</th>
            <th className="py-2 px-2 text-right text-violet-300">Shrunk SR (Est.)</th>
            <th className="py-2 px-2 text-right">Econ</th>
            <th className="py-2 px-2">Best Window</th>
            <th className="py-2 px-2">Sample Status</th>
            <th className="py-2 pl-2 text-right">Inspect</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-800/80">
          {rows.map((m) => {
            const label = perspective === 'bowler' ? m.batter_name : m.bowler_name;
            return (
              <tr
                key={`${m.batter_id}-${m.bowler_id}`}
                className={m.is_low_sample ? 'opacity-75 bg-amber-950/5' : 'hover:bg-navy-900/50'}
              >
                <td className="py-2.5 pr-3 font-medium text-slate-100 whitespace-nowrap">
                  {label}
                </td>
                <td className="py-2.5 px-2 text-right tabular-nums">
                  {m.balls_faced} ({m.overs} ov)
                </td>
                <td className="py-2.5 px-2 text-right tabular-nums">{m.batter_runs}</td>
                <td className="py-2.5 px-2 text-right tabular-nums text-rose-300 font-semibold">
                  {m.bowler_wickets}
                </td>
                <td className="py-2.5 px-2 text-right tabular-nums font-semibold text-sky-200">
                  {m.strike_rate !== null && m.strike_rate !== undefined
                    ? m.strike_rate.toFixed(1)
                    : '—'}
                </td>
                <td className="py-2.5 px-2 text-right tabular-nums text-violet-200">
                  {m.shrunk_sr !== null && m.shrunk_sr !== undefined
                    ? m.shrunk_sr.toFixed(1)
                    : 'Disabled'}
                </td>
                <td className="py-2.5 px-2 text-right tabular-nums">
                  {m.economy_rate !== null && m.economy_rate !== undefined
                    ? m.economy_rate.toFixed(2)
                    : '—'}
                </td>
                <td className="py-2.5 px-2 text-slate-300 whitespace-nowrap">
                  {m.best_phase_for_bowler ? formatPhaseLabel(m.best_phase_for_bowler) : '—'}
                </td>
                <td className="py-2.5 px-2">
                  <ExploitStatusBadge status={m.data_status} />
                </td>
                <td className="py-2.5 pl-2 text-right">
                  <button
                    type="button"
                    onClick={() => onSelectDuel(m.batter_id, m.bowler_id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-sky-400/25 bg-navy-900 px-2 py-1 text-[10px] font-medium text-sky-200 hover:border-electric-400 hover:text-white transition"
                  >
                    Duel
                    <ArrowUpRight className="h-3 w-3" />
                  </button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function BowlerVsLineupSection({
  data,
  onSelectDuel,
}: {
  data: LineupIntelligenceResponse;
  onSelectDuel: (batterId: string, bowlerId: string) => void;
}) {
  const [showLowSample, setShowLowSample] = useState(true);
  const qualified = data.matchups.filter((m) => !m.is_low_sample);
  const lowSample = data.matchups.filter((m) => m.is_low_sample);

  return (
    <div className="space-y-4">
      <div className="cric-card p-5 space-y-3 border-sky-400/25">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-slate-50 flex items-center gap-2">
              <ShieldAlert className="h-4.5 w-4.5 text-electric-400" />
              Bowler vs Lineup: {data.bowler_name}
              {data.batting_team_name ? ` vs ${data.batting_team_name}` : ''}
            </h2>
            <p className="text-xs text-slate-300 mt-0.5">{data.tactical_summary}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <EvidenceStrengthBadge strength={data.evidence_strength} status={data.status} />
            <ExploitStatusBadge status={data.data_status} />
            {data.balls_per_over === 5 && (
              <span className="cric-pill text-[10px]">5-ball Hundred overs</span>
            )}
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
          <div className="cric-metric-box">
            <div className="cric-kpi-label">Batters Evaluated</div>
            <div className="text-lg font-bold text-slate-100 mt-1">{data.batters_evaluated}</div>
          </div>
          <div className="cric-metric-box">
            <div className="cric-kpi-label">Total Balls Bowled</div>
            <div className="text-lg font-bold text-slate-100 mt-1">{data.total_balls_faced}</div>
          </div>
          <div className="cric-metric-box">
            <div className="cric-kpi-label">Total Wickets</div>
            <div className="text-lg font-bold text-rose-200 mt-1">{data.total_bowler_wickets}</div>
          </div>
          <div className="cric-metric-box">
            <div className="cric-kpi-label">Overall Economy</div>
            <div className="text-lg font-bold text-sky-200 mt-1">
              {data.overall_economy_vs_lineup !== null &&
              data.overall_economy_vs_lineup !== undefined
                ? data.overall_economy_vs_lineup.toFixed(2)
                : '—'}
            </div>
          </div>
        </div>
      </div>

      {/* Highlighted Evidence-Backed Vulnerabilities */}
      <div className="cric-card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-slate-100">
            Evidence-Backed Matchup Targets ({qualified.length})
          </h3>
          <span className="text-[11px] text-slate-400">
            Observed columns strictly separated from Empirical Bayes estimates
          </span>
        </div>
        {qualified.length > 0 ? (
          <MatchupComparisonTable
            rows={qualified}
            perspective="bowler"
            onSelectDuel={onSelectDuel}
          />
        ) : (
          <EmptyStateCard
            title="No high-sample targets in lineup"
            message="None of the selected batters reached the format sample gate against this bowler. Review low-sample history below."
          />
        )}
      </div>

      {lowSample.length > 0 && (
        <div className="cric-card p-5 space-y-3 border-amber-400/20">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-amber-200 flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-amber-400" />
              Insufficient / Low-Sample Lineup Rows ({lowSample.length})
            </h3>
            <button
              type="button"
              onClick={() => setShowLowSample((s) => !s)}
              className="text-xs text-sky-300 hover:underline"
            >
              {showLowSample ? 'Hide' : 'Show'} Low-Sample Rows
            </button>
          </div>
          {showLowSample && (
            <MatchupComparisonTable
              rows={lowSample}
              perspective="bowler"
              onSelectDuel={onSelectDuel}
            />
          )}
        </div>
      )}

      <UnsupportedNoticesPanel
        unsupportedGaps={data.unsupported_gaps}
        unsupportedMetrics={data.unsupported_metrics}
      />
    </div>
  );
}

export function BatterVsAttackSection({
  data,
  onSelectDuel,
}: {
  data: AttackIntelligenceResponse;
  onSelectDuel: (batterId: string, bowlerId: string) => void;
}) {
  return (
    <div className="space-y-4">
      <div className="cric-card p-5 space-y-3 border-sky-400/25">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-slate-50 flex items-center gap-2">
              <Swords className="h-4.5 w-4.5 text-electric-400" />
              Batter vs Attack: {data.batter_name}
              {data.bowling_team_name ? ` vs ${data.bowling_team_name}` : ''}
            </h2>
            <p className="text-xs text-slate-300 mt-0.5">{data.tactical_summary}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <EvidenceStrengthBadge strength={data.evidence_strength} status={data.status} />
            <ExploitStatusBadge status={data.data_status} />
            {data.balls_per_over === 5 && (
              <span className="cric-pill text-[10px]">5-ball Hundred overs</span>
            )}
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
          <div className="cric-metric-box">
            <div className="cric-kpi-label">Bowlers Evaluated</div>
            <div className="text-lg font-bold text-slate-100 mt-1">{data.bowlers_evaluated}</div>
          </div>
          <div className="cric-metric-box">
            <div className="cric-kpi-label">Total Balls Faced</div>
            <div className="text-lg font-bold text-slate-100 mt-1">{data.total_balls_faced}</div>
          </div>
          <div className="cric-metric-box">
            <div className="cric-kpi-label">Total Runs Scored</div>
            <div className="text-lg font-bold text-emerald-200 mt-1">{data.total_runs_scored}</div>
          </div>
          <div className="cric-metric-box">
            <div className="cric-kpi-label">Overall Observed SR</div>
            <div className="text-lg font-bold text-sky-200 mt-1">
              {data.overall_sr_vs_attack !== null && data.overall_sr_vs_attack !== undefined
                ? data.overall_sr_vs_attack.toFixed(1)
                : '—'}
            </div>
          </div>
        </div>
      </div>

      <div className="cric-card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-violet-300" />
            Observed H2H vs Shrunk SR Estimate Across Bowling Attack
          </h3>
          <span className="text-[11px] text-slate-400">
            Observed Strike Rate never replaced by Shrunk Estimate
          </span>
        </div>

        <MatchupComparisonTable
          rows={data.matchups}
          perspective="batter"
          onSelectDuel={onSelectDuel}
        />
      </div>

      <UnsupportedNoticesPanel
        unsupportedGaps={data.unsupported_gaps}
        unsupportedMetrics={data.unsupported_metrics}
      />
    </div>
  );
}
