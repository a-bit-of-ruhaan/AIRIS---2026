import React, { useMemo } from 'react';
import type { EChartsOption } from 'echarts';
import type { SyntheticSeriesPoint } from '../../api/types';
import { EChartWrapper } from './EChartWrapper';

export interface TruthLabChartProps {
  series: SyntheticSeriesPoint[];
}

export const TruthLabChart: React.FC<TruthLabChartProps> = ({ series }) => {
  const option = useMemo<EChartsOption>(() => {
    const periods = series.map((p) => p.period_id);
    return {
      animationDuration: 220,
      tooltip: {
        trigger: 'axis',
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
          'Known True Index',
          'GEKS-Jevons',
          'TPD (Second Estimator)',
          'Naive Mean (Not fit for use)',
        ],
      },
      grid: { top: 44, left: 52, right: 24, bottom: 32 },
      xAxis: {
        type: 'category',
        data: periods,
        axisLabel: { color: '#64748B', fontFamily: 'IBM Plex Mono', fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        scale: true,
        axisLabel: { color: '#64748B', fontFamily: 'IBM Plex Mono', fontSize: 11 },
        splitLine: { lineStyle: { color: '#E2E8F0', type: 'dashed' } },
      },
      series: [
        {
          name: 'Known True Index',
          type: 'line',
          data: series.map((p) => p.true_index),
          connectNulls: false,
          symbol: 'none',
          lineStyle: { color: '#111827', width: 2.5, type: 'dotted' },
          itemStyle: { color: '#111827' },
        },
        {
          name: 'GEKS-Jevons',
          type: 'line',
          data: series.map((p) => p.geks_jevons),
          connectNulls: false,
          symbol: 'circle',
          symbolSize: 6,
          lineStyle: { color: '#155f9d', width: 2.5 },
          itemStyle: { color: '#155f9d' },
        },
        {
          name: 'TPD (Second Estimator)',
          type: 'line',
          data: series.map((p) => p.tpd),
          connectNulls: false,
          symbol: 'diamond',
          symbolSize: 5,
          lineStyle: { color: '#0D9488', width: 2 },
          itemStyle: { color: '#0D9488' },
        },
        {
          name: 'Naive Mean (Not fit for use)',
          type: 'line',
          data: series.map((p) => p.naive_mean),
          connectNulls: false,
          symbol: 'circle',
          symbolSize: 4,
          lineStyle: { color: '#94A3B8', width: 1.75, type: 'dashed' },
          itemStyle: { color: '#94A3B8' },
        },
      ],
    };
  }, [series]);

  return (
    <EChartWrapper
      option={option}
      height={360}
      ariaLabel="Synthetic Truth Lab recovery chart comparing Known True Index, GEKS-Jevons, TPD, and Naive Mean"
    />
  );
};
