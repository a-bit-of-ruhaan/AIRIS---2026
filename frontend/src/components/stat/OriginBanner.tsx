import React from 'react';
import { AlertTriangle, Database, Scale } from 'lucide-react';
import type { DataOrigin, WeightProvenance } from '../../api/types';

export interface OriginBannerProps {
  dataOrigin: DataOrigin;
  weightProvenance?: WeightProvenance;
  compact?: boolean;
}

export const OriginBanner: React.FC<OriginBannerProps> = ({
  dataOrigin,
  weightProvenance,
  compact = false,
}) => {
  const isSynthetic = dataOrigin === 'synthetic';

  return (
    <div
      data-testid="origin-banner"
      className={`flex flex-wrap items-center gap-2 ${compact ? '' : 'py-1'}`}
    >
      {isSynthetic ? (
        <span
          data-testid="origin-pill-synthetic"
          className="inline-flex items-center gap-1.5 rounded-lg border border-amber-400 bg-amber-100 px-2.5 py-1 font-sans text-xs font-semibold text-amber-950 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200"
        >
          <AlertTriangle className="h-3.5 w-3.5 text-amber-800 dark:text-amber-200" aria-hidden="true" />
          Synthetic data · not real fares
        </span>
      ) : (
        <span
          data-testid="origin-pill-real"
          className="inline-flex items-center gap-1.5 rounded-lg border border-sky-200 bg-sky-50 px-2.5 py-1 font-sans text-xs font-semibold text-[#155f9d] dark:border-slate-600 dark:bg-slate-800 dark:text-blue-200"
        >
          <Database className="h-3.5 w-3.5 text-[#155f9d] dark:text-blue-200" aria-hidden="true" />
          Data origin: Real collection
        </span>
      )}

      {weightProvenance === 'illustrative' ? (
        <span
          data-testid="weight-provenance-tag"
          className="inline-flex items-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50 px-2.5 py-1 font-sans text-xs font-medium text-amber-900 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200"
        >
          <Scale className="h-3.5 w-3.5 text-amber-700" aria-hidden="true" />
          Weights: Illustrative (not DGCA)
        </span>
      ) : weightProvenance === 'DGCA' ? (
        <span
          data-testid="weight-provenance-tag"
          className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-emerald-50 px-2.5 py-1 font-sans text-xs font-medium text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-200"
        >
          <Scale className="h-3.5 w-3.5 text-emerald-700" aria-hidden="true" />
          Weights: Official DGCA ASKM
        </span>
      ) : null}
    </div>
  );
};
