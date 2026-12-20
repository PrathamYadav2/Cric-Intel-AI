import { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, Search, UserCheck, Users } from 'lucide-react';
import { fetchPlayers } from '../../api/dashboardApi';
import type { GenderParam, PlayerSummary } from '../../types/api';
import { formatCompactNumber } from '../../utils/formatters';
import { PlayerAvatar } from '../common/PlayerAvatar';
import { CardSkeleton, EmptyStateCard, ErrorStateCard } from '../common/StateCards';

const PAGE_SIZE = 18;

export function PlayerSearchPanel({
  selectedPlayerId,
  onSelectPlayer,
}: {
  selectedPlayerId?: string | null;
  onSelectPlayer: (player: PlayerSummary) => void;
}) {
  const [searchInput, setSearchInput] = useState('');
  const [debouncedQuery, setDebouncedQuery] = useState('');
  const [genderFilter, setGenderFilter] = useState<GenderParam | ''>('');
  const [poolFilter, setPoolFilter] = useState<'all' | 'ipl' | 'international'>('all');
  const [page, setPage] = useState(1);

  const [players, setPlayers] = useState<PlayerSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadNonce, setReloadNonce] = useState(0);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedQuery(searchInput.trim());
      setPage(1);
    }, 240);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);

    fetchPlayers(
      {
        q: debouncedQuery || undefined,
        scope: 'universal',
        gender: genderFilter || undefined,
        isIplPlayer: poolFilter === 'ipl' ? true : undefined,
        isInternationalPlayer: poolFilter === 'international' ? true : undefined,
        page,
        pageSize: PAGE_SIZE,
      },
      controller.signal,
    )
      .then((res) => {
        setPlayers(res.data);
        setTotal(res.meta.total);
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setError(err instanceof Error ? err.message : 'Unable to search players');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [debouncedQuery, genderFilter, poolFilter, page, reloadNonce]);

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="space-y-4">
      <div className="cric-card p-5 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
              <Users className="h-5 w-5 text-electric-400" />
              Universal Player Directory
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Search {formatCompactNumber(total)} indexed cricketers across Men&apos;s &amp; Women&apos;s
              Test, ODI, T20I, Franchise T20, Hundred, First-Class, and List-A archives.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-xl border border-sky-400/20 bg-navy-950/90 p-1">
              {(
                [
                  { id: '', label: 'All Genders' },
                  { id: 'male', label: "Men's" },
                  { id: 'female', label: "Women's" },
                ] as const
              ).map((g) => (
                <button
                  key={g.label}
                  type="button"
                  onClick={() => {
                    setGenderFilter(g.id);
                    setPage(1);
                  }}
                  className={`rounded-lg px-2.5 py-1 text-xs font-medium transition ${
                    genderFilter === g.id
                      ? 'bg-electric-500/20 text-sky-200 border border-electric-400/40'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {g.label}
                </button>
              ))}
            </div>

            <div className="inline-flex rounded-xl border border-sky-400/20 bg-navy-950/90 p-1">
              {(
                [
                  { id: 'all', label: 'All Pools' },
                  { id: 'international', label: 'International' },
                  { id: 'ipl', label: 'IPL' },
                ] as const
              ).map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => {
                    setPoolFilter(p.id);
                    setPage(1);
                  }}
                  className={`rounded-lg px-2.5 py-1 text-xs font-medium transition ${
                    poolFilter === p.id
                      ? 'bg-electric-500/20 text-sky-200 border border-electric-400/40'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="relative">
          <Search
            className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-sky-400/80"
            aria-hidden="true"
          />
          <input
            type="search"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            aria-label="Search player directory by name or alias"
            placeholder="Search player name or known alias (e.g., Virat Kohli, Ellyse Perry, Sam Curran, Marizanne Kapp)..."
            className="cric-input w-full pl-10"
          />
        </div>
      </div>

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {Array.from({ length: 6 }).map((_, idx) => (
            <CardSkeleton key={idx} rows={2} heightClass="h-28" />
          ))}
        </div>
      ) : error ? (
        <ErrorStateCard
          title="Unable to load player directory"
          message={error}
          onRetry={() => setReloadNonce((n) => n + 1)}
        />
      ) : players.length === 0 ? (
        <EmptyStateCard
          title="No Matching Players Found"
          message="Try another spelling, alias, or reset the gender/competition pool toggles."
          actionLabel="Reset Search"
          onAction={() => {
            setSearchInput('');
            setGenderFilter('');
            setPoolFilter('all');
            setPage(1);
          }}
        />
      ) : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3.5">
            {players.map((player) => {
              const isSelected = selectedPlayerId === player.player_id;
              const genderLabel =
                player.has_male_matches && player.has_female_matches
                  ? "Men's & Women's"
                  : player.has_female_matches
                    ? "Women's"
                    : player.has_male_matches
                      ? "Men's"
                      : 'Registry Only';

              return (
                <button
                  key={player.player_id}
                  type="button"
                  onClick={() => onSelectPlayer(player)}
                  className={`cric-card-glow p-4 text-left flex items-start justify-between gap-3 transition ${
                    isSelected ? 'border-electric-400/70 bg-electric-500/10' : ''
                  }`}
                >
                  <div className="flex items-start gap-3 min-w-0">
                    <PlayerAvatar playerId={player.player_id} name={player.name} size="md" />
                    <div className="min-w-0">
                      <div className="text-sm font-semibold text-slate-100 truncate flex items-center gap-1.5">
                        {player.name}
                        {isSelected && <UserCheck className="h-3.5 w-3.5 text-sky-400 shrink-0" />}
                      </div>
                      {player.aliases.length > 0 && (
                        <div className="text-[11px] text-slate-400 truncate mt-0.5">
                          Aliases: {player.aliases.slice(0, 2).join(', ')}
                        </div>
                      )}
                      <div className="flex flex-wrap items-center gap-1.5 mt-2">
                        <span className="rounded-md border border-sky-400/20 bg-navy-950 px-2 py-0.5 text-[10px] font-medium text-sky-200">
                          {genderLabel}
                        </span>
                        {player.has_international_matches && (
                          <span className="rounded-md border border-emerald-400/25 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-medium text-emerald-200">
                            International
                          </span>
                        )}
                        {player.is_ipl_player && (
                          <span className="rounded-md border border-electric-400/30 bg-electric-500/10 px-2 py-0.5 text-[10px] font-medium text-sky-300">
                            IPL
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                  <span className="text-[10px] font-mono text-slate-500 shrink-0">
                    {player.player_id}
                  </span>
                </button>
              );
            })}
          </div>

          {totalPages > 1 && (
            <div className="flex items-center justify-between pt-2 text-xs text-slate-400">
              <span>
                Page {page} of {totalPages} ({formatCompactNumber(total)} players)
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="inline-flex items-center gap-1 rounded-lg border border-sky-400/20 bg-navy-900 px-3 py-1.5 text-xs font-medium text-slate-200 disabled:opacity-40 hover:border-sky-400/40"
                >
                  <ChevronLeft className="h-3.5 w-3.5" /> Prev
                </button>
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="inline-flex items-center gap-1 rounded-lg border border-sky-400/20 bg-navy-900 px-3 py-1.5 text-xs font-medium text-slate-200 disabled:opacity-40 hover:border-sky-400/40"
                >
                  Next <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
