import React, { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2 } from 'lucide-react';
import { fetchSensitivity } from '../api/client';
import type { SensitivityResponse, SensitivityTab } from '../api/types';
import { SensitivityChart } from '../components/charts/SensitivityChart';
import { PageHeader } from '../components/layout/PageHeader';
import { MethodologyBlock } from '../components/stat/MethodologyBlock';
import { ApiErrorBanner, LoadingSkeleton } from '../components/stat/StateFeedback';

const TABS: Array<{ id: SensitivityTab; label: string; desc: string }> = [
  {
    id: 'price_concept',
    label: '1. Full Ticket Price vs. Base Fare Only',
    desc: 'Checks whether removing airport fees & GST taxes changes the price trend.',
  },
  {
    id: 'splice_method',
    label: '2. Linking Weeks (Mean vs. Movement vs. Window)',
    desc: 'Tests if different ways of chaining 13-week rolling windows give the same result.',
  },
  {
    id: 'geks_vs_tpd',
    label: '3. GEKS-Jevons vs. TPD Model',
    desc: 'Compares our two main price-index formulas side by side to spot any disagreement.',
  },
];

export const SensitivityPage: React.FC = () => {
  const [tab, setTab] = useState<SensitivityTab>('geks_vs_tpd');
  const [data, setData] = useState<SensitivityResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchSensitivity('A', { signal: controller.signal })
      .then((res) => setData(res))
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to load sensitivity diagnostics.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [reloadKey]);

  const activeTabInfo = TABS.find((t) => t.id === tab) ?? TABS[0]!;
  const flaggedFindings = (data?.divergence_findings ?? []).filter((f) => f.flagged);

  return (
    <div>
      <PageHeader
        title="Method & Assumption Checks"
        subtitle="Tests whether changing how we define fares, link weeks, or estimate prices changes the overall trend."
        dataOrigin={data?.methodology.data_origin ?? 'real'}
        weightProvenance={data?.methodology.weight_provenance ?? 'illustrative'}
      />

      {loading ? <LoadingSkeleton label="Loading sensitivity series..." /> : null}

      {!loading && error ? (
        <ApiErrorBanner
          message={error}
          endpoint="/sensitivity?series_type=A"
          onRetry={() => setReloadKey((k) => k + 1)}
        />
      ) : null}

      {!loading && !error && data ? (
        <div className="space-y-6">
          {/* Tabs */}
          <div className="flex flex-wrap gap-2">
            {TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`rounded border px-3.5 py-2 text-xs font-semibold transition-colors ${
                  tab === t.id
                    ? 'border-[#0B3D91] bg-[#0B3D91] text-white'
                    : 'border-border bg-surface text-ink-secondary hover:bg-slate-50'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {/* Overlay Chart */}
          <section className="stat-card p-5">
            <h2 className="text-base font-bold text-ink-primary">{activeTabInfo.label}</h2>
            <p className="mb-3 text-xs text-ink-secondary">{activeTabInfo.desc}</p>
            <SensitivityChart points={data.points} tab={tab} />
          </section>

          {/* Estimator Divergence Callout Panel */}
          <section className="stat-card p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-bold text-ink-primary">
                  Where the Two Main Models Disagreed (|GEKS - TPD|)
                </h2>
                <p className="text-xs text-ink-secondary">
                  Whenever our two formulas differ by more than 0.75 points, we flag it openly here instead of hiding it.
                </p>
              </div>
              <span className="rounded border border-amber-300 bg-amber-50 px-2.5 py-1 font-mono text-xs font-semibold text-amber-900">
                {flaggedFindings.length} Flagged Week(s)
              </span>
            </div>

            <div className="space-y-3">
              {data.divergence_findings.map((finding) => (
                <div
                  key={`${finding.level}-${finding.period_id}`}
                  className={`rounded border p-4 ${
                    finding.flagged
                      ? 'border-amber-300 bg-amber-50/70'
                      : 'border-emerald-200 bg-emerald-50/40'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      {finding.flagged ? (
                        <AlertTriangle className="h-4 w-4 text-amber-800" />
                      ) : (
                        <CheckCircle2 className="h-4 w-4 text-emerald-800" />
                      )}
                      <span className="font-mono text-sm font-bold text-ink-primary">
                        {finding.flagged ? 'STATISTICAL FINDING' : 'WITHIN TOLERANCE'} · {finding.period_id}
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-3 font-mono text-xs tabular-nums">
                      <span>GEKS: {finding.geks_value.toFixed(2)}</span>
                      <span>TPD: {finding.tpd_value.toFixed(2)}</span>
                      <span className="font-bold">
                        |Diff|: {finding.abs_diff.toFixed(2)} pts ({(finding.rel_diff * 100).toFixed(2)}%)
                      </span>
                    </div>
                  </div>
                  <p className="mt-1.5 text-xs text-ink-secondary">{finding.interpretation}</p>
                </div>
              ))}
            </div>
          </section>

          <MethodologyBlock methodology={data.methodology} />
        </div>
      ) : null}
    </div>
  );
};
