import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowDownRight, ArrowRight, ArrowUpRight, CircleHelp, ExternalLink } from 'lucide-react';
import { fetchIndexSeries } from '../api/client';
import type { IndexPoint, IndexSeriesResponse, SeriesType, Stratum } from '../api/types';
import { HeadlineChart } from '../components/charts/HeadlineChart';
import { PageHeader } from '../components/layout/PageHeader';
import { GradeBadge } from '../components/stat/GradeBadge';
import { MethodologyBlock } from '../components/stat/MethodologyBlock';
import { ApiErrorBanner, EmptyState, LoadingSkeleton } from '../components/stat/StateFeedback';
import { StatusPill } from '../components/stat/StatusPill';

const ROUTE_GROUPS: Array<{ value: Stratum | 'all'; label: string }> = [
  { value: 'all', label: 'All routes · India total' },
  { value: 'metro_trunk', label: 'Major metro routes · DEL–BOM' },
  { value: 'metro_tier2', label: 'Metro to Tier-2 cities' },
  { value: 'thin_regional', label: 'Smaller regional routes' },
];

const InfoTip: React.FC<{ title: string; children: React.ReactNode }> = ({ title, children }) => (
  <details className="relative inline-flex">
    <summary aria-label={`What does ${title} mean?`} className="flex h-7 w-7 cursor-pointer list-none items-center justify-center rounded-full text-ink-muted hover:bg-canvas hover:text-ink-primary [&::-webkit-details-marker]:hidden">
      <CircleHelp className="h-4 w-4" aria-hidden="true" />
    </summary>
    <div className="absolute right-0 top-8 z-20 w-64 rounded-xl border border-border bg-surface p-3 text-left text-xs leading-relaxed text-ink-secondary shadow-xl">
      <p className="font-semibold text-ink-primary">{title}</p>
      <div className="mt-1">{children}</div>
    </div>
  </details>
);

function Sparkline({ points }: { points: IndexPoint[] }) {
  const values = points.slice(-10).map((point) => point.value).filter((value): value is number => value !== null);
  if (values.length < 2) return <div className="h-12 w-36 rounded-lg bg-blue-50 dark:bg-slate-700" aria-label="Not enough weeks for a sparkline" />;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const coords = values.map((value, index) => `${(index / (values.length - 1)) * 144},${38 - ((value - min) / range) * 32}`).join(' ');
  return (
    <svg viewBox="0 0 144 44" className="h-12 w-36 overflow-visible" role="img" aria-label="Recent index trend">
      <polyline points={coords} fill="none" stroke="var(--accent)" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="144" cy={38 - (((values[values.length - 1] ?? min) - min) / range) * 32} r="3.5" fill="var(--accent)" />
    </svg>
  );
}

export const HomePage: React.FC = () => {
  const [seriesType, setSeriesType] = useState<SeriesType>('A');
  const [stratum, setStratum] = useState<Stratum | 'all'>('all');
  const [routeSearch, setRouteSearch] = useState('All routes · India total');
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
      .then(setData)
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to load the airfare index.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [seriesType, stratum, reloadKey]);

  const validPoints = useMemo(() => (data?.series ?? []).filter((point) => point.value !== null), [data]);
  const latestPoint = validPoints[validPoints.length - 1] ?? null;
  const previousPoint = validPoints[validPoints.length - 2] ?? null;
  const activePoint = selectedPoint ?? latestPoint;
  const pctChange = latestPoint && previousPoint && latestPoint.value !== null && previousPoint.value !== null
    ? ((latestPoint.value - previousPoint.value) / previousPoint.value) * 100
    : null;
  const headline = latestPoint && pctChange !== null
    ? `Flight prices are ${pctChange < 0 ? 'down' : 'up'} ${Math.abs(pctChange).toFixed(2)}% compared to last week, based on ${latestPoint.matched_obs.toLocaleString()} matching tickets (confidence: ${latestPoint.coverage_grade}).`
    : 'Flight prices are measured by comparing the same ticket types across weeks.';

  return (
    <div>
      <PageHeader
        title="Headline Index"
        subtitle="A weekly measure of domestic airfare changes, built by comparing the same kinds of tickets over time."
        dataOrigin={data?.data_origin}
        weightProvenance={data?.methodology.weight_provenance}
        actions={
          <div className="flex flex-wrap items-end gap-3">
            <label className="flex flex-col gap-1 text-xs font-medium text-ink-secondary">
              Route group
              <input
                list="airis-route-groups"
                value={routeSearch}
                onChange={(event) => {
                  setRouteSearch(event.target.value);
                  const match = ROUTE_GROUPS.find((option) => option.label === event.target.value);
                  if (match) setStratum(match.value);
                }}
                aria-label="Search route group"
                className="w-60 rounded-lg border border-border bg-surface px-3 py-2 text-sm text-ink-primary"
              />
              <datalist id="airis-route-groups">
                {ROUTE_GROUPS.map((option) => <option key={option.value} value={option.label} />)}
              </datalist>
            </label>
            <div className="inline-flex rounded-lg border border-border bg-canvas p-1" role="group" aria-label="Index time view">
              <button type="button" onClick={() => setSeriesType('A')} aria-pressed={seriesType === 'A'} className={`rounded-md px-3 py-2 text-xs font-semibold transition-colors ${seriesType === 'A' ? 'bg-[#155f9d] text-white shadow-sm' : 'text-ink-secondary hover:bg-surface'}`}>
                21-day advance
              </button>
              <button type="button" onClick={() => setSeriesType('B')} aria-pressed={seriesType === 'B'} className={`rounded-md px-3 py-2 text-xs font-semibold transition-colors ${seriesType === 'B' ? 'bg-[#155f9d] text-white shadow-sm' : 'text-ink-secondary hover:bg-surface'}`}>
                By departure week
              </button>
            </div>
          </div>
        }
      />

      {loading && <LoadingSkeleton label="Loading the latest airfare index..." />}
      {!loading && error && <ApiErrorBanner title="The index could not be loaded" message={error} endpoint={`/index?series_type=${seriesType}&stratum=${stratum}`} onRetry={() => setReloadKey((key) => key + 1)} />}
      {!loading && !error && data && validPoints.length < 2 && <EmptyState
        title="Not enough weeks to show a trend yet"
        description={seriesType === 'A'
          ? `We have ${validPoints.length} collection week for the 21-day advance view. A second week is needed to measure change. You can switch to departure week to review the available travel dates.`
          : `We have ${validPoints.length} valid departure week so far. At least two periods are needed to measure price movement.`}
        actionLabel={seriesType === 'A' ? 'View by departure week' : undefined}
        onAction={seriesType === 'A' ? () => setSeriesType('B') : undefined}
      />}

      {!loading && !error && data && latestPoint && latestPoint.value !== null && (
        <div className="space-y-5">
          <p className="rounded-xl border border-sky-200 bg-gradient-to-r from-white via-sky-50 to-blue-50 px-4 py-3 text-sm font-medium leading-relaxed text-[#155f9d] shadow-sm dark:border-slate-600 dark:bg-slate-800 dark:text-blue-100">
            {headline}
          </p>

          <div className="grid gap-4 xl:grid-cols-[minmax(0,1.55fr)_minmax(310px,0.9fr)]">
            <section className="stat-card overflow-hidden p-5 md:p-6">
              <div className="flex flex-wrap items-start justify-between gap-5">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <h2 className="text-sm font-semibold text-ink-secondary">Airfare Price Index</h2>
                    <InfoTip title="Airfare Price Index">
                      It compares matching routes, airlines, and ticket types from week to week. For example, a value of 108 means prices are about 8% above the base period.
                    </InfoTip>
                  </div>
                  <p className="mt-1 text-xs text-ink-muted">Main measure · GEKS-Jevons method · {latestPoint.period_id}</p>
                  <div className="mt-3 flex flex-wrap items-end gap-x-3 gap-y-2">
                    <span className="font-sans text-[56px] font-semibold leading-none tracking-[-0.055em] text-[#155f9d] tabular-nums dark:text-blue-200 md:text-[68px]">
                      {latestPoint.value.toFixed(2)}
                    </span>
                    {pctChange !== null && <span className={`mb-1 inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-sm font-semibold tabular-nums ${pctChange >= 0 ? 'bg-amber-50 text-amber-800 dark:bg-amber-950 dark:text-amber-200' : 'bg-emerald-50 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200'}`}>
                      {pctChange >= 0 ? <ArrowUpRight className="h-4 w-4" /> : <ArrowDownRight className="h-4 w-4" />}
                      {pctChange >= 0 ? '+' : ''}{pctChange.toFixed(2)}%
                    </span>}
                  </div>
                  <p className="mt-1 text-xs text-ink-muted">Base period {data.base_period} = 100.00</p>
                </div>
                <div className="flex min-w-[145px] flex-col items-start gap-2 sm:items-end">
                  <Sparkline points={validPoints} />
                  <div className="flex flex-wrap items-center gap-2 sm:justify-end">
                    <GradeBadge grade={latestPoint.coverage_grade} size="md" showLabel />
                    <StatusPill status={latestPoint.status} />
                  </div>
                  {latestPoint.status === 'provisional' && <p className="max-w-[220px] text-right text-[11px] leading-relaxed text-amber-800 dark:text-amber-200">Provisional: may be updated as more data arrives.</p>}
                </div>
              </div>

              <div className="mt-5 grid gap-3 border-t border-border pt-4 sm:grid-cols-3">
                <div>
                  <p className="text-xs text-ink-muted">Matching tickets</p>
                  <p className="mt-1 text-lg font-semibold tabular-nums">{latestPoint.matched_obs.toLocaleString()}</p>
                </div>
                <div>
                  <p className="text-xs text-ink-muted">Why this grade</p>
                  <p className="mt-1 text-xs leading-relaxed text-ink-secondary">{latestPoint.grade_reason}</p>
                  <div className="mt-2 flex items-center gap-1" aria-label={`Data confidence scale A to D. Current grade ${latestPoint.coverage_grade}`}>
                    {(['A', 'B', 'C', 'D'] as const).map((grade) => (
                      <span key={grade} className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${grade === latestPoint.coverage_grade ? 'bg-[#155f9d] text-white dark:bg-blue-300 dark:text-slate-950' : 'bg-canvas text-ink-muted'}`}>{grade}</span>
                    ))}
                    <span className="ml-1 text-[10px] text-ink-muted">Data confidence</span>
                  </div>
                </div>
                <div>
                  <p className="text-xs text-ink-muted">Updated</p>
                  <p className="mt-1 text-sm font-medium">{new Date(latestPoint.updated_at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}</p>
                </div>
              </div>
              <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-border pt-3 text-xs">
                {latestPoint.index_id && <Link to={`/lineage/${encodeURIComponent(latestPoint.index_id)}`} className="inline-flex items-center gap-1 font-semibold text-[#1378bd] hover:underline dark:text-blue-300">View ticket evidence <ArrowRight className="h-3.5 w-3.5" /></Link>}
                <Link to="/movement" className="inline-flex items-center gap-1 font-semibold text-ink-secondary hover:text-ink-primary hover:underline">Why did prices move? <ArrowRight className="h-3.5 w-3.5" /></Link>
                <Link to={`/quality?index_id=${encodeURIComponent(latestPoint.index_id ?? '')}`} className="inline-flex items-center gap-1 font-semibold text-ink-secondary hover:text-ink-primary hover:underline">Review data quality <ArrowRight className="h-3.5 w-3.5" /></Link>
              </div>
            </section>

            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-1">
              <section className="stat-card p-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold">Second opinion</h2>
                    <p className="mt-1 text-xs leading-relaxed text-ink-secondary">A different method that should give a similar answer.</p>
                  </div>
                  <InfoTip title="Second opinion">
                    This independent calculation checks the main index. For example, a small gap between the two methods suggests the result is stable.
                  </InfoTip>
                </div>
                <div className="mt-3 flex flex-wrap items-baseline gap-2">
                  <span className="text-3xl font-semibold tracking-tight text-[#0b806f] tabular-nums dark:text-emerald-300">{latestPoint.tpd_value !== null ? latestPoint.tpd_value.toFixed(2) : 'Not available'}</span>
                  <GradeBadge grade={latestPoint.coverage_grade} size="sm" />
                </div>
                <p className="mt-1 text-xs text-ink-muted">TPD method · difference from main: {latestPoint.tpd_value !== null ? `${(latestPoint.value - latestPoint.tpd_value).toFixed(2)} index points` : 'Not available'}</p>
              </section>

              <section className="stat-card p-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold">Simple average (misleading)</h2>
                    <p className="mt-1 text-xs leading-relaxed text-ink-secondary">It jumps when cheaper seats sell out, so we do not use it.</p>
                  </div>
                  <InfoTip title="Simple average">
                    This averages all fares without matching ticket types across weeks. If cheap seats sell out, the average rises even when prices for the same ticket do not.
                  </InfoTip>
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <span className="text-3xl font-semibold tracking-tight text-ink-muted tabular-nums">{latestPoint.naive_value !== null ? latestPoint.naive_value.toFixed(2) : 'Not available'}</span>
                  <GradeBadge grade={latestPoint.coverage_grade} size="sm" />
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                  <span className="rounded-full border border-red-200 bg-red-50 px-2 py-1 font-semibold text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200">Not fit for use</span>
                  <span className="text-ink-muted">Fake inflation gap: {latestPoint.naive_value !== null ? `${(latestPoint.naive_value - latestPoint.value >= 0 ? '+' : '')}${(latestPoint.naive_value - latestPoint.value).toFixed(2)} points` : 'Not available'}</span>
                </div>
              </section>
            </div>
          </div>

          <section className="stat-card p-5 md:p-6">
            <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-1">
                  <h2 className="text-base font-bold">Weekly airfare price trend</h2>
                  <InfoTip title="How to read this chart">
                    The blue line is the published index; the teal line is an independent check. The dashed line is a simple average and is not fit for use. For example, a widening shaded gap means the mix of tickets changed.
                  </InfoTip>
                </div>
                <p className="mt-1 max-w-3xl text-sm text-ink-secondary">Compare the main measure with its second opinion and a simple average. The shaded gap shows why averaging unlike tickets can mislead.</p>
              </div>
              <div className="flex flex-wrap gap-2 text-xs">
                <span className="inline-flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-amber-900 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200"><span className="h-3 w-3 rounded-sm bg-amber-300/70 dark:bg-amber-700/70" /> Fake inflation band</span>
                <span className="inline-flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1.5 text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200"><span className="h-3 w-3 rounded-sm bg-degraded-hatch" /> Excluded bad run</span>
                <span className="inline-flex items-center gap-2 rounded-lg border border-border bg-canvas px-2.5 py-1.5 text-ink-secondary"><span className="h-3 w-3 rounded-sm bg-missing-hatch" /> No data collected</span>
              </div>
            </div>
            <HeadlineChart points={data.series} selectedPeriodId={activePoint?.period_id ?? null} onSelectPeriod={setSelectedPoint} />
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-ink-muted">
              <span>Click any plotted week to inspect its tickets.</span>
              <span>Blank weeks are not estimated or joined.</span>
            </div>

            {activePoint && activePoint.value !== null && <div data-testid="chart-quick-action-bar" className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-blue-200 bg-blue-50/70 px-4 py-3 text-sm dark:border-slate-600 dark:bg-slate-800">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
                <span className="font-semibold text-[#155f9d] dark:text-blue-200">Selected week: {activePoint.period_id}</span>
                <span className="font-medium tabular-nums">Index {activePoint.value.toFixed(2)}</span>
                <GradeBadge grade={activePoint.coverage_grade} size="sm" />
                <StatusPill status={activePoint.status} />
                <span className="text-xs text-ink-secondary">{activePoint.matched_obs.toLocaleString()} matching tickets · {activePoint.contributing_cells} flight groups</span>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {activePoint.index_id && <Link to={`/lineage/${encodeURIComponent(activePoint.index_id)}`} className="inline-flex items-center gap-1 rounded-lg bg-[#155f9d] px-3 py-2 text-xs font-semibold text-white hover:bg-[#104d83]">Inspect tickets <ExternalLink className="h-3.5 w-3.5" /></Link>}
                <Link to={`/movement?period=${encodeURIComponent(activePoint.period_id)}`} className="inline-flex items-center gap-1 rounded-lg border border-border bg-surface px-3 py-2 text-xs font-semibold text-ink-primary hover:bg-canvas">Explain this week <ArrowRight className="h-3.5 w-3.5" /></Link>
              </div>
            </div>}
          </section>

          <MethodologyBlock methodology={data.methodology} />
        </div>
      )}
    </div>
  );
};
