import React, { useEffect, useState } from 'react';
import { Download } from 'lucide-react';
import {
  fetchIndexSeries,
  fetchSourcesStatus,
  getExportDownloadUrl,
  isMockModeEnabled,
} from '../api/client';
import type { IndexSeriesResponse, SourcesStatusResponse } from '../api/types';
import { PageHeader } from '../components/layout/PageHeader';
import { MethodologyBlock } from '../components/stat/MethodologyBlock';
import { ApiErrorBanner, LoadingSkeleton } from '../components/stat/StateFeedback';

export const MethodologyPage: React.FC = () => {
  const [indexData, setIndexData] = useState<IndexSeriesResponse | null>(null);
  const [sourcesData, setSourcesData] = useState<SourcesStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    Promise.all([
      fetchIndexSeries({ seriesType: 'A' }, { signal: controller.signal }),
      fetchSourcesStatus({ signal: controller.signal }),
    ])
      .then(([idx, src]) => {
        setIndexData(idx);
        setSourcesData(src);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to load methodology metadata.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [reloadKey]);

  const validPeriodsCount = (indexData?.series ?? []).filter((p) => p.value !== null).length;
  const mockMode = isMockModeEnabled();

  return (
    <div>
      <PageHeader
        title="How It Works, Honest Limits & Downloads"
        subtitle="Plain-English guide to the math formulas, known data limits, and direct CSV, JSON, and SDMX file downloads."
        dataOrigin={indexData?.data_origin ?? 'real'}
        weightProvenance={indexData?.methodology.weight_provenance ?? 'illustrative'}
      />

      {loading ? <LoadingSkeleton label="Loading methodology documentation..." /> : null}

      {!loading && error ? (
        <ApiErrorBanner
          message={error}
          endpoint="/index"
          onRetry={() => setReloadKey((k) => k + 1)}
        />
      ) : null}

      {!loading && !error && indexData && sourcesData ? (
        <div className="space-y-6">
          {/* Expanded Methodology Disclosure */}
          <MethodologyBlock
            methodology={indexData.methodology}
            defaultExpanded
            title="Full Methodology & Proxies Disclosure"
          />

          {/* Exact Mathematical Formulas */}
          <section className="stat-card p-5">
            <h2 className="mb-1 text-base font-bold text-ink-primary">
              How the Index Math Works
            </h2>
            <p className="mb-3 text-xs text-ink-secondary">
              Four building blocks turn raw ticket quotes into an honest price index free from mix-shift and outlier distortion.
            </p>
            <div className="grid gap-4 md:grid-cols-2">
              <div className="rounded border border-border bg-canvas p-4">
                <div className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                  Step 1 · Average Price Per Flight Group (Jevons)
                </div>
                <p className="mt-1 text-[11px] text-ink-secondary">
                  Takes the geometric mean of valid quotes inside each route + airline + fare group.
                </p>
                <pre className="mt-2 whitespace-pre-wrap font-mono text-xs text-ink-primary">
                  {indexData.methodology.level1_formula ??
                    'I_{c,t} = exp((1 / n_{c,t}) * sum_{i in c,t} ln(p_i))'}
                </pre>
              </div>
              <div className="rounded border border-border bg-canvas p-4">
                <div className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                  Step 2 · Rolling 13-Week Link (GEKS-Jevons)
                </div>
                <p className="mt-1 text-[11px] text-ink-secondary">
                  Links every week against surrounding weeks so temporary price dips do not cause permanent drift.
                </p>
                <pre className="mt-2 whitespace-pre-wrap font-mono text-xs text-ink-primary">
                  {indexData.methodology.level2_formula ??
                    'GEKS_t = prod_{k in W_t} (J_{k,t} / J_{k,t-1})^{1 / |W_t|}'}
                </pre>
              </div>
              <div className="rounded border border-border bg-canvas p-4">
                <div className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                  Backup Check · Time Product Dummy (TPD)
                </div>
                <p className="mt-1 text-[11px] text-ink-secondary">
                  Weighted regression separating each flight&apos;s base price level from the week-by-week market trend.
                </p>
                <pre className="mt-2 whitespace-pre-wrap font-mono text-xs text-ink-primary">
                  {indexData.methodology.tpd_formula ??
                    'ln(p_{c,t}) = alpha_c + delta_t + eps_{c,t} via weighted least squares'}
                </pre>
              </div>
              <div className="rounded border border-border bg-canvas p-4">
                <div className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                  Route Weighting &amp; Glitch Filter (MAD)
                </div>
                <p className="mt-1 text-[11px] text-ink-secondary">
                  Weights busier routes higher and drops extreme price glitches (&gt; 3.5× typical spread).
                </p>
                <pre className="mt-2 whitespace-pre-wrap font-mono text-xs text-ink-primary">
                  {`${indexData.methodology.aggregation_formula ?? 'I_t = sum_r w_r * I_{r,t}'}\n${indexData.methodology.outlier_rule ?? '|ln(p) - med| / (1.4826 * MAD) > 3.5'}`}
                </pre>
              </div>
            </div>
          </section>

          {/* Weights Table & Honest Limits */}
          <div className="grid gap-4 lg:grid-cols-2">
            <section className="stat-card p-5">
              <h2 className="mb-1 text-base font-bold text-ink-primary">
                Route Groups &amp; Weight Source
              </h2>
              <p className="mb-3 text-xs text-ink-secondary">
                Shows how routes across India are grouped and weighted in the national index.
              </p>
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border bg-slate-50 text-ink-secondary">
                    <th className="px-3 py-2 font-semibold">Stratum</th>
                    <th className="px-3 py-2 font-semibold">Selection Rule</th>
                    <th className="px-3 py-2 font-semibold">Provenance</th>
                  </tr>
                </thead>
                <tbody>
                  <tr className="border-b border-border/70">
                    <td className="px-3 py-2 font-mono font-semibold">metro_trunk</td>
                    <td className="px-3 py-2">PPS certainty + systematic draw</td>
                    <td className="px-3 py-2 font-mono">{indexData.methodology.weight_provenance}</td>
                  </tr>
                  <tr className="border-b border-border/70">
                    <td className="px-3 py-2 font-mono font-semibold">metro_tier2</td>
                    <td className="px-3 py-2">Stratified PPS (HT weight)</td>
                    <td className="px-3 py-2 font-mono">{indexData.methodology.weight_provenance}</td>
                  </tr>
                  <tr>
                    <td className="px-3 py-2 font-mono font-semibold">thin_regional</td>
                    <td className="px-3 py-2">Stratified PPS (HT weight)</td>
                    <td className="px-3 py-2 font-mono">{indexData.methodology.weight_provenance}</td>
                  </tr>
                </tbody>
              </table>
            </section>

            <section className="stat-card border-l-4 border-l-amber-500 p-5">
              <h2 className="mb-1 text-base font-bold text-ink-primary">Honest Limits Summary</h2>
              <p className="mb-3 text-xs text-ink-secondary">
                Upfront facts about current data coverage and placeholder route weights.
              </p>
              <dl className="space-y-2 text-xs">
                <div className="flex justify-between border-b border-border/60 pb-1.5">
                  <dt className="text-ink-secondary">Valid Real Collection Periods</dt>
                  <dd className="font-mono font-bold tabular-nums">{validPeriodsCount}</dd>
                </div>
                <div className="flex justify-between border-b border-border/60 pb-1.5">
                  <dt className="text-ink-secondary">Active Working vs Blocked Sources</dt>
                  <dd className="font-mono font-bold tabular-nums">
                    {sourcesData.summary.working_count} working / {sourcesData.summary.blocked_count} blocked
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-ink-secondary">Route Weight Provenance</dt>
                  <dd className="font-mono font-bold text-amber-800">
                    {indexData.methodology.weight_provenance === 'illustrative'
                      ? 'Illustrative (non-DGCA)'
                      : 'Official DGCA ASKM'}
                  </dd>
                </div>
              </dl>
            </section>
          </div>

          {/* Official Download Center */}
          <section className="stat-card p-5">
            <h2 className="mb-1 text-base font-bold text-ink-primary">Official Download Center</h2>
            <p className="mb-4 text-xs text-ink-secondary">
              Export machine-readable releases directly from the FastAPI publication endpoints.
              {mockMode ? ' (Start the FastAPI backend to download live generated exports.)' : ''}
            </p>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {[
                {
                  label: 'Export CSV',
                  desc: 'Flat statistical table (index_value)',
                  href: getExportDownloadUrl('csv'),
                  filename: 'airfare_index_export.csv',
                },
                {
                  label: 'Export JSON',
                  desc: 'Full JSON + methodology metadata',
                  href: getExportDownloadUrl('json'),
                  filename: 'airfare_index_export.json',
                },
                {
                  label: 'SDMX-CSV v2',
                  desc: 'IN_MOSPI:DF_AIRFARE_INDEX(1.0)',
                  href: getExportDownloadUrl('sdmx-csv'),
                  filename: 'airfare_index_sdmx_v2.csv',
                },
                {
                  label: 'SDMX-JSON 2.0',
                  desc: 'Structured SDMX dataSet payload',
                  href: getExportDownloadUrl('sdmx-json'),
                  filename: 'airfare_index_sdmx.json',
                },
              ].map((exp) => (
                <a
                  key={exp.label}
                  href={exp.href}
                  download={exp.filename}
                  className="flex flex-col justify-between rounded border border-border bg-canvas p-3.5 transition-colors hover:border-[#0B3D91] hover:bg-slate-50"
                >
                  <div>
                    <div className="flex items-center justify-between text-xs font-bold text-[#0B3D91]">
                      <span>{exp.label}</span>
                      <Download className="h-3.5 w-3.5" />
                    </div>
                    <p className="mt-1 text-[11px] text-ink-secondary">{exp.desc}</p>
                  </div>
                  <span className="mt-2 font-mono text-[10px] text-ink-muted">{exp.filename}</span>
                </a>
              ))}
            </div>
          </section>
        </div>
      ) : null}
    </div>
  );
};
