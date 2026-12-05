import type { Config } from 'tailwindcss';

const config: Config = {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"IBM Plex Sans"', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['"IBM Plex Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      colors: {
        canvas: '#F8F9FA',
        surface: '#FFFFFF',
        border: '#E2E8F0',
        ink: {
          primary: '#0F172A',
          secondary: '#475569',
          muted: '#64748B',
        },
        series: {
          geks: '#0B3D91',
          tpd: '#0D9488',
          naive: '#94A3B8',
          truth: '#111827',
        },
        grade: {
          aText: '#065F46',
          aBg: '#D1FAE5',
          aBorder: '#6EE7B7',
          bText: '#1E40AF',
          bBg: '#DBEAFE',
          bBorder: '#93C5FD',
          cText: '#92400E',
          cBg: '#FEF3C7',
          cBorder: '#FCD34D',
          dText: '#991B1B',
          dBg: '#FEE2E2',
          dBorder: '#FCA5A5',
        },
      },
    },
  },
  plugins: [],
};

export default config;
