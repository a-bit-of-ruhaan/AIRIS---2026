import React, { useMemo } from 'react';
import type { EChartsOption } from 'echarts';
import type { SensitivityPoint, SensitivityTab } from '../../api/types';
import { EChartWrapper } from './EChartWrapper';

export interface SensitivityChartProps {
  points: SensitivityPoint[];
  tab: SensitivityTab;
}

export const SensitivityChart: React.FC<SensitivityChartProps> = ({ points, tab }) => {
  const option = useMemo<EChartsOption>(() => {
    const categories = points.map((p) => p.period_id);

    const seriesList: EChartsOption['series'] =
      tab === 'price_concept'
        ? [
            {
              name: 'All-Inclusive Fare (Published)',
              type: 'line',
              data: points.map((p) => p.all_inclusive),
              connectNulls: false,
              lineStyle: { color: '#0B3D91', width: 2.5 },
              itemStyle: { color: '#0B3D91' },
            },
            {
              name: 'Base Fare Only (Excl. UDF/ASF/GST)',
              type: 'line',
              data: points.map((p) => p.base_fare),
              connectNulls: false,
              lineStyle: { color: '#D97706', width: 2, type: 'dashed' },
              itemStyle: { color: '#D97706' },
            },
          ]
        : tab === 'splice_method'
          ? [
              {
                name: 'Mean Splice (Published)',
                type: 'line',
                data: points.map((p) => p.mean_splice),
                connectNulls: false,
                lineStyle: { color: '#0B3D91', width: 2.5 },
                itemStyle: { color: '#0B3D91' },
              },
              {
                name: 'Movement Splice',
                type: 'line',
                data: points.map((p) => p.movement_splice),
                connectNulls: false,
                lineStyle: { color: '#0D9488', width: 2 },
                itemStyle: { color: '#0D9488' },
              },
              {
                name: 'Window Splice',
                type: 'line',
                data: points.map((p) => p.window_splice),
                connectNulls: false,
                lineStyle: { color: '#64748B', width: 1.75, type: 'dashed' },
                itemStyle: { color: '#64748B' },
              },
            ]
          : [
              {
                name: 'GEKS-Jevons (Published)',
                type: 'line',
                data: points.map((p) => p.geks_jevons),
                connectNulls: false,
                lineStyle: { color: '#0B3D91', width: 2.5 },
                itemStyle: { color: '#0B3D91' },
              },
              {
                name: 'TPD (Second Estimator)',
                type: 'line',
                data: points.map((p) => p.tpd),
                connectNulls: false,
                lineStyle: { color: '#0D9488', width: 2 },
                itemStyle: { color: '#0D9488' },
              },
            ];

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
      },
      grid: { top: 44, left: 52, right: 24, bottom: 32 },
      xAxis: {
        type: 'category',
        data: categories,
        axisLabel: { color: '#64748B', fontFamily: 'IBM Plex Mono', fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        scale: true,
        axisLabel: { color: '#64748B', fontFamily: 'IBM Plex Mono', fontSize: 11 },
        splitLine: { lineStyle: { color: '#E2E8F0', type: 'dashed' } },
      },
      series: seriesList,
    };
  }, [points, tab]);

  return (
    <EChartWrapper
      option={option}
      height={350}
      ariaLabel="Sensitivity comparison chart"
    />
  );
};
