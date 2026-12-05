import React, { useMemo } from 'react';
import type { EChartsOption } from 'echarts';
import type { DecompositionPoint } from '../../api/types';
import { EChartWrapper } from './EChartWrapper';

export interface DecompositionChartProps {
  points: DecompositionPoint[];
}

export const DecompositionChart: React.FC<DecompositionChartProps> = ({ points }) => {
  const option = useMemo<EChartsOption>(() => {
    const periods = points.map((p) => p.period_id);
    const matched = points.map((p) => p.matched_pct_change);
    const composition = points.map((p) => p.composition_pct_effect);
    const naive = points.map((p) => p.naive_pct_change);

    return {
      animationDuration: 250,
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: '#FFFFFF',
        borderColor: '#CBD5E1',
        borderWidth: 1,
        textStyle: { color: '#0F172A', fontSize: 12 },
      },
      legend: {
        top: 0,
        left: 0,
        textStyle: { fontSize: 12, color: '#475569' },
        data: [
          'Real Matched Price Change (%)',
          'Fake Composition / Mix Effect (pp)',
          'Naive Mean Period Change (%)',
        ],
      },
      grid: { top: 44, left: 48, right: 20, bottom: 32 },
      xAxis: {
        type: 'category',
        data: periods,
        axisLabel: { color: '#64748B', fontFamily: 'IBM Plex Mono', fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        axisLabel: {
          color: '#64748B',
          fontFamily: 'IBM Plex Mono',
          fontSize: 11,
          formatter: '{value}%',
        },
        splitLine: { lineStyle: { color: '#E2E8F0', type: 'dashed' } },
      },
      series: [
        {
          name: 'Real Matched Price Change (%)',
          type: 'bar',
          stack: 'decomp',
          data: matched,
          itemStyle: { color: '#0B3D91' },
          barMaxWidth: 26,
        },
        {
          name: 'Fake Composition / Mix Effect (pp)',
          type: 'bar',
          stack: 'decomp',
          data: composition,
          itemStyle: { color: '#D97706' },
          barMaxWidth: 26,
        },
        {
          name: 'Naive Mean Period Change (%)',
          type: 'line',
          data: naive,
          symbol: 'circle',
          symbolSize: 6,
          lineStyle: { color: '#94A3B8', width: 2, type: 'dashed' },
          itemStyle: { color: '#64748B' },
        },
      ],
    };
  }, [points]);

  return (
    <EChartWrapper
      option={option}
      height={340}
      ariaLabel="Mix-shift decomposition chart splitting real matched price change from composition effect"
    />
  );
};
