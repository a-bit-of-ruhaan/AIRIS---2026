import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { AlertTriangle } from 'lucide-react';
import { fetchQuality } from '../api/client';
import type { QualityComponent, QualityResponse } from '../api/types';
import { PageHeader } from '../components/layout/PageHeader';
import { GradeBadge } from '../components/stat/GradeBadge';
import { MethodologyBlock } from '../components/stat/MethodologyBlock';
import { ApiErrorBanner, LoadingSkeleton } from '../components/stat/StateFeedback';
import { StatusPill } from '../components/stat/StatusPill';

const COMPONENT_PLAIN_HELP: Record<QualityComponent['key'], string> = {
  matched_obs: 'Number of tickets that could be compared with the previous week.',
  contributing_cells: 'Number of distinct route + airline + fare-type groups included.',
  thin_cell_share: 'Share of flight groups with fewer than 3 ticket quotes.',
  surrogate_share: 'Share of flights matched by time/stops instead of an exact fare code.',
  spliced_share: 'Share of flight groups that could not be matched directly to last week.',
};

function computeBarFillPercent(comp: QualityComponent): number {
  if (comp.direction === 'gte') {
    const cap = comp.thresholds.A * 1.2;
    return Math.min(100, Math.max(4, (comp.measured_value / cap) * 100));
  }
  const cap = comp.thresholds.C * 1.25;
  return Math.min(100, Math.max(4, (comp.measured_value / cap) * 100));
}

export const QualityPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const indexId = searchParams.get('index_id') || 'idx_A_geks_2026W48';

  const [data, setData] = useState<QualityResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchQuality(indexId, { signal: controller.signal })
      .then((res) => setData(res))
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to load quality assessment.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [indexId, reloadKey]);

  return (
    <div>
      <PageHeader
        title="Data Quality"
        subtitle="Shows how much usable data supports each published number. The grade is set by the weakest part of the data."
        dataOrigin={data?.methodology.data_origin}
        weightProvenance={data?.methodology.weight_provenance}
      />

      {loading ? <LoadingSkeleton label="Loading 5-component quality diagnostics..." /> : null}

      {!loading && error ? (
        <ApiErrorBanner
          message={error}
          endpoint={`/index/${indexId}/quality`}
          onRetry={() => setReloadKey((k) => k + 1)}
        />
      ) : null}

      {!loading && !error && data ? (
        <div className="space-y-6">
          {/* Overall Grade Banner */}
          <section className="stat-card p-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                  Published value · {data.period_id} ({data.index_id})
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-4">
                  <span className="font-mono text-3xl font-bold text-[#155f9d] tabular-nums">
                    {data.value.toFixed(2)}
                  </span>
                  <GradeBadge grade={data.overall_grade} size="lg" showLabel />
                  <StatusPill status={data.status} />
                </div>
                <p className="mt-3 text-sm font-medium text-ink-primary">{data.grade_reason}</p>
              </div>

              <div className="grid grid-cols-2 gap-4 rounded border border-border bg-canvas px-4 py-3 text-xs">
                <div>
                  <div className="text-ink-muted">95% estimated range</div>
                  <div className="mt-0.5 font-mono font-semibold tabular-nums">
                    {data.ci_lower !== null && data.ci_upper !== null
                      ? `[${data.ci_lower.toFixed(2)}, ${data.ci_upper.toFixed(2)}]`
                      : 'N/A — insufficient sample'}
                  </div>
                </div>
                <div>
                  <div className="text-ink-muted">Price spread within groups</div>
                  <div className="mt-0.5 font-mono font-semibold tabular-nums">
                    {data.dispersion.toFixed(4)}
                  </div>
                </div>
                <div className="col-span-2">
                  <div className="text-ink-muted">Data Sources Used</div>
                  <div className="mt-0.5 font-mono text-ink-primary">
                    {data.contributing_sources.join(', ') || 'None'}
                  </div>
                </div>
              </div>
            </div>
          </section>

          {/* 5-Component Breakdown Grid */}
          <section>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-bold text-ink-primary">
                Five checks behind the grade
              </h2>
              <span className="font-mono text-xs text-ink-secondary">
                The lowest-scoring check sets the grade
              </span>
            </div>

            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {data.components.map((comp) => {
                const fillPct = computeBarFillPercent(comp);
                const thresholdText =
                  comp.direction === 'gte'
                    ? `A >= ${comp.thresholds.A} | B >= ${comp.thresholds.B} | C >= ${comp.thresholds.C}`
                    : `A <= ${(comp.thresholds.A * 100).toFixed(0)}% | B <= ${(comp.thresholds.B * 100).toFixed(0)}% | C <= ${(comp.thresholds.C * 100).toFixed(0)}%`;

                return (
                  <div
                    key={comp.key}
                    data-testid={`quality-component-${comp.key}`}
                    className={`stat-card p-5 ${
                      comp.is_binding_worst
                        ? 'border-2 border-sky-400 ring-2 ring-sky-200'
                        : ''
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-bold text-ink-primary">{comp.key === 'matched_obs' ? 'Matching tickets' : comp.label}</h3>
                        <p className="mt-0.5 text-[11px] text-ink-secondary">
                          {COMPONENT_PLAIN_HELP[comp.key]}
                        </p>
                        <div className="mt-1.5 font-mono text-2xl font-bold text-ink-primary tabular-nums">
                          {comp.formatted_value}
                        </div>
                      </div>
                      <GradeBadge grade={comp.grade} size="sm" />
                    </div>

                    {/* Threshold progress bar */}
                    <div className="mt-3">
                      <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
                        <div
                          className={`h-full rounded-full ${
                            comp.grade === 'A'
                              ? 'bg-[#065F46]'
                              : comp.grade === 'B'
                                ? 'bg-[#1E40AF]'
                                : comp.grade === 'C'
                                  ? 'bg-[#92400E]'
                                  : 'bg-[#991B1B]'
                          }`}
                          style={{ width: `${fillPct}%` }}
                        />
                      </div>
                      <p className="mt-1.5 font-mono text-[11px] text-ink-muted">{thresholdText}</p>
                    </div>

                    {comp.is_binding_worst ? (
                      <div
                        data-testid="worst-component-badge"
                        className="mt-3 flex items-center gap-1.5 rounded border border-sky-300 bg-sky-50 px-2.5 py-1.5 text-[11px] font-semibold text-[#155f9d]"
                      >
                        <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                        Sets the grade: the weakest part of the data
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          </section>

          <MethodologyBlock methodology={data.methodology} />
        </div>
      ) : null}
    </div>
  );
};
