import React from 'react';
import type { CoverageGrade } from '../../api/types';

export interface GradeBadgeProps {
  grade: CoverageGrade;
  reason?: string;
  size?: 'sm' | 'md' | 'lg';
  showLabel?: boolean;
}

const GRADE_STYLE_MAP: Record<
  CoverageGrade,
  { text: string; bg: string; border: string; label: string }
> = {
  A: {
    text: 'text-[#065F46]',
    bg: 'bg-[#D1FAE5]',
    border: 'border-[#6EE7B7]',
    label: 'High Coverage',
  },
  B: {
    text: 'text-[#1E40AF]',
    bg: 'bg-[#DBEAFE]',
    border: 'border-[#93C5FD]',
    label: 'Moderate Coverage',
  },
  C: {
    text: 'text-[#92400E]',
    bg: 'bg-[#FEF3C7]',
    border: 'border-[#FCD34D]',
    label: 'Limited Coverage',
  },
  D: {
    text: 'text-[#991B1B]',
    bg: 'bg-[#FEE2E2]',
    border: 'border-[#FCA5A5]',
    label: 'Insufficient / Excluded',
  },
};

export const GradeBadge: React.FC<GradeBadgeProps> = ({
  grade,
  reason,
  size = 'md',
  showLabel = false,
}) => {
  const styles = GRADE_STYLE_MAP[grade];

  const sizeClass =
    size === 'lg'
      ? 'px-3 py-1 text-sm font-semibold'
      : size === 'sm'
        ? 'px-1.5 py-0.5 text-[11px] font-semibold'
        : 'px-2 py-0.5 text-xs font-semibold';

  return (
    <div className="inline-flex flex-col items-start gap-1">
      <span
        data-testid="coverage-grade-badge"
        className={`inline-flex items-center gap-1.5 rounded border font-mono tabular-nums tracking-tight ${styles.bg} ${styles.text} ${styles.border} ${sizeClass}`}
      >
        <span>Grade {grade}</span>
        {showLabel ? <span className="font-sans font-medium">· {styles.label}</span> : null}
      </span>
      {reason ? (
        <p className="text-xs leading-snug text-ink-secondary">{reason}</p>
      ) : null}
    </div>
  );
};
