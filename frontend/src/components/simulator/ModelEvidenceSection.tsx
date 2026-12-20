import { useEffect, useState } from 'react';
import { BookOpen, CheckCircle2, Database, Lock, ShieldAlert } from 'lucide-react';
import { fetchModelDetail } from '../../api/simulationApi';
import type { ModelRunItem, WhatIfSimulationResponse } from '../../types/api';
import { SimulatorErrorAlert, SimulatorNoticeList } from './SimulatorShared';

function renderMetricEntries(metrics: Record<string, unknown> | undefined): Array<[string, string]> {
  if (!metrics) return [];
  const test = (metrics.test as Record<string, unknown> | undefined) ?? metrics;
  const preferredKeys = [
    'n_samples',
    'mae',
    'rmse',
    'r2',
    'interval_50_coverage',
    'brier_score',
    'log_loss',
    'roc_auc',
    'ece',
    'accuracy',
    'draw_auc',
  ];
  const rows: Array<[string, string]> = [];
  for (const key of preferredKeys) {
    const val = test[key];
    if (typeof val === 'number') {
      rows.push([key, Number.isInteger(val) ? String(val) : val.toFixed(4).replace(/0+$/, '').replace(/\.$/, '')]);
    }
  }
  return rows;
}

export function ModelEvidenceSection({
  models,
  activeCohortModels,
  lastSimulation,
  cohortSupported,
  cohortReason,
}: {
  models: ModelRunItem[];
  activeCohortModels: ModelRunItem[];
  lastSimulation: WhatIfSimulationResponse | null;
  cohortSupported: boolean;
  cohortReason?: string;
}) {
  const [selectedModelId, setSelectedModelId] = useState<string>('');
  const [detailModel, setDetailModel] = useState<ModelRunItem | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [detailError, setDetailError] = useState<unknown>(null);

  const primaryId = activeCohortModels[0]?.model_id || models[0]?.model_id || '';
  const targetModelId = selectedModelId || primaryId;

  useEffect(() => {
    if (!targetModelId) return;
    const ac = new AbortController();
    setLoadingDetail(true);
    setDetailError(null);
    fetchModelDetail(targetModelId, ac.signal)
      .then((res) => {
        if (!ac.signal.aborted) setDetailModel(res.data);
      })
      .catch((err) => {
        if (!ac.signal.aborted) setDetailError(err);
      })
      .finally(() => {
        if (!ac.signal.aborted) setLoadingDetail(false);
      });
    return () => ac.abort();
  }, [targetModelId]);

  const metricRows = renderMetricEntries(detailModel?.evaluation_metrics);

  return (
    <section aria-label="Model Evidence Panel" className="space-y-4">
      <div className="cric-card p-5 space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 border-b border-sky-400/10 pb-3.5">
          <div>
            <div className="flex items-center gap-2">
              <BookOpen className="h-4 w-4 text-sky-400" />
              <h2 className="text-base font-semibold text-white">Model Evidence &amp; Provenance Panel</h2>
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Out-of-time validation windows, feature fallbacks, model limitations, and registered cohort availability from <span className="font-mono text-slate-300">/api/v1/models</span>.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <label className="text-xs text-slate-400" htmlFor="evidence-model-select">
              Inspect Model:
            </label>
            <select
              id="evidence-model-select"
              value={targetModelId}
              onChange={(e) => setSelectedModelId(e.target.value)}
              className="cric-select"
            >
              {models.map((m) => (
                <option key={m.model_id} value={m.model_id}>
                  {m.model_id} ({m.status})
                </option>
              ))}
            </select>
          </div>
        </div>

        {!cohortSupported && cohortReason && (
          <div className="rounded-xl border border-rose-400/30 bg-rose-950/20 p-3.5 flex items-start gap-2.5 text-xs text-rose-200">
            <ShieldAlert className="h-4 w-4 text-rose-400 shrink-0 mt-0.5" />
            <span>{cohortReason}</span>
          </div>
        )}

        {detailError != null && <SimulatorErrorAlert error={detailError} />}

        {loadingDetail && !detailModel ? (
          <p className="text-xs text-slate-400">Loading registered model detail…</p>
        ) : detailModel ? (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div className="lg:col-span-7 cric-panel p-4 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold text-white">{detailModel.model_name}</h3>
                  <div className="flex flex-wrap items-center gap-2 mt-1 text-[11px] text-slate-400">
                    <span className="font-mono text-sky-300">{detailModel.model_id}</span>
                    <span>v{detailModel.model_version}</span>
                    <span>Cohort: {detailModel.format_group} / {detailModel.gender}</span>
                  </div>
                </div>
                <span
                  className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
                    detailModel.status === 'approved'
                      ? 'border-emerald-400/30 bg-emerald-500/10 text-emerald-300'
                      : 'border-rose-400/30 bg-rose-500/15 text-rose-200'
                  }`}
                >
                  {detailModel.status === 'approved' ? (
                    <CheckCircle2 className="h-3 w-3" />
                  ) : (
                    <Lock className="h-3 w-3" />
                  )}
                  {detailModel.status}
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
                <div className="rounded-lg border border-sky-400/10 bg-navy-900/70 p-2.5">
                  <div className="text-[10px] uppercase text-slate-400">Training Period</div>
                  <div className="text-slate-200 mt-0.5 font-mono text-[11px]">{detailModel.train_period || '—'}</div>
                </div>
                <div className="rounded-lg border border-sky-400/10 bg-navy-900/70 p-2.5">
                  <div className="text-[10px] uppercase text-slate-400">Validation Period</div>
                  <div className="text-slate-200 mt-0.5 font-mono text-[11px]">{detailModel.val_period || '—'}</div>
                </div>
                <div className="rounded-lg border border-sky-400/10 bg-navy-900/70 p-2.5">
                  <div className="text-[10px] uppercase text-slate-400">Held-Out Test</div>
                  <div className="text-slate-200 mt-0.5 font-mono text-[11px]">{detailModel.test_period || '—'}</div>
                </div>
              </div>

              {detailModel.supported_competitions && (
                <div className="text-xs text-slate-300">
                  <span className="text-slate-400">Supported Competitions: </span>
                  {detailModel.supported_competitions}
                </div>
              )}

              {detailModel.limitations && (
                <div className="rounded-lg border border-amber-400/20 bg-amber-950/15 p-3 text-xs text-amber-100/90 leading-relaxed">
                  <span className="font-semibold text-amber-200">Limitations: </span>
                  {detailModel.limitations}
                </div>
              )}
            </div>

            <div className="lg:col-span-5 cric-panel p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-sky-300">
                  Held-Out Test Metrics &amp; Provenance
                </h4>
                <Database className="h-3.5 w-3.5 text-sky-400" />
              </div>

              {metricRows.length > 0 ? (
                <div className="grid grid-cols-2 gap-2">
                  {metricRows.map(([k, v]) => (
                    <div key={k} className="rounded-lg border border-sky-400/10 bg-navy-900/70 px-3 py-2 flex items-center justify-between">
                      <span className="text-[11px] text-slate-400 uppercase">{k}</span>
                      <span className="text-xs font-semibold text-slate-100 tabular-nums-mono">{v}</span>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-400">
                  No evaluation metrics available for blocked cohort ({detailModel.status}).
                </p>
              )}

              {detailModel.dataset_provenance && (
                <div className="text-[11px] text-slate-400 border-t border-sky-400/10 pt-2.5 space-y-0.5 font-mono">
                  <div>dataset: {detailModel.dataset_provenance.dataset_version}</div>
                  <div>pipeline: {detailModel.dataset_provenance.pipeline_version}</div>
                </div>
              )}
            </div>
          </div>
        ) : null}

        {lastSimulation && (
          <SimulatorNoticeList
            fallbacks={lastSimulation.feature_fallbacks}
            warnings={[...lastSimulation.assumptions, ...lastSimulation.warnings]}
          />
        )}
      </div>

      {/* Registry Summary Matrix */}
      <div className="cric-card p-5 space-y-3">
        <h3 className="text-sm font-semibold text-white">
          Universal Model Registry ({models.length} Tracked Cohorts)
        </h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-sky-400/15 text-slate-400">
                <th className="py-2 pr-3 font-medium">Model ID</th>
                <th className="py-2 pr-3 font-medium">Cohort</th>
                <th className="py-2 pr-3 font-medium">Task</th>
                <th className="py-2 pr-3 font-medium">Formats</th>
                <th className="py-2 font-medium">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-sky-400/10">
              {models.map((m) => (
                <tr
                  key={m.model_id}
                  onClick={() => setSelectedModelId(m.model_id)}
                  className="hover:bg-navy-800/50 cursor-pointer transition"
                >
                  <td className="py-2 pr-3 font-mono text-sky-300">{m.model_id}</td>
                  <td className="py-2 pr-3 text-slate-200">{m.format_group} · {m.gender}</td>
                  <td className="py-2 pr-3 text-slate-300">{m.task_type}</td>
                  <td className="py-2 pr-3 text-slate-400">{(m.supported_formats ?? []).join(', ')}</td>
                  <td className="py-2">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                        m.status === 'approved'
                          ? 'bg-emerald-500/15 text-emerald-300'
                          : 'bg-rose-500/15 text-rose-200'
                      }`}
                    >
                      {m.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
