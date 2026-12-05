import React, { useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import {
  Activity,
  BookOpen,
  FlaskConical,
  GitBranch,
  History,
  Menu,
  Scale,
  Server,
  ShieldCheck,
  TrendingUp,
  X,
} from 'lucide-react';
import type { DataOrigin, WeightProvenance } from '../../api/types';
import { isMockModeEnabled } from '../../api/client';
import { OriginBanner } from '../stat/OriginBanner';

export interface NavItem {
  to: string;
  label: string;
  shortDesc: string;
  icon: React.ComponentType<{ className?: string }>;
}

export const NAV_ITEMS: NavItem[] = [
  {
    to: '/',
    label: 'Headline Index',
    shortDesc: 'Main price trend & comparison',
    icon: TrendingUp,
  },
  {
    to: '/movement',
    label: 'Why Did It Move?',
    shortDesc: 'Which routes & airlines drove changes',
    icon: Activity,
  },
  {
    to: '/lineage',
    label: 'Evidence Trail',
    shortDesc: 'Trace numbers to raw ticket quotes',
    icon: GitBranch,
  },
  {
    to: '/quality',
    label: 'Data Quality',
    shortDesc: 'How complete & reliable the data is',
    icon: ShieldCheck,
  },
  {
    to: '/vintages',
    label: 'Revision History',
    shortDesc: 'How numbers updated over time',
    icon: History,
  },
  {
    to: '/sensitivity',
    label: 'Method Checks',
    shortDesc: 'Compare calculation choices',
    icon: Scale,
  },
  {
    to: '/collection',
    label: 'Collection & Rules',
    shortDesc: 'Source health & robots.txt log',
    icon: Server,
  },
  {
    to: '/truth-lab',
    label: 'Synthetic Truth Lab',
    shortDesc: 'Accuracy tests on simulated fares',
    icon: FlaskConical,
  },
  {
    to: '/methodology',
    label: 'How It Works & Exports',
    shortDesc: 'Formulas, limits & downloads',
    icon: BookOpen,
  },
];

export interface AppShellProps {
  dataOrigin?: DataOrigin;
  weightProvenance?: WeightProvenance;
  children: React.ReactNode;
}

export const AppShell: React.FC<AppShellProps> = ({
  dataOrigin,
  weightProvenance = 'illustrative',
  children,
}) => {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const location = useLocation();
  const isTruthLabRoute = location.pathname.startsWith('/truth-lab');
  const effectiveOrigin: DataOrigin = dataOrigin ?? (isTruthLabRoute ? 'synthetic' : 'real');
  const mockMode = isMockModeEnabled();

  return (
    <div className="min-h-screen bg-canvas text-ink-primary">
      {/* Persistent Official Statistical Header */}
      <header className="sticky top-0 z-30 border-b border-border bg-surface">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-2.5 lg:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileNavOpen((prev) => !prev)}
              aria-label="Toggle navigation menu"
              className="inline-flex items-center justify-center rounded border border-border p-1.5 text-ink-secondary hover:bg-slate-50 lg:hidden"
            >
              {mobileNavOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>

            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded bg-[#0B3D91] font-mono text-xs font-bold text-white">
                IN
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-sm font-bold tracking-tight text-ink-primary">
                    AIRIS · Airfare Price Index (India)
                  </span>
                  <span className="hidden rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-ink-secondary sm:inline-block">
                    Official Price Bulletin
                  </span>
                </div>
                <p className="text-[11px] text-ink-muted">
                  Measures real domestic ticket price changes by tracking identical flights over time
                </p>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <OriginBanner
              dataOrigin={effectiveOrigin}
              weightProvenance={weightProvenance}
              compact
            />
            {mockMode ? (
              <span
                data-testid="mock-mode-pill"
                className="rounded border border-slate-300 bg-slate-100 px-2 py-1 font-mono text-[11px] font-medium text-ink-secondary"
              >
                FIXTURE MODE
              </span>
            ) : null}
          </div>
        </div>
      </header>

      <div className="mx-auto flex max-w-[1440px]">
        {/* Desktop Sidebar */}
        <aside
          aria-label="Bulletin sections"
          className="hidden w-64 shrink-0 border-r border-border bg-surface lg:block"
        >
          <nav className="sticky top-[57px] flex h-[calc(100vh-57px)] flex-col justify-between overflow-y-auto px-3 py-4">
            <ul className="space-y-1">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                return (
                  <li key={item.to}>
                    <NavLink
                      to={item.to}
                      end={item.to === '/'}
                      className={({ isActive }) =>
                        `flex items-start gap-2.5 rounded-md border px-3 py-2 text-left transition-colors ${
                          isActive
                            ? 'border-[#0B3D91]/25 bg-[#0B3D91]/5 text-[#0B3D91]'
                            : 'border-transparent text-ink-secondary hover:border-slate-200 hover:bg-slate-50 hover:text-ink-primary'
                        }`
                      }
                    >
                      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
                      <span className="min-w-0">
                        <span className="block text-[13px] font-semibold leading-tight">
                          {item.label}
                        </span>
                        <span className="mt-0.5 block text-[11px] leading-tight text-ink-muted">
                          {item.shortDesc}
                        </span>
                      </span>
                    </NavLink>
                  </li>
                );
              })}
            </ul>

            <div className="mt-6 rounded border border-border bg-canvas p-3 text-[11px] text-ink-secondary">
              <div className="font-semibold text-ink-primary">Data Honesty Promise</div>
              <p className="mt-1 leading-relaxed">
                Runs 100% offline with zero price guessing—missing weeks stay visibly blank instead of being smoothed over.
              </p>
            </div>
          </nav>
        </aside>

        {/* Mobile Drawer */}
        {mobileNavOpen ? (
          <div className="fixed inset-0 z-40 flex lg:hidden">
            <div
              className="fixed inset-0 bg-slate-900/30"
              onClick={() => setMobileNavOpen(false)}
              aria-hidden="true"
            />
            <nav
              aria-label="Mobile bulletin navigation"
              className="relative z-50 w-72 border-r border-border bg-surface p-4"
            >
              <div className="mb-3 flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-ink-muted">
                  Bulletin Views
                </span>
                <button
                  type="button"
                  onClick={() => setMobileNavOpen(false)}
                  aria-label="Close navigation menu"
                  className="rounded p-1 text-ink-secondary hover:bg-slate-100"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <ul className="space-y-1">
                {NAV_ITEMS.map((item) => {
                  const Icon = item.icon;
                  return (
                    <li key={item.to}>
                      <NavLink
                        to={item.to}
                        end={item.to === '/'}
                        onClick={() => setMobileNavOpen(false)}
                        className={({ isActive }) =>
                          `flex items-center gap-2.5 rounded-md border px-3 py-2 text-sm font-medium ${
                            isActive
                              ? 'border-[#0B3D91]/25 bg-[#0B3D91]/5 text-[#0B3D91]'
                              : 'border-transparent text-ink-secondary hover:bg-slate-50'
                          }`
                        }
                      >
                        <Icon className="h-4 w-4 shrink-0" />
                        <span>{item.label}</span>
                      </NavLink>
                    </li>
                  );
                })}
              </ul>
            </nav>
          </div>
        ) : null}

        {/* Main Workspace */}
        <main className="min-w-0 flex-1 px-4 py-6 lg:px-8">{children}</main>
      </div>
    </div>
  );
};
