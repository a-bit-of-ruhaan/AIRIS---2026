import React, { createContext, useContext, useEffect } from 'react';
import type { DataOrigin, WeightProvenance } from '../../api/types';

export interface TrustMetadata {
  dataOrigin?: DataOrigin;
  weightProvenance?: WeightProvenance;
}

export const TrustMetadataContext = createContext<{
  updateTrustMetadata: (metadata: TrustMetadata) => void;
} | null>(null);

export interface PageHeaderProps {
  title: string;
  subtitle: string;
  dataOrigin?: DataOrigin;
  weightProvenance?: WeightProvenance;
  actions?: React.ReactNode;
}

export const PageHeader: React.FC<PageHeaderProps> = ({
  title,
  subtitle,
  dataOrigin,
  weightProvenance,
  actions,
}) => {
  const updateTrustMetadata = useContext(TrustMetadataContext)?.updateTrustMetadata;

  useEffect(() => {
    updateTrustMetadata?.({ dataOrigin, weightProvenance });
  }, [dataOrigin, weightProvenance, updateTrustMetadata]);

  return (
    <div className="mb-6 flex flex-col gap-4 border-b border-border pb-5 md:flex-row md:items-end md:justify-between">
      <div className="space-y-1.5">
        <h1 className="text-2xl font-bold tracking-tight text-ink-primary md:text-[28px]">{title}</h1>
        <p className="max-w-3xl text-sm leading-relaxed text-ink-secondary">{subtitle}</p>
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
};
