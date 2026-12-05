import React, { useMemo } from 'react';
import type { EChartsOption } from 'echarts';
import type { ContributionItem } from '../../api/types';
import { EChartWrapper } from './EChartWrapper';

export interface ContributionsChartProps {
  items: ContributionItem[];
}

export const ContributionsChart: React.FC<ContributionsChartProps> = ({ items }) => {
  const sorted = useMemo(
    () => [...items].sort((a, b) => a.contribution - b.contribution),
    [items]
  );

  const option = useMemo<EChartsOption>(() => {
    const labels = sorted.map((item) => item.component_label || item.component_id);
    const values = sorted.map((item) => ({
      value: item.contribution,
      itemStyle: {
        color: item.contribution >= 0 ? '#B45309' : '#0D9488',
      },
    }));

    return {
      animationDuration: 250,
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: '#FFFFFF',
        borderColor: '#CBD5E1',
        borderWidth: 1,
        textStyle: { color: '#0F172A', fontSize: 12 },
        formatter: (raw: unknown) => {
          const list = Array.isArray(raw) ? raw : [];
          const first = list[0] as { dataIndex?: number } | undefined;
          const item = first?.dataIndex !== undefined ? sorted[first.dataIndex] : undefined;
          if (!item) return '';
          const sign = item.contribution >= 0 ? '+' : '';
          return `<div style="font-size:12px;line-height:1.5;">
            <div style="font-weight:700;">${item.component_label}</div>
            <div>Weight: <span style="font-family:'IBM Plex Mono',monospace;">${(item.weight * 100).toFixed(1)}%</span></div>
            <div>Index: <span style="font-family:'IBM Plex Mono',monospace;">${item.component_index_prev.toFixed(2)} → ${item.component_index_curr.toFixed(2)}</span></div>
            <div>Contribution: <strong style="font-family:'IBM Plex Mono',monospace;">${sign}${item.contribution.toFixed(2)} pts</strong></div>
          </div>`;
        },
      },
      grid: { top: 20, left: 165, right: 44, bottom: 32 },
      xAxis: {
        type: 'value',
        name: 'Index points',
        nameLocation: 'middle',
        nameGap: 24,
        axisLabel: { color: '#64748B', fontFamily: 'IBM Plex Mono', fontSize: 11 },
        splitLine: { lineStyle: { color: '#E2E8F0', type: 'dashed' } },
      },
      yAxis: {
        type: 'category',
        data: labels,
        axisLine: { lineStyle: { color: '#CBD5E1' } },
        axisLabel: { color: '#0F172A', fontFamily: 'IBM Plex Mono', fontSize: 11 },
      },
      series: [
        {
          type: 'bar',
          data: values,
          barMaxWidth: 24,
          label: {
            show: true,
            position: 'right',
            fontFamily: 'IBM Plex Mono',
            fontSize: 11,
            formatter: (params: { value?: unknown }) => {
              const num = Number(params.value ?? 0);
              return `${num >= 0 ? '+' : ''}${num.toFixed(2)}`;
            },
          },
        },
      ],
    };
  }, [sorted]);

  return (
    <EChartWrapper
      option={option}
      height={Math.max(280, sorted.length * 36 + 70)}
      ariaLabel="Additive movement contribution horizontal bar chart"
    />
  );
};
