import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { GradeBadge } from '../components/stat/GradeBadge';
import { OriginBanner } from '../components/stat/OriginBanner';
import { QualityPage } from '../pages/QualityPage';

describe('Statistical UI components', () => {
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
      'DATA ORIGIN: REAL COLLECTION'
    );
    expect(screen.getByTestId('weight-provenance-tag')).toHaveTextContent(
      'Weights: Illustrative (non-DGCA)'
    );

    rerender(<OriginBanner dataOrigin="synthetic" weightProvenance="illustrative" />);
    expect(screen.getByTestId('origin-pill-synthetic')).toHaveTextContent(
      'SYNTHETIC TRUTH LAB — NOT REAL FARES'
    );
  });

  it('highlights worst binding component on QualityPage in mock mode', async () => {
    // Force mock mode env for component render test
    import.meta.env.VITE_USE_MOCKS = 'true';
    render(
      <MemoryRouter initialEntries={['/quality?index_id=idx_A_geks_2026W48']}>
        <QualityPage />
      </MemoryRouter>
    );

    const badge = await screen.findByTestId('worst-component-badge');
    expect(badge).toHaveTextContent('Sets overall grade (worst-of rule — no averaging)');
    const thinCard = screen.getByTestId('quality-component-thin_cell_share');
    expect(thinCard).toHaveTextContent('16.0%');
  });
});
