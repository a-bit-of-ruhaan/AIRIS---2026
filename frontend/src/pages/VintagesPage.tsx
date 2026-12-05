import React, { useEffect, useMemo, useState } from 'react';
import type { EChartsOption } from 'echarts';
import { fetchVintages } from '../api/client';
import type { VintagesResponse } from '../api/types';
import { EChartWrapper } from '../components/charts/EChartWrapper';
import { PageHeader } from '../components/layout/PageHeader';
import { MethodologyBlock } from '../components/stat/MethodologyBlock';
import { ApiErrorBanner, EmptyState, LoadingSkeleton } from '../components/stat/StateFeedback';
import { StatusPill } from '../components/stat/StatusPill';

export const VintagesPage: React.FC = () => {
  const [seriesId, setSeriesId] = useState('SER_A_H21_ALL_INCL');
  const [periodId, setPeriodId] = useState('2026-W47');
  const [data, setData] = useState<VintagesResponse | null>(null);
  const [sliderIndex, setSliderIndex] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchVintages(seriesId, periodId, { signal: controller.signal })
      .then((res) => {
        setData(res);
        setSliderIndex(Math.max(0, res.vintages.length - 1));
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to load vintage revision ledger.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [seriesId, periodId, reloadKey]);

  const vintages = data?.vintages ?? [];
  const activeVintage = vintages[sliderIndex] ?? vintages[vintages.length - 1] ?? null;
  const firstVintage = vintages[0] ?? null;

  const stepOption = useMemo<EChartsOption>(() => {
    const labels = vintages.map((v, idx) => `v${idx + 1} (${v.status})`);
    const vals = vintages.map((v) => v.published_value);
    return {
      animationDuration: 200,
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#FFFFFF',
        borderColor: '#CBD5E1',
        borderWidth: 1,
        textStyle: { color: '#0F172A', fontSize: 12 },
      },
      grid: { top: 24, left: 56, right: 24, bottom: 36 },
      xAxis: {
        type: 'category',
        data: labels,
        axisLabel: { color: '#64748B', fontFamily: 'IBM Plex Mono', fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        scale: true,
        axisLabel: { color: '#64748B', fontFamily: 'IBM Plex Mono', fontSize: 11 },
        splitLine: { lineStyle: { color: '#E2E8F0', type: 'dashed' } },
      },
      series: [
        {
          name: 'Published Vintage Value',
          type: 'line',
          step: 'end',
          data: vals,
          symbolSize: 8,
          lineStyle: { color: '#0B3D91', width: 2.5 },
          itemStyle: { color: '#0B3D91' },
        },
      ],
    };
  }, [vintages]);

  return (
    <div>
      <PageHeader
        title="Revision History (How Numbers Updated)"
        subtitle="See if and why a week's published index changed—from its first early release to its final locked number."
        dataOrigin={data?.methodology.data_origin ?? 'real'}
        weightProvenance={data?.methodology.weight_provenance ?? 'illustrative'}
        actions={
          data ? (
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={seriesId}
                onChange={(e) => setSeriesId(e.target.value)}
                className="rounded border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink-primary"
              >
                {data.available_series.map((s) => (
                  <option key={s.series_id} value={s.series_id}>
                    {s.label}
                  </option>
                ))}
              </select>
              <select
                value={data.period_id}
                onChange={(e) => setPeriodId(e.target.value)}
                className="rounded border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink-primary"
              >
                {data.available_periods.map((p) => (
                  <option key={p} value={p}>
                    Period {p}
                  </option>
                ))}
              </select>
            </div>
          ) : null
        }
      />

      {loading ? <LoadingSkeleton label="Loading revision vintages..." /> : null}

      {!loading && error ? (
        <ApiErrorBanner
          message={error}
          endpoint={`/vintages?series_id=${seriesId}&period_id=${periodId}`}
          onRetry={() => setReloadKey((k) => k + 1)}
        />
      ) : null}

      {!loading && !error && data && vintages.length === 0 ? (
        <EmptyState
          title="No vintages published for selected period"
          description="Select another period from the header dropdown."
        />
      ) : null}

      {!loading && !error && data && activeVintage && firstVintage ? (
        <div className="space-y-6">
          {/* Interactive Vintage Timeline Slider + Diff Readout */}
          <section className="stat-card p-5">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <h2 className="text-base font-bold text-ink-primary">
                  Release Timeline Slider · {data.period_id}
                </h2>
                <p className="text-xs text-ink-secondary">
                  Slide through each saved snapshot to compare the first estimate against later updates.
                </p>
              </div>
              <StatusPill status={activeVintage.status} />
            </div>

            {vintages.length > 1 ? (
              <div className="mt-4">
                <input
                  type="range"
                  min={0}
                  max={vintages.length - 1}
                  value={sliderIndex}
                  onChange={(e) => setSliderIndex(Number(e.target.value))}
                  aria-label="Vintage timeline slider"
                  className="w-full accent-[#0B3D91]"
                />
                <div className="mt-1 flex justify-between font-mono text-[11px] text-ink-muted">
                  {vintages.map((v, idx) => (
                    <span key={v.vintage_id}>
                      v{idx + 1} ({v.published_at.slice(0, 10)})
                    </span>
                  ))}
                </div>
              </div>
            ) : null}

            <div className="mt-4 grid gap-4 sm:grid-cols-4">
              <div className="rounded border border-border bg-canvas p-3">
                <div className="text-[11px] uppercase text-ink-muted">First Released</div>
                <div className="mt-1 font-mono text-xl font-bold tabular-nums">
                  {firstVintage.published_value.toFixed(2)}
                </div>
              </div>
              <div className="rounded border border-border bg-canvas p-3">
                <div className="text-[11px] uppercase text-ink-muted">Previous Release</div>
                <div className="mt-1 font-mono text-xl font-bold tabular-nums">
                  {activeVintage.previous_value !== null
                    ? activeVintage.previous_value.toFixed(2)
                    : '— (Initial)'}
                </div>
              </div>
              <div className="rounded border border-border bg-canvas p-3">
                <div className="text-[11px] uppercase text-ink-muted">Selected Release</div>
                <div className="mt-1 font-mono text-xl font-bold text-[#0B3D91] tabular-nums">
                  {activeVintage.published_value.toFixed(2)}
                </div>
              </div>
              <div className="rounded border border-border bg-canvas p-3">
                <div className="text-[11px] uppercase text-ink-muted">Update Change</div>
                <div className="mt-1 font-mono text-xl font-bold tabular-nums">
                  {activeVintage.delta !== null
                    ? `${activeVintage.delta >= 0 ? '+' : ''}${activeVintage.delta.toFixed(2)} pts`
                    : '0.00 pts'}
                </div>
              </div>
            </div>
            <p className="mt-3 text-xs text-ink-secondary">
              <strong>Why it changed:</strong> {activeVintage.reason}
            </p>
          </section>

          {/* Step Chart */}
          <section className="stat-card p-5">
            <h3 className="mb-1 text-sm font-bold text-ink-primary">
              Step-by-Step Value Updates ({data.period_id})
            </h3>
            <p className="mb-2 text-xs text-ink-secondary">
              Shows each time this week&apos;s number was updated or locked as final.
            </p>
            <EChartWrapper
              option={stepOption}
              height={260}
              ariaLabel="Vintage evolution step chart"
            />
          </section>

          {/* Audit Table */}
          <section className="stat-card p-5">
            <h3 className="mb-1 text-sm font-bold text-ink-primary">
              Full Update Log
            </h3>
            <p className="mb-3 text-xs text-ink-secondary">
              Every historical release is kept permanently—nothing is silently overwritten.
            </p>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border bg-slate-50 text-ink-secondary">
                    <th className="px-3 py-2 font-semibold">Vintage</th>
                    <th className="px-3 py-2 font-semibold">Timestamp</th>
                    <th className="px-3 py-2 font-semibold">Previous</th>
                    <th className="px-3 py-2 font-semibold">Published</th>
                    <th className="px-3 py-2 font-semibold">Delta</th>
                    <th className="px-3 py-2 font-semibold">Status</th>
                    <th className="px-3 py-2 font-semibold">Revision Reason</th>
                  </tr>
                </thead>
                <tbody>
                  {vintages.map((v, idx) => (
                    <tr
                      key={v.vintage_id}
                      onClick={() => setSliderIndex(idx)}
                      className={`cursor-pointer border-b border-border/70 ${
                        idx === sliderIndex ? 'bg-[#0B3D91]/5' : 'hover:bg-slate-50'
                      }`}
                    >
                      <td className="px-3 py-2.5 font-mono font-semibold">v{idx + 1}</td>
                      <td className="px-3 py-2.5 font-mono">{v.published_at}</td>
                      <td className="px-3 py-2.5 font-mono tabular-nums">
                        {v.previous_value !== null ? v.previous_value.toFixed(2) : '—'}
                      </td>
                      <td className="px-3 py-2.5 font-mono font-semibold tabular-nums">
                        {v.published_value.toFixed(2)}
                      </td>
                      <td className="px-3 py-2.5 font-mono tabular-nums">
                        {v.delta !== null
                          ? `${v.delta >= 0 ? '+' : ''}${v.delta.toFixed(2)}`
                          : '0.00'}
                      </td>
                      <td className="px-3 py-2.5">
                        <StatusPill status={v.status} />
                      </td>
                      <td className="px-3 py-2.5 text-ink-secondary">{v.reason}</td>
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
