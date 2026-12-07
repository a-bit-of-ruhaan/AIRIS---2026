import React from 'react';
import type {
  CollectionRunStatus,
  PublicationStatus,
  SourceDailyStatus,
} from '../../api/types';

export type PillVariant = PublicationStatus | SourceDailyStatus | CollectionRunStatus;

export interface StatusPillProps {
  status: PillVariant;
  label?: string;
}

const PILL_STYLES: Record<PillVariant, string> = {
  provisional: 'bg-amber-50 text-amber-900 border-amber-300 dark:bg-amber-950 dark:text-amber-200 dark:border-amber-800',
  revised: 'bg-sky-50 text-sky-900 border-sky-300 dark:bg-sky-950 dark:text-sky-200 dark:border-sky-800',
  final: 'bg-emerald-50 text-emerald-900 border-emerald-300 dark:bg-emerald-950 dark:text-emerald-200 dark:border-emerald-800',
  working: 'bg-emerald-50 text-emerald-900 border-emerald-300 dark:bg-emerald-950 dark:text-emerald-200 dark:border-emerald-800',
  ok: 'bg-emerald-50 text-emerald-900 border-emerald-300 dark:bg-emerald-950 dark:text-emerald-200 dark:border-emerald-800',
  degraded: 'bg-amber-50 text-amber-900 border-amber-300 dark:bg-amber-950 dark:text-amber-200 dark:border-amber-800',
  blocked: 'bg-red-50 text-red-900 border-red-300 dark:bg-red-950 dark:text-red-200 dark:border-red-800',
  failed: 'bg-red-50 text-red-900 border-red-300 dark:bg-red-950 dark:text-red-200 dark:border-red-800',
};

const DEFAULT_LABELS: Record<PillVariant, string> = {
  provisional: 'Provisional',
  revised: 'Revised',
  final: 'Final',
  working: 'Working',
  ok: 'OK',
  degraded: 'Degraded',
  blocked: 'Blocked',
  failed: 'Failed',
};

export const StatusPill: React.FC<StatusPillProps> = ({ status, label }) => {
  const style = PILL_STYLES[status];
  const display = label ?? DEFAULT_LABELS[status];

  return (
    <span
      data-testid={`status-pill-${status}`}
      title={status === 'provisional' ? 'Provisional: may be updated as more data arrives.' : undefined}
      className={`inline-flex items-center rounded-md border px-2 py-1 font-sans text-[11px] font-semibold ${style}`}
    >
      {display}
    </span>
  );
};
