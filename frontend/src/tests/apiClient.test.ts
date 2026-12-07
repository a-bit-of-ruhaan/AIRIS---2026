import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  ApiClientError,
  fetchCollectionLog,
  fetchContributions,
  fetchIndexSeries,
  fetchQuality,
  fetchSyntheticCheck,
} from '../api/client';

describe('API client', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('requests index data from the backend using the selected query', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ data_origin: 'real', series: [] }), { status: 200 })
    );

    await fetchIndexSeries({ seriesType: 'B', stratum: 'metro_trunk' });

    expect(fetchSpy).toHaveBeenCalledOnce();
    expect(String(fetchSpy.mock.calls[0]?.[0])).toContain(
      '/index?series_type=B&stratum=metro_trunk'
    );
  });

  it('requests contribution and quality values from backend endpoints', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async () =>
      new Response(JSON.stringify({}), { status: 200 })
    );

    await fetchContributions('index/one', 'carrier', '2026-W48');
    await fetchQuality('index/one');

    expect(String(fetchSpy.mock.calls[0]?.[0])).toContain(
      '/index/index%2Fone/contributions?dimension=carrier&period_id=2026-W48'
    );
    expect(String(fetchSpy.mock.calls[1]?.[0])).toContain('/index/index%2Fone/quality');
  });

  it('requests collection and synthetic-lab data from the backend', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async () =>
      new Response(JSON.stringify({}), { status: 200 })
    );

    await fetchCollectionLog();
    await fetchSyntheticCheck();

    expect(String(fetchSpy.mock.calls[0]?.[0])).toContain('/collection/log');
    expect(String(fetchSpy.mock.calls[1]?.[0])).toContain('/synthetic/check');
  });

  it('raises ApiClientError when the backend request fails', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ detail: 'Database offline' }), {
        status: 503,
        headers: { 'Content-Type': 'application/json' },
      })
    );

    await expect(fetchQuality('idx_missing')).rejects.toBeInstanceOf(ApiClientError);
  });
});
