import React, { useEffect, useMemo, useState } from 'react';
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  useReactTable,
} from '@tanstack/react-table';
import { fetchCollectionLog, fetchSourcesStatus } from '../api/client';
import type {
  CollectionLogResponse,
  CollectionRunEntry,
  RequestPolitenessEntry,
  SourcesStatusResponse,
} from '../api/types';
import { PageHeader } from '../components/layout/PageHeader';
import { MethodologyBlock } from '../components/stat/MethodologyBlock';
import { ApiErrorBanner, LoadingSkeleton } from '../components/stat/StateFeedback';
import { StatusPill } from '../components/stat/StatusPill';

const runColHelper = createColumnHelper<CollectionRunEntry>();
const logColHelper = createColumnHelper<RequestPolitenessEntry>();

export const CollectionLogPage: React.FC = () => {
  const [logData, setLogData] = useState<CollectionLogResponse | null>(null);
  const [statusData, setStatusData] = useState<SourcesStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    Promise.all([
      fetchCollectionLog({ signal: controller.signal }),
      fetchSourcesStatus({ signal: controller.signal }),
    ])
      .then(([lRes, sRes]) => {
        setLogData(lRes);
        setStatusData(sRes);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to load collection logs.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [reloadKey]);

  const runColumns = useMemo(
    () => [
      runColHelper.accessor('run_id', {
        header: 'Run ID',
        cell: (info) => <span className="font-mono font-semibold">{info.getValue()}</span>,
      }),
      runColHelper.accessor('source', {
        header: 'Source',
        cell: (info) => <span className="font-mono">{info.getValue()}</span>,
      }),
      runColHelper.accessor('started_at', {
        header: 'Started At',
        cell: (info) => <span className="font-mono text-[11px]">{info.getValue()}</span>,
      }),
      runColHelper.accessor('queries_sent', {
        header: 'Sent',
        cell: (info) => <span className="font-mono tabular-nums">{info.getValue()}</span>,
      }),
      runColHelper.accessor('quotes_captured', {
        header: 'Captured',
        cell: (info) => <span className="font-mono font-semibold tabular-nums">{info.getValue()}</span>,
      }),
      runColHelper.display({
        id: 'expected_range',
        header: 'Expected Range',
        cell: (info) => (
          <span className="font-mono tabular-nums">
            [{info.row.original.expected_min}, {info.row.original.expected_max}]
          </span>
        ),
      }),
      runColHelper.accessor('canary_result', {
        header: 'Canary Verdict',
        cell: (info) => <span className="font-mono text-[11px]">{info.getValue()}</span>,
      }),
      runColHelper.accessor('status', {
        header: 'Status',
        cell: (info) => <StatusPill status={info.getValue()} />,
      }),
    ],
    []
  );

  const runsTable = useReactTable({
    data: logData?.runs ?? [],
    columns: runColumns,
    getCoreRowModel: getCoreRowModel(),
  });

  const politenessColumns = useMemo(
    () => [
      logColHelper.accessor('run_id', {
        header: 'Run ID',
        cell: (info) => <span className="font-mono text-[11px]">{info.getValue()}</span>,
      }),
      logColHelper.accessor('host', {
        header: 'Host',
        cell: (info) => <span className="font-mono">{info.getValue()}</span>,
      }),
      logColHelper.accessor('robots_allowed', {
        header: 'robots_allowed',
        cell: (info) => (
          <span
            className={`rounded border px-2 py-0.5 font-mono text-[11px] font-bold ${
              info.getValue()
                ? 'border-emerald-300 bg-emerald-50 text-emerald-900'
                : 'border-red-300 bg-red-50 text-red-900'
            }`}
          >
            {info.getValue() ? 'YES' : 'NO'}
          </span>
        ),
      }),
      logColHelper.accessor('request_succeeded', {
        header: 'request_succeeded',
        cell: (info) => (
          <span
            className={`rounded border px-2 py-0.5 font-mono text-[11px] font-bold ${
              info.getValue()
                ? 'border-emerald-300 bg-emerald-50 text-emerald-900'
                : 'border-red-300 bg-red-50 text-red-900'
            }`}
          >
            {info.getValue() ? 'YES' : 'NO'}
          </span>
        ),
      }),
      logColHelper.accessor('http_status', {
        header: 'HTTP',
        cell: (info) => (
          <span className="font-mono tabular-nums">{info.getValue() ?? '—'}</span>
        ),
      }),
      logColHelper.accessor('delay_sec', {
        header: 'Delay (s)',
        cell: (info) => <span className="font-mono tabular-nums">{info.getValue().toFixed(1)}s</span>,
      }),
      logColHelper.accessor('host_req_rate', {
        header: 'Req/s',
        cell: (info) => (
          <span className="font-mono tabular-nums">
            {info.getValue() !== null ? info.getValue()!.toFixed(2) : '—'}
          </span>
        ),
      }),
      logColHelper.accessor('robots_directives', {
        header: 'robots_directives',
        cell: (info) => (
          <span className="font-mono text-[11px] text-ink-secondary">
            {info.getValue() ?? '—'}
          </span>
        ),
      }),
    ],
    []
  );

  const politenessTable = useReactTable({
    data: logData?.request_logs ?? [],
    columns: politenessColumns,
    getCoreRowModel: getCoreRowModel(),
  });

  const entryLookup = useMemo(() => {
    const map = new Map<string, SourcesStatusResponse['entries'][number]>();
    for (const e of statusData?.entries ?? []) {
      map.set(`${e.source}::${e.status_date}`, e);
    }
    return map;
  }, [statusData]);

  return (
    <div>
      <PageHeader
        title="Data Collection & Politeness Log"
        subtitle="Shows which ticket sources worked, which blocked requests, which low-volume runs were thrown out, and proof that robots.txt rules were respected."
        dataOrigin={logData?.methodology.data_origin ?? 'real'}
        weightProvenance={logData?.methodology.weight_provenance ?? 'illustrative'}
      />

      {loading ? <LoadingSkeleton label="Loading collection & politeness audit..." /> : null}

      {!loading && error ? (
        <ApiErrorBanner
          message={error}
          endpoint="/collection/log"
          onRetry={() => setReloadKey((k) => k + 1)}
        />
      ) : null}

      {!loading && !error && logData && statusData ? (
        <div className="space-y-6">
          {/* Source Health Matrix */}
          <section className="stat-card p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-base font-bold text-ink-primary">
                  Daily Source Health Matrix (Honest Limits)
                </h2>
                <p className="text-xs text-ink-secondary">
                  Shows every day&apos;s status per flight source—working (green), partial/degraded (amber), or blocked (red).
                </p>
              </div>
              <div className="flex flex-wrap gap-2 font-mono text-xs">
                <span className="rounded border border-emerald-300 bg-emerald-50 px-2 py-0.5 text-emerald-900">
                  Working: {statusData.summary.working_count}
                </span>
                <span className="rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-amber-900">
                  Degraded: {statusData.summary.degraded_count}
                </span>
                <span className="rounded border border-red-300 bg-red-50 px-2 py-0.5 text-red-900">
                  Blocked: {statusData.summary.blocked_count}
                </span>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border bg-slate-50 text-ink-secondary">
                    <th className="px-3 py-2 font-semibold">Source</th>
                    {statusData.dates.map((d) => (
                      <th key={d} className="px-3 py-2 font-mono font-semibold">
                        {d}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {statusData.sources.map((src) => (
                    <tr key={src} className="border-b border-border/70">
                      <td className="px-3 py-2.5 font-mono font-semibold text-ink-primary">
                        {src}
                      </td>
                      {statusData.dates.map((d) => {
                        const cell = entryLookup.get(`${src}::${d}`);
                        return (
                          <td key={d} className="px-3 py-2.5" title={cell?.details ?? ''}>
                            {cell ? <StatusPill status={cell.status} /> : <span className="text-ink-muted">—</span>}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Canary Run Table */}
          <section className="stat-card p-5">
            <h2 className="mb-1 text-base font-bold text-ink-primary">
              Collection Runs &amp; Volume Safety Checks
            </h2>
            <p className="mb-3 text-xs text-ink-secondary">
              Every fetch must capture enough quotes to pass. Runs with too few quotes are marked degraded and kept out of the index.
            </p>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  {runsTable.getHeaderGroups().map((hg) => (
                    <tr key={hg.id} className="border-b border-border bg-slate-50 text-ink-secondary">
                      {hg.headers.map((h) => (
                        <th key={h.id} className="px-3 py-2 font-semibold">
                          {flexRender(h.column.columnDef.header, h.getContext())}
                        </th>
                      ))}
                    </tr>
                  ))}
                </thead>
                <tbody>
                  {runsTable.getRowModel().rows.map((row) => (
                    <tr
                      key={row.id}
                      className={`border-b border-border/70 ${
                        row.original.status === 'degraded'
                          ? 'bg-amber-50/60'
                          : row.original.status === 'blocked'
                            ? 'bg-red-50/50'
                            : ''
                      }`}
                    >
                      {row.getVisibleCells().map((cell) => (
                        <td key={cell.id} className="px-3 py-2.5">
                          {flexRender(cell.column.columnDef.cell, cell.getContext())}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Politeness Evidence Table */}
          <section className="stat-card p-5">
            <h2 className="mb-1 text-base font-bold text-ink-primary">
              Politeness &amp; robots.txt Log (robots_allowed vs request_succeeded)
            </h2>
            <p className="mb-3 text-xs text-ink-secondary">
              Tracks site permission (robots_allowed) separately from whether the request got through (request_succeeded)—if blocked (HTTP 403/429), we stop politely.
            </p>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  {politenessTable.getHeaderGroups().map((hg) => (
                    <tr key={hg.id} className="border-b border-border bg-slate-50 text-ink-secondary">
                      {hg.headers.map((h) => (
                        <th key={h.id} className="px-3 py-2 font-semibold">
                          {flexRender(h.column.columnDef.header, h.getContext())}
                        </th>
                      ))}
                    </tr>
                  ))}
                </thead>
                <tbody>
                  {politenessTable.getRowModel().rows.map((row) => (
                    <tr key={row.id} className="border-b border-border/70">
                      {row.getVisibleCells().map((cell) => (
                        <td key={cell.id} className="px-3 py-2.5">
                          {flexRender(cell.column.columnDef.cell, cell.getContext())}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <MethodologyBlock methodology={logData.methodology} />
        </div>
      ) : null}
    </div>
  );
};
