import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  ApiClientError,
  fetchCollectionLog,
  fetchContributions,
  fetchIndexSeries,
  fetchQuality,
  fetchSyntheticCheck,
} from '../api/client';

describe('API client mock fallback and typed parsing', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('returns coherent Series A & Series B mock fixtures when useMocks=true', async () => {
    const seriesA = await fetchIndexSeries({ seriesType: 'A' }, { useMocks: true });
    expect(seriesA.data_origin).toBe('real');
    expect(seriesA.series_type).toBe('A');
    expect(seriesA.series.some((p) => p.is_degraded_excluded)).toBe(true);
    expect(seriesA.series.some((p) => p.is_missing_gap)).toBe(true);

    const seriesB = await fetchIndexSeries({ seriesType: 'B' }, { useMocks: true });
    expect(seriesB.series_type).toBe('B');
    expect(seriesB.series.length).toBeGreaterThanOrEqual(2);
  });

  it('reconciles additive contributions and preserves synthetic origin isolation', async () => {
    const contrib = await fetchContributions('idx_A_geks_2026W48', 'route', '2026-W48', {
      useMocks: true,
    });
    expect(Math.abs(contrib.reconciliation_diff)).toBeLessThan(0.01);

    const synth = await fetchSyntheticCheck({ useMocks: true });
    expect(synth.data_origin).toBe('synthetic');
    expect(synth.scenarios).toHaveLength(6);
  });

  it('separates robots_allowed and request_succeeded in collection log mock', async () => {
    const log = await fetchCollectionLog({ useMocks: true });
    const blocked = log.request_logs.find((r) => r.robots_allowed && !r.request_succeeded);
    expect(blocked).toBeDefined();
    expect(blocked?.http_status).toBe(403);
  });

  it('raises ApiClientError when live fetch fails', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ detail: 'Database offline' }), {
        status: 503,
        headers: { 'Content-Type': 'application/json' },
      })
    );

    await expect(fetchQuality('idx_missing', { useMocks: false })).rejects.toBeInstanceOf(
      ApiClientError
    );
  });
});
