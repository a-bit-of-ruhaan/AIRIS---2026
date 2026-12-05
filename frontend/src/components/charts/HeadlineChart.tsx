import React, { useMemo } from 'react';
import type { ECElementEvent, EChartsOption } from 'echarts';
import type { IndexPoint } from '../../api/types';
import { EChartWrapper } from './EChartWrapper';

export interface HeadlineChartProps {
  points: IndexPoint[];
  selectedPeriodId?: string | null;
  onSelectPeriod?: (point: IndexPoint) => void;
}

export const HeadlineChart: React.FC<HeadlineChartProps> = ({
  points,
  selectedPeriodId,
  onSelectPeriod,
}) => {
  const option = useMemo<EChartsOption>(() => {
    const categories = points.map((p) => p.period_id);
    const geksData = points.map((p) => p.value);
    const tpdData = points.map((p) => p.tpd_value);
    const naiveData = points.map((p) => p.naive_value);

    // Shaded mix-shift band between GEKS-Jevons (lower bound) and Naive Mean (upper bound)
    // Implemented via stacked base + positive delta area while preserving connectNulls: false
    const bandBase = points.map((p) =>
      p.value !== null && p.naive_value !== null ? Math.min(p.value, p.naive_value) : null
    );
    const bandSpread = points.map((p) =>
      p.value !== null && p.naive_value !== null ? Math.abs(p.naive_value - p.value) : null
    );

    const degradedAreas = points
      .filter((p) => p.is_degraded_excluded)
      .map(
        (p) =>
          [
            {
              name: 'Degraded run excluded',
              xAxis: p.period_id,
              itemStyle: {
                color: 'rgba(153, 27, 27, 0.12)',
                borderColor: '#FCA5A5',
                borderWidth: 1,
                borderType: 'dashed' as const,
              },
              label: {
                show: true,
                position: 'insideTop' as const,
                formatter: 'Degraded run excluded',
                color: '#991B1B',
                fontSize: 10,
                fontFamily: 'IBM Plex Mono',
              },
            },
            { xAxis: p.period_id },
          ] as [{ name: string; xAxis: string; itemStyle: Record<string, unknown>; label: Record<string, unknown> }, { xAxis: string }]
      );

    const missingMarkLines = points
      .filter((p) => p.is_missing_gap)
      .map((p) => ({
        xAxis: p.period_id,
        lineStyle: { color: '#CBD5E1', type: 'dotted' as const, width: 1.5 },
        label: {
          show: true,
          position: 'insideEndTop' as const,
          formatter: 'Missing gap',
          color: '#64748B',
          fontSize: 10,
          fontFamily: 'IBM Plex Mono',
        },
      }));

    return {
      animationDuration: 250,
      textStyle: {
        fontFamily: 'IBM Plex Sans, sans-serif',
        color: '#0F172A',
      },
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#FFFFFF',
        borderColor: '#CBD5E1',
        borderWidth: 1,
        textStyle: { color: '#0F172A', fontSize: 12 },
        formatter: (rawParams: unknown) => {
          const list = Array.isArray(rawParams) ? rawParams : [];
          const first = list[0] as { dataIndex?: number } | undefined;
          const idx = first?.dataIndex ?? -1;
          const pt = points[idx];
          if (!pt) return '';
          if (pt.value === null) {
            return `<div style="font-family:'IBM Plex Mono',monospace;font-size:12px;">
              <strong>${pt.period_id}</strong><br/>
              <span style="color:#991B1B;">${pt.is_degraded_excluded ? 'Degraded run excluded' : 'Missing period (unbridged)'}</span><br/>
              <span style="color:#475569;font-family:'IBM Plex Sans',sans-serif;">${pt.grade_reason}</span>
            </div>`;
          }
          const gap = pt.naive_value !== null ? (pt.naive_value - pt.value).toFixed(2) : 'N/A';
          return `<div style="font-size:12px;line-height:1.5;">
            <div style="font-family:'IBM Plex Mono',monospace;font-weight:700;">${pt.period_id} · Grade ${pt.coverage_grade} (${pt.status})</div>
            <div><span style="color:#0B3D91;">■</span> GEKS-Jevons: <strong style="font-family:'IBM Plex Mono',monospace;">${pt.value.toFixed(2)}</strong></div>
            <div><span style="color:#0D9488;">■</span> TPD: <strong style="font-family:'IBM Plex Mono',monospace;">${pt.tpd_value !== null ? pt.tpd_value.toFixed(2) : 'N/A'}</strong></div>
            <div><span style="color:#94A3B8;">---</span> Naive Mean (Not fit for use): <strong style="font-family:'IBM Plex Mono',monospace;">${pt.naive_value !== null ? pt.naive_value.toFixed(2) : 'N/A'}</strong></div>
            <div style="color:#92400E;">Mix-shift gap: <strong style="font-family:'IBM Plex Mono',monospace;">${gap} pts</strong></div>
            <div style="margin-top:4px;color:#475569;font-size:11px;">Click point to inspect lineage or movement</div>
          </div>`;
        },
      },
      legend: {
        top: 0,
        left: 0,
        itemGap: 18,
        textStyle: { fontSize: 12, color: '#475569' },
        data: ['GEKS-Jevons (Published)', 'TPD (Second Estimator)', 'Naive Mean (Not fit for use)'],
      },
      grid: {
        top: 48,
        left: 52,
        right: 24,
        bottom: 36,
      },
      xAxis: {
        type: 'category',
        data: categories,
        axisLine: { lineStyle: { color: '#CBD5E1' } },
        axisLabel: {
          color: '#64748B',
          fontFamily: 'IBM Plex Mono',
          fontSize: 11,
        },
      },
      yAxis: {
        type: 'value',
        scale: true,
        axisLabel: {
          color: '#64748B',
          fontFamily: 'IBM Plex Mono',
          fontSize: 11,
        },
        splitLine: { lineStyle: { color: '#E2E8F0', type: 'dashed' } },
      },
      series: [
        {
          name: 'MixShiftBase',
          type: 'line',
          stack: 'mix_gap',
          data: bandBase,
          connectNulls: false,
          lineStyle: { opacity: 0 },
          symbol: 'none',
          silent: true,
          tooltip: { show: false },
        },
        {
          name: 'Mix-Shift Gap',
          type: 'line',
          stack: 'mix_gap',
          data: bandSpread,
          connectNulls: false,
          lineStyle: { opacity: 0 },
          areaStyle: { color: 'rgba(217, 119, 6, 0.12)' },
          symbol: 'none',
          silent: true,
          tooltip: { show: false },
        },
        {
          name: 'GEKS-Jevons (Published)',
          type: 'line',
          data: geksData.map((v, i) => ({
            value: v,
            symbolSize: categories[i] === selectedPeriodId ? 10 : 6,
          })),
          connectNulls: false,
          symbol: 'circle',
          lineStyle: { color: '#0B3D91', width: 2.5 },
          itemStyle: { color: '#0B3D91' },
          markArea: degradedAreas.length > 0 ? { silent: true, data: degradedAreas } : undefined,
          markLine: missingMarkLines.length > 0 ? { symbol: 'none', silent: true, data: missingMarkLines } : undefined,
        },
        {
          name: 'TPD (Second Estimator)',
          type: 'line',
          data: tpdData,
          connectNulls: false,
          symbol: 'diamond',
          symbolSize: 6,
          lineStyle: { color: '#0D9488', width: 2 },
          itemStyle: { color: '#0D9488' },
        },
        {
          name: 'Naive Mean (Not fit for use)',
          type: 'line',
          data: naiveData,
          connectNulls: false,
          symbol: 'circle',
          symbolSize: 4,
          lineStyle: { color: '#94A3B8', width: 1.75, type: 'dashed' },
          itemStyle: { color: '#94A3B8' },
        },
      ],
    };
  }, [points, selectedPeriodId]);

  const handleClick = (params: ECElementEvent) => {
    if (!onSelectPeriod || typeof params.dataIndex !== 'number') return;
    const pt = points[params.dataIndex];
    if (pt && pt.value !== null) {
      onSelectPeriod(pt);
    }
  };

  return (
    <EChartWrapper
      option={option}
      height={390}
      onPointClick={handleClick}
      ariaLabel="Headline Airfare Price Index chart comparing GEKS-Jevons, TPD, and Naive Mean"
    />
  );
};
