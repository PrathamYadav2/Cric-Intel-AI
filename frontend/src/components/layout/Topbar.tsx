import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Bell,
  HelpCircle,
  Menu,
  Search,
  ShieldCheck,
  Sparkles,
  Trophy,
  User,
  X,
} from 'lucide-react';
import { fetchCompetitions, fetchPlayers } from '../../api/dashboardApi';
import { useGlobalFilters } from '../../context/FiltersContext';
import type { CompetitionCoverageItem, PlayerSummary } from '../../types/api';
import { formatCompactNumber } from '../../utils/formatters';
import { PlayerAvatar } from '../common/PlayerAvatar';

interface TopbarProps {
  onOpenMobileNav: () => void;
}

export function Topbar({ onOpenMobileNav }: TopbarProps) {
  const navigate = useNavigate();
  const { health, healthError, provenance, setCompetition, refreshHealth } = useGlobalFilters();

  const [query, setQuery] = useState('');
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchLoading, setSearchLoading] = useState(false);
  const [playerHits, setPlayerHits] = useState<PlayerSummary[]>([]);
  const [compHits, setCompHits] = useState<CompetitionCoverageItem[]>([]);
  const [searchError, setSearchError] = useState<string | null>(null);

  const [activePopover, setActivePopover] = useState<'notifications' | 'help' | 'profile' | null>(
    null,
  );

  const searchInputRef = useRef<HTMLInputElement | null>(null);
  const searchBoxRef = useRef<HTMLDivElement | null>(null);

  // Keyboard shortcut Ctrl+K or '/' focuses global search
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        searchInputRef.current?.focus();
        setSearchOpen(true);
      } else if (
        e.key === '/' &&
        document.activeElement?.tagName !== 'INPUT' &&
        document.activeElement?.tagName !== 'TEXTAREA' &&
        document.activeElement?.tagName !== 'SELECT'
      ) {
        e.preventDefault();
        searchInputRef.current?.focus();
        setSearchOpen(true);
      } else if (e.key === 'Escape') {
        setSearchOpen(false);
        setActivePopover(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  // Close search dropdown on outside click
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (searchBoxRef.current && !searchBoxRef.current.contains(e.target as Node)) {
        setSearchOpen(false);
      }
    };
    document.addEventListener('mousedown', onClick);
    return () => document.removeEventListener('mousedown', onClick);
  }, []);

  // Debounced live search against /players and /competitions
  useEffect(() => {
    const trimmed = query.trim();
    if (trimmed.length < 2) {
      setPlayerHits([]);
      setCompHits([]);
      setSearchError(null);
      return;
    }

    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setSearchLoading(true);
      setSearchError(null);
      try {
        const [playersRes, compsRes] = await Promise.all([
          fetchPlayers({ q: trimmed, scope: 'universal', pageSize: 5 }, controller.signal),
          fetchCompetitions({ q: trimmed, includeDomestic: true, pageSize: 5 }, controller.signal),
        ]);
        setPlayerHits(playersRes.data);
        setCompHits(compsRes.data);
      } catch (err: unknown) {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setSearchError(err instanceof Error ? err.message : 'Search failed');
      } finally {
        setSearchLoading(false);
      }
    }, 240);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [query]);

  const togglePopover = (key: 'notifications' | 'help' | 'profile') => {
    setActivePopover((prev) => (prev === key ? null : key));
  };

  return (
    <header className="sticky top-0 z-20 border-b border-sky-400/15 bg-[#060B19]/85 backdrop-blur-xl">
      <div className="flex h-16 items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
        {/* Left: mobile menu toggle + global search */}
        <div className="flex flex-1 items-center gap-3 max-w-2xl">
          <button
            type="button"
            onClick={onOpenMobileNav}
            aria-label="Open navigation menu"
            className="lg:hidden rounded-xl border border-sky-400/20 bg-navy-900 p-2 text-slate-300 hover:border-sky-400/40 hover:text-white"
          >
            <Menu className="h-5 w-5" />
          </button>

          <div ref={searchBoxRef} className="relative flex-1">
            <Search
              className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-sky-400/80"
              aria-hidden="true"
            />
            <input
              ref={searchInputRef}
              type="search"
              value={query}
              onFocus={() => setSearchOpen(true)}
              onChange={(e) => {
                setQuery(e.target.value);
                setSearchOpen(true);
              }}
              aria-label="Global search for players, teams, matches and tournaments"
              placeholder="Search players, teams, matches & tournaments..."
              className="w-full rounded-xl border border-sky-400/20 bg-navy-900/90 pl-10 pr-20 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-sky-400/60 focus:outline-none focus:ring-2 focus:ring-sky-400/20"
            />
            {query ? (
              <button
                type="button"
                onClick={() => {
                  setQuery('');
                  setPlayerHits([]);
                  setCompHits([]);
                }}
                aria-label="Clear search"
                className="absolute right-3 top-1/2 -translate-y-1/2 rounded p-0.5 text-slate-400 hover:text-white"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            ) : (
              <kbd className="hidden sm:inline-flex items-center rounded border border-sky-400/20 bg-navy-950 px-1.5 py-0.5 text-[10px] font-mono text-slate-400 absolute right-3 top-1/2 -translate-y-1/2">
                Ctrl K
              </kbd>
            )}

            {/* Search results popover */}
            {searchOpen && query.trim().length >= 2 && (
              <div
                role="region"
                aria-label="Search results"
                className="absolute left-0 right-0 mt-2 rounded-2xl border border-sky-400/25 bg-[#091126] p-3 shadow-2xl z-40 max-h-[420px] overflow-y-auto"
              >
                {searchLoading && (
                  <p className="px-3 py-4 text-xs text-slate-400">
                    Searching CricIntel universal records...
                  </p>
                )}

                {searchError && (
                  <p className="px-3 py-3 text-xs text-amber-300">{searchError}</p>
                )}

                {!searchLoading && !searchError && playerHits.length === 0 && compHits.length === 0 && (
                  <p className="px-3 py-4 text-xs text-slate-400">
                    No players or tournaments matched “{query.trim()}”.
                  </p>
                )}

                {playerHits.length > 0 && (
                  <div className="mb-3">
                    <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
                      Players
                    </div>
                    <ul className="space-y-1">
                      {playerHits.map((p) => (
                        <li key={p.player_id}>
                          <button
                            type="button"
                            onClick={() => {
                              setSearchOpen(false);
                              navigate(`/player-intelligence?player=${encodeURIComponent(p.player_id)}`);
                            }}
                            className="w-full flex items-center justify-between gap-3 rounded-xl px-2.5 py-2 text-left hover:bg-navy-800/80 transition"
                          >
                            <div className="flex items-center gap-2.5 min-w-0">
                              <PlayerAvatar playerId={p.player_id} name={p.name} size="sm" />
                              <div className="min-w-0">
                                <div className="text-xs font-semibold text-slate-100 truncate">
                                  {p.name}
                                </div>
                                <div className="text-[11px] text-slate-400 truncate">
                                  {p.is_ipl_player ? 'IPL & Universal' : 'Universal'}
                                  {p.has_international_matches ? ' · International' : ''}
                                </div>
                              </div>
                            </div>
                            <span className="text-[10px] font-mono text-sky-400 shrink-0">
                              {p.player_id}
                            </span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {compHits.length > 0 && (
                  <div>
                    <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
                      Tournaments & Leagues
                    </div>
                    <ul className="space-y-1">
                      {compHits.map((c) => (
                        <li key={`${c.competition}-${c.competition_tier}`}>
                          <button
                            type="button"
                            onClick={() => {
                              setCompetition(c.competition);
                              setSearchOpen(false);
                              navigate('/');
                            }}
                            className="w-full flex items-center justify-between gap-3 rounded-xl px-2.5 py-2 text-left hover:bg-navy-800/80 transition"
                          >
                            <div className="flex items-center gap-2.5 min-w-0">
                              <span className="h-7 w-7 rounded-lg border border-sky-400/20 bg-navy-900 flex items-center justify-center text-sky-300 shrink-0">
                                <Trophy className="h-3.5 w-3.5" />
                              </span>
                              <div className="min-w-0">
                                <div className="text-xs font-semibold text-slate-100 truncate">
                                  {c.competition}
                                </div>
                                <div className="text-[11px] text-slate-400">
                                  {c.formats.join(', ')} · {formatCompactNumber(c.matches_count)} matches
                                </div>
                              </div>
                            </div>
                            <span className="text-[10px] text-sky-300 shrink-0">Filter</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Right: Utility controls */}
        <div className="relative flex items-center gap-2">
          <button
            type="button"
            onClick={() => togglePopover('notifications')}
            aria-label="Notifications"
            aria-expanded={activePopover === 'notifications'}
            className="relative rounded-xl border border-sky-400/15 bg-navy-900/90 p-2 text-slate-300 hover:border-sky-400/40 hover:text-white transition"
          >
            <Bell className="h-4.5 w-4.5" />
            {healthError && (
              <span className="absolute top-1.5 right-1.5 h-2 w-2 rounded-full bg-amber-400" />
            )}
          </button>

          <button
            type="button"
            onClick={() => togglePopover('help')}
            aria-label="Help and data provenance"
            aria-expanded={activePopover === 'help'}
            className="rounded-xl border border-sky-400/15 bg-navy-900/90 p-2 text-slate-300 hover:border-sky-400/40 hover:text-white transition"
          >
            <HelpCircle className="h-4.5 w-4.5" />
          </button>

          <button
            type="button"
            onClick={() => togglePopover('profile')}
            aria-label="User profile"
            aria-expanded={activePopover === 'profile'}
            className="flex items-center gap-2.5 rounded-xl border border-sky-400/20 bg-navy-900/90 px-2.5 py-1.5 hover:border-sky-400/45 transition"
          >
            <div className="flex h-7 w-7 items-center justify-center rounded-full border border-sky-400/35 bg-gradient-to-br from-sky-500/30 to-blue-700/40 text-sky-200">
              <User className="h-3.5 w-3.5" />
            </div>
            <div className="hidden md:block text-left">
              <div className="text-xs font-semibold text-slate-100 leading-none">
                Analyst Workspace
              </div>
              <div className="text-[10px] text-sky-300/80 leading-none mt-1">
                Local Engine
              </div>
            </div>
          </button>

          {/* Popovers */}
          {activePopover === 'notifications' && (
            <div
              role="dialog"
              aria-label="System notifications"
              className="absolute right-0 top-12 w-80 rounded-2xl border border-sky-400/25 bg-[#091126] p-4 shadow-2xl z-40"
            >
              <div className="flex items-center justify-between mb-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-sky-300">
                  System & Feed Status
                </h3>
                <button
                  type="button"
                  onClick={() => setActivePopover(null)}
                  className="text-slate-400 hover:text-white"
                  aria-label="Close notifications"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
              {healthError ? (
                <div className="rounded-xl border border-amber-400/25 bg-amber-950/30 p-3 text-xs text-amber-200 space-y-2">
                  <p>FastAPI backend unreachable: {healthError}</p>
                  <button
                    type="button"
                    onClick={refreshHealth}
                    className="text-sky-300 underline font-medium"
                  >
                    Re-check connection
                  </button>
                </div>
              ) : health ? (
                <div className="space-y-2 text-xs text-slate-300">
                  <div className="flex items-center gap-2 rounded-xl border border-emerald-400/20 bg-emerald-950/20 p-2.5">
                    <ShieldCheck className="h-4 w-4 text-emerald-400 shrink-0" />
                    <span>
                      Backend {health.api_version} status: <strong>{health.status}</strong> (
                      {health.available_tables.length} IPL + {health.universal_available_tables.length}{' '}
                      Universal tables)
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-400">
                    No unread alerts. Live Cricsheet historical feeds & calibrated models active.
                  </p>
                </div>
              ) : (
                <p className="text-xs text-slate-400">Checking backend health...</p>
              )}
            </div>
          )}

          {activePopover === 'help' && (
            <div
              role="dialog"
              aria-label="CricIntel AI Help and Limitations"
              className="absolute right-0 top-12 w-80 sm:w-96 rounded-2xl border border-sky-400/25 bg-[#091126] p-4 shadow-2xl z-40 space-y-2.5"
            >
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-sky-300 flex items-center gap-1.5">
                  <Sparkles className="h-3.5 w-3.5" />
                  Provenance & Data Scope
                </h3>
                <button
                  type="button"
                  onClick={() => setActivePopover(null)}
                  className="text-slate-400 hover:text-white"
                  aria-label="Close help"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
              <p className="text-xs text-slate-300 leading-relaxed">
                All metrics, win probabilities, and score projections come from validated
                Cricsheet Parquet tables and calibrated Phase 5 ML models served by FastAPI.
              </p>
              <div className="rounded-xl border border-sky-400/15 bg-navy-950/80 p-3 text-[11px] text-slate-400 space-y-1">
                <div>
                  Pipeline:{' '}
                  <span className="text-slate-200 font-mono">
                    {provenance?.pipeline_version || '—'}
                  </span>
                </div>
                <div>
                  Dataset:{' '}
                  <span className="text-slate-200 font-mono">
                    {provenance?.dataset_version || '—'}
                  </span>
                </div>
              </div>
              <p className="text-[11px] text-slate-400 leading-relaxed">
                Known source limitations: Cricsheet feeds omit pitch/weather, dew, pace vs. spin,
                batter handedness, and ball-tracking data.
              </p>
            </div>
          )}

          {activePopover === 'profile' && (
            <div
              role="dialog"
              aria-label="Analyst Profile"
              className="absolute right-0 top-12 w-64 rounded-2xl border border-sky-400/25 bg-[#091126] p-4 shadow-2xl z-40 space-y-2.5"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-white">Local Analyst Session</span>
                <button
                  type="button"
                  onClick={() => setActivePopover(null)}
                  className="text-slate-400 hover:text-white"
                  aria-label="Close profile"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
              <p className="text-[11px] text-slate-400">
                Running locally against FastAPI `/api/v1` with SQLite persistence for practice logs
                and tactical plans.
              </p>
              <button
                type="button"
                onClick={() => {
                  setActivePopover(null);
                  navigate('/settings');
                }}
                className="w-full rounded-xl border border-sky-400/25 bg-sky-500/10 py-1.5 text-xs font-medium text-sky-300 hover:bg-sky-500/20 transition"
              >
                Open Settings
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
