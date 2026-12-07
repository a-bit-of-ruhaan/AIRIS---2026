import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { GradeBadge } from '../components/stat/GradeBadge';
import { OriginBanner } from '../components/stat/OriginBanner';
import { QualityPage } from '../pages/QualityPage';
import qualityMock from '../api/mocks/quality.json';

describe('Statistical UI components', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renders GradeBadge inline with grade and explicit one-line reason', () => {
    render(
      <GradeBadge
        grade="B"
        reason="Thin-cell share 0.16 exceeds Grade A cutoff (<= 0.10)."
        showLabel
      />
    );
    expect(screen.getByTestId('coverage-grade-badge')).toHaveTextContent('Grade B');
    expect(
      screen.getByText('Thin-cell share 0.16 exceeds Grade A cutoff (<= 0.10).')
    ).toBeInTheDocument();
  });

  it('renders REAL vs SYNTHETIC origin banners and illustrative weight tag', () => {
    const { rerender } = render(
      <OriginBanner dataOrigin="real" weightProvenance="illustrative" />
    );
    expect(screen.getByTestId('origin-pill-real')).toHaveTextContent(
      'Data origin: Real collection'
    );
    expect(screen.getByTestId('weight-provenance-tag')).toHaveTextContent(
      'Weights: Illustrative (not DGCA)'
    );

    rerender(<OriginBanner dataOrigin="synthetic" weightProvenance="illustrative" />);
    expect(screen.getByTestId('origin-pill-synthetic')).toHaveTextContent(
      'Synthetic data · not real fares'
    );
  });

  it('renders the backend quality response on QualityPage', async () => {
    const quality = Object.values(qualityMock.by_index_id)[0];
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify(quality), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    );
    render(
      <MemoryRouter initialEntries={['/quality?index_id=idx_A_geks_2026W48']}>
        <QualityPage />
      </MemoryRouter>
    );

    const badge = await screen.findByTestId('worst-component-badge');
    expect(badge).toHaveTextContent('Sets the grade: the weakest part of the data');
    const thinCard = screen.getByTestId('quality-component-thin_cell_share');
    expect(thinCard).toHaveTextContent('16.0%');
  });
});
