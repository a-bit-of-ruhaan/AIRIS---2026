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
    text: 'text-emerald-900 dark:text-emerald-200',
    bg: 'bg-emerald-100 dark:bg-emerald-950',
    border: 'border-emerald-300 dark:border-emerald-800',
    label: 'Very good',
  },
  B: {
    text: 'text-teal-900 dark:text-teal-200',
    bg: 'bg-teal-100 dark:bg-teal-950',
    border: 'border-teal-300 dark:border-teal-800',
    label: 'Good',
  },
  C: {
    text: 'text-amber-900 dark:text-amber-200',
    bg: 'bg-amber-100 dark:bg-amber-950',
    border: 'border-amber-300 dark:border-amber-800',
    label: 'Fair',
  },
  D: {
    text: 'text-red-900 dark:text-red-200',
    bg: 'bg-red-100 dark:bg-red-950',
    border: 'border-red-300 dark:border-red-800',
    label: 'Limited',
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
