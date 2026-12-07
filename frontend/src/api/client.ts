import type {
  CollectionLogResponse,
  ContributionDimension,
  ContributionsResponse,
  DecompositionResponse,
  IndexSeriesResponse,
  LineageResponse,
  QualityResponse,
  SensitivityResponse,
  SeriesType,
  SourcesStatusResponse,
  Stratum,
  SyntheticCheckResponse,
  VintagesResponse,
} from './types';

export class ApiClientError extends Error {
  public readonly status: number;
  public readonly endpoint: string;

  constructor(message: string, status: number, endpoint: string) {
    super(message);
    this.name = 'ApiClientError';
    this.status = status;
    this.endpoint = endpoint;
  }
}

export interface ApiRequestOptions {
  signal?: AbortSignal;
}

export function getApiBaseUrl(): string {
  const raw = import.meta.env.VITE_API_BASE_URL;
  if (typeof raw !== 'string') {
    return '';
  }
  return raw.replace(/\/+$/, '');
}

export function buildApiUrl(path: string): string {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  return `${getApiBaseUrl()}${normalizedPath}`;
}

async function fetchJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const url = buildApiUrl(path);
  let response: Response;
  try {
    response = await fetch(url, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal,
    });
  } catch (err) {
    const message = err instanceof Error
      ? err.message
      : 'Network failure while contacting Airfare Index API.';
    throw new ApiClientError(message, 0, path);
  }

  if (!response.ok) {
    let detail = `HTTP ${response.status} ${response.statusText}`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body && typeof body.detail === 'string' && body.detail.length > 0) {
        detail = body.detail;
      }
    } catch {
      // Preserve HTTP status message when error body is not JSON.
    }
    throw new ApiClientError(detail, response.status, path);
  }

  return (await response.json()) as T;
}

export interface IndexQueryParams {
  seriesType?: SeriesType;
  horizonDays?: number | null;
  stratum?: Stratum | 'all';
}

export async function fetchIndexSeries(
  params: IndexQueryParams = {},
  options?: ApiRequestOptions
): Promise<IndexSeriesResponse> {
  const seriesType = params.seriesType ?? 'A';
  const horizonDays =
    params.horizonDays === undefined ? (seriesType === 'A' ? 21 : null) : params.horizonDays;
  const stratum = params.stratum ?? 'all';
  const search = new URLSearchParams({ series_type: seriesType, stratum });
  if (horizonDays !== null) {
    search.set('horizon_days', String(horizonDays));
  }
  return fetchJson<IndexSeriesResponse>(`/index?${search.toString()}`, options?.signal);
}

export async function fetchQuality(
  indexId: string,
  options?: ApiRequestOptions
): Promise<QualityResponse> {
  return fetchJson<QualityResponse>(
    `/index/${encodeURIComponent(indexId)}/quality`,
    options?.signal
  );
}

export async function fetchContributions(
  indexId: string,
  dimension: ContributionDimension = 'route',
  periodId?: string,
  options?: ApiRequestOptions
): Promise<ContributionsResponse> {
  const search = new URLSearchParams({ dimension });
  if (periodId) {
    search.set('period_id', periodId);
  }
  return fetchJson<ContributionsResponse>(
    `/index/${encodeURIComponent(indexId)}/contributions?${search.toString()}`,
    options?.signal
  );
}

export async function fetchDecomposition(
  indexId: string,
  options?: ApiRequestOptions
): Promise<DecompositionResponse> {
  return fetchJson<DecompositionResponse>(
    `/index/${encodeURIComponent(indexId)}/decomposition`,
    options?.signal
  );
}

export async function fetchLineage(
  indexId: string,
  options?: ApiRequestOptions
): Promise<LineageResponse> {
  return fetchJson<LineageResponse>(
    `/index/${encodeURIComponent(indexId)}/lineage`,
    options?.signal
  );
}

export async function fetchVintages(
  seriesId = 'SER_A_H21_ALL_INCL',
  periodId = '2026-W47',
  options?: ApiRequestOptions
): Promise<VintagesResponse> {
  const search = new URLSearchParams({ series_id: seriesId, period_id: periodId });
  return fetchJson<VintagesResponse>(`/vintages?${search.toString()}`, options?.signal);
}

export async function fetchSensitivity(
  seriesType: SeriesType = 'A',
  options?: ApiRequestOptions
): Promise<SensitivityResponse> {
  const search = new URLSearchParams({ series_type: seriesType });
  return fetchJson<SensitivityResponse>(`/sensitivity?${search.toString()}`, options?.signal);
}

export async function fetchCollectionLog(
  options?: ApiRequestOptions
): Promise<CollectionLogResponse> {
  return fetchJson<CollectionLogResponse>('/collection/log', options?.signal);
}

export async function fetchSourcesStatus(
  options?: ApiRequestOptions
): Promise<SourcesStatusResponse> {
  return fetchJson<SourcesStatusResponse>('/sources/status', options?.signal);
}

export async function fetchSyntheticCheck(
  options?: ApiRequestOptions
): Promise<SyntheticCheckResponse> {
  return fetchJson<SyntheticCheckResponse>('/synthetic/check', options?.signal);
}

export function getExportDownloadUrl(
  format: 'json' | 'csv' | 'sdmx-csv' | 'sdmx-json'
): string {
  switch (format) {
    case 'json':
      return buildApiUrl('/export/json');
    case 'csv':
      return buildApiUrl('/export/csv');
    case 'sdmx-csv':
      return buildApiUrl('/export/sdmx');
    case 'sdmx-json':
      return buildApiUrl('/export/sdmx?sdmx_format=json');
  }
}
