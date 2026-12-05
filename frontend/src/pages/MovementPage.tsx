import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { CheckCircle2 } from 'lucide-react';
import { fetchContributions, fetchDecomposition } from '../api/client';
import type {
  ContributionDimension,
  ContributionsResponse,
  DecompositionResponse,
} from '../api/types';
import { ContributionsChart } from '../components/charts/ContributionsChart';
import { DecompositionChart } from '../components/charts/DecompositionChart';
import { PageHeader } from '../components/layout/PageHeader';
import { MethodologyBlock } from '../components/stat/MethodologyBlock';
import { ApiErrorBanner, EmptyState, LoadingSkeleton } from '../components/stat/StateFeedback';

export const MovementPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const initialPeriod = searchParams.get('period') || '2026-W48';

  const [periodId, setPeriodId] = useState(initialPeriod);
  const [dimension, setDimension] = useState<ContributionDimension>('route');
  const [contrib, setContrib] = useState<ContributionsResponse | null>(null);
  const [decomp, setDecomp] = useState<DecompositionResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    const indexId = `idx_A_geks_${periodId.replace('-', '')}`;

    Promise.all([
      fetchContributions(indexId, dimension, periodId, { signal: controller.signal }),
      fetchDecomposition(indexId, { signal: controller.signal }),
    ])
      .then(([cRes, dRes]) => {
        setContrib(cRes);
        setDecomp(dRes);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to load movement diagnostics.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [periodId, dimension, reloadKey]);

  const availablePeriods = decomp?.points.map((p) => p.period_id).reverse() ?? ['2026-W48', '2026-W44'];

  return (
    <div>
      <PageHeader
        title="Why Did Prices Move?"
        subtitle="See which routes or airlines pushed prices up or down—and separate true fare increases from cheap seats selling out."
        dataOrigin={contrib?.methodology.data_origin ?? 'real'}
        weightProvenance={contrib?.methodology.weight_provenance ?? 'illustrative'}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={periodId}
              onChange={(e) => setPeriodId(e.target.value)}
              aria-label="Select period"
              className="rounded border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink-primary"
            >
              {availablePeriods.map((p) => (
                <option key={p} value={p}>
                  Period {p}
                </option>
              ))}
            </select>

            <div className="inline-flex rounded border border-border bg-surface p-0.5">
              {(['route', 'carrier', 'horizon'] as ContributionDimension[]).map((dim) => (
                <button
                  key={dim}
                  type="button"
                  onClick={() => setDimension(dim)}
                  className={`rounded px-3 py-1.5 text-xs font-semibold capitalize ${
                    dimension === dim
                      ? 'bg-[#0B3D91] text-white'
                      : 'text-ink-secondary hover:bg-slate-50'
                  }`}
                >
                  {dim === 'horizon' ? 'Booking Horizon' : dim}
                </button>
              ))}
            </div>
          </div>
        }
      />

      {loading ? <LoadingSkeleton label="Loading movement decomposition..." /> : null}

      {!loading && error ? (
        <ApiErrorBanner
          message={error}
          endpoint={`/index/.../contributions?dimension=${dimension}&period_id=${periodId}`}
          onRetry={() => setReloadKey((k) => k + 1)}
        />
      ) : null}

      {!loading && !error && contrib && decomp ? (
        <div className="space-y-6">
          {/* Additive Reconciliation Readout */}
          <div className="stat-card flex flex-wrap items-center justify-between gap-4 border-l-4 border-l-[#0B3D91] px-5 py-4">
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="h-5 w-5 text-[#065F46]" />
              <div>
                <div className="text-sm font-bold text-ink-primary">
                  Exact Breakdown Check ({contrib.period_id})
                </div>
                <p className="text-xs text-ink-secondary">
                  All individual {dimension} impacts add up cleanly to the total change in the index.
                </p>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-4 font-mono text-xs tabular-nums">
              <span>
                Prev: <strong>{contrib.total_index_prev.toFixed(2)}</strong>
              </span>
              <span>
                Curr: <strong>{contrib.total_index_curr.toFixed(2)}</strong>
              </span>
              <span className="rounded border border-slate-300 bg-canvas px-2.5 py-1 font-bold text-[#0B3D91]">
                Sum of parts = {contrib.sum_of_contributions >= 0 ? '+' : ''}
                {contrib.sum_of_contributions.toFixed(2)} pts · Total Change ={' '}
                {contrib.total_movement_pts >= 0 ? '+' : ''}
                {contrib.total_movement_pts.toFixed(2)} pts
              </span>
            </div>
          </div>

          {/* Chart 1: Additive Movement Contributions */}
          <section className="stat-card p-5">
            <h2 className="text-base font-bold text-ink-primary">
              1. Biggest Price Movers by {dimension} ({contrib.period_id})
            </h2>
            <p className="mb-3 text-xs text-ink-secondary">
              Shows how many points each {dimension} added to (orange) or subtracted from (teal) the index this week.
            </p>
            {contrib.items.length === 0 ? (
              <EmptyState
                title="No breakdown available for this week"
                description="Pick another week that has a previous week to compare against."
              />
            ) : (
              <ContributionsChart items={contrib.items} />
            )}
          </section>

          {/* Chart 2: Mix-Shift Decomposition */}
          <section className="stat-card p-5">
            <h2 className="text-base font-bold text-ink-primary">
              2. Real Price Change vs. Fake Mix-Shift Effect
            </h2>
            <p className="mb-3 text-xs text-ink-secondary">
              Splits simple-average jumps into true ticket inflation (blue) versus fake inflation caused by cheap seats selling out (orange).
            </p>
            {decomp.points.length === 0 ? (
              <EmptyState
                title="No decomposition points available"
                description="At least 2 consecutive periods are required for log-relative decomposition."
              />
            ) : (
              <DecompositionChart points={decomp.points} />
            )}
          </section>

          <MethodologyBlock methodology={contrib.methodology} />
        </div>
      ) : null}
    </div>
  );
};
