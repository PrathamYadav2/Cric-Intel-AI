import { ArrowRight, BrainCircuit, CheckCircle2, Info, Users } from 'lucide-react';
import type {
  CanonicalFormat,
  GenderParam,
  PlayerArchetypesProfile,
  PlayerSimilarityProfile,
} from '../../types/api';
import { PlayerAvatar } from '../common/PlayerAvatar';
import { EstimateBadge } from '../common/StateCards';
import { DataStatusBadge, DnaSectionFrame } from './DnaShared';

export function ArchetypesSimilarityTab({
  archetypesData,
  archetypesLoading,
  archetypesError,
  onRetryArchetypes,
  similarityData,
  similarityLoading,
  similarityError,
  similarityRole,
  onChangeSimilarityRole,
  onRetrySimilarity,
  onSelectFormat,
  onSelectGender,
  onInspectPlayer,
}: {
  archetypesData: PlayerArchetypesProfile | null;
  archetypesLoading: boolean;
  archetypesError: unknown;
  onRetryArchetypes: () => void;
  similarityData: PlayerSimilarityProfile | null;
  similarityLoading: boolean;
  similarityError: unknown;
  similarityRole: 'batting' | 'bowling';
  onChangeSimilarityRole: (role: 'batting' | 'bowling') => void;
  onRetrySimilarity: () => void;
  onSelectFormat: (fmt: CanonicalFormat) => void;
  onSelectGender: (gender: GenderParam) => void;
  onInspectPlayer: (playerId: string) => void;
}) {
  return (
    <div className="space-y-6">
      {/* Methodological Disclaimer */}
      <div className="cric-panel border-sky-400/25 bg-sky-500/5 px-4 py-3 text-xs text-slate-300 flex items-start gap-2.5">
        <Info className="h-4 w-4 text-sky-400 shrink-0 mt-0.5" />
        <div>
          <span className="font-semibold text-sky-200">Explainable Heuristics &amp; Z-Score Peers:</span>{' '}
          Playing-style archetypes are transparent threshold classifications computed from recorded
          deliveries. Similar-player rankings measure statistical proximity across normalized Z-score
          features within compatible formats and genders — never claiming identical playing styles
          or video biomechanics.
        </div>
      </div>

      {/* Section 1: Player Archetypes */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <BrainCircuit className="h-4 w-4 text-sky-400" />
            <h2 className="text-sm font-semibold text-slate-100">
              Data-Driven Playing Style Archetypes
            </h2>
          </div>
          <EstimateBadge label="Heuristic Classification" />
        </div>

        <DnaSectionFrame
          loading={archetypesLoading}
          error={archetypesError}
          onRetry={onRetryArchetypes}
          onSelectFormat={onSelectFormat}
          onSelectGender={onSelectGender}
          isEmpty={!archetypesData || archetypesData.archetypes.length === 0}
          emptyTitle="No Archetype Qualifying Tags"
          emptyMessage={
            archetypesData?.status_reason ||
            'Sample size thresholds or metric thresholds were not triggered for this player under the active cohort.'
          }
        >
          {archetypesData && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
                <span>
                  Method: {archetypesData.classification_method} · Formats:{' '}
                  {archetypesData.formats_included.join(', ') || archetypesData.canonical_format}
                </span>
                <DataStatusBadge status={archetypesData.data_status} />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {archetypesData.archetypes.map((arc) => (
                  <div
                    key={arc.archetype_id}
                    className="cric-card p-5 space-y-3 border-electric-400/25"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <span className="text-[10px] uppercase tracking-wider text-sky-300 font-semibold">
                          {arc.role} Archetype
                        </span>
                        <h3 className="text-base font-bold text-slate-50 mt-0.5">{arc.label}</h3>
                      </div>
                      <span className="rounded-full border border-sky-400/30 bg-sky-500/10 px-2.5 py-0.5 text-[10px] font-medium text-sky-200 capitalize">
                        {arc.confidence} Confidence
                      </span>
                    </div>

                    <div className="space-y-1.5">
                      <div className="text-[11px] font-medium text-slate-400">Triggered Rules</div>
                      <ul className="space-y-1">
                        {arc.rules_triggered.map((rule, idx) => (
                          <li
                            key={idx}
                            className="flex items-start gap-1.5 text-xs text-slate-300"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 shrink-0 mt-0.5" />
                            <span>{rule}</span>
                          </li>
                        ))}
                      </ul>
                    </div>

                    {Object.keys(arc.supporting_metrics).length > 0 && (
                      <div className="flex flex-wrap gap-2 pt-1">
                        {Object.entries(arc.supporting_metrics).map(([k, v]) => (
                          <span
                            key={k}
                            className="rounded-lg border border-sky-400/15 bg-navy-950/80 px-2.5 py-1 text-[11px] text-slate-300 tabular-nums-mono"
                          >
                            {k.replace(/_/g, ' ')}: {typeof v === 'number' ? v.toFixed(2) : String(v)}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </DnaSectionFrame>
      </div>

      {/* Section 2: Comparable / Similar Players */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Users className="h-4 w-4 text-sky-400" />
            <h2 className="text-sm font-semibold text-slate-100">
              Comparable Players (Cohort Z-Score Distance)
            </h2>
          </div>

          <div className="inline-flex rounded-xl border border-sky-400/15 bg-navy-950/80 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => onChangeSimilarityRole('batting')}
              className={`rounded-lg px-3 py-1 font-medium transition ${
                similarityRole === 'batting' ? 'bg-electric-500/25 text-white' : 'text-slate-400'
              }`}
            >
              Batting Peers
            </button>
            <button
              type="button"
              onClick={() => onChangeSimilarityRole('bowling')}
              className={`rounded-lg px-3 py-1 font-medium transition ${
                similarityRole === 'bowling' ? 'bg-electric-500/25 text-white' : 'text-slate-400'
              }`}
            >
              Bowling Peers
            </button>
          </div>
        </div>

        <DnaSectionFrame
          loading={similarityLoading}
          error={similarityError}
          onRetry={onRetrySimilarity}
          onSelectFormat={onSelectFormat}
          onSelectGender={onSelectGender}
          isEmpty={!similarityData || similarityData.similar_players.length === 0}
          emptyTitle={`No Comparable ${similarityRole === 'batting' ? 'Batting' : 'Bowling'} Peers`}
          emptyMessage={
            similarityData?.status_reason ||
            'Insufficient qualified peers in this format/gender cohort to compute reliable similarity distances.'
          }
        >
          {similarityData && (
            <div className="space-y-3">
              <div className="cric-panel px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
                <span>
                  Cohort: {similarityData.format_group} · {similarityData.cohort_size} qualified
                  players · Features: {similarityData.features_used.join(', ')}
                </span>
                <DataStatusBadge status={similarityData.data_status} />
              </div>

              {similarityData.disclaimer && (
                <p className="text-[11px] text-slate-400 italic px-1">{similarityData.disclaimer}</p>
              )}

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                {similarityData.similar_players.map((peer) => (
                  <div
                    key={peer.player_id}
                    className="cric-card p-4 space-y-3 hover:border-sky-400/40 transition"
                  >
                    <div className="flex items-center justify-between gap-3">
                      <div className="flex items-center gap-3 min-w-0">
                        <PlayerAvatar playerId={peer.player_id} name={peer.name} size="md" />
                        <div className="min-w-0">
                          <div className="text-sm font-bold text-slate-100 truncate">
                            {peer.name}
                          </div>
                          <div className="text-[11px] font-mono text-slate-400">
                            {peer.player_id}
                          </div>
                        </div>
                      </div>

                      <div className="text-right shrink-0">
                        <div className="text-lg font-bold text-sky-300 tabular-nums-mono">
                          {peer.similarity_score.toFixed(1)}%
                        </div>
                        <div className="text-[10px] text-slate-400">Statistical Match</div>
                      </div>
                    </div>

                    {peer.top_matching_metrics.length > 0 && (
                      <div className="space-y-1.5">
                        <div className="text-[11px] font-medium text-slate-400">
                          Top Aligned Features
                        </div>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                          {peer.top_matching_metrics.slice(0, 4).map((m) => (
                            <div
                              key={m.metric}
                              className="rounded-lg border border-sky-400/10 bg-navy-950/75 px-2.5 py-1.5 text-[11px]"
                            >
                              <div className="flex items-center justify-between text-slate-300 font-medium">
                                <span className="capitalize">{m.metric.replace(/_/g, ' ')}</span>
                                <span className="text-sky-300 text-[10px] uppercase">
                                  {m.alignment.replace('_', ' ')}
                                </span>
                              </div>
                              <div className="text-slate-400 tabular-nums-mono mt-0.5">
                                {m.target_value?.toFixed(2) ?? '—'} vs {m.peer_value?.toFixed(2) ?? '—'}{' '}
                                (Δz {m.z_diff.toFixed(2)})
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    <div className="flex justify-end pt-1">
                      <button
                        type="button"
                        onClick={() => onInspectPlayer(peer.player_id)}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-electric-400/30 bg-electric-500/15 px-3 py-1.5 text-xs font-semibold text-sky-200 hover:bg-electric-500/25 transition"
                      >
                        Inspect Peer DNA
                        <ArrowRight className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </DnaSectionFrame>
      </div>
    </div>
  );
}
