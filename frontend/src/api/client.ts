import indexSeriesMock from './mocks/index_series.json';
import qualityMock from './mocks/quality.json';
import contributionsMock from './mocks/contributions.json';
import decompositionMock from './mocks/decomposition.json';
import lineageMock from './mocks/lineage.json';
import vintagesMock from './mocks/vintages.json';
import sensitivityMock from './mocks/sensitivity.json';
import collectionLogMock from './mocks/collection_log.json';
import sourcesStatusMock from './mocks/sources_status.json';
import syntheticCheckMock from './mocks/synthetic_check.json';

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
  useMocks?: boolean;
  signal?: AbortSignal;
}

export function getApiBaseUrl(): string {
  const raw = import.meta.env.VITE_API_BASE_URL;
  if (typeof raw !== 'string') {
    return '';
  }
  return raw.replace(/\/+$/, '');
}

export function isMockModeEnabled(override?: boolean): boolean {
  if (typeof override === 'boolean') {
    return override;
  }
  return String(import.meta.env.VITE_USE_MOCKS ?? 'false').toLowerCase() === 'true';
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
      headers: {
        Accept: 'application/json',
      },
      signal,
    });
  } catch (err) {
    const message =
      err instanceof Error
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
      // Preserve HTTP status message when error body is not JSON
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

  if (isMockModeEnabled(options?.useMocks)) {
    const mocks = indexSeriesMock as unknown as {
      series_a: IndexSeriesResponse;
      series_b: IndexSeriesResponse;
    };
    const base = seriesType === 'B' ? mocks.series_b : mocks.series_a;
    return {
      ...base,
      horizon_days: horizonDays,
      stratum,
    };
  }

  const search = new URLSearchParams({
    series_type: seriesType,
    stratum,
  });
  if (horizonDays !== null) {
    search.set('horizon_days', String(horizonDays));
  }
  return fetchJson<IndexSeriesResponse>(`/index?${search.toString()}`, options?.signal);
}

export async function fetchQuality(
  indexId: string,
  options?: ApiRequestOptions
): Promise<QualityResponse> {
  if (isMockModeEnabled(options?.useMocks)) {
    const mocks = qualityMock as unknown as {
      by_index_id: Record<string, QualityResponse>;
    };
    const exact = mocks.by_index_id[indexId];
    if (exact) {
      return exact;
    }
    const fallback = Object.values(mocks.by_index_id)[0];
    if (!fallback) {
      throw new ApiClientError('No mock quality fixture available', 404, `/index/${indexId}/quality`);
    }
    return { ...fallback, index_id: indexId };
  }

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
  if (isMockModeEnabled(options?.useMocks)) {
    const mocks = contributionsMock as unknown as {
      by_period: Record<
        string,
        {
          index_id: string;
          series_id: string;
          period_id: string;
          total_index_prev: number;
          total_index_curr: number;
          total_movement_pts: number;
          by_dimension: Record<ContributionDimension, ContributionsResponse['items']>;
        }
      >;
      methodology: ContributionsResponse['methodology'];
    };
    const resolvedPeriod =
      periodId && mocks.by_period[periodId] ? periodId : '2026-W48';
    const record = mocks.by_period[resolvedPeriod] ?? Object.values(mocks.by_period)[0];
    if (!record) {
      throw new ApiClientError('No mock contributions fixture available', 404, '/contributions');
    }
    const items = record.by_dimension[dimension] ?? [];
    const sumOfContributions = Number(
      items.reduce((acc, item) => acc + item.contribution, 0).toFixed(4)
    );
    return {
      index_id: indexId || record.index_id,
      series_id: record.series_id,
      period_id: record.period_id,
      dimension,
      total_index_prev: record.total_index_prev,
      total_index_curr: record.total_index_curr,
      total_movement_pts: record.total_movement_pts,
      sum_of_contributions: sumOfContributions,
      reconciliation_diff: Number((record.total_movement_pts - sumOfContributions).toFixed(4)),
      items,
      methodology: mocks.methodology,
    };
  }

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
  if (isMockModeEnabled(options?.useMocks)) {
    const mock = decompositionMock as unknown as DecompositionResponse;
    return { ...mock, index_id: indexId || mock.index_id };
  }

  return fetchJson<DecompositionResponse>(
    `/index/${encodeURIComponent(indexId)}/decomposition`,
    options?.signal
  );
}

export async function fetchLineage(
  indexId: string,
  options?: ApiRequestOptions
): Promise<LineageResponse> {
  if (isMockModeEnabled(options?.useMocks)) {
    const mock = lineageMock as unknown as LineageResponse;
    if (!indexId || indexId === mock.index.index_id) {
      return mock;
    }
    return {
      ...mock,
      index: {
        ...mock.index,
        index_id: indexId,
      },
    };
  }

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
  if (isMockModeEnabled(options?.useMocks)) {
    const mocks = vintagesMock as unknown as {
      by_key: Record<
        string,
        { series_id: string; period_id: string; vintages: VintagesResponse['vintages'] }
      >;
      available_periods: string[];
      available_series: VintagesResponse['available_series'];
      methodology: VintagesResponse['methodology'];
    };
    const key = `${seriesId}::${periodId}`;
    const entry = mocks.by_key[key] ?? Object.values(mocks.by_key)[0];
    return {
      series_id: entry?.series_id ?? seriesId,
      period_id: entry?.period_id ?? periodId,
      available_periods: mocks.available_periods,
      available_series: mocks.available_series,
      vintages: entry?.vintages ?? [],
      methodology: mocks.methodology,
    };
  }

  const search = new URLSearchParams({
    series_id: seriesId,
    period_id: periodId,
  });
  return fetchJson<VintagesResponse>(`/vintages?${search.toString()}`, options?.signal);
}

export async function fetchSensitivity(
  seriesType: SeriesType = 'A',
  options?: ApiRequestOptions
): Promise<SensitivityResponse> {
  if (isMockModeEnabled(options?.useMocks)) {
    const mock = sensitivityMock as unknown as SensitivityResponse;
    return { ...mock, series_type: seriesType };
  }

  const search = new URLSearchParams({ series_type: seriesType });
  return fetchJson<SensitivityResponse>(`/sensitivity?${search.toString()}`, options?.signal);
}

export async function fetchCollectionLog(
  options?: ApiRequestOptions
): Promise<CollectionLogResponse> {
  if (isMockModeEnabled(options?.useMocks)) {
    return collectionLogMock as unknown as CollectionLogResponse;
  }

  return fetchJson<CollectionLogResponse>('/collection/log', options?.signal);
}

export async function fetchSourcesStatus(
  options?: ApiRequestOptions
): Promise<SourcesStatusResponse> {
  if (isMockModeEnabled(options?.useMocks)) {
    return sourcesStatusMock as unknown as SourcesStatusResponse;
  }

  return fetchJson<SourcesStatusResponse>('/sources/status', options?.signal);
}

export async function fetchSyntheticCheck(
  options?: ApiRequestOptions
): Promise<SyntheticCheckResponse> {
  if (isMockModeEnabled(options?.useMocks)) {
    return syntheticCheckMock as unknown as SyntheticCheckResponse;
  }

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
