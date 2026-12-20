import { BrainCircuit, BookmarkCheck, BookmarkPlus } from 'lucide-react';
import { useState } from 'react';
import { explainMatchDecision, explainPredictionDecision } from '../../api/explainerApi';
import type { FormatTacticalCapabilities, PinnedDecisionNote } from '../../api/strategyApi';
import type {
  CanonicalFormat,
  GenderParam,
  MatchDecisionExplainResponse,
  PredictionExplainResponse,
} from '../../types/api';

export function StrategyDecisionIntelSection({
  capabilities,
  ourTeamId,
  opponentTeamId,
  venueId,
  pinnedDecisions,
  onPinDecision,
}: {
  capabilities: FormatTacticalCapabilities;
  ourTeamId?: string;
  opponentTeamId?: string;
  venueId?: string;
  pinnedDecisions: PinnedDecisionNote[];
  onPinDecision: (note: PinnedDecisionNote) => void;
}) {
  const fmt = capabilities.canonical_format as CanonicalFormat;
  const gender = capabilities.gender as GenderParam;

  const [predExp, setPredExp] = useState<PredictionExplainResponse | null>(null);
  const [decisionExp, setDecisionExp] = useState<MatchDecisionExplainResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const sampleSim = {
    scope: 'universal' as const,
    canonical_format: fmt,
    gender,
    innings_number: capabilities.is_multi_innings ? 3 : 2,
    current_score: capabilities.is_multi_innings ? 130 : fmt === 'ODI' ? 145 : 88,
    overs_completed: capabilities.is_multi_innings ? 40 : fmt === 'ODI' ? 25 : 10,
    wickets_lost: 3,
    target_runs: capabilities.is_multi_innings ? null : fmt === 'ODI' ? 275 : 175,
    batting_team_id: ourTeamId || null,
    bowling_team_id: opponentTeamId || null,
    venue_id: venueId || null,
    prior_team1_runs: capabilities.is_multi_innings ? 290 : 0,
    prior_team2_runs: capabilities.is_multi_innings ? 265 : 0,
    prior_match_overs: capabilities.is_multi_innings ? 170 : 0,
  };

  const handleExplainPrediction = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await explainPredictionDecision({
        simulation: sampleSim,
        question: `Explain contributing model drivers for ${fmt} (${gender})`,
      });
      setPredExp(res.data);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to generate prediction attribution.');
    } finally {
      setLoading(false);
    }
  };

  const handleExplainMatchDecision = async (decisionType: 'toss_venue_choice' | 'bowling_selection') => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await explainMatchDecision({
        decision_type: decisionType,
        simulation: sampleSim,
        bowler_id: decisionType === 'bowling_selection' ? (gender === 'female' ? 'be150fc8' : '14f96089') : undefined,
        include_alternatives: true,
      });
      setDecisionExp(res.data);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to explain tactical decision.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <section id="strategy-decision-intel-section" className="cric-card p-5 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-sky-400/10 pb-3">
        <div>
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <BrainCircuit className="h-4 w-4 text-sky-400" />
            Decision Intelligence &amp; Attribution Evidence (Module 6 Integration)
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Inspect closed-form feature attributions, alternative decision proxies, and missing telemetry guards. Heuristics and associations are never presented as proven causal laws.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={!capabilities.predictive_model_supported || loading}
            onClick={() => void handleExplainPrediction()}
            className="rounded-xl bg-electric-500 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-electric-400 disabled:opacity-40"
          >
            Explain Model Drivers
          </button>
          <button
            type="button"
            disabled={!capabilities.predictive_model_supported || loading}
            onClick={() => void handleExplainMatchDecision('toss_venue_choice')}
            className="rounded-xl border border-sky-400/30 bg-sky-500/15 px-3 py-1.5 text-[11px] font-medium text-sky-100 hover:bg-sky-500/25 disabled:opacity-40"
          >
            Explain Toss/Venue Decision
          </button>
        </div>
      </div>

      {!capabilities.predictive_model_supported && (
        <div className="rounded-lg border border-amber-400/30 bg-amber-950/20 px-3 py-2 text-xs text-amber-200">
          Model attribution and match-decision explanations are disabled for {capabilities.gender} {capabilities.canonical_format} ({capabilities.predictive_block_reason}).
        </div>
      )}

      {errorMsg && (
        <div className="rounded-lg border border-rose-400/30 bg-rose-500/15 px-3 py-2 text-xs text-rose-200">
          {errorMsg}
        </div>
      )}

      {predExp && (
        <div className="cric-panel p-4 space-y-3 border border-sky-400/15">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-2 text-xs">
                <span className="rounded-full border border-sky-400/30 bg-sky-500/15 px-2 py-0.5 text-[10px] font-semibold text-sky-200 uppercase">
                  Exact Additive Attribution · proves_causation: false
                </span>
                <span className="font-semibold text-white">{predExp.summary}</span>
              </div>
            </div>
            <button
              type="button"
              onClick={() =>
                onPinDecision({
                  key: `pred:${fmt}:${gender}`,
                  topic: 'prediction',
                  title: `${fmt} Model Drivers`,
                  summary: predExp.summary,
                  top_drivers: predExp.bullet_points.slice(0, 3),
                  proves_causation: predExp.proves_causation,
                })
              }
              className="inline-flex items-center gap-1 rounded-lg border border-sky-400/30 bg-sky-500/15 px-2.5 py-1 text-[11px] text-sky-200 hover:bg-sky-500/25"
            >
              {pinnedDecisions.some((d) => d.key === `pred:${fmt}:${gender}`) ? (
                <>
                  <BookmarkCheck className="h-3.5 w-3.5 text-emerald-300" /> Pinned
                </>
              ) : (
                <>
                  <BookmarkPlus className="h-3.5 w-3.5" /> Pin Attribution to Plan
                </>
              )}
            </button>
          </div>

          <ul className="space-y-1 text-xs text-slate-300 list-disc pl-4">
            {predExp.bullet_points.slice(0, 5).map((b, idx) => (
              <li key={idx}>{b}</li>
            ))}
          </ul>
        </div>
      )}

      {decisionExp && (
        <div className="cric-panel p-4 space-y-2.5 border border-sky-400/15">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="rounded-full border border-amber-400/35 bg-amber-500/15 px-2 py-0.5 text-[10px] font-semibold text-amber-200 uppercase">
                {decisionExp.is_heuristic_proxy ? 'Heuristic Proxy' : 'Statistical Evidence'} · Confidence{' '}
                {decisionExp.confidence?.score ?? '—'}
              </span>
              <span className="font-semibold text-white">{decisionExp.decision_type}</span>
            </div>
            <button
              type="button"
              onClick={() =>
                onPinDecision({
                  key: `dec:${decisionExp.decision_type}:${fmt}`,
                  topic: decisionExp.decision_type,
                  title: `${decisionExp.decision_type} (${fmt})`,
                  summary: decisionExp.summary,
                  top_drivers: decisionExp.bullet_points.slice(0, 3),
                  proves_causation: decisionExp.proves_causation,
                })
              }
              className="rounded-lg border border-sky-400/30 bg-sky-500/15 px-2.5 py-1 text-[11px] text-sky-200"
            >
              Pin Decision Note
            </button>
          </div>
          <p className="text-xs text-slate-200">{decisionExp.summary}</p>
          <ul className="space-y-1 text-[11px] text-slate-400 list-disc pl-4">
            {decisionExp.bullet_points.slice(0, 4).map((b, idx) => (
              <li key={idx}>{b}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
