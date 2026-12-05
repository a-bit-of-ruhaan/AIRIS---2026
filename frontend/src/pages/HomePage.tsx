import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, ExternalLink } from 'lucide-react';
import { fetchIndexSeries } from '../api/client';
import type { IndexPoint, IndexSeriesResponse, SeriesType, Stratum } from '../api/types';
import { HeadlineChart } from '../components/charts/HeadlineChart';
import { PageHeader } from '../components/layout/PageHeader';
import { GradeBadge } from '../components/stat/GradeBadge';
import { MethodologyBlock } from '../components/stat/MethodologyBlock';
import { ApiErrorBanner, EmptyState, LoadingSkeleton } from '../components/stat/StateFeedback';
import { StatusPill } from '../components/stat/StatusPill';

export const HomePage: React.FC = () => {
  const [seriesType, setSeriesType] = useState<SeriesType>('A');
  const [stratum, setStratum] = useState<Stratum | 'all'>('all');
  const [data, setData] = useState<IndexSeriesResponse | null>(null);
  const [selectedPoint, setSelectedPoint] = useState<IndexPoint | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    setSelectedPoint(null);

    fetchIndexSeries({ seriesType, stratum }, { signal: controller.signal })
      .then((res) => {
        setData(res);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to load headline index series.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [seriesType, stratum, reloadKey]);

  const validPoints: IndexPoint[] = (data?.series ?? []).filter((p) => p.value !== null);
  const latestPoint = validPoints[validPoints.length - 1] ?? null;
  const previousPoint = validPoints[validPoints.length - 2] ?? null;
  const activePoint = selectedPoint ?? latestPoint;

  const pctChange =
    latestPoint && previousPoint && latestPoint.value !== null && previousPoint.value !== null
      ? ((latestPoint.value - previousPoint.value) / previousPoint.value) * 100
      : null;

  return (
    <div>
      <PageHeader
        title="Airfare Price Index (India)"
        subtitle="Tracks how domestic flight prices actually change over time by comparing identical tickets—rather than misleading simple averages."
        dataOrigin={data?.data_origin}
        weightProvenance={data?.methodology.weight_provenance}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-1.5 text-xs font-medium text-ink-secondary">
              <span>Route Group:</span>
              <select
                value={stratum}
                onChange={(e) => setStratum(e.target.value as Stratum | 'all')}
                className="rounded border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink-primary"
              >
                <option value="all">All Routes (India Total)</option>
                <option value="metro_trunk">Major Metro Routes (e.g. DEL-BOM)</option>
                <option value="metro_tier2">Metro to Tier-2 Cities</option>
                <option value="thin_regional">Smaller Regional Routes</option>
              </select>
            </label>

            <div className="inline-flex rounded border border-border bg-surface p-0.5">
              <button
                type="button"
                onClick={() => setSeriesType('A')}
                className={`rounded px-3 py-1.5 text-xs font-semibold transition-colors ${
                  seriesType === 'A'
                    ? 'bg-[#0B3D91] text-white'
                    : 'text-ink-secondary hover:bg-slate-50'
                }`}
              >
                21-Day Advance (Main)
              </button>
              <button
                type="button"
                onClick={() => setSeriesType('B')}
                className={`rounded px-3 py-1.5 text-xs font-semibold transition-colors ${
                  seriesType === 'B'
                    ? 'bg-[#0B3D91] text-white'
                    : 'text-ink-secondary hover:bg-slate-50'
                }`}
              >
                By Departure Week
              </button>
            </div>
          </div>
        }
      />

      {loading ? <LoadingSkeleton label="Loading airfare index..." /> : null}

      {!loading && error ? (
        <ApiErrorBanner
          message={error}
          endpoint={`/index?series_type=${seriesType}&stratum=${stratum}`}
          onRetry={() => setReloadKey((k) => k + 1)}
        />
      ) : null}

      {!loading && !error && data && validPoints.length < 2 ? (
        <EmptyState
          title="Not enough weeks yet to show a price trend"
          description={
            seriesType === 'A'
              ? `Only ${validPoints.length} collection week has been fetched for the 21-day advance view. Switch to "By Departure Week" to inspect future travel dates already collected, or collect again in a second week.`
              : `Only ${validPoints.length} valid departure week has been collected so far—at least 2 periods are needed to measure price movement.`
          }
          actionLabel={seriesType === 'A' ? 'Switch to By Departure Week' : undefined}
          onAction={seriesType === 'A' ? () => setSeriesType('B') : undefined}
        />
      ) : null}

      {!loading && !error && data && latestPoint && latestPoint.value !== null ? (
        <div className="space-y-6">
          {/* Hero KPI Strip */}
          <div className="grid gap-4 lg:grid-cols-3">
            <div className="stat-card p-5 lg:col-span-2">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <div className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                    Main Price Index (GEKS-Jevons) · {latestPoint.period_id} (Start {data.base_period} = 100.00)
                  </div>
                  <p className="mt-0.5 text-xs text-ink-secondary">
                    Compares identical route and ticket types across weeks so sold-out cheap seats do not create fake inflation.
                  </p>
                  <div className="mt-2 flex flex-wrap items-baseline gap-3">
                    <span className="font-mono text-4xl font-bold tracking-tight text-[#0B3D91] tabular-nums">
                      {latestPoint.value.toFixed(2)}
                    </span>
                    {pctChange !== null ? (
                      <span
                        className={`font-mono text-sm font-semibold tabular-nums ${
                          pctChange >= 0 ? 'text-amber-800' : 'text-emerald-800'
                        }`}
                      >
                        {pctChange >= 0 ? '+' : ''}
                        {pctChange.toFixed(2)}% vs {previousPoint?.period_id}
                      </span>
                    ) : null}
                  </div>
                </div>
                <StatusPill status={latestPoint.status} />
              </div>

              <div className="mt-4">
                <GradeBadge
                  grade={latestPoint.coverage_grade}
                  reason={latestPoint.grade_reason}
                  showLabel
                />
              </div>

              <div className="mt-4 flex flex-wrap items-center gap-4 border-t border-border pt-3 text-xs">
                {latestPoint.index_id ? (
                  <Link
                    to={`/lineage/${encodeURIComponent(latestPoint.index_id)}`}
                    className="inline-flex items-center gap-1 font-semibold text-[#0B3D91] hover:underline"
                  >
                    See Source Tickets <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                ) : null}
                <Link
                  to="/movement"
                  className="inline-flex items-center gap-1 font-semibold text-ink-secondary hover:text-ink-primary hover:underline"
                >
                  See Why Prices Moved <ArrowRight className="h-3.5 w-3.5" />
                </Link>
                <Link
                  to={`/quality?index_id=${encodeURIComponent(latestPoint.index_id ?? '')}`}
                  className="inline-flex items-center gap-1 font-semibold text-ink-secondary hover:text-ink-primary hover:underline"
                >
                  Check Data Quality Score <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            </div>

            <div className="space-y-4">
              <div className="stat-card p-4">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                    Backup Check (TPD Model)
                  </span>
                  <GradeBadge grade={latestPoint.coverage_grade} size="sm" />
                </div>
                <div className="mt-1.5 font-mono text-2xl font-bold text-[#0D9488] tabular-nums">
                  {latestPoint.tpd_value !== null ? latestPoint.tpd_value.toFixed(2) : 'N/A'}
                </div>
                <p className="mt-1 text-xs text-ink-secondary">
                  Difference vs Main:{' '}
                  <span className="font-mono font-semibold tabular-nums">
                    {latestPoint.tpd_value !== null
                      ? `${(latestPoint.value - latestPoint.tpd_value).toFixed(2)} pts`
                      : 'N/A'}
                  </span>
                  {' · '}Independent regression cross-check.
                </p>
              </div>

              <div className="stat-card p-4">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                    Simple Average (Naive Mean)
                  </span>
                  <span className="rounded border border-slate-300 bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase text-slate-700">
                    Not fit for use
                  </span>
                </div>
                <div className="mt-1.5 font-mono text-2xl font-bold text-[#64748B] tabular-nums">
                  {latestPoint.naive_value !== null ? latestPoint.naive_value.toFixed(2) : 'N/A'}
                </div>
                <p className="mt-1 text-xs text-ink-secondary">
                  Fake mix-shift gap:{' '}
                  <span className="font-mono font-semibold text-amber-800 tabular-nums">
                    {latestPoint.naive_value !== null
                      ? `${latestPoint.naive_value - latestPoint.value >= 0 ? '+' : ''}${(latestPoint.naive_value - latestPoint.value).toFixed(2)} pts`
                      : 'N/A'}
                  </span>
                  {' · '}Spikes falsely when cheap seats sell out.
                </p>
              </div>
            </div>
          </div>

          {/* Main ECharts Headline Chart */}
          <section className="stat-card p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-base font-bold text-ink-primary">
                  True Price Trend vs. Simple Average
                </h2>
                <p className="text-xs text-ink-secondary">
                  The shaded orange area shows misleading inflation in a simple average. Blank spaces mark missing or excluded weeks (we never guess missing data). Click any dot to inspect its tickets.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono">
                <span className="bg-degraded-hatch rounded border border-[#FCA5A5] px-2 py-0.5 text-[#991B1B]">
                  Red Band = Bad Run Excluded
                </span>
              </div>
            </div>

            <HeadlineChart
              points={data.series}
              selectedPeriodId={activePoint?.period_id ?? null}
              onSelectPeriod={(pt) => setSelectedPoint(pt)}
            />

            {/* Quick Action Bar for Clicked / Active Period Node */}
            {activePoint && activePoint.value !== null ? (
              <div
                data-testid="chart-quick-action-bar"
                className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded border border-[#0B3D91]/20 bg-[#0B3D91]/5 px-4 py-3 text-xs"
              >
                <div className="flex flex-wrap items-center gap-3">
                  <span className="font-mono font-bold text-[#0B3D91]">
                    Selected Week: {activePoint.period_id}
                  </span>
                  <span className="font-mono tabular-nums text-ink-primary">
                    Index {activePoint.value.toFixed(2)}
                  </span>
                  <GradeBadge grade={activePoint.coverage_grade} size="sm" />
                  <StatusPill status={activePoint.status} />
                  <span className="font-mono text-ink-secondary">
                    {activePoint.matched_obs} tickets · {activePoint.contributing_cells} flight groups
                  </span>
                </div>

                <div className="flex flex-wrap items-center gap-3">
                  {activePoint.index_id ? (
                    <Link
                      to={`/lineage/${encodeURIComponent(activePoint.index_id)}`}
                      className="inline-flex items-center gap-1 rounded bg-[#0B3D91] px-3 py-1.5 font-semibold text-white hover:bg-[#092f73]"
                    >
                      Inspect Source Tickets <ExternalLink className="h-3 w-3" />
                    </Link>
                  ) : null}
                  <Link
                    to={`/movement?period=${encodeURIComponent(activePoint.period_id)}`}
                    className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-3 py-1.5 font-semibold text-ink-primary hover:bg-slate-50"
                  >
                    Why Did This Week Move? <ArrowRight className="h-3 w-3" />
                  </Link>
                </div>
              </div>
            ) : null}
          </section>

          <MethodologyBlock methodology={data.methodology} />
        </div>
      ) : null}
    </div>
  );
};
