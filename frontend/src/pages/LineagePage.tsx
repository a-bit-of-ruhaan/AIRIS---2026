import React, { useEffect, useMemo, useState } from 'react';
import { useParams } from 'react-router-dom';
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getSortedRowModel,
  type SortingState,
  useReactTable,
} from '@tanstack/react-table';
import { ArrowUpDown, ChevronRight, Search } from 'lucide-react';
import { fetchLineage } from '../api/client';
import type {
  IdentityMethod,
  LineageCellRow,
  LineageObservationRow,
  LineageResponse,
} from '../api/types';
import { PageHeader } from '../components/layout/PageHeader';
import { GradeBadge } from '../components/stat/GradeBadge';
import { MethodologyBlock } from '../components/stat/MethodologyBlock';
import { ApiErrorBanner, EmptyState, LoadingSkeleton } from '../components/stat/StateFeedback';
import { StatusPill } from '../components/stat/StatusPill';

const IDENTITY_BADGE_MAP: Record<IdentityMethod, { label: string; cls: string }> = {
  fare_basis: {
    label: 'fare_basis',
    cls: 'border-emerald-300 bg-emerald-50 text-emerald-900',
  },
  rbd: {
    label: 'rbd',
    cls: 'border-sky-300 bg-sky-50 text-sky-900',
  },
  surrogate: {
    label: 'surrogate',
    cls: 'border-amber-300 bg-amber-50 text-amber-900',
  },
};

const cellColHelper = createColumnHelper<LineageCellRow>();
const obsColHelper = createColumnHelper<LineageObservationRow>();

export const LineagePage: React.FC = () => {
  const { indexId } = useParams<{ indexId?: string }>();
  const targetId = indexId ?? 'idx_A_geks_2026W48';

  const [data, setData] = useState<LineageResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  const [cellFilter, setCellFilter] = useState('');
  const [cellSorting, setCellSorting] = useState<SortingState>([]);
  const [obsSorting, setObsSorting] = useState<SortingState>([]);

  const [selectedCellId, setSelectedCellId] = useState<number | null>(null);
  const [selectedObsId, setSelectedObsId] = useState<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchLineage(targetId, { signal: controller.signal })
      .then((res) => {
        setData(res);
        const firstCell = res.cells[0] ?? null;
        setSelectedCellId(firstCell?.cell_id ?? null);
        setSelectedObsId(firstCell?.observations[0]?.obs_id ?? null);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : 'Unable to load lineage audit trail.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [targetId, reloadKey]);

  const cells = data?.cells ?? [];
  const activeCell = useMemo(
    () => cells.find((c) => c.cell_id === selectedCellId) ?? cells[0] ?? null,
    [cells, selectedCellId]
  );

  const observations = activeCell?.observations ?? [];
  const activeObs = useMemo(
    () => observations.find((o) => o.obs_id === selectedObsId) ?? observations[0] ?? null,
    [observations, selectedObsId]
  );

  const cellColumns = useMemo(
    () => [
      cellColHelper.accessor('route_id', {
        header: 'Route',
        cell: (info) => (
          <div>
            <span className="font-mono font-semibold text-ink-primary">{info.getValue()}</span>
            <span className="ml-1.5 text-[11px] text-ink-muted">{info.row.original.stratum}</span>
          </div>
        ),
      }),
      cellColHelper.accessor('carrier', {
        header: 'Carrier',
        cell: (info) => <span className="font-mono font-semibold">{info.getValue()}</span>,
      }),
      cellColHelper.accessor('product_identity', {
        header: 'Product Identity',
        cell: (info) => {
          const method = info.row.original.identity_method;
          const badge = IDENTITY_BADGE_MAP[method];
          return (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-mono text-xs text-ink-primary">{info.getValue()}</span>
              <span
                className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${badge.cls}`}
              >
                {badge.label}
              </span>
            </div>
          );
        },
      }),
      cellColHelper.accessor('horizon_days', {
        header: 'Horizon',
        cell: (info) => <span className="font-mono">{info.getValue()}d</span>,
      }),
      cellColHelper.accessor('source', {
        header: 'Source',
        cell: (info) => <span className="font-mono text-xs text-ink-secondary">{info.getValue()}</span>,
      }),
      cellColHelper.accessor('geom_mean', {
        header: 'Geom Mean (INR)',
        cell: (info) => (
          <span className="font-mono font-semibold tabular-nums">
            ₹{info.getValue().toLocaleString('en-IN', { maximumFractionDigits: 2 })}
          </span>
        ),
      }),
      cellColHelper.accessor('obs_count', {
        header: 'Obs',
        cell: (info) => <span className="font-mono tabular-nums">{info.getValue()}</span>,
      }),
      cellColHelper.accessor('dispersion', {
        header: 'Dispersion',
        cell: (info) => <span className="font-mono tabular-nums">{info.getValue().toFixed(3)}</span>,
      }),
    ],
    []
  );

  const cellsTable = useReactTable({
    data: cells,
    columns: cellColumns,
    state: { globalFilter: cellFilter, sorting: cellSorting },
    onGlobalFilterChange: setCellFilter,
    onSortingChange: setCellSorting,
    getCoreRowModel: getCoreRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  const obsColumns = useMemo(
    () => [
      obsColHelper.accessor('obs_id', {
        header: 'Obs ID',
        cell: (info) => <span className="font-mono text-xs">#{info.getValue()}</span>,
      }),
      obsColHelper.accessor('collection_date', {
        header: 'Collected',
        cell: (info) => <span className="font-mono text-xs">{info.getValue()}</span>,
      }),
      obsColHelper.accessor('price_used', {
        header: 'Price Used',
        cell: (info) => (
          <span className="font-mono font-semibold tabular-nums">
            {info.getValue() !== null
              ? `₹${info.getValue()!.toLocaleString('en-IN', { maximumFractionDigits: 2 })}`
              : 'N/A'}
          </span>
        ),
      }),
      obsColHelper.accessor('base_fare', {
        header: 'Base Fare',
        cell: (info) => (
          <span className="font-mono tabular-nums">
            {info.getValue() !== null ? `₹${info.getValue()!.toLocaleString('en-IN')}` : 'N/A'}
          </span>
        ),
      }),
      obsColHelper.accessor('taxes', {
        header: 'Taxes',
        cell: (info) => (
          <span className="font-mono tabular-nums">
            {info.getValue() !== null ? `₹${info.getValue()!.toLocaleString('en-IN')}` : 'N/A'}
          </span>
        ),
      }),
      obsColHelper.accessor('is_valid', {
        header: 'Validation',
        cell: (info) => {
          const row = info.row.original;
          if (row.is_valid) {
            return (
              <span className="rounded border border-emerald-300 bg-emerald-50 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-900">
                VALID MATCHED
              </span>
            );
          }
          return (
            <span className="rounded border border-red-300 bg-red-50 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-red-900">
              {row.is_outlier
                ? `OUTLIER (z=${row.outlier_z.toFixed(2)})`
                : row.is_duplicate
                  ? 'DUPLICATE'
                  : row.rejection_reason ?? 'REJECTED'}
            </span>
          );
        },
      }),
    ],
    []
  );

  const obsTable = useReactTable({
    data: observations,
    columns: obsColumns,
    state: { sorting: obsSorting },
    onSortingChange: setObsSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  return (
    <div>
      <PageHeader
        title="Evidence Trail (Quote-by-Quote Audit)"
        subtitle="Trace any published index number down through 4 steps—from matched flight groups to individual ticket prices and raw saved JSON."
        dataOrigin={data?.methodology.data_origin ?? 'real'}
        weightProvenance={data?.methodology.weight_provenance ?? 'illustrative'}
      />

      {loading ? <LoadingSkeleton label="Loading 4-level lineage chain..." /> : null}

      {!loading && error ? (
        <ApiErrorBanner
          message={error}
          endpoint={`/index/${targetId}/lineage`}
          onRetry={() => setReloadKey((k) => k + 1)}
        />
      ) : null}

      {!loading && !error && data && cells.length === 0 ? (
        <EmptyState
          title="No contributing cells found"
          description="No elementary cell records were linked to this index release."
        />
      ) : null}

      {!loading && !error && data ? (
        <div className="space-y-6">
          {/* Persistent 4-level Breadcrumb Bar */}
          <nav
            aria-label="Lineage audit levels"
            className="stat-card flex flex-wrap items-center gap-2 px-4 py-2.5 font-mono text-xs"
          >
            <a href="#level-1" className="font-semibold text-[#0B3D91] hover:underline">
              1. Final Index [{data.index.index_id} · Grade {data.index.coverage_grade}]
            </a>
            <ChevronRight className="h-3.5 w-3.5 text-ink-muted" />
            <a href="#level-2" className="font-semibold text-ink-primary hover:underline">
              2. Matched Flight Groups ({cells.length})
            </a>
            <ChevronRight className="h-3.5 w-3.5 text-ink-muted" />
            <a href="#level-3" className="font-semibold text-ink-primary hover:underline">
              3. Individual Quotes ({activeCell ? `${activeCell.route_id} · ${activeCell.carrier}` : 'None'})
            </a>
            <ChevronRight className="h-3.5 w-3.5 text-ink-muted" />
            <a href="#level-4" className="font-semibold text-ink-primary hover:underline">
              4. Raw Saved JSON &amp; Fetch Run ({activeObs ? `#${activeObs.raw_id}` : 'None'})
            </a>
          </nav>

          {/* Level 1: Index Summary Card */}
          <section id="level-1" className="stat-card p-5">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                  Step 1 · Published Index Number
                </div>
                <p className="mt-0.5 text-xs text-ink-secondary">
                  Summary of the published week, its reliability grade, and how it was calculated.
                </p>
                <div className="mt-1.5 flex flex-wrap items-baseline gap-3">
                  <span className="font-mono text-3xl font-bold text-[#0B3D91] tabular-nums">
                    {data.index.value.toFixed(2)}
                  </span>
                  <span className="font-mono text-sm text-ink-secondary">
                    Period {data.index.period_id} · {data.index.estimator} ({data.index.splice_method})
                  </span>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <StatusPill status={data.index.status} />
                <GradeBadge grade={data.index.coverage_grade} showLabel />
              </div>
            </div>
            <p className="mt-2 text-xs text-ink-secondary">{data.index.grade_reason}</p>
          </section>

          {/* Level 2: Contributing Cells Table */}
          <section id="level-2" className="stat-card p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-base font-bold text-ink-primary">
                  Step 2 · Matched Flight Groups (Cells)
                </h2>
                <p className="text-xs text-ink-secondary">
                  Each row groups identical route, airline, ticket class, and advance-booking days. Click any row to inspect its tickets below.
                </p>
              </div>
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-ink-muted" />
                <input
                  type="text"
                  value={cellFilter}
                  onChange={(e) => setCellFilter(e.target.value)}
                  placeholder="Filter route, carrier, fare basis..."
                  className="rounded border border-border bg-canvas py-1.5 pl-8 pr-3 text-xs text-ink-primary focus:border-[#0B3D91] focus:outline-none"
                />
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  {cellsTable.getHeaderGroups().map((hg) => (
                    <tr key={hg.id} className="border-b border-border bg-slate-50 text-ink-secondary">
                      {hg.headers.map((header) => (
                        <th key={header.id} className="px-3 py-2 font-semibold">
                          <button
                            type="button"
                            onClick={header.column.getToggleSortingHandler()}
                            className="inline-flex items-center gap-1 hover:text-ink-primary"
                          >
                            {flexRender(header.column.columnDef.header, header.getContext())}
                            <ArrowUpDown className="h-3 w-3" />
                          </button>
                        </th>
                      ))}
                    </tr>
                  ))}
                </thead>
                <tbody>
                  {cellsTable.getRowModel().rows.map((row) => {
                    const isSelected = row.original.cell_id === activeCell?.cell_id;
                    return (
                      <tr
                        key={row.id}
                        onClick={() => {
                          setSelectedCellId(row.original.cell_id);
                          setSelectedObsId(row.original.observations[0]?.obs_id ?? null);
                        }}
                        className={`cursor-pointer border-b border-border/70 transition-colors ${
                          isSelected ? 'bg-[#0B3D91]/5' : 'hover:bg-slate-50'
                        }`}
                      >
                        {row.getVisibleCells().map((cell) => (
                          <td key={cell.id} className="px-3 py-2.5">
                            {flexRender(cell.column.columnDef.cell, cell.getContext())}
                          </td>
                        ))}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          {/* Level 3: Observations Table */}
          <section id="level-3" className="stat-card p-5">
            <div className="mb-3">
              <h2 className="text-base font-bold text-ink-primary">
                Step 3 · Individual Ticket Quotes{' '}
                {activeCell ? `(${activeCell.route_id} · ${activeCell.carrier} · ${activeCell.product_identity})` : ''}
              </h2>
              <p className="text-xs text-ink-secondary">
                Valid quotes feed the index; duplicates and extreme price glitches are flagged and left out. Click any row to view its raw JSON.
              </p>
            </div>

            {observations.length === 0 ? (
              <EmptyState
                title="No observations in selected cell"
                description="Select another contributing cell above."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    {obsTable.getHeaderGroups().map((hg) => (
                      <tr key={hg.id} className="border-b border-border bg-slate-50 text-ink-secondary">
                        {hg.headers.map((header) => (
                          <th key={header.id} className="px-3 py-2 font-semibold">
                            <button
                              type="button"
                              onClick={header.column.getToggleSortingHandler()}
                              className="inline-flex items-center gap-1 hover:text-ink-primary"
                            >
                              {flexRender(header.column.columnDef.header, header.getContext())}
                              <ArrowUpDown className="h-3 w-3" />
                            </button>
                          </th>
                        ))}
                      </tr>
                    ))}
                  </thead>
                  <tbody>
                    {obsTable.getRowModel().rows.map((row) => {
                      const isSelected = row.original.obs_id === activeObs?.obs_id;
                      return (
                        <tr
                          key={row.id}
                          onClick={() => setSelectedObsId(row.original.obs_id)}
                          className={`cursor-pointer border-b border-border/70 transition-colors ${
                            isSelected ? 'bg-[#0B3D91]/5' : 'hover:bg-slate-50'
                          }`}
                        >
                          {row.getVisibleCells().map((cell) => (
                            <td key={cell.id} className="px-3 py-2.5">
                              {flexRender(cell.column.columnDef.cell, cell.getContext())}
                            </td>
                          ))}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {/* Level 4: Immutable Raw Quote JSON & Parent Collection Run Inspector */}
          {activeObs ? (
            <section id="level-4" className="grid gap-4 lg:grid-cols-2">
              <div className="stat-card p-5">
                <div className="mb-2 flex items-center justify-between">
                  <h3 className="text-sm font-bold text-ink-primary">
                    Step 4A · Raw Saved Ticket JSON (raw_id #{activeObs.raw_id})
                  </h3>
                  <span className="rounded border border-slate-300 bg-slate-100 px-2 py-0.5 font-mono text-[10px] font-semibold text-ink-secondary">
                    LOCKED AGAINST EDITS
                  </span>
                </div>
                <p className="mb-2 text-xs text-ink-secondary">
                  Exact untouched payload saved when collected—protected by database rules so history cannot be altered.
                </p>
                <div className="mb-2 flex flex-wrap gap-2 font-mono text-[11px]">
                  <span className="rounded border border-emerald-300 bg-emerald-50 px-2 py-0.5 text-emerald-900">
                    fare_basis: {String(activeObs.parsed_fields.fare_basis ?? 'null')}
                  </span>
                  <span className="rounded border border-sky-300 bg-sky-50 px-2 py-0.5 text-sky-900">
                    rbd: {String(activeObs.parsed_fields.rbd ?? 'null')}
                  </span>
                </div>
                <pre className="max-h-72 overflow-auto rounded border border-slate-200 bg-slate-900 p-3 font-mono text-xs leading-relaxed text-slate-100">
                  {JSON.stringify(activeObs.raw_json, null, 2)}
                </pre>
              </div>

              <div className="stat-card p-5">
                <div className="mb-2 flex items-center justify-between">
                  <h3 className="text-sm font-bold text-ink-primary">
                    Step 4B · Collection Run Details
                  </h3>
                  <StatusPill status={activeObs.collection_run.status} />
                </div>
                <p className="mb-3 text-xs text-ink-secondary">
                  Shows which data fetch batch captured this quote and whether it passed volume checks.
                </p>
                <dl className="grid grid-cols-2 gap-3 text-xs">
                  <div>
                    <dt className="text-ink-muted">Run ID</dt>
                    <dd className="mt-0.5 font-mono font-semibold">{activeObs.collection_run.run_id}</dd>
                  </div>
                  <div>
                    <dt className="text-ink-muted">Source</dt>
                    <dd className="mt-0.5 font-mono font-semibold">{activeObs.collection_run.source}</dd>
                  </div>
                  <div>
                    <dt className="text-ink-muted">Started At</dt>
                    <dd className="mt-0.5 font-mono">{activeObs.collection_run.started_at}</dd>
                  </div>
                  <div>
                    <dt className="text-ink-muted">Quotes Captured / Sent</dt>
                    <dd className="mt-0.5 font-mono tabular-nums">
                      {activeObs.collection_run.quotes_captured} / {activeObs.collection_run.queries_sent}
                    </dd>
                  </div>
                  <div className="col-span-2">
                    <dt className="text-ink-muted">Canary Verdict</dt>
                    <dd className="mt-1 rounded border border-slate-200 bg-canvas px-3 py-2 font-mono text-xs">
                      {activeObs.collection_run.canary_result}
                    </dd>
                  </div>
                </dl>
              </div>
            </section>
          ) : null}

          <MethodologyBlock methodology={data.methodology} />
        </div>
      ) : null}
    </div>
  );
};
