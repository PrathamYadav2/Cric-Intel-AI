import { AlertCircle, CheckCircle2, Info, ShieldAlert, TrendingDown, TrendingUp } from 'lucide-react';
import type { PersonalAssessmentResponse } from '../../api/coachingApi';
import { CoachSectionFrame, EpistemicBadge } from './CoachShared';

function formatRoleLabel(role: string): string {
  return role.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

export function PlayerAssessmentPanel({
  assessment,
}: {
  assessment: PersonalAssessmentResponse;
}) {
  const { role_classification: roleCls, measured_performance: mp, statistical_inference: si } = assessment;
  const bat = mp.batting;
  const bowl = mp.bowling;
  const field = mp.fielding;
  const selfRole = assessment.linked_profile?.self_reported_role;

  return (
    <CoachSectionFrame
      id="coach-assessment-section"
      title="Personal Player Assessment"
      subtitle="Clearly separates directly observed match telemetry from heuristic role classification and format/gender peer Z-score inference."
      badge={
        <div className="flex flex-wrap items-center gap-1.5">
          <EpistemicBadge kind="measured" />
          <EpistemicBadge kind="inference" />
        </div>
      }
    >
      {/* Role & Confidence Strip */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
        <div className="cric-panel p-4 space-y-2 border-electric-400/20">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] uppercase tracking-wider text-slate-400">Detected Cricket Role</span>
            <EpistemicBadge kind="inference" label={roleCls.is_heuristic ? 'Heuristic Rule' : 'Telemetry'} />
          </div>
          <div className="flex items-baseline justify-between gap-2">
            <div className="text-lg font-bold text-white">{formatRoleLabel(roleCls.role)}</div>
            <span className="text-xs font-semibold tabular-nums-mono text-sky-300">
              {roleCls.confidence_score.toFixed(1)} / 100 ({roleCls.confidence_label})
            </span>
          </div>
          {roleCls.warning && (
            <div className="rounded-lg border border-amber-400/30 bg-amber-950/30 px-2.5 py-1.5 text-[11px] text-amber-200 flex items-start gap-1.5">
              <AlertCircle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
              <span>{roleCls.warning}</span>
            </div>
          )}
          {selfRole && (
            <div className="text-[11px] text-amber-200/90 border-t border-sky-400/10 pt-1.5 flex items-center justify-between">
              <span>Manual self-reported role:</span>
              <strong className="font-semibold">{formatRoleLabel(selfRole)}</strong>
            </div>
          )}
          <div className="text-[10px] text-slate-400 space-y-0.5 pt-1">
            {roleCls.rules_triggered.slice(0, 3).map((r) => (
              <div key={r} className="truncate font-mono" title={r}>
                • {r}
              </div>
            ))}
          </div>
        </div>

        {/* Measured Batting Summary */}
        <div className="cric-panel p-4 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] uppercase tracking-wider text-slate-400">Observed Batting</span>
            <EpistemicBadge kind="measured" label={bat.data_status} />
          </div>
          <div className="grid grid-cols-3 gap-2 tabular-nums-mono">
            <div>
              <div className="text-[10px] text-slate-400">Runs / Innings</div>
              <div className="text-sm font-semibold text-white">
                {bat.runs} <span className="text-xs text-slate-400">({bat.innings})</span>
              </div>
            </div>
            <div>
              <div className="text-[10px] text-slate-400">Avg / SR</div>
              <div className="text-sm font-semibold text-white">
                {bat.average ?? '—'} / {bat.strike_rate ?? '—'}
              </div>
            </div>
            <div>
              <div className="text-[10px] text-slate-400">Dot% / Bnd%</div>
              <div className="text-sm font-semibold text-white">
                {bat.dot_pct ?? '—'}% / {bat.boundary_pct ?? '—'}%
              </div>
            </div>
          </div>
          <div className="text-[11px] text-slate-400 pt-1">
            Sample: <span className="text-slate-200 tabular-nums-mono">{bat.balls_faced} balls faced</span>
            {bat.early_entry_dismissal_pct != null && (
              <> • Early-entry dismissal rate: {bat.early_entry_dismissal_pct}%</>
            )}
          </div>
        </div>

        {/* Measured Bowling & Fielding Summary */}
        <div className="cric-panel p-4 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] uppercase tracking-wider text-slate-400">Observed Bowling &amp; Fielding</span>
            <EpistemicBadge kind="measured" label={bowl.data_status} />
          </div>
          <div className="grid grid-cols-3 gap-2 tabular-nums-mono">
            <div>
              <div className="text-[10px] text-slate-400">Overs ({assessment.balls_per_over ?? 6}b)</div>
              <div className="text-sm font-semibold text-white">{bowl.overs ?? '0.0'}</div>
            </div>
            <div>
              <div className="text-[10px] text-slate-400">Wkts / Econ</div>
              <div className="text-sm font-semibold text-white">
                {bowl.wickets} / {bowl.economy ?? '—'}
              </div>
            </div>
            <div>
              <div className="text-[10px] text-slate-400">Wides / NB</div>
              <div className="text-sm font-semibold text-white">
                {bowl.wides} / {bowl.noballs}
              </div>
            </div>
          </div>
          <div className="text-[11px] text-slate-300 pt-1 border-t border-sky-400/10">
            {field.alias_status === 'unique_resolved' ? (
              <span className="tabular-nums-mono">
                Fielding ({field.unique_aliases[0]}): {field.catches ?? 0} catches, {field.stumpings ?? 0} stumpings,{' '}
                {field.run_outs ?? 0} run-outs
              </span>
            ) : (
              <span className="text-amber-200/90">
                Fielding ({field.alias_status.replace(/_/g, ' ')}): counts withheld to prevent misattribution.
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Format/Gender Cohort Z-Scores */}
      <div className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="text-xs font-semibold text-slate-200">
            Format &amp; Gender Cohort Benchmarks ({si.z_score_cohort.canonical_format || si.z_score_cohort.format_group} •{' '}
            {si.z_score_cohort.gender ?? 'all'})
          </div>
          <EpistemicBadge kind="inference" label="Cohort Z-Scores" />
        </div>

        {si.cohort_comparisons.length === 0 ? (
          <div className="rounded-xl border border-sky-400/10 bg-navy-950/60 px-4 py-3 text-xs text-slate-400">
            Cohort Z-score comparisons were skipped or below minimum sample thresholds for this selection.
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-2.5">
            {si.cohort_comparisons.map((cmp) => (
              <div key={cmp.metric_key} className="cric-panel p-3 space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-medium text-slate-200">{cmp.label}</span>
                  <span
                    className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                      cmp.performance_band === 'strength'
                        ? 'bg-emerald-500/15 text-emerald-300'
                        : cmp.performance_band === 'improvement_area'
                          ? 'bg-amber-500/15 text-amber-300'
                          : 'bg-slate-700/60 text-slate-300'
                    }`}
                  >
                    {cmp.performance_band.replace('_', ' ')}
                  </span>
                </div>
                <div className="flex items-baseline justify-between tabular-nums-mono">
                  <span className="text-sm font-bold text-white">
                    {cmp.player_value ?? '—'} <span className="text-[10px] font-normal text-slate-400">{cmp.unit}</span>
                  </span>
                  <span className="text-xs text-sky-300">
                    Z {cmp.z_score != null ? (cmp.z_score >= 0 ? `+${cmp.z_score}` : cmp.z_score) : '—'}
                  </span>
                </div>
                <div className="text-[10px] text-slate-400 tabular-nums-mono">
                  Cohort mean: {cmp.cohort_mean ?? '—'} ({cmp.cohort_peer_count} peers) • n={cmp.sample_size} {cmp.sample_unit}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Strengths, Weaknesses & Matchup Vulnerabilities */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="cric-panel p-4 space-y-2.5">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-emerald-300 flex items-center gap-1.5">
              <TrendingUp className="h-4 w-4" />
              Evidence-Backed Strengths ({assessment.strengths.length})
            </h3>
            <EpistemicBadge kind="measured" />
          </div>
          {assessment.strengths.length === 0 ? (
            <p className="text-xs text-slate-400">No statistically standout strengths cleared sample thresholds in this cohort.</p>
          ) : (
            <div className="space-y-2">
              {assessment.strengths.map((item) => (
                <div key={item.insight_id} className="rounded-xl border border-emerald-400/20 bg-emerald-950/15 p-3 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-white">{item.title}</span>
                    <span className="text-[10px] tabular-nums-mono text-emerald-300">
                      Conf {item.confidence_score.toFixed(0)}% • {item.sample_size} {item.sample_unit}
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-300 leading-relaxed">{item.summary}</p>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="cric-panel p-4 space-y-2.5">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-amber-300 flex items-center gap-1.5">
              <TrendingDown className="h-4 w-4" />
              Priority Weaknesses &amp; Vulnerabilities ({assessment.weaknesses.length})
            </h3>
            <EpistemicBadge kind="inference" />
          </div>
          {assessment.weaknesses.length === 0 ? (
            <p className="text-xs text-slate-400">No critical statistical deficits detected; curated maintenance guidance remains available below.</p>
          ) : (
            <div className="space-y-2">
              {assessment.weaknesses.map((item) => (
                <div key={item.insight_id} className="rounded-xl border border-amber-400/20 bg-amber-950/15 p-3 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-white">{item.title}</span>
                    <span className="text-[10px] tabular-nums-mono text-amber-200">
                      Conf {item.confidence_score.toFixed(0)}% • {item.sample_size} {item.sample_unit}
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-300 leading-relaxed">{item.summary}</p>
                </div>
              ))}
            </div>
          )}

          {assessment.matchup_vulnerabilities.length > 0 && (
            <div className="pt-2 border-t border-sky-400/10 space-y-1.5">
              <div className="text-[11px] font-semibold text-sky-300">Observed Duel Vulnerabilities (Module 4 Bridge)</div>
              {assessment.matchup_vulnerabilities.slice(0, 3).map((mv) => (
                <div key={`${mv.duel_role}-${mv.opponent_player_id}`} className="text-[11px] text-slate-300 flex items-start gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-sky-400 shrink-0 mt-0.5" />
                  <span>
                    {mv.summary} <span className="text-slate-400">(Conf {mv.confidence_score.toFixed(0)}%)</span>
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Explicit Unsupported Telemetry & Epistemic Boundary Disclosures */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 pt-1">
        <div className="rounded-xl border border-sky-400/15 bg-navy-950/75 p-3.5 space-y-1.5">
          <div className="text-[11px] font-semibold text-slate-200 flex items-center gap-1.5">
            <ShieldAlert className="h-3.5 w-3.5 text-amber-300" />
            Unsupported Telemetry (Never Fabricated)
          </div>
          <div className="text-[11px] text-slate-400 space-y-1">
            <p className="text-slate-300">{field.disclosure}</p>
            <div className="flex flex-wrap gap-1.5 pt-1">
              {assessment.unsupported_telemetry.map((u) => (
                <span
                  key={u.metric_key}
                  title={u.reason}
                  className="rounded-md border border-slate-700/80 bg-navy-900 px-2 py-0.5 text-[10px] text-slate-400"
                >
                  {u.label}
                </span>
              ))}
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-sky-400/15 bg-navy-950/75 p-3.5 space-y-1.5">
          <div className="text-[11px] font-semibold text-slate-200 flex items-center gap-1.5">
            <Info className="h-3.5 w-3.5 text-sky-300" />
            Epistemic Guardrail &amp; Manual Context Prompts
          </div>
          <p className="text-[11px] text-slate-300 leading-relaxed">{assessment.disclaimer.statement}</p>
          <ul className="text-[11px] text-slate-400 space-y-0.5">
            {assessment.manual_inputs_needed.slice(0, 3).map((m) => (
              <li key={m.input_key}>• {m.label}</li>
            ))}
          </ul>
        </div>
      </div>
    </CoachSectionFrame>
  );
}
