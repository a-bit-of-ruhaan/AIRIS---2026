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
          className="inline-flex items-center gap-1.5 rounded border border-amber-400 bg-amber-100 px-2.5 py-1 font-mono text-xs font-semibold tracking-wide text-amber-950"
        >
          <AlertTriangle className="h-3.5 w-3.5 text-amber-800" aria-hidden="true" />
          SYNTHETIC TRUTH LAB — NOT REAL FARES
        </span>
      ) : (
        <span
          data-testid="origin-pill-real"
          className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-slate-100 px-2.5 py-1 font-mono text-xs font-semibold tracking-wide text-[#0B3D91]"
        >
          <Database className="h-3.5 w-3.5 text-[#0B3D91]" aria-hidden="true" />
          DATA ORIGIN: REAL COLLECTION
        </span>
      )}

      {weightProvenance === 'illustrative' ? (
        <span
          data-testid="weight-provenance-tag"
          className="inline-flex items-center gap-1.5 rounded border border-amber-300 bg-amber-50 px-2.5 py-1 font-mono text-xs font-medium text-amber-900"
        >
          <Scale className="h-3.5 w-3.5 text-amber-700" aria-hidden="true" />
          Weights: Illustrative (non-DGCA)
        </span>
      ) : weightProvenance === 'DGCA' ? (
        <span
          data-testid="weight-provenance-tag"
          className="inline-flex items-center gap-1.5 rounded border border-emerald-300 bg-emerald-50 px-2.5 py-1 font-mono text-xs font-medium text-emerald-900"
        >
          <Scale className="h-3.5 w-3.5 text-emerald-700" aria-hidden="true" />
          Weights: Official DGCA ASKM
        </span>
      ) : null}
    </div>
  );
};
