import React, { useEffect, useMemo, useState } from 'react';
import type { ECElementEvent, EChartsOption } from 'echarts';
import type { IndexPoint } from '../../api/types';
import { EChartWrapper } from './EChartWrapper';

export interface HeadlineChartProps {
  points: IndexPoint[];
  selectedPeriodId?: string | null;
  onSelectPeriod?: (point: IndexPoint) => void;
}

const escapeHtml = (value: string) => value.replace(/[&<>"']/g, (character) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[character] ?? character));

export const HeadlineChart: React.FC<HeadlineChartProps> = ({
  points,
  selectedPeriodId,
  onSelectPeriod,
}) => {
  const [darkMode, setDarkMode] = useState(() => document.documentElement.classList.contains('dark'));

  useEffect(() => {
    const observer = new MutationObserver(() => setDarkMode(document.documentElement.classList.contains('dark')));
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
    return () => observer.disconnect();
  }, []);

  const option = useMemo<EChartsOption>(() => {
    const palette = darkMode
      ? { text: '#b0bfd3', strong: '#e8eef8', grid: '#304158', tooltip: '#1d2c42', main: '#6bb8ff', secondary: '#57d0b1', naive: '#9eacc0', fill: 'rgba(107, 184, 255, .16)' }
      : { text: '#526a83', strong: '#142a42', grid: '#e3eef8', tooltip: '#ffffff', main: '#155f9d', secondary: '#0b806f', naive: '#8794a8', fill: 'rgba(38, 155, 232, .20)' };
    const categories = points.map((point) => point.period_id);
    const validBand = points.map((point) => point.value !== null && point.naive_value !== null);
    const bandBase = points.map((point, index) => validBand[index] ? Math.min(point.value!, point.naive_value!) : null);
    const bandSpread = points.map((point, index) => validBand[index] ? Math.abs(point.naive_value! - point.value!) : null);
    const excludedAreas = points
      .map((point, index) => ({ point, index }))
      .filter(({ point }) => point.is_degraded_excluded)
      .map(({ point, index }) => [
        {
          name: 'Excluded bad run',
          xAxis: categories[Math.max(index - 1, 0)] ?? point.period_id,
          itemStyle: { color: 'rgba(180, 35, 50, 0.13)', borderColor: '#dc6872', borderWidth: 1 },
          label: {
            show: true,
            position: 'insideTop' as const,
            formatter: 'Excluded bad run',
            color: darkMode ? '#ffc0c7' : '#8f1d2b',
            fontSize: 10,
            fontFamily: 'IBM Plex Sans',
            backgroundColor: darkMode ? '#40242b' : '#fff5f5',
            padding: [4, 7],
            borderRadius: 5,
          },
        },
        { xAxis: categories[Math.min(index + 1, categories.length - 1)] ?? point.period_id },
      ]);
    const missingAreas = points
      .map((point, index) => ({ point, index }))
      .filter(({ point }) => point.is_missing_gap)
      .map(({ point, index }) => [
        {
          name: 'No data collected',
          xAxis: categories[Math.max(index - 1, 0)] ?? point.period_id,
          itemStyle: { color: 'rgba(100, 116, 139, 0.08)', borderColor: '#aab5c4', borderWidth: 1, borderType: 'dashed' as const },
          label: {
            show: true,
            position: 'insideBottom' as const,
            formatter: 'No data collected',
            color: darkMode ? '#d0d9e7' : '#52627a',
            fontSize: 10,
            fontFamily: 'IBM Plex Sans',
            backgroundColor: darkMode ? '#27364a' : '#f5f7fa',
            padding: [4, 7],
            borderRadius: 5,
          },
        },
        { xAxis: categories[Math.min(index + 1, categories.length - 1)] ?? point.period_id },
      ]);

    return {
      animationDuration: 220,
      animationEasing: 'cubicOut',
      textStyle: { fontFamily: 'IBM Plex Sans, sans-serif', color: palette.text },
      tooltip: {
        trigger: 'axis',
        backgroundColor: palette.tooltip,
        borderColor: palette.grid,
        borderWidth: 1,
        padding: 12,
        textStyle: { color: palette.strong, fontSize: 12 },
        extraCssText: 'border-radius:12px;box-shadow:0 10px 28px rgba(20,33,61,.16);',
        formatter: (rawParams: unknown) => {
          const list = Array.isArray(rawParams) ? rawParams : [];
          const first = list[0] as { dataIndex?: number } | undefined;
          const point = points[first?.dataIndex ?? -1];
          if (!point) return '';
          const period = escapeHtml(point.period_label ?? point.period_id);
          if (point.value === null) {
            const reason = point.is_degraded_excluded ? 'Excluded because this collection run was degraded.' : 'No data was collected for this week.';
            return `<div style="font-size:12px;line-height:1.55"><strong>${period}</strong><div style="margin-top:5px">${reason}</div></div>`;
          }
          const val = (value: number | null) => value === null ? 'Not available' : value.toFixed(2);
          return `<div style="min-width:210px;font-size:12px;line-height:1.65">
            <div style="font-weight:700;font-size:13px;margin-bottom:5px">${period}</div>
            <div><span style="color:#155f9d">●</span> Airfare Price Index: <strong>${val(point.value)}</strong></div>
            <div><span style="color:#0b806f">◆</span> Second opinion (TPD): <strong>${val(point.tpd_value)}</strong></div>
            <div><span style="color:#8794a8">╌</span> Simple average — Not fit for use: <strong>${val(point.naive_value)}</strong></div>
            <div style="margin-top:5px;border-top:1px solid #e2e8f0;padding-top:5px">Grade ${escapeHtml(point.coverage_grade)} · ${escapeHtml(point.status.charAt(0).toUpperCase() + point.status.slice(1))}</div>
            <div>${point.matched_obs.toLocaleString()} matching tickets · ${point.contributing_cells} flight groups</div>
            <div style="margin-top:4px;color:#52627a">${escapeHtml(point.grade_reason)}</div>
          </div>`;
        },
      },
      legend: {
        top: 0,
        left: 0,
        itemGap: 18,
        textStyle: { fontSize: 12, color: palette.text },
        data: ['Airfare Price Index', 'Second opinion (TPD)', 'Simple average — Not fit for use'],
        selectedMode: true,
      },
      grid: { top: 48, left: 54, right: 24, bottom: 40 },
      xAxis: {
        type: 'category',
        data: categories,
        axisLine: { lineStyle: { color: palette.grid } },
        axisTick: { show: false },
        axisLabel: { color: palette.text, fontFamily: 'IBM Plex Sans', fontSize: 11, margin: 12 },
      },
      yAxis: {
        type: 'value',
        scale: true,
        splitNumber: 4,
        axisLabel: { color: palette.text, fontFamily: 'IBM Plex Sans', fontSize: 11, margin: 12 },
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: palette.grid, type: 'solid' } },
      },
      series: [
        {
          name: 'Fake inflation area base',
          type: 'line',
          stack: 'fake-inflation',
          data: bandBase,
          connectNulls: false,
          lineStyle: { opacity: 0 },
          symbol: 'none',
          silent: true,
          tooltip: { show: false },
        },
        {
          name: 'Fake inflation',
          type: 'line',
          stack: 'fake-inflation',
          data: bandSpread,
          connectNulls: false,
          lineStyle: { opacity: 0 },
          areaStyle: { color: 'rgba(231, 153, 43, 0.20)' },
          symbol: 'none',
          silent: true,
          tooltip: { show: false },
        },
        {
          name: 'Airfare Price Index',
          type: 'line',
          data: points.map((point, index) => ({
            value: point.value,
            symbolSize: categories[index] === selectedPeriodId ? 10 : 6,
          })),
          smooth: 0.28,
          connectNulls: false,
          symbol: 'circle',
          lineStyle: { color: palette.main, width: 3.2 },
          itemStyle: { color: palette.main, borderColor: darkMode ? '#182538' : '#ffffff', borderWidth: 2 },
          areaStyle: {
            color: {
              type: 'linear',
              x: 0,
              y: 0,
              x2: 0,
              y2: 1,
              colorStops: [{ offset: 0, color: palette.fill }, { offset: 1, color: 'rgba(22, 135, 217, .01)' }],
            },
          },
          markArea: excludedAreas.length ? { silent: true, data: excludedAreas as never } : undefined,
        },
        {
          name: 'Second opinion (TPD)',
          type: 'line',
          data: points.map((point) => point.tpd_value),
          smooth: 0.2,
          connectNulls: false,
          symbol: 'diamond',
          symbolSize: 6,
          lineStyle: { color: palette.secondary, width: 2.4 },
          itemStyle: { color: palette.secondary },
          markArea: missingAreas.length ? { silent: true, data: missingAreas as never } : undefined,
        },
        {
          name: 'Simple average — Not fit for use',
          type: 'line',
          data: points.map((point) => point.naive_value),
          smooth: 0.18,
          connectNulls: false,
          symbol: 'circle',
          symbolSize: 4,
          lineStyle: { color: palette.naive, width: 2, type: 'dashed' },
          itemStyle: { color: palette.naive },
        },
      ],
    };
  }, [darkMode, points, selectedPeriodId]);

  const handleClick = (params: ECElementEvent) => {
    if (!onSelectPeriod || typeof params.dataIndex !== 'number') return;
    const point = points[params.dataIndex];
    if (point && point.value !== null) onSelectPeriod(point);
  };

  return <EChartWrapper option={option} height={390} onPointClick={handleClick} ariaLabel="Weekly airfare index chart showing the main index, second opinion, and a simple average that is not fit for use" />;
};
