import React, { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, XCircle } from 'lucide-react';
import { fetchSyntheticCheck } from '../api/client';
import type { SyntheticCheckResponse, SyntheticScenarioId } from '../api/types';
import { TruthLabChart } from '../components/charts/TruthLabChart';
import { PageHeader } from '../components/layout/PageHeader';
import { MethodologyBlock } from '../components/stat/MethodologyBlock';
import { ApiErrorBanner, LoadingSkeleton } from '../components/stat/StateFeedback';

export const TruthLabPage: React.FC = () => {
  const [data, setData] = useState<SyntheticCheckResponse | null>(null);
  const [selectedScenario, setSelectedScenario] = useState<SyntheticScenarioId>('heavy_mix_shift');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchSyntheticCheck({ signal: controller.signal })
      .then((res) => {
        setData(res);
        if (res.scenarios.length > 0 && !res.scenarios.some((s) => s.scenario === selectedScenario)) {
          setSelectedScenario(res.scenarios[0]!.scenario);
        }
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to load synthetic Truth Lab.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [reloadKey]);

  const activeScenario =
    data?.scenarios.find((s) => s.scenario === selectedScenario) ?? data?.scenarios[0] ?? null;

  return (
    <div>
      {/* Prominent Non-Dismissible Synthetic Top Banner */}
      <div
        data-testid="truth-lab-top-banner"
        className="mb-5 rounded-md border-2 border-amber-400 bg-amber-100 px-4 py-3 text-amber-950"
      >
        <div className="flex items-start gap-2.5">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-800" />
          <div>
            <div className="font-mono text-xs font-bold uppercase tracking-wider">
              SYNTHETIC DATA — CONTROLLED TRUTH LAB ({data?.db_path ?? 'data/synthetic.db'})
            </div>
            <p className="mt-0.5 text-xs text-amber-900">
              Real ticket prices do not come with a hidden &quot;answer key&quot;, so we test our math on 6 simulated datasets (kept strictly separate from real data) where the true inflation rate is known.
            </p>
          </div>
        </div>
      </div>

      <PageHeader
        title="Synthetic Truth Lab"
        subtitle="Tests how accurately GEKS-Jevons, TPD, and Naive Mean recover the known true price trend under 6 tough scenarios."
        dataOrigin="synthetic"
        weightProvenance={data?.methodology.weight_provenance ?? 'illustrative'}
      />

      {loading ? <LoadingSkeleton label="Loading synthetic Truth Lab scenarios..." /> : null}

      {!loading && error ? (
        <ApiErrorBanner
          message={error}
          endpoint="/synthetic/check"
          onRetry={() => setReloadKey((k) => k + 1)}
        />
      ) : null}

      {!loading && !error && data && activeScenario ? (
        <div className="space-y-6">
          {/* Scenario Selector */}
          <div className="flex flex-wrap gap-2">
            {data.scenarios.map((sc) => (
              <button
                key={sc.scenario}
                type="button"
                onClick={() => setSelectedScenario(sc.scenario)}
                className={`rounded border px-3 py-2 font-mono text-xs font-semibold transition-colors ${
                  sc.scenario === activeScenario.scenario
                    ? 'border-[#0B3D91] bg-[#0B3D91] text-white'
                    : 'border-border bg-surface text-ink-secondary hover:bg-slate-50'
                }`}
              >
                {sc.scenario}
              </button>
            ))}
          </div>

          {/* Truth Recovery Chart */}
          <section className="stat-card p-5">
            <div className="mb-3">
              <h2 className="text-base font-bold text-ink-primary">{activeScenario.title}</h2>
              <p className="text-xs text-ink-secondary">{activeScenario.description}</p>
            </div>
            <TruthLabChart series={activeScenario.series} />
          </section>

          {/* Error Metrics Table */}
          <section className="stat-card p-5">
            <h3 className="mb-1 text-sm font-bold text-ink-primary">
              Accuracy Scoreboard ({activeScenario.scenario})
            </h3>
            <p className="mb-3 text-xs text-ink-secondary">
              Lower error is better. PASS means the method stayed close enough to recover the known true price line.
            </p>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border bg-slate-50 text-ink-secondary">
                    <th className="px-3 py-2 font-semibold">Estimator</th>
                    <th className="px-3 py-2 font-semibold">MAE</th>
                    <th className="px-3 py-2 font-semibold">RMSE</th>
                    <th className="px-3 py-2 font-semibold">Max Abs Error</th>
                    <th className="px-3 py-2 font-semibold">Chain Drift Error</th>
                    <th className="px-3 py-2 font-semibold">Recovered Truth</th>
                  </tr>
                </thead>
                <tbody>
                  {activeScenario.metrics.map((m) => (
                    <tr key={m.estimator} className="border-b border-border/70">
                      <td className="px-3 py-2.5 font-semibold text-ink-primary">{m.label}</td>
                      <td className="px-3 py-2.5 font-mono tabular-nums">{m.mae.toFixed(3)}</td>
                      <td className="px-3 py-2.5 font-mono tabular-nums">{m.rmse.toFixed(3)}</td>
                      <td className="px-3 py-2.5 font-mono tabular-nums">
                        {m.max_abs_error.toFixed(3)}
                      </td>
                      <td className="px-3 py-2.5 font-mono tabular-nums">
                        {m.drift_error >= 0 ? '+' : ''}
                        {m.drift_error.toFixed(3)}
                      </td>
                      <td className="px-3 py-2.5">
                        {m.recovered_truth ? (
                          <span className="inline-flex items-center gap-1 rounded border border-[#6EE7B7] bg-[#D1FAE5] px-2 py-0.5 font-mono text-[11px] font-bold text-[#065F46]">
                            <CheckCircle2 className="h-3.5 w-3.5" /> PASS
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 rounded border border-[#FCA5A5] bg-[#FEE2E2] px-2 py-0.5 font-mono text-[11px] font-bold text-[#991B1B]">
                            <XCircle className="h-3.5 w-3.5" /> FAIL
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <MethodologyBlock methodology={data.methodology} />
        </div>
      ) : null}
    </div>
  );
};
