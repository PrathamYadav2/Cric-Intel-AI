import { useCallback, useEffect, useState } from 'react';
import {
  ArrowLeftRight,
  GitCompare,
  Grid3X3,
  ShieldAlert,
  Swords,
  UserSquare2,
} from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import {
  MAX_MATRIX_PLAYERS,
  type MatchupFinderCatalogs,
  type MatchupFinderFilterState,
  fetchBatterVsAttack,
  fetchBowlerVsLineup,
  fetchMatchupDuel,
  fetchMatchupFinderCatalogs,
  fetchMatchupMatrix,
} from '../api/matchupFinderApi';
import { EmptyStateCard } from '../components/common/StateCards';
import {
  ExploitationErrorCard,
  ExploitationLoadingGrid,
} from '../components/exploitation/ExploitationShared';
import { AlternativeMatchupsDrawer } from '../components/matchupFinder/AlternativeMatchupsDrawer';
import { DirectDuelSection } from '../components/matchupFinder/DirectDuelSection';
import {
  BatterVsAttackSection,
  BowlerVsLineupSection,
} from '../components/matchupFinder/LineupAndAttackSection';
import {
  MatchupFilterBar,
  MultiPlayerPicker,
  type PickedPlayer,
  SinglePlayerPicker,
} from '../components/matchupFinder/MatchupFilterBar';
import { MatrixSection } from '../components/matchupFinder/MatrixSection';
import type {
  AlternativeRole,
  AttackIntelligenceResponse,
  CanonicalFormat,
  DuelIntelligenceResponse,
  GenderParam,
  LineupIntelligenceResponse,
  MatrixIntelligenceResponse,
  PhaseType,
} from '../types/api';

type MatchupSectionMode = 'duel' | 'lineup' | 'attack' | 'matrix';

const MODES: Array<{
  id: MatchupSectionMode;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}> = [
  { id: 'duel', label: 'Direct Duel', icon: Swords },
  { id: 'lineup', label: 'Bowler vs Lineup', icon: ShieldAlert },
  { id: 'attack', label: 'Batter vs Attack', icon: UserSquare2 },
  { id: 'matrix', label: 'Lineup vs Attack Matrix', icon: Grid3X3 },
];

const EMPTY_CATALOGS: MatchupFinderCatalogs = {
  competitions: [],
  seasons: [],
  teams: [],
  venues: [],
};

function parseCsvPicked(raw: string | null): PickedPlayer[] {
  if (!raw) return [];
  return raw
    .split(',')
    .map((id) => id.trim())
    .filter(Boolean)
    .slice(0, MAX_MATRIX_PLAYERS)
    .map((player_id) => ({ player_id, name: player_id }));
}

function filtersFromSearchParams(sp: URLSearchParams): MatchupFinderFilterState {
  const fmt = (sp.get('format') || undefined) as CanonicalFormat | undefined;
  const g = (sp.get('gender') || undefined) as GenderParam | undefined;
  return {
    scope: 'universal',
    canonicalFormat: fmt,
    gender: g,
    competition: sp.get('competition') || undefined,
    season: sp.get('season') || undefined,
    venueId: sp.get('venue') || undefined,
    phase: (sp.get('phase') || undefined) as PhaseType | undefined,
    opponentTeamId: sp.get('opponent') || undefined,
    includeDomestic:
      sp.get('include_domestic') === 'true' || fmt === 'First-Class' || fmt === 'List-A',
    includeSuperOver: sp.get('include_super_over') === 'true',
  };
}

export function TacticalMatchupFinderPage() {
  const [searchParams, setSearchParams] = useSearchParams();

  const [mode, setMode] = useState<MatchupSectionMode>(() => {
    const m = searchParams.get('mode');
    return m === 'lineup' || m === 'attack' || m === 'matrix' ? m : 'duel';
  });

  const [filters, setFilters] = useState<MatchupFinderFilterState>(() =>
    filtersFromSearchParams(searchParams),
  );

  // Player & Squad selection state (never hardcoded with fake player fixtures)
  const [batter, setBatter] = useState<PickedPlayer | null>(() => {
    const id = searchParams.get('batter');
    return id ? { player_id: id, name: searchParams.get('batterName') || id } : null;
  });
  const [bowler, setBowler] = useState<PickedPlayer | null>(() => {
    const id = searchParams.get('bowler');
    return id ? { player_id: id, name: searchParams.get('bowlerName') || id } : null;
  });

  const [battingTeamId, setBattingTeamId] = useState<string>(
    () => searchParams.get('battingTeam') || '',
  );
  const [bowlingTeamId, setBowlingTeamId] = useState<string>(
    () => searchParams.get('bowlingTeam') || '',
  );
  const [customBatters, setCustomBatters] = useState<PickedPlayer[]>(() =>
    parseCsvPicked(searchParams.get('batters')),
  );
  const [customBowlers, setCustomBowlers] = useState<PickedPlayer[]>(() =>
    parseCsvPicked(searchParams.get('bowlers')),
  );

  // Catalogs
  const [catalogs, setCatalogs] = useState<MatchupFinderCatalogs>(EMPTY_CATALOGS);
  const [catalogsLoading, setCatalogsLoading] = useState(false);

  // Section responses
  const [duel, setDuel] = useState<DuelIntelligenceResponse | null>(null);
  const [lineup, setLineup] = useState<LineupIntelligenceResponse | null>(null);
  const [attack, setAttack] = useState<AttackIntelligenceResponse | null>(null);
  const [matrix, setMatrix] = useState<MatrixIntelligenceResponse | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [reloadNonce, setReloadNonce] = useState(0);

  // Alternative Matchups Drawer
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerRole, setDrawerRole] = useState<AlternativeRole>('find_bowlers_for_batter');

  const batterId = batter?.player_id || null;
  const bowlerId = bowler?.player_id || null;
  const customBattersCsv = customBatters.map((p) => p.player_id).join(',');
  const customBowlersCsv = customBowlers.map((p) => p.player_id).join(',');

  // Sync URL params cleanly (only when serialized query actually changes)
  useEffect(() => {
    const next = new URLSearchParams();
    next.set('mode', mode);
    if (batterId) next.set('batter', batterId);
    if (bowlerId) next.set('bowler', bowlerId);
    if (battingTeamId) next.set('battingTeam', battingTeamId);
    if (bowlingTeamId) next.set('bowlingTeam', bowlingTeamId);
    if (customBattersCsv) next.set('batters', customBattersCsv);
    if (customBowlersCsv) next.set('bowlers', customBowlersCsv);
    if (filters.canonicalFormat) next.set('format', filters.canonicalFormat);
    if (filters.gender) next.set('gender', filters.gender);
    if (filters.competition) next.set('competition', filters.competition);
    if (filters.season) next.set('season', filters.season);
    if (filters.venueId) next.set('venue', filters.venueId);
    if (filters.phase) next.set('phase', filters.phase);
    if (filters.opponentTeamId) next.set('opponent', filters.opponentTeamId);
    if (filters.includeDomestic) next.set('include_domestic', 'true');
    if (filters.includeSuperOver) next.set('include_super_over', 'true');
    if (next.toString() !== searchParams.toString()) {
      setSearchParams(next, { replace: true });
    }
  }, [
    mode,
    batterId,
    bowlerId,
    battingTeamId,
    bowlingTeamId,
    customBattersCsv,
    customBowlersCsv,
    filters,
    searchParams,
    setSearchParams,
  ]);

  // Load dynamic filter catalogs
  useEffect(() => {
    const controller = new AbortController();
    setCatalogsLoading(true);
    fetchMatchupFinderCatalogs(
      {
        canonicalFormat: filters.canonicalFormat,
        gender: filters.gender,
        includeDomestic: filters.includeDomestic,
      },
      controller.signal,
    )
      .then((res) => setCatalogs(res))
      .catch(() => {})
      .finally(() => {
        if (!controller.signal.aborted) setCatalogsLoading(false);
      });
    return () => controller.abort();
  }, [filters.canonicalFormat, filters.gender, filters.includeDomestic]);

  // Fetch active mode payload only when inputs are ready
  useEffect(() => {
    const controller = new AbortController();
    setError(null);

    if (mode === 'duel') {
      if (!batterId || !bowlerId) {
        setDuel(null);
        setLoading(false);
        return () => controller.abort();
      }
      setLoading(true);
      fetchMatchupDuel(batterId, bowlerId, filters, 50, controller.signal)
        .then((res) => {
          setDuel(res.data);
          setBatter((prev) =>
            prev && prev.player_id === res.data.batter_id && prev.name !== res.data.batter_name
              ? { ...prev, name: res.data.batter_name }
              : prev,
          );
          setBowler((prev) =>
            prev && prev.player_id === res.data.bowler_id && prev.name !== res.data.bowler_name
              ? { ...prev, name: res.data.bowler_name }
              : prev,
          );
        })
        .catch((err: unknown) => {
          if ((err as { name?: string })?.name === 'AbortError') return;
          setError(err);
        })
        .finally(() => {
          if (!controller.signal.aborted) setLoading(false);
        });
      return () => controller.abort();
    }

    if (mode === 'lineup') {
      const batList = customBattersCsv ? customBattersCsv.split(',') : [];
      if (!bowlerId || (!battingTeamId && batList.length === 0)) {
        setLineup(null);
        setLoading(false);
        return () => controller.abort();
      }
      setLoading(true);
      try {
        fetchBowlerVsLineup(
          bowlerId,
          {
            batterIds: batList.length > 0 ? batList : undefined,
            battingTeamId: batList.length === 0 ? battingTeamId || undefined : undefined,
          },
          filters,
          controller.signal,
        )
          .then((res) => setLineup(res.data))
          .catch((err: unknown) => {
            if ((err as { name?: string })?.name === 'AbortError') return;
            setError(err);
          })
          .finally(() => {
            if (!controller.signal.aborted) setLoading(false);
          });
      } catch (syncErr) {
        setError(syncErr);
        setLoading(false);
      }
      return () => controller.abort();
    }

    if (mode === 'attack') {
      const bowlList = customBowlersCsv ? customBowlersCsv.split(',') : [];
      if (!batterId || (!bowlingTeamId && bowlList.length === 0)) {
        setAttack(null);
        setLoading(false);
        return () => controller.abort();
      }
      setLoading(true);
      try {
        fetchBatterVsAttack(
          batterId,
          {
            bowlerIds: bowlList.length > 0 ? bowlList : undefined,
            bowlingTeamId: bowlList.length === 0 ? bowlingTeamId || undefined : undefined,
          },
          filters,
          controller.signal,
        )
          .then((res) => setAttack(res.data))
          .catch((err: unknown) => {
            if ((err as { name?: string })?.name === 'AbortError') return;
            setError(err);
          })
          .finally(() => {
            if (!controller.signal.aborted) setLoading(false);
          });
      } catch (syncErr) {
        setError(syncErr);
        setLoading(false);
      }
      return () => controller.abort();
    }

    // Matrix mode
    const batList = customBattersCsv ? customBattersCsv.split(',') : [];
    const bowlList = customBowlersCsv ? customBowlersCsv.split(',') : [];
    const hasBattersSide = Boolean(battingTeamId) || batList.length > 0;
    const hasBowlersSide = Boolean(bowlingTeamId) || bowlList.length > 0;
    if (!hasBattersSide || !hasBowlersSide) {
      setMatrix(null);
      setLoading(false);
      return () => controller.abort();
    }
    setLoading(true);
    try {
      fetchMatchupMatrix(
        {
          batterIds: batList.length > 0 ? batList : undefined,
          bowlerIds: bowlList.length > 0 ? bowlList : undefined,
          battingTeamId: batList.length === 0 ? battingTeamId || undefined : undefined,
          bowlingTeamId: bowlList.length === 0 ? bowlingTeamId || undefined : undefined,
        },
        filters,
        controller.signal,
      )
        .then((res) => setMatrix(res.data))
        .catch((err: unknown) => {
          if ((err as { name?: string })?.name === 'AbortError') return;
          setError(err);
        })
        .finally(() => {
          if (!controller.signal.aborted) setLoading(false);
        });
    } catch (syncErr) {
      setError(syncErr);
      setLoading(false);
    }
    return () => controller.abort();
  }, [
    mode,
    batterId,
    bowlerId,
    battingTeamId,
    bowlingTeamId,
    customBattersCsv,
    customBowlersCsv,
    filters,
    reloadNonce,
  ]);

  const handleOpenDuelFromSubView = useCallback((batterId: string, bowlerId: string) => {
    setBatter({ player_id: batterId, name: batterId });
    setBowler({ player_id: bowlerId, name: bowlerId });
    setMode('duel');
  }, []);

  const handleResetFilters = useCallback(() => {
    setFilters({
      scope: 'universal',
      includeDomestic: false,
      includeSuperOver: false,
    });
  }, []);

  const drawerTarget =
    mode === 'lineup'
      ? bowler
      : mode === 'attack'
        ? batter
        : drawerRole === 'find_batters_vs_bowler'
          ? bowler || batter
          : batter || bowler;
  const drawerExclude =
    drawerTarget?.player_id === batter?.player_id ? bowler?.player_id || null : batter?.player_id || null;

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="cric-card p-5 border-sky-400/25 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl sm:text-2xl font-bold text-slate-50 tracking-tight flex items-center gap-2">
              <Swords className="h-5 w-5 text-electric-400" />
              Tactical Matchup Finder
            </h1>
            <span className="rounded-full border border-sky-400/25 bg-navy-950 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-sky-300">
              All Formats · Observed + Shrunk SR
            </span>
          </div>
          <p className="text-xs text-slate-400 mt-1">
            Compare batter vs bowler duels, evaluate bowlers against batting lineups and batters
            against attacks, inspect interactive 11×11 squad matrices, and rank evidence-backed
            alternatives.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => {
              setDrawerRole(mode === 'lineup' ? 'find_batters_vs_bowler' : 'find_bowlers_for_batter');
              setDrawerOpen(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-xl border border-electric-400/40 bg-electric-500/20 px-3.5 py-2 text-xs font-semibold text-sky-100 hover:bg-electric-500/30 transition"
          >
            <GitCompare className="h-4 w-4 text-sky-300" />
            Alternative Matchups Drawer
          </button>
        </div>
      </div>

      {/* Mode Switcher */}
      <div
        role="tablist"
        aria-label="Matchup Finder Views"
        className="flex flex-wrap gap-2 rounded-2xl border border-sky-400/15 bg-[#080E20]/80 p-1.5"
      >
        {MODES.map((m) => {
          const Icon = m.icon;
          const active = mode === m.id;
          return (
            <button
              key={m.id}
              role="tab"
              type="button"
              aria-selected={active}
              onClick={() => setMode(m.id)}
              className={`inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                active
                  ? 'border border-sky-400/40 bg-electric-500/20 text-sky-100 shadow-blue-glow'
                  : 'border border-transparent text-slate-400 hover:bg-navy-900 hover:text-slate-100'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {m.label}
            </button>
          );
        })}
      </div>

      {/* Persistent Universal Filter Bar */}
      <MatchupFilterBar
        filters={filters}
        catalogs={catalogs}
        catalogsLoading={catalogsLoading}
        showOpponentFilter={mode === 'duel'}
        onChangeFilters={setFilters}
        onResetFilters={handleResetFilters}
      />

      {/* Mode-Specific Selection Controls */}
      <div className="cric-card p-5 space-y-4">
        {mode === 'duel' && (
          <div className="grid grid-cols-1 md:grid-cols-[1fr_auto_1fr] gap-3 items-end">
            <SinglePlayerPicker
              label="Batter"
              placeholder="Search any batter across Men's & Women's archives..."
              value={batter}
              genderFilter={filters.gender}
              excludePlayerId={bowler?.player_id}
              onSelect={setBatter}
              onClear={() => setBatter(null)}
            />
            <button
              type="button"
              aria-label="Swap Batter and Bowler"
              disabled={!batter && !bowler}
              onClick={() => {
                const prevB = batter;
                setBatter(bowler);
                setBowler(prevB);
              }}
              className="inline-flex items-center justify-center rounded-xl border border-sky-400/25 bg-navy-950 p-2.5 text-sky-200 hover:border-electric-400 disabled:opacity-40 transition"
            >
              <ArrowLeftRight className="h-4 w-4" />
            </button>
            <SinglePlayerPicker
              label="Bowler"
              placeholder="Search any bowler across Men's & Women's archives..."
              value={bowler}
              genderFilter={filters.gender}
              excludePlayerId={batter?.player_id}
              onSelect={setBowler}
              onClear={() => setBowler(null)}
            />
          </div>
        )}

        {mode === 'lineup' && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <SinglePlayerPicker
              label="Selected Bowler"
              placeholder="Search bowler..."
              value={bowler}
              genderFilter={filters.gender}
              onSelect={setBowler}
              onClear={() => setBowler(null)}
            />
            <div className="space-y-3">
              <div>
                <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                  Opposing Batting Team (or pick custom batters below)
                </label>
                <select
                  aria-label="Opposing Batting Team"
                  value={battingTeamId}
                  onChange={(e) => setBattingTeamId(e.target.value)}
                  className="cric-select w-full"
                >
                  <option value="">Select Batting Team from catalog...</option>
                  {catalogs.teams.map((t) => (
                    <option key={t.team_id} value={t.team_id}>
                      {t.canonical_team_name} ({t.gender === 'female' ? 'W' : 'M'} ·{' '}
                      {t.matches_played} matches)
                    </option>
                  ))}
                </select>
              </div>
              <MultiPlayerPicker
                label="Or Custom Batting Lineup"
                selectedPlayers={customBatters}
                genderFilter={filters.gender}
                excludePlayerId={bowler?.player_id}
                onChange={setCustomBatters}
              />
            </div>
          </div>
        )}

        {mode === 'attack' && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <SinglePlayerPicker
              label="Selected Batter"
              placeholder="Search batter..."
              value={batter}
              genderFilter={filters.gender}
              onSelect={setBatter}
              onClear={() => setBatter(null)}
            />
            <div className="space-y-3">
              <div>
                <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                  Opposing Bowling Team (or pick custom bowlers below)
                </label>
                <select
                  aria-label="Opposing Bowling Team"
                  value={bowlingTeamId}
                  onChange={(e) => setBowlingTeamId(e.target.value)}
                  className="cric-select w-full"
                >
                  <option value="">Select Bowling Team from catalog...</option>
                  {catalogs.teams.map((t) => (
                    <option key={t.team_id} value={t.team_id}>
                      {t.canonical_team_name} ({t.gender === 'female' ? 'W' : 'M'} ·{' '}
                      {t.matches_played} matches)
                    </option>
                  ))}
                </select>
              </div>
              <MultiPlayerPicker
                label="Or Custom Bowling Attack"
                selectedPlayers={customBowlers}
                genderFilter={filters.gender}
                excludePlayerId={batter?.player_id}
                onChange={setCustomBowlers}
              />
            </div>
          </div>
        )}

        {mode === 'matrix' && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="space-y-3">
              <div>
                <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                  Batting Squad (Rows · max 11)
                </label>
                <select
                  aria-label="Matrix Batting Team"
                  value={battingTeamId}
                  onChange={(e) => setBattingTeamId(e.target.value)}
                  className="cric-select w-full"
                >
                  <option value="">Select Batting Team...</option>
                  {catalogs.teams.map((t) => (
                    <option key={t.team_id} value={t.team_id}>
                      {t.canonical_team_name} ({t.gender === 'female' ? 'W' : 'M'})
                    </option>
                  ))}
                </select>
              </div>
              <MultiPlayerPicker
                label="Custom Matrix Batters"
                selectedPlayers={customBatters}
                genderFilter={filters.gender}
                onChange={setCustomBatters}
              />
            </div>

            <div className="space-y-3">
              <div>
                <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                  Bowling Squad (Columns · max 11)
                </label>
                <select
                  aria-label="Matrix Bowling Team"
                  value={bowlingTeamId}
                  onChange={(e) => setBowlingTeamId(e.target.value)}
                  className="cric-select w-full"
                >
                  <option value="">Select Bowling Team...</option>
                  {catalogs.teams.map((t) => (
                    <option key={t.team_id} value={t.team_id}>
                      {t.canonical_team_name} ({t.gender === 'female' ? 'W' : 'M'})
                    </option>
                  ))}
                </select>
              </div>
              <MultiPlayerPicker
                label="Custom Matrix Bowlers"
                selectedPlayers={customBowlers}
                genderFilter={filters.gender}
                onChange={setCustomBowlers}
              />
            </div>
          </div>
        )}
      </div>

      {/* Main Content */}
      {loading ? (
        <ExploitationLoadingGrid />
      ) : error ? (
        <ExploitationErrorCard
          error={error}
          onRetry={() => setReloadNonce((n) => n + 1)}
          onSelectFormat={(fmt) =>
            setFilters((prev) => ({
              ...prev,
              scope: 'universal',
              canonicalFormat: fmt,
              includeDomestic:
                fmt === 'First-Class' || fmt === 'List-A' ? true : prev.includeDomestic,
            }))
          }
          onSelectGender={(g) =>
            setFilters((prev) => ({
              ...prev,
              scope: 'universal',
              gender: g,
            }))
          }
        />
      ) : mode === 'duel' ? (
        duel ? (
          <DirectDuelSection
            duel={duel}
            onOpenAlternatives={(r) => {
              setDrawerRole(r);
              setDrawerOpen(true);
            }}
          />
        ) : (
          <EmptyStateCard
            title="Select a Batter and Bowler"
            message="Use the dynamic player search pickers above to inspect observed H2H records, Empirical Bayes SR estimates, phase breakdowns, and chronological match history."
          />
        )
      ) : mode === 'lineup' ? (
        lineup ? (
          <BowlerVsLineupSection data={lineup} onSelectDuel={handleOpenDuelFromSubView} />
        ) : (
          <EmptyStateCard
            title="Select a Bowler and Batting Lineup"
            message="Choose a bowler plus an opposing team (or up to 11 custom batters) to rank matchup targets and sample warnings."
          />
        )
      ) : mode === 'attack' ? (
        attack ? (
          <BatterVsAttackSection data={attack} onSelectDuel={handleOpenDuelFromSubView} />
        ) : (
          <EmptyStateCard
            title="Select a Batter and Bowling Attack"
            message="Choose a batter plus an opposing team (or up to 11 custom bowlers) to compare observed vs shrunk performance."
          />
        )
      ) : matrix ? (
        <MatrixSection matrix={matrix} onSelectDuel={handleOpenDuelFromSubView} />
      ) : (
        <EmptyStateCard
          title="Select Batting & Bowling Squads for Matrix"
          message="Select two teams or custom player lists (max 11 batters × 11 bowlers) to generate the interactive matchup matrix."
        />
      )}

      {/* Section F: Alternative Matchups Drawer */}
      <AlternativeMatchupsDrawer
        open={drawerOpen}
        targetPlayerId={drawerTarget?.player_id || null}
        targetPlayerName={drawerTarget?.name || null}
        excludePlayerId={drawerExclude}
        initialRole={drawerRole}
        teams={catalogs.teams}
        filters={filters}
        onClose={() => setDrawerOpen(false)}
        onSelectAlternativeDuel={(batId, bowlId) => handleOpenDuelFromSubView(batId, bowlId)}
      />
    </div>
  );
}
