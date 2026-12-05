import React, { useState } from 'react';
import { ChevronDown, ChevronRight, FileText } from 'lucide-react';
import type { MethodologyMetadata } from '../../api/types';
import { OriginBanner } from './OriginBanner';

export interface MethodologyBlockProps {
  methodology: MethodologyMetadata;
  defaultExpanded?: boolean;
  title?: string;
}

export const MethodologyBlock: React.FC<MethodologyBlockProps> = ({
  methodology,
  defaultExpanded = false,
  title = 'How This Is Calculated & Limitations',
}) => {
  const [expanded, setExpanded] = useState(defaultExpanded);

  return (
    <section
      aria-label={title}
      className="stat-card overflow-hidden"
      data-testid="methodology-block"
    >
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        aria-expanded={expanded}
        className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition-colors hover:bg-slate-50"
      >
        <div className="flex flex-wrap items-center gap-2.5">
          <FileText className="h-4 w-4 text-ink-secondary" aria-hidden="true" />
          <span className="text-sm font-semibold text-ink-primary">{title}</span>
          <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[11px] text-ink-secondary">
            {methodology.weight_provenance === 'illustrative'
              ? 'Weights: Illustrative (non-DGCA)'
              : 'Weights: DGCA'}
          </span>
        </div>
        <span className="inline-flex items-center gap-1 text-xs font-medium text-ink-secondary">
          {expanded ? 'Hide details' : 'Show formula & notes'}
          {expanded ? (
            <ChevronDown className="h-4 w-4" aria-hidden="true" />
          ) : (
            <ChevronRight className="h-4 w-4" aria-hidden="true" />
          )}
        </span>
      </button>

      {expanded ? (
        <div className="border-t border-border bg-slate-50/50 px-4 py-4 text-sm">
          <div className="mb-3">
            <OriginBanner
              dataOrigin={methodology.data_origin}
              weightProvenance={methodology.weight_provenance}
              compact
            />
          </div>

          <dl className="grid gap-4 md:grid-cols-2">
            <div>
              <dt className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                Calculation Formula
              </dt>
              <dd className="mt-1 rounded border border-slate-200 bg-white px-3 py-2 font-mono text-xs text-ink-primary">
                {methodology.formula}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                How Routes Are Weighted
              </dt>
              <dd className="mt-1 rounded border border-slate-200 bg-white px-3 py-2 text-xs text-ink-primary">
                {methodology.weights}
              </dd>
            </div>
          </dl>

          {methodology.proxies_used.length > 0 ? (
            <div className="mt-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                Approximations / Proxies Used
              </h4>
              <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs text-ink-secondary">
                {methodology.proxies_used.map((proxy) => (
                  <li key={proxy}>{proxy}</li>
                ))}
              </ul>
            </div>
          ) : null}

          {methodology.caveats.length > 0 ? (
            <div className="mt-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                Things to Keep in Mind
              </h4>
              <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs text-ink-secondary">
                {methodology.caveats.map((caveat) => (
                  <li key={caveat}>{caveat}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
};
