import React, { useEffect, useRef } from 'react';
import * as echarts from 'echarts';
import type { ECElementEvent, EChartsOption } from 'echarts';

export interface EChartWrapperProps {
  option: EChartsOption;
  height?: number | string;
  className?: string;
  onPointClick?: (params: ECElementEvent) => void;
  ariaLabel?: string;
}

export const EChartWrapper: React.FC<EChartWrapperProps> = ({
  option,
  height = 380,
  className = '',
  onPointClick,
  ariaLabel = 'Statistical chart',
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const clickHandlerRef = useRef<((params: ECElementEvent) => void) | undefined>(onPointClick);
  clickHandlerRef.current = onPointClick;

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const instance = echarts.init(el, undefined, { renderer: 'canvas' });
    chartRef.current = instance;

    const handleClick = (params: ECElementEvent) => {
      clickHandlerRef.current?.(params);
    };
    instance.on('click', handleClick);

    const observer = new ResizeObserver(() => {
      instance.resize();
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
      instance.off('click', handleClick);
      instance.dispose();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    chartRef.current?.setOption(option, { notMerge: true, lazyUpdate: false });
  }, [option]);

  return (
    <div
      ref={containerRef}
      role="img"
      aria-label={ariaLabel}
      className={`w-full ${className}`}
      style={{ height: typeof height === 'number' ? `${height}px` : height }}
    />
  );
};
