import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowUpRight,
  GitCompare,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react';
import {
  type MatchupFinderFilterState,
  fetchAlternativeMatchups,
} from '../../api/matchupFinderApi';
import type {
  AlternativeMatchupCandidate,
  AlternativeMatchupsResponse,
  AlternativeRole,
  TeamRecordItem,
} from '../../types/api';
import { CardSkeleton, EmptyStateCard } from '../common/StateCards';
import {
  EvidenceStrengthBadge,
  ExploitationErrorCard,
} from '../exploitation/ExploitationShared';
import { MatchupConfidenceBadge } from './DirectDuelSection';

function AlternativeCandidateCard({
  item,
  rank,
  onCompare,
}: {
  item: AlternativeMatchupCandidate;
  rank?: number;
  onCompare: (playerId: string) => void;
}) {
  const isSuppressed = item.status === 'suppressed' || item.status === 'insufficient_data';
  return (
    <div
      className={`rounded-xl border p-3.5 space-y-2.5 ${
        isSuppressed
          ? 'border-amber-400/25 bg-amber-950/15'
          : 'border-sky-400/20 bg-navy-900/80'
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            {rank !== undefined && !isSuppressed && (
              <span className="rounded-md bg-electric-500/25 border border-electric-400/35 px-1.5 py-0.5 text-[10px] font-bold text-sky-200">
                #{rank}
              </span>
            )}
            <span className="text-sm font-bold text-slate-100 truncate">{item.player_name}</span>
            <EvidenceStrengthBadge strength={item.evidence_strength} status={item.status} />
          </div>
          <div className="text-[11px] text-slate-400 mt-0.5">
            Sample: <strong className="text-slate-200">{item.balls_faced}</strong> balls (
            {item.overs} ov, {item.bowler_wickets} wkts)
          </div>
        </div>
        <MatchupConfidenceBadge
          score={item.confidence_score}
          breakdown={item.confidence_breakdown}
        />
      </div>

      <div className="grid grid-cols-2 gap-2">
        <div className="rounded-lg border border-emerald-400/20 bg-navy-950/80 px-2.5 py-1.5">
          <div className="text-[10px] uppercase tracking-wider text-emerald-300 flex items-center gap-1">
            <ShieldCheck className="h-3 w-3" />
            Observed
          </div>
          <div className="text-xs font-bold text-slate-100 mt-0.5 tabular-nums">
            SR{' '}
            {item.observed_strike_rate !== null && item.observed_strike_rate !== undefined
              ? item.observed_strike_rate.toFixed(1)
              : '—'}{' '}
            · Econ{' '}
            {item.observed_economy_rate !== null && item.observed_economy_rate !== undefined
              ? item.observed_economy_rate.toFixed(2)
              : '—'}
          </div>
        </div>

        <div className="rounded-lg border border-violet-400/20 bg-navy-950/80 px-2.5 py-1.5">
          <div className="text-[10px] uppercase tracking-wider text-violet-300 flex items-center gap-1">
            <Sparkles className="h-3 w-3" />
            Shrunk SR (Est.)
          </div>
          <div className="text-xs font-bold text-violet-200 mt-0.5 tabular-nums">
            {item.shrunk_estimate_is_enabled &&
            item.shrunk_sr_estimate !== null &&
            item.shrunk_sr_estimate !== undefined
              ? item.shrunk_sr_estimate.toFixed(1)
              : `Prior ${item.prior_sr_estimate?.toFixed(1) ?? '—'}`}
          </div>
        </div>
      </div>

      <p className="text-[11px] text-slate-300 leading-relaxed">{item.rationale}</p>

      <div className="flex justify-end">
        <button
          type="button"
          onClick={() => onCompare(item.player_id)}
          className="inline-flex items-center gap-1 rounded-lg border border-sky-400/25 bg-navy-950 px-2.5 py-1 text-[11px] font-medium text-sky-200 hover:border-electric-400 hover:text-white transition"
        >
          Compare in Duel
          <ArrowUpRight className="h-3 w-3" />
        </button>
      </div>
    </div>
  );
}

export function AlternativeMatchupsDrawer({
  open,
  targetPlayerId,
  targetPlayerName,
  excludePlayerId,
  initialRole,
  teams,
  filters,
  onClose,
  onSelectAlternativeDuel,
}: {
  open: boolean;
  targetPlayerId: string | null;
  targetPlayerName: string | null;
  excludePlayerId: string | null;
  initialRole: AlternativeRole;
  teams: TeamRecordItem[];
  filters: MatchupFinderFilterState;
  onClose: () => void;
  onSelectAlternativeDuel: (batterId: string, bowlerId: string, name?: string) => void;
}) {
  const [role, setRole] = useState<AlternativeRole>(initialRole);
  const [candidateTeamId, setCandidateTeamId] = useState<string>('');
  const [showSuppressed, setShowSuppressed] = useState(false);

  const [data, setData] = useState<AlternativeMatchupsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    setRole(initialRole);
  }, [initialRole]);

  useEffect(() => {
    if (!open || !targetPlayerId) return;
    const controller = new AbortController();
    setLoading(true);
    setError(null);

    fetchAlternativeMatchups(
      targetPlayerId,
      {
        role,
        candidateTeamId: candidateTeamId || undefined,
        excludePlayerId: excludePlayerId || undefined,
        limit: 8,
      },
      filters,
      controller.signal,
    )
      .then((res) => setData(res.data))
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setError(err);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [open, targetPlayerId, excludePlayerId, role, candidateTeamId, filters]);

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-label="Alternative Matchups Drawer"
      aria-modal="true"
      className="fixed inset-0 z-50 flex justify-end bg-black/70 backdrop-blur-sm"
    >
      <div className="w-full max-w-xl h-full bg-[#070B19] border-l border-sky-400/25 shadow-2xl flex flex-col">
        <div className="p-4 border-b border-sky-400/15 flex items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-slate-50 flex items-center gap-2">
              <GitCompare className="h-4.5 w-4.5 text-electric-400" />
              Alternative Matchups Drawer
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Target: <strong className="text-sky-200">{targetPlayerName || targetPlayerId || 'None'}</strong>
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close Alternative Matchups Drawer"
            className="rounded-lg border border-sky-400/20 bg-navy-900 p-1.5 text-slate-300 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Drawer Controls */}
        <div className="p-4 border-b border-sky-400/10 space-y-2.5 bg-navy-950/60">
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => setRole('find_bowlers_for_batter')}
              className={`rounded-xl border px-3 py-2 text-xs font-semibold transition ${
                role === 'find_bowlers_for_batter'
                  ? 'border-electric-400 bg-electric-500/20 text-sky-100'
                  : 'border-sky-400/15 bg-navy-900 text-slate-400 hover:text-slate-100'
              }`}
            >
              Alternative Bowlers vs Batter
            </button>
            <button
              type="button"
              onClick={() => setRole('find_batters_vs_bowler')}
              className={`rounded-xl border px-3 py-2 text-xs font-semibold transition ${
                role === 'find_batters_vs_bowler'
                  ? 'border-electric-400 bg-electric-500/20 text-sky-100'
                  : 'border-sky-400/15 bg-navy-900 text-slate-400 hover:text-slate-100'
              }`}
            >
              Alternative Batters vs Bowler
            </button>
          </div>

          <select
            aria-label="Candidate squad filter"
            value={candidateTeamId}
            onChange={(e) => setCandidateTeamId(e.target.value)}
            className="cric-select w-full"
          >
            <option value="">All Opponents in Cohort History</option>
            {teams.map((t) => (
              <option key={t.team_id} value={t.team_id}>
                Filter Squad: {t.canonical_team_name} ({t.gender === 'female' ? 'W' : 'M'})
              </option>
            ))}
          </select>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {!targetPlayerId ? (
            <EmptyStateCard
              title="Select a player first"
              message="Choose a batter or bowler in Direct Duel or Lineup/Attack before requesting evidence-backed alternatives."
            />
          ) : loading ? (
            <div className="space-y-3">
              <CardSkeleton rows={3} heightClass="h-28" />
              <CardSkeleton rows={3} heightClass="h-28" />
            </div>
          ) : error ? (
            <ExploitationErrorCard error={error} />
          ) : data ? (
            <>
              <div className="space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-sky-200">
                    Evidence-Backed Ranked Alternatives ({data.alternatives.length})
                  </h3>
                  <span className="text-[10px] text-slate-400">
                    Ranked only when sample meets format gate
                  </span>
                </div>

                {data.alternatives.length === 0 ? (
                  <EmptyStateCard
                    title="No evidence-backed alternatives found"
                    message="No candidate players met the minimum sample-size gate for this filter slice."
                  />
                ) : (
                  <div className="space-y-2.5">
                    {data.alternatives.map((cand, idx) => (
                      <AlternativeCandidateCard
                        key={cand.player_id}
                        item={cand}
                        rank={idx + 1}
                        onCompare={(pid) => {
                          if (!targetPlayerId) return;
                          if (role === 'find_bowlers_for_batter') {
                            onSelectAlternativeDuel(targetPlayerId, pid);
                          } else {
                            onSelectAlternativeDuel(pid, targetPlayerId);
                          }
                          onClose();
                        }}
                      />
                    ))}
                  </div>
                )}
              </div>

              {data.suppressed_alternatives.length > 0 && (
                <div className="pt-3 border-t border-amber-400/20 space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-amber-200 flex items-center gap-1.5">
                      <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                      Low-Sample / Unranked Candidates ({data.suppressed_alternatives.length})
                    </span>
                    <button
                      type="button"
                      onClick={() => setShowSuppressed((s) => !s)}
                      className="text-[11px] text-sky-300 hover:underline"
                    >
                      {showSuppressed ? 'Hide' : 'Show'} Suppressed
                    </button>
                  </div>
                  {showSuppressed && (
                    <div className="space-y-2">
                      {data.suppressed_alternatives.map((cand) => (
                        <AlternativeCandidateCard
                          key={cand.player_id}
                          item={cand}
                          onCompare={(pid) => {
                            if (!targetPlayerId) return;
                            if (role === 'find_bowlers_for_batter') {
                              onSelectAlternativeDuel(targetPlayerId, pid);
                            } else {
                              onSelectAlternativeDuel(pid, targetPlayerId);
                            }
                            onClose();
                          }}
                        />
                      ))}
                    </div>
                  )}
                </div>
              )}
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
