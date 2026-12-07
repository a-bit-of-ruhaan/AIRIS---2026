import type { Config } from 'tailwindcss';

const config: Config = {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"IBM Plex Sans"', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['"IBM Plex Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      colors: {
        canvas: 'var(--canvas)',
        surface: 'var(--surface)',
        border: 'var(--border)',
        ink: {
          primary: 'var(--ink-primary)',
          secondary: 'var(--ink-secondary)',
          muted: 'var(--ink-muted)',
        },
        series: {
          geks: '#155f9d',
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
