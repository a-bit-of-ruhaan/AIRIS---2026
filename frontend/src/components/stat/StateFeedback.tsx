import React from 'react';
import { AlertCircle, Info, RefreshCw } from 'lucide-react';

export interface LoadingSkeletonProps {
  rows?: number;
  label?: string;
}

export const LoadingSkeleton: React.FC<LoadingSkeletonProps> = ({
  rows = 3,
  label = 'Loading statistical series...',
}) => {
  return (
    <div
      role="status"
      aria-label={label}
      className="stat-card space-y-3 p-5"
      data-testid="loading-skeleton"
    >
      <div className="flex items-center justify-between">
        <div className="h-4 w-48 animate-pulse rounded bg-slate-200" />
        <div className="h-4 w-24 animate-pulse rounded bg-slate-200" />
      </div>
      <div className="h-40 w-full animate-pulse rounded bg-slate-100" />
      <div className="space-y-2">
        {Array.from({ length: rows }).map((_, idx) => (
          <div key={idx} className="h-3.5 w-full animate-pulse rounded bg-slate-200" />
        ))}
      </div>
      <p className="text-xs text-ink-muted">{label}</p>
    </div>
  );
};

export interface EmptyStateProps {
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
}

export const EmptyState: React.FC<EmptyStateProps> = ({
  title,
  description,
  actionLabel,
  onAction,
}) => {
  return (
    <div
      className="stat-card flex flex-col items-start gap-2 p-6"
      data-testid="empty-state"
    >
      <div className="flex items-center gap-2 text-ink-primary">
        <Info className="h-4 w-4 text-[#155f9d]" aria-hidden="true" />
        <h3 className="text-sm font-semibold">{title}</h3>
      </div>
      <p className="max-w-2xl text-sm text-ink-secondary">{description}</p>
      {actionLabel && onAction ? (
        <button
          type="button"
          onClick={onAction}
          className="mt-2 rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-ink-primary hover:bg-slate-50"
        >
          {actionLabel}
        </button>
      ) : null}
    </div>
  );
};

export interface ApiErrorBannerProps {
  title?: string;
  message: string;
  endpoint?: string;
  onRetry?: () => void;
}

export const ApiErrorBanner: React.FC<ApiErrorBannerProps> = ({
  title = 'Statistical API Unavailable',
  message,
  endpoint,
  onRetry,
}) => {
  return (
    <div
      role="alert"
      data-testid="api-error-banner"
      className="rounded-md border border-[#FCA5A5] bg-[#FEE2E2]/60 p-4 text-[#991B1B]"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div>
            <h3 className="text-sm font-semibold">{title}</h3>
            <p className="mt-1 text-xs leading-relaxed text-[#7F1D1D]">{message}</p>
            {endpoint ? (
              <p className="mt-1 font-mono text-[11px] text-[#991B1B]">
                Endpoint: {endpoint}
              </p>
            ) : null}
          </div>
        </div>
        {onRetry ? (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-1.5 rounded border border-[#FCA5A5] bg-white px-3 py-1.5 text-xs font-semibold text-[#991B1B] hover:bg-red-50"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Retry request
          </button>
        ) : null}
      </div>
    </div>
  );
};
