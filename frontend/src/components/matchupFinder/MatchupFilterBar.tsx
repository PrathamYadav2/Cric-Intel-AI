import { useEffect, useState } from 'react';
import { Filter, Plus, RotateCcw, Search, UserCheck, X } from 'lucide-react';
import {
  MAX_MATRIX_PLAYERS,
  type MatchupFinderCatalogs,
  type MatchupFinderFilterState,
  searchMatchupPlayers,
} from '../../api/matchupFinderApi';
import type {
  CanonicalFormat,
  GenderParam,
  PhaseType,
  PlayerSummary,
} from '../../types/api';
import { PlayerAvatar } from '../common/PlayerAvatar';

const FORMAT_OPTIONS: CanonicalFormat[] = [
  'Test',
  'ODI',
  'T20I',
  'T20',
  'Hundred',
  'First-Class',
  'List-A',
];

const WHITE_BALL_PHASES: Array<{ id: PhaseType; label: string }> = [
  { id: 'powerplay', label: 'Powerplay' },
  { id: 'middle', label: 'Middle Overs' },
  { id: 'death', label: 'Death Overs' },
  { id: 'shortened_post_powerplay', label: 'Shortened Post-PP' },
  { id: 'super_over', label: 'Super Over' },
];

const RED_BALL_PHASES: Array<{ id: PhaseType; label: string }> = [
  { id: 'new_ball', label: 'New Ball (1–20 ov)' },
  { id: 'middle_overs', label: 'Middle Overs (20–80 ov)' },
  { id: 'late_innings', label: 'Late Innings (80+ ov)' },
];

export interface PickedPlayer {
  player_id: string;
  name: string;
  gender?: string | null;
}

export function SinglePlayerPicker({
  label,
  placeholder,
  value,
  genderFilter,
  onSelect,
  onClear,
  excludePlayerId,
}: {
  label: string;
  placeholder: string;
  value: PickedPlayer | null;
  genderFilter?: GenderParam;
  onSelect: (player: PickedPlayer) => void;
  onClear: () => void;
  excludePlayerId?: string;
}) {
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const [results, setResults] = useState<PlayerSummary[]>([]);
  const [loading, setLoading] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      setLoading(true);
      setSearchError(null);
      searchMatchupPlayers(
        { q: query || undefined, gender: genderFilter, page: 1, pageSize: 12 },
        controller.signal,
      )
        .then((res) => {
          setResults(res.data.filter((p) => p.player_id !== excludePlayerId));
        })
        .catch((err: unknown) => {
          if ((err as { name?: string })?.name === 'AbortError') return;
          setSearchError(err instanceof Error ? err.message : 'Player search unavailable');
        })
        .finally(() => {
          if (!controller.signal.aborted) setLoading(false);
        });
    }, 200);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [open, query, genderFilter, excludePlayerId]);

  return (
    <div className="relative space-y-1.5">
      <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400">
        {label}
      </label>

      {value ? (
        <div className="flex items-center justify-between gap-2 rounded-xl border border-electric-400/35 bg-navy-900/90 px-3 py-2">
          <div className="flex items-center gap-2.5 min-w-0">
            <PlayerAvatar name={value.name} size="sm" />
            <div className="min-w-0">
              <div className="text-xs font-semibold text-slate-100 truncate">{value.name}</div>
              <div className="text-[10px] font-mono text-sky-300 truncate">{value.player_id}</div>
            </div>
          </div>
          <div className="flex items-center gap-1 shrink-0">
            <button
              type="button"
              onClick={() => setOpen((o) => !o)}
              className="rounded-lg border border-sky-400/20 px-2 py-1 text-[10px] font-medium text-sky-200 hover:bg-navy-800"
            >
              Change
            </button>
            <button
              type="button"
              onClick={onClear}
              aria-label={`Clear ${label}`}
              className="rounded-lg p-1 text-slate-400 hover:bg-navy-800 hover:text-white"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      ) : (
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-slate-400" />
          <input
            type="text"
            aria-label={label}
            value={query}
            onFocus={() => setOpen(true)}
            onChange={(e) => {
              setQuery(e.target.value);
              setOpen(true);
            }}
            placeholder={placeholder}
            className="w-full rounded-xl border border-sky-400/20 bg-navy-950/90 pl-9 pr-3 py-2 text-xs text-slate-100 placeholder:text-slate-500 focus:border-electric-400 focus:outline-none"
          />
        </div>
      )}

      {open && (
        <div className="z-30 rounded-xl border border-sky-400/30 bg-[#080E21] shadow-2xl p-2 space-y-1.5">
          <div className="flex items-center gap-2">
            <input
              type="text"
              aria-label={`Search ${label}`}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={`Type name for ${label.toLowerCase()}...`}
              className="w-full rounded-lg border border-sky-400/20 bg-navy-950 px-2.5 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-electric-400 focus:outline-none"
            />
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="rounded-lg border border-slate-700 px-2 py-1.5 text-[10px] text-slate-300 hover:text-white"
            >
              Close
            </button>
          </div>

          {loading && <p className="px-2 py-2 text-[11px] text-slate-400">Searching players...</p>}
          {searchError && <p className="px-2 py-1 text-[11px] text-rose-300">{searchError}</p>}
          {!loading && !searchError && results.length === 0 && (
            <p className="px-2 py-2 text-[11px] text-slate-400">
              No matching players found for current query/gender filter.
            </p>
          )}
          <ul className="max-h-48 overflow-y-auto divide-y divide-slate-800/80">
            {results.map((p) => {
              const pGender =
                p.has_female_matches && !p.has_male_matches
                  ? 'female'
                  : p.has_male_matches && !p.has_female_matches
                    ? 'male'
                    : null;
              return (
                <li key={p.player_id}>
                  <button
                    type="button"
                    onClick={() => {
                      onSelect({ player_id: p.player_id, name: p.name, gender: pGender });
                      setOpen(false);
                      setQuery('');
                    }}
                    className="w-full flex items-center justify-between gap-2 px-2.5 py-1.5 text-left rounded-lg hover:bg-electric-500/15 transition"
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      <PlayerAvatar name={p.name} size="sm" />
                      <span className="text-xs font-medium text-slate-100 truncate">{p.name}</span>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      {pGender && (
                        <span className="text-[10px] uppercase text-slate-400">{pGender}</span>
                      )}
                      <span className="text-[10px] font-mono text-sky-400">{p.player_id}</span>
                      <UserCheck className="h-3 w-3 text-sky-300" />
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </div>
  );
}

export function MultiPlayerPicker({
  label,
  selectedPlayers,
  genderFilter,
  onChange,
  excludePlayerId,
}: {
  label: string;
  selectedPlayers: PickedPlayer[];
  genderFilter?: GenderParam;
  onChange: (next: PickedPlayer[]) => void;
  excludePlayerId?: string;
}) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<PlayerSummary[]>([]);
  const [limitWarning, setLimitWarning] = useState<string | null>(null);

  useEffect(() => {
    if (!query.trim()) {
      setResults([]);
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      searchMatchupPlayers(
        { q: query.trim(), gender: genderFilter, page: 1, pageSize: 10 },
        controller.signal,
      )
        .then((res) => setResults(res.data))
        .catch(() => {});
    }, 200);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [query, genderFilter]);

  const atLimit = selectedPlayers.length >= MAX_MATRIX_PLAYERS;

  const handleAdd = (p: PlayerSummary) => {
    if (p.player_id === excludePlayerId) {
      setLimitWarning('Cannot add the same player to both sides.');
      return;
    }
    if (selectedPlayers.some((s) => s.player_id === p.player_id)) {
      setLimitWarning(`${p.name} is already in this list.`);
      return;
    }
    if (selectedPlayers.length >= MAX_MATRIX_PLAYERS) {
      setLimitWarning(`Maximum ${MAX_MATRIX_PLAYERS} players allowed per lineup/attack.`);
      return;
    }
    setLimitWarning(null);
    const derivedGender =
      p.has_female_matches && !p.has_male_matches
        ? 'female'
        : p.has_male_matches && !p.has_female_matches
          ? 'male'
          : null;
    onChange([
      ...selectedPlayers,
      { player_id: p.player_id, name: p.name, gender: derivedGender },
    ]);
    setQuery('');
    setResults([]);
  };

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          {label}
        </label>
        <span
          className={`text-[10px] font-semibold ${
            atLimit ? 'text-amber-300' : 'text-sky-300'
          }`}
        >
          {selectedPlayers.length} / {MAX_MATRIX_PLAYERS} max
        </span>
      </div>

      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-slate-400" />
        <input
          type="text"
          aria-label={`Add player to ${label}`}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={
            atLimit
              ? `Limit of ${MAX_MATRIX_PLAYERS} players reached`
              : `Search to add players (max ${MAX_MATRIX_PLAYERS})...`
          }
          className="w-full rounded-xl border border-sky-400/20 bg-navy-950/90 pl-9 pr-3 py-2 text-xs text-slate-100 placeholder:text-slate-500 focus:border-electric-400 focus:outline-none"
        />
      </div>

      {limitWarning && (
        <p role="status" className="text-[11px] text-amber-300">
          {limitWarning}
        </p>
      )}

      {results.length > 0 && (
        <div className="rounded-xl border border-sky-400/25 bg-[#080E21] p-1.5 max-h-40 overflow-y-auto divide-y divide-slate-800/80">
          {results.map((p) => {
            const alreadySelected = selectedPlayers.some((s) => s.player_id === p.player_id);
            return (
              <button
                key={p.player_id}
                type="button"
                disabled={alreadySelected || atLimit}
                onClick={() => handleAdd(p)}
                className="w-full flex items-center justify-between gap-2 px-2.5 py-1.5 text-left rounded-lg hover:bg-electric-500/15 disabled:opacity-45 transition"
              >
                <span className="text-xs text-slate-100 truncate">
                  {p.name}{' '}
                  <span className="text-[10px] font-mono text-slate-400">({p.player_id})</span>
                </span>
                <span className="inline-flex items-center gap-1 text-[10px] text-sky-300">
                  <Plus className="h-3 w-3" />
                  {alreadySelected ? 'Added' : 'Add'}
                </span>
              </button>
            );
          })}
        </div>
      )}

      {selectedPlayers.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {selectedPlayers.map((p) => (
            <span
              key={p.player_id}
              className="inline-flex items-center gap-1.5 rounded-full border border-sky-400/30 bg-navy-900 px-2.5 py-1 text-[11px] text-sky-100"
            >
              <span>{p.name}</span>
              <button
                type="button"
                aria-label={`Remove ${p.name}`}
                onClick={() => {
                  setLimitWarning(null);
                  onChange(selectedPlayers.filter((s) => s.player_id !== p.player_id));
                }}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export function MatchupFilterBar({
  filters,
  catalogs,
  catalogsLoading,
  showOpponentFilter,
  onChangeFilters,
  onResetFilters,
}: {
  filters: MatchupFinderFilterState;
  catalogs: MatchupFinderCatalogs;
  catalogsLoading: boolean;
  showOpponentFilter: boolean;
  onChangeFilters: (updater: (prev: MatchupFinderFilterState) => MatchupFinderFilterState) => void;
  onResetFilters: () => void;
}) {
  const isRedBall =
    filters.canonicalFormat === 'Test' || filters.canonicalFormat === 'First-Class';
  const phaseOptions = isRedBall ? RED_BALL_PHASES : WHITE_BALL_PHASES;

  return (
    <div className="cric-panel p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs font-semibold text-sky-200">
          <Filter className="h-3.5 w-3.5 text-sky-400" />
          Universal Matchup Filters
          {catalogsLoading && (
            <span className="text-[10px] font-normal text-slate-400">Updating catalogs...</span>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={filters.includeDomestic}
              onChange={(e) =>
                onChangeFilters((prev) => ({
                  ...prev,
                  scope: 'universal',
                  includeDomestic: e.target.checked,
                }))
              }
              className="rounded border-sky-400/40 bg-navy-950 text-electric-500"
            />
            Include Domestic (First-Class / List-A)
          </label>
          <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={filters.includeSuperOver}
              onChange={(e) =>
                onChangeFilters((prev) => ({
                  ...prev,
                  includeSuperOver: e.target.checked,
                }))
              }
              className="rounded border-sky-400/40 bg-navy-950 text-electric-500"
            />
            Include Super Overs
          </label>
          <button
            type="button"
            onClick={onResetFilters}
            className="inline-flex items-center gap-1 rounded-lg border border-sky-400/20 bg-navy-950 px-2.5 py-1 text-[11px] text-slate-300 hover:border-sky-400/45 hover:text-white transition"
          >
            <RotateCcw className="h-3 w-3" />
            Reset Filters
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7 gap-2.5">
        <select
          aria-label="Format filter"
          value={filters.canonicalFormat || ''}
          onChange={(e) => {
            const nextFmt = (e.target.value as CanonicalFormat) || undefined;
            const nextRedBall = nextFmt === 'Test' || nextFmt === 'First-Class';
            onChangeFilters((prev) => {
              const validPhases = nextRedBall
                ? RED_BALL_PHASES.map((p) => p.id)
                : WHITE_BALL_PHASES.map((p) => p.id);
              const nextPhase =
                prev.phase && validPhases.includes(prev.phase) ? prev.phase : undefined;
              return {
                ...prev,
                scope: 'universal',
                canonicalFormat: nextFmt,
                phase: nextPhase,
                includeDomestic:
                  nextFmt === 'First-Class' || nextFmt === 'List-A'
                    ? true
                    : prev.includeDomestic,
              };
            });
          }}
          className="cric-select"
        >
          <option value="">Format: Auto / All</option>
          {FORMAT_OPTIONS.map((fmt) => (
            <option key={fmt} value={fmt}>
              {fmt}
            </option>
          ))}
        </select>

        <select
          aria-label="Gender filter"
          value={filters.gender || ''}
          onChange={(e) =>
            onChangeFilters((prev) => ({
              ...prev,
              scope: 'universal',
              gender: (e.target.value as GenderParam) || undefined,
            }))
          }
          className="cric-select"
        >
          <option value="">Gender: All</option>
          <option value="male">Men&apos;s Cricket</option>
          <option value="female">Women&apos;s Cricket</option>
        </select>

        <select
          aria-label="Competition filter"
          value={filters.competition || ''}
          onChange={(e) =>
            onChangeFilters((prev) => ({
              ...prev,
              scope: 'universal',
              competition: e.target.value || undefined,
            }))
          }
          className="cric-select"
        >
          <option value="">All Competitions</option>
          {catalogs.competitions.map((comp) => (
            <option key={comp.competition} value={comp.competition}>
              {comp.competition} ({comp.formats.join('/')})
            </option>
          ))}
        </select>

        <select
          aria-label="Season filter"
          value={filters.season || ''}
          onChange={(e) =>
            onChangeFilters((prev) => ({
              ...prev,
              season: e.target.value || undefined,
            }))
          }
          className="cric-select"
        >
          <option value="">All Seasons</option>
          {catalogs.seasons.map((s) => (
            <option key={s.season} value={s.season}>
              {s.season}
            </option>
          ))}
        </select>

        <select
          aria-label="Venue filter"
          value={filters.venueId || ''}
          onChange={(e) =>
            onChangeFilters((prev) => ({
              ...prev,
              venueId: e.target.value || undefined,
            }))
          }
          className="cric-select"
        >
          <option value="">All Venues</option>
          {catalogs.venues.map((v) => (
            <option key={v.venue_id} value={v.venue_id}>
              {v.canonical_venue_name}
            </option>
          ))}
        </select>

        <select
          aria-label="Phase filter"
          value={filters.phase || ''}
          onChange={(e) =>
            onChangeFilters((prev) => ({
              ...prev,
              phase: (e.target.value as PhaseType) || undefined,
            }))
          }
          className="cric-select"
        >
          <option value="">All Phases</option>
          {phaseOptions.map((ph) => (
            <option key={ph.id} value={ph.id}>
              {ph.label}
            </option>
          ))}
        </select>

        <select
          aria-label="Opponent filter"
          disabled={!showOpponentFilter}
          value={filters.opponentTeamId || ''}
          onChange={(e) =>
            onChangeFilters((prev) => ({
              ...prev,
              opponentTeamId: e.target.value || undefined,
            }))
          }
          className="cric-select disabled:opacity-45"
        >
          <option value="">
            {showOpponentFilter ? 'All Opponents' : 'Opponent (Direct Duel only)'}
          </option>
          {catalogs.teams.map((t) => (
            <option key={t.team_id} value={t.team_id}>
              {t.canonical_team_name} ({t.gender === 'female' ? 'W' : 'M'})
            </option>
          ))}
        </select>
      </div>
    </div>
  );
}
