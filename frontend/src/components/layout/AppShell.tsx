import React, { useCallback, useEffect, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import {
  Activity, BookOpen, Check, ChevronLeft, ChevronRight, FlaskConical, GitBranch,
  History, Menu, Moon, Scale, Server, ShieldCheck, Sun, TrendingUp, X,
} from 'lucide-react';
import { OriginBanner } from '../stat/OriginBanner';
import { TrustMetadataContext, type TrustMetadata } from './PageHeader';

export interface NavItem {
  to: string;
  label: string;
  shortDesc: string;
  icon: React.ComponentType<{ className?: string }>;
}

export const NAV_ITEMS: NavItem[] = [
  { to: '/', label: 'Headline Index', shortDesc: 'Main price trend', icon: TrendingUp },
  { to: '/movement', label: 'Why Did It Move?', shortDesc: 'Routes and airlines', icon: Activity },
  { to: '/lineage', label: 'Evidence Trail', shortDesc: 'From index to ticket', icon: GitBranch },
  { to: '/quality', label: 'Data Quality', shortDesc: 'Coverage and confidence', icon: ShieldCheck },
  { to: '/vintages', label: 'Revision History', shortDesc: 'Changes to published values', icon: History },
  { to: '/sensitivity', label: 'Method Checks', shortDesc: 'Compare calculation methods', icon: Scale },
  { to: '/collection', label: 'Collection & Rules', shortDesc: 'Collection and source health', icon: Server },
  { to: '/truth-lab', label: 'Synthetic Truth Lab', shortDesc: 'Tests using simulated data', icon: FlaskConical },
  { to: '/methodology', label: 'How It Works & Exports', shortDesc: 'Methods, limits and downloads', icon: BookOpen },
];

const NAV_GROUPS = [
  { label: 'Overview', paths: ['/'] },
  { label: 'Evidence', paths: ['/movement', '/lineage', '/quality', '/vintages'] },
  { label: 'Method', paths: ['/sensitivity', '/collection'] },
  { label: 'Tools', paths: ['/truth-lab', '/methodology'] },
];

const TOUR_STEPS = [
  { title: 'The index', text: 'Start with the headline number and its week-to-week change. Each published value carries its confidence grade and status.' },
  { title: 'The chart', text: 'Compare the main index, a second method, and a simple average. Blank weeks are not filled in.' },
  { title: 'The grade', text: 'The A–D grade shows how much supporting data is available. The reason is shown beside the grade.' },
  { title: 'The evidence trail', text: 'Follow a published number to the flight groups and collected ticket quotes behind it.' },
];

export interface AppShellProps {
  children: React.ReactNode;
}

export const AppShell: React.FC<AppShellProps> = ({ children }) => {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [darkMode, setDarkMode] = useState(() => localStorage.getItem('airis-theme') === 'dark');
  const [tourStep, setTourStep] = useState<number | null>(null);
  const [storedTrustMetadata, setStoredTrustMetadata] = useState<TrustMetadata & { pathname: string }>({ pathname: '' });
  const location = useLocation();
  const updateTrustMetadata = useCallback((metadata: TrustMetadata) => {
    setStoredTrustMetadata({ ...metadata, pathname: location.pathname });
  }, [location.pathname]);
  const trustMetadata: TrustMetadata = storedTrustMetadata.pathname === location.pathname
    ? storedTrustMetadata
    : {};

  useEffect(() => {
    document.documentElement.classList.toggle('dark', darkMode);
    localStorage.setItem('airis-theme', darkMode ? 'dark' : 'light');
  }, [darkMode]);

  useEffect(() => {
    if (!localStorage.getItem('airis-tour-seen')) setTourStep(0);
  }, []);

  const finishTour = () => {
    localStorage.setItem('airis-tour-seen', 'true');
    setTourStep(null);
  };

  const navContent = (
    <div className="space-y-5">
      {NAV_GROUPS.map((group) => (
        <div key={group.label}>
          <p className="mb-1.5 px-3 text-[11px] font-semibold uppercase tracking-wide text-ink-muted">
            {collapsed ? group.label.slice(0, 1) : group.label}
          </p>
          <ul className="space-y-1">
            {NAV_ITEMS.filter((item) => group.paths.includes(item.to)).map((item) => {
              const Icon = item.icon;
              return (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    end={item.to === '/'}
                    title={collapsed ? item.label : undefined}
                    onClick={() => setMobileNavOpen(false)}
                    className={({ isActive }) =>
                      `relative flex items-center gap-3 rounded-lg border px-3 py-2.5 transition-colors ${
                        isActive
                          ? 'border-sky-200 bg-sky-50 text-[#155f9d] dark:border-slate-600 dark:bg-slate-700 dark:text-blue-100'
                          : 'border-transparent text-ink-secondary hover:bg-slate-100 dark:hover:bg-slate-700'
                      }`
                    }
                  >
                    {({ isActive }) => (
                      <>
                        {isActive && <span className="absolute inset-y-2 left-0 w-1 rounded-r bg-[#269be8]" />}
                        <Icon className="h-[18px] w-[18px] shrink-0" aria-hidden="true" />
                        {!collapsed && <span className="min-w-0">
                          <span className="block text-[13px] font-semibold leading-tight">{item.label}</span>
                          <span className="mt-1 block text-[11px] leading-tight text-ink-muted">{item.shortDesc}</span>
                        </span>}
                      </>
                    )}
                  </NavLink>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </div>
  );

  return (
    <TrustMetadataContext.Provider value={{ updateTrustMetadata }}>
    <div className="min-h-screen bg-canvas text-ink-primary">
      <header className="sticky top-0 z-30 border-b border-border bg-surface/95 backdrop-blur">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-3 lg:px-7">
          <div className="flex items-center gap-3">
            <button type="button" onClick={() => setMobileNavOpen((prev) => !prev)} aria-label="Toggle navigation menu" className="rounded-lg border border-border p-2 text-ink-secondary hover:bg-canvas lg:hidden">
              {mobileNavOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#155f9d] text-white shadow-sm">
              <span className="text-sm font-bold tracking-tight">A</span>
            </div>
            <div>
              <div className="flex items-baseline gap-2">
                <span className="text-base font-bold tracking-tight">AIRIS</span>
                <span className="hidden text-xs text-ink-muted sm:inline">Airfare Price Index · India</span>
              </div>
              <p className="hidden text-[11px] text-ink-secondary md:block">A clear measure of domestic airfare price change</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2">
            <div className="hidden items-center gap-3 rounded-xl border border-border bg-canvas/70 px-3 py-2 2xl:flex">
              {trustMetadata.dataOrigin
                ? <OriginBanner dataOrigin={trustMetadata.dataOrigin} weightProvenance={trustMetadata.weightProvenance} compact />
                : <span className="text-xs text-ink-muted">Data source details appear when the API responds.</span>}
              <span className="h-5 border-l border-border" />
              <span className="text-[11px] text-ink-secondary">Status per value · update time per release</span>
            </div>
            <button type="button" onClick={() => setTourStep(0)} className="hidden rounded-lg border border-border px-3 py-2 text-xs font-semibold text-ink-secondary hover:bg-canvas sm:inline-flex">
              How to read this page
            </button>
            <button type="button" onClick={() => setDarkMode((value) => !value)} aria-label={darkMode ? 'Switch to light mode' : 'Switch to dark mode'} className="rounded-lg border border-border p-2 text-ink-secondary hover:bg-canvas">
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </div>
        <div className="border-t border-border bg-canvas px-4 py-2 2xl:hidden">
          {trustMetadata.dataOrigin
            ? <OriginBanner dataOrigin={trustMetadata.dataOrigin} weightProvenance={trustMetadata.weightProvenance} compact />
            : <span className="text-xs text-ink-muted">Data source details appear when the API responds.</span>}
          <span className="ml-1 text-[11px] text-ink-secondary">Status per value · update time per release</span>
        </div>
      </header>

      <div className="mx-auto flex max-w-[1440px]">
        <aside aria-label="Dashboard sections" className={`hidden shrink-0 border-r border-border bg-surface transition-[width] duration-200 lg:block ${collapsed ? 'w-[76px]' : 'w-[252px]'}`}>
          <nav className="sticky top-[73px] flex h-[calc(100vh-73px)] flex-col justify-between overflow-y-auto px-3 py-5">
            <div>{navContent}</div>
            <div className="mt-5">
              {!collapsed && <div className="rounded-xl border border-border bg-canvas p-3.5 text-xs text-ink-secondary">
                <div className="flex items-center gap-2 font-semibold text-ink-primary"><ShieldCheck className="h-4 w-4 text-[#087a55]" /> Data honesty promise</div>
                <p className="mt-2 leading-relaxed">No price guessing. Missing weeks stay blank and excluded bad runs remain visible.</p>
              </div>}
              <button type="button" onClick={() => setCollapsed((value) => !value)} aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} className="mt-3 flex w-full items-center justify-center rounded-lg border border-border p-2 text-ink-muted hover:bg-canvas">
                {collapsed ? <ChevronRight className="h-4 w-4" /> : <><ChevronLeft className="h-4 w-4" /><span className="ml-1 text-xs">Collapse</span></>}
              </button>
            </div>
          </nav>
        </aside>

        {mobileNavOpen && <div className="fixed inset-0 z-40 lg:hidden">
          <button type="button" aria-label="Close navigation" onClick={() => setMobileNavOpen(false)} className="absolute inset-0 bg-slate-950/40" />
          <nav aria-label="Mobile dashboard navigation" className="relative z-10 h-full w-[min(320px,86vw)] overflow-y-auto border-r border-border bg-surface p-4">
            <div className="mb-4 flex items-center justify-between">
              <span className="font-semibold">Dashboard</span>
              <button type="button" onClick={() => setMobileNavOpen(false)} aria-label="Close navigation menu" className="rounded-lg p-2 hover:bg-canvas"><X className="h-4 w-4" /></button>
            </div>
            {navContent}
          </nav>
        </div>}

        <main className="min-w-0 flex-1 px-4 py-6 lg:px-8 lg:py-8">
          <div className="app-enter">{children}</div>
        </main>
      </div>

      {tourStep !== null && <div role="dialog" aria-modal="true" aria-labelledby="tour-title" className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/45 p-4">
        <section className="stat-card w-full max-w-md p-6">
          <div className="mb-3 flex items-center justify-between">
            <span className="text-xs font-semibold text-ink-muted">Quick tour · {tourStep + 1} of {TOUR_STEPS.length}</span>
            <button type="button" aria-label="Close quick tour" onClick={finishTour} className="rounded-md p-1 text-ink-muted hover:bg-canvas"><X className="h-4 w-4" /></button>
          </div>
          <h2 id="tour-title" className="text-xl font-bold">{TOUR_STEPS[tourStep]?.title}</h2>
          <p className="mt-2 text-sm leading-relaxed text-ink-secondary">{TOUR_STEPS[tourStep]?.text}</p>
          <div className="mt-6 flex items-center justify-between">
            <button type="button" onClick={finishTour} className="text-sm font-medium text-ink-muted hover:text-ink-primary">Skip tour</button>
            <button type="button" onClick={() => tourStep === TOUR_STEPS.length - 1 ? finishTour() : setTourStep(tourStep + 1)} className="inline-flex items-center gap-2 rounded-lg bg-[#155f9d] px-4 py-2 text-sm font-semibold text-white hover:bg-[#104d83]">
              {tourStep === TOUR_STEPS.length - 1 ? <><Check className="h-4 w-4" /> Finish</> : <>Next <ChevronRight className="h-4 w-4" /></>}
            </button>
          </div>
        </section>
      </div>}
    </div>
    </TrustMetadataContext.Provider>
  );
};
