import { NavLink } from 'react-router-dom';
import { X, Zap } from 'lucide-react';
import {
  ENGINE_BADGE_ICON,
  NAV_ROUTES,
  NAV_SECTION_LABELS,
  type NavRouteItem,
} from '../../config/navigation';
import { useGlobalFilters } from '../../context/FiltersContext';

interface SidebarProps {
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

const SECTION_ORDER: NavRouteItem['section'][] = [
  'overview',
  'intelligence',
  'simulation',
  'workspace',
];

export function Sidebar({ mobileOpen, onCloseMobile }: SidebarProps) {
  const { health, healthError } = useGlobalFilters();
  const StatusIcon = ENGINE_BADGE_ICON;

  const isHealthy = health?.status === 'ok';
  const universalReady = Boolean(health?.universal_datasets_available);

  const navContent = (
    <div className="flex h-full flex-col bg-[#060A18]/95 border-r border-sky-400/15 backdrop-blur-xl">
      {/* Brand header */}
      <div className="flex items-center justify-between px-5 py-5 border-b border-sky-400/10">
        <NavLink
          to="/"
          onClick={onCloseMobile}
          className="flex items-center gap-3 group focus:outline-none"
        >
          <div className="relative flex h-9 w-9 items-center justify-center rounded-xl border border-sky-400/40 bg-gradient-to-br from-electric-500/30 via-electric-600/40 to-navy-900 shadow-blue-glow">
            <Zap className="h-4.5 w-4.5 text-sky-300" />
          </div>
          <div>
            <div className="flex items-center gap-1.5">
              <span className="text-base font-bold tracking-tight text-white">
                CricIntel
              </span>
              <span className="rounded-md border border-sky-400/35 bg-sky-400/15 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-sky-300">
                AI
              </span>
            </div>
            <p className="text-[11px] text-slate-400 leading-none mt-0.5">
              Universal Cricket Engine
            </p>
          </div>
        </NavLink>

        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation menu"
          className="lg:hidden rounded-lg p-1.5 text-slate-400 hover:bg-navy-800 hover:text-white"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Scrollable nav sections */}
      <nav aria-label="Main navigation" className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
        {SECTION_ORDER.map((section) => {
          const items = NAV_ROUTES.filter((r) => r.section === section);
          return (
            <div key={section}>
              <div className="px-3 mb-1.5 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
                {NAV_SECTION_LABELS[section]}
              </div>
              <ul className="space-y-0.5">
                {items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <li key={item.id}>
                      <NavLink
                        to={item.path}
                        end={item.path === '/'}
                        onClick={onCloseMobile}
                        className={({ isActive }) =>
                          [
                            'group flex items-center gap-3 rounded-xl px-3 py-2 text-[13px] font-medium transition-all duration-150',
                            isActive
                              ? 'border border-sky-400/30 bg-gradient-to-r from-electric-600/25 via-electric-500/15 to-transparent text-sky-200 shadow-[inset_0_1px_0_rgba(56,189,248,0.2)]'
                              : 'border border-transparent text-slate-400 hover:border-sky-400/10 hover:bg-navy-850/80 hover:text-slate-100',
                          ].join(' ')
                        }
                      >
                        {({ isActive }) => (
                          <>
                            <Icon
                              className={`h-4 w-4 shrink-0 transition-colors ${
                                isActive
                                  ? 'text-sky-400'
                                  : 'text-slate-500 group-hover:text-sky-300'
                              }`}
                            />
                            <span className="truncate flex-1">{item.label}</span>
                            {!item.isReady && (
                              <span className="text-[9px] uppercase tracking-wider text-slate-600 group-hover:text-slate-400">
                                Soon
                              </span>
                            )}
                          </>
                        )}
                      </NavLink>
                    </li>
                  );
                })}
              </ul>
            </div>
          );
        })}
      </nav>

      {/* Engine health footer */}
      <div className="p-3 border-t border-sky-400/10">
        <div className="rounded-xl border border-sky-400/15 bg-navy-900/90 p-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <StatusIcon
                className={`h-3.5 w-3.5 ${
                  healthError
                    ? 'text-rose-400'
                    : isHealthy
                      ? 'text-emerald-400'
                      : 'text-amber-400'
                }`}
              />
              <span className="text-xs font-semibold text-slate-200">
                {healthError
                  ? 'API Offline'
                  : isHealthy
                    ? 'Engine Online'
                    : 'Connecting...'}
              </span>
            </div>
            <span
              className={`h-2 w-2 rounded-full ${
                healthError
                  ? 'bg-rose-400'
                  : isHealthy
                    ? 'bg-emerald-400 shadow-[0_0_8px_#34d399]'
                    : 'bg-amber-400 animate-pulse'
              }`}
            />
          </div>
          <p className="mt-1.5 text-[11px] text-slate-400 leading-snug">
            {healthError
              ? 'Start FastAPI backend on port 8000.'
              : universalReady
                ? 'IPL + Universal Parquet & SQLite active'
                : 'Checking dataset tables...'}
          </p>
        </div>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop fixed sidebar */}
      <aside className="hidden lg:block lg:fixed lg:inset-y-0 lg:left-0 lg:z-30 lg:w-[260px]">
        {navContent}
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-sm"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="fixed inset-y-0 left-0 w-[272px] max-w-[85vw] z-10">
            {navContent}
          </aside>
        </div>
      )}
    </>
  );
}
