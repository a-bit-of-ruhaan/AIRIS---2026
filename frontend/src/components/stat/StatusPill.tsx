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
  provisional: 'bg-amber-50 text-amber-900 border-amber-300',
  revised: 'bg-sky-50 text-sky-900 border-sky-300',
  final: 'bg-emerald-50 text-emerald-900 border-emerald-300',
  working: 'bg-[#D1FAE5] text-[#065F46] border-[#6EE7B7]',
  ok: 'bg-[#D1FAE5] text-[#065F46] border-[#6EE7B7]',
  degraded: 'bg-[#FEF3C7] text-[#92400E] border-[#FCD34D]',
  blocked: 'bg-[#FEE2E2] text-[#991B1B] border-[#FCA5A5]',
  failed: 'bg-[#FEE2E2] text-[#991B1B] border-[#FCA5A5]',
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
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[11px] font-semibold uppercase tracking-wider ${style}`}
    >
      {display}
    </span>
  );
};
