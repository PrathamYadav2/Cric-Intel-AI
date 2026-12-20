import { useMemo, useState } from 'react';
import { ArrowUpDown, Filter, MapPin, Swords } from 'lucide-react';
import type {
  CanonicalFormat,
  GenderParam,
  OppositionDNAProfile,
  VenueDNAProfile,
} from '../../types/api';
import { formatCompactNumber } from '../../utils/formatters';
import { DataStatusBadge, DnaSectionFrame } from './DnaShared';

type EntityMode = 'opposition' | 'venues';
type RoleMode = 'batting' | 'bowling';
type SortKey = 'primary_count' | 'average' | 'rate' | 'matches';

export function OppositionVenueTab({
  oppositionData,
  oppositionLoading,
  oppositionError,
  onRetryOpposition,
  venueData,
  venueLoading,
  venueError,
  onRetryVenue,
  onSelectFormat,
  onSelectGender,
  onFilterByOpponent,
  onFilterByVenue,
}: {
  oppositionData: OppositionDNAProfile | null;
  oppositionLoading: boolean;
  oppositionError: unknown;
  onRetryOpposition: () => void;
  venueData: VenueDNAProfile | null;
  venueLoading: boolean;
  venueError: unknown;
  onRetryVenue: () => void;
  onSelectFormat: (fmt: CanonicalFormat) => void;
  onSelectGender: (gender: GenderParam) => void;
  onFilterByOpponent: (opponentTeamId: string) => void;
  onFilterByVenue: (venueId: string) => void;
}) {
  const [entityMode, setEntityMode] = useState<EntityMode>('opposition');
  const [roleMode, setRoleMode] = useState<RoleMode>('batting');
  const [sortBy, setSortBy] = useState<SortKey>('primary_count');

  const oppBatRows = useMemo(() => {
    const rows = [...(oppositionData?.batting_by_opponent ?? [])];
    rows.sort((a, b) => {
      if (sortBy === 'average') return (b.average ?? -1) - (a.average ?? -1);
      if (sortBy === 'rate') return (b.strike_rate ?? -1) - (a.strike_rate ?? -1);
      if (sortBy === 'matches') return b.matches_count - a.matches_count;
      return b.runs - a.runs;
    });
    return rows;
  }, [oppositionData, sortBy]);

  const oppBowlRows = useMemo(() => {
    const rows = [...(oppositionData?.bowling_by_opponent ?? [])];
    rows.sort((a, b) => {
      if (sortBy === 'average') return (a.bowling_average ?? 999) - (b.bowling_average ?? 999);
      if (sortBy === 'rate') return (a.economy ?? 999) - (b.economy ?? 999);
      if (sortBy === 'matches') return b.matches_count - a.matches_count;
      return b.wickets - a.wickets;
    });
    return rows;
  }, [oppositionData, sortBy]);

  const venueBatRows = useMemo(() => {
    const rows = [...(venueData?.batting_by_venue ?? [])];
    rows.sort((a, b) => {
      if (sortBy === 'average') return (b.average ?? -1) - (a.average ?? -1);
      if (sortBy === 'rate') return (b.strike_rate ?? -1) - (a.strike_rate ?? -1);
      if (sortBy === 'matches') return b.matches_count - a.matches_count;
      return b.runs - a.runs;
    });
    return rows;
  }, [venueData, sortBy]);

  const venueBowlRows = useMemo(() => {
    const rows = [...(venueData?.bowling_by_venue ?? [])];
    rows.sort((a, b) => {
      if (sortBy === 'average') return (a.bowling_average ?? 999) - (b.bowling_average ?? 999);
      if (sortBy === 'rate') return (a.economy ?? 999) - (b.economy ?? 999);
      if (sortBy === 'matches') return b.matches_count - a.matches_count;
      return b.wickets - a.wickets;
    });
    return rows;
  }, [venueData, sortBy]);

  return (
    <div className="space-y-4">
      {/* Sub-navigation and sorting controls */}
      <div className="cric-panel p-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setEntityMode('opposition')}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold border transition ${
              entityMode === 'opposition'
                ? 'border-electric-400/50 bg-electric-500/20 text-white'
                : 'border-sky-400/15 bg-navy-950/70 text-slate-300 hover:text-white'
            }`}
          >
            <Swords className="h-3.5 w-3.5 text-sky-400" />
            Opposition Splits ({oppBatRows.length + oppBowlRows.length})
          </button>

          <button
            type="button"
            onClick={() => setEntityMode('venues')}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold border transition ${
              entityMode === 'venues'
                ? 'border-electric-400/50 bg-electric-500/20 text-white'
                : 'border-sky-400/15 bg-navy-950/70 text-slate-300 hover:text-white'
            }`}
          >
            <MapPin className="h-3.5 w-3.5 text-sky-400" />
            Venue Splits ({venueBatRows.length + venueBowlRows.length})
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl border border-sky-400/15 bg-navy-950/80 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setRoleMode('batting')}
              className={`rounded-lg px-3 py-1 font-medium transition ${
                roleMode === 'batting' ? 'bg-electric-500/25 text-white' : 'text-slate-400'
              }`}
            >
              Batting
            </button>
            <button
              type="button"
              onClick={() => setRoleMode('bowling')}
              className={`rounded-lg px-3 py-1 font-medium transition ${
                roleMode === 'bowling' ? 'bg-electric-500/25 text-white' : 'text-slate-400'
              }`}
            >
              Bowling
            </button>
          </div>

          <span className="inline-flex items-center gap-1 text-[11px] text-slate-400">
            <ArrowUpDown className="h-3 w-3" />
          </span>
          <select
            aria-label="Sort Records"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as SortKey)}
            className="cric-select text-xs"
          >
            <option value="primary_count">
              {roleMode === 'batting' ? 'Sort by Runs' : 'Sort by Wickets'}
            </option>
            <option value="average">Sort by Average</option>
            <option value="rate">
              {roleMode === 'batting' ? 'Sort by Strike Rate' : 'Sort by Economy'}
            </option>
            <option value="matches">Sort by Matches</option>
          </select>
        </div>
      </div>

      {entityMode === 'opposition' ? (
        <DnaSectionFrame
          loading={oppositionLoading}
          error={oppositionError}
          onRetry={onRetryOpposition}
          onSelectFormat={onSelectFormat}
          onSelectGender={onSelectGender}
          isEmpty={
            roleMode === 'batting' ? oppBatRows.length === 0 : oppBowlRows.length === 0
          }
          emptyTitle={`No ${roleMode === 'batting' ? 'Batting' : 'Bowling'} Opposition Splits`}
          emptyMessage="No opposition team breakdown matches this player and active filter combination."
        >
          <div className="cric-card p-5 overflow-x-auto">
            {roleMode === 'batting' ? (
              <table className="w-full text-left text-xs">
                <thead className="border-b border-sky-400/15 text-[11px] uppercase tracking-wider text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Opponent</th>
                    <th className="py-2 px-3">Format</th>
                    <th className="py-2 px-3">Inns (NO)</th>
                    <th className="py-2 px-3">Runs (HS)</th>
                    <th className="py-2 px-3">Avg</th>
                    <th className="py-2 px-3">SR</th>
                    <th className="py-2 px-3">Bdry % / Dot %</th>
                    <th className="py-2 px-3">Sample</th>
                    <th className="py-2 pl-3 text-right">Focus</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-sky-400/10">
                  {oppBatRows.map((r) => (
                    <tr
                      key={`${r.opponent_team_id}-${r.canonical_format}-${r.gender ?? ''}`}
                      className="hover:bg-sky-500/5"
                    >
                      <td className="py-2.5 pr-3 font-semibold text-slate-100">
                        {r.opponent_team_name}
                      </td>
                      <td className="py-2.5 px-3 text-sky-300">{r.canonical_format}</td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                        {r.innings_batted} ({r.not_outs})
                      </td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-slate-100 font-semibold">
                        {formatCompactNumber(r.runs)} ({r.highest_score})
                      </td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                        {r.average !== null && r.average !== undefined ? r.average.toFixed(2) : '—'}
                      </td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-sky-300">
                        {r.strike_rate !== null && r.strike_rate !== undefined
                          ? r.strike_rate.toFixed(1)
                          : '—'}
                      </td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                        {r.boundary_pct !== null && r.boundary_pct !== undefined
                          ? `${r.boundary_pct.toFixed(1)}%`
                          : '—'}{' '}
                        /{' '}
                        {r.dot_pct !== null && r.dot_pct !== undefined
                          ? `${r.dot_pct.toFixed(1)}%`
                          : '—'}
                      </td>
                      <td className="py-2.5 px-3">
                        <DataStatusBadge status={r.data_status} />
                      </td>
                      <td className="py-2.5 pl-3 text-right">
                        <button
                          type="button"
                          onClick={() => onFilterByOpponent(r.opponent_team_id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-sky-400/25 bg-navy-950 px-2 py-1 text-[11px] text-sky-300 hover:border-sky-400/50 transition"
                        >
                          <Filter className="h-3 w-3" />
                          Isolate
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <table className="w-full text-left text-xs">
                <thead className="border-b border-sky-400/15 text-[11px] uppercase tracking-wider text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Opponent</th>
                    <th className="py-2 px-3">Format</th>
                    <th className="py-2 px-3">Inns</th>
                    <th className="py-2 px-3">Overs / Wkts</th>
                    <th className="py-2 px-3">Bowl Avg</th>
                    <th className="py-2 px-3">Econ</th>
                    <th className="py-2 px-3">Dot %</th>
                    <th className="py-2 px-3">Sample</th>
                    <th className="py-2 pl-3 text-right">Focus</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-sky-400/10">
                  {oppBowlRows.map((r) => (
                    <tr
                      key={`${r.opponent_team_id}-${r.canonical_format}-${r.gender ?? ''}`}
                      className="hover:bg-sky-500/5"
                    >
                      <td className="py-2.5 pr-3 font-semibold text-slate-100">
                        {r.opponent_team_name}
                      </td>
                      <td className="py-2.5 px-3 text-sky-300">{r.canonical_format}</td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                        {r.innings_bowled}
                      </td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-slate-100 font-semibold">
                        {r.overs} / {r.wickets}
                      </td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                        {r.bowling_average !== null && r.bowling_average !== undefined
                          ? r.bowling_average.toFixed(2)
                          : '—'}
                      </td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-sky-300">
                        {r.economy !== null && r.economy !== undefined ? r.economy.toFixed(2) : '—'}
                      </td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                        {r.dot_pct !== null && r.dot_pct !== undefined
                          ? `${r.dot_pct.toFixed(1)}%`
                          : '—'}
                      </td>
                      <td className="py-2.5 px-3">
                        <DataStatusBadge status={r.data_status} />
                      </td>
                      <td className="py-2.5 pl-3 text-right">
                        <button
                          type="button"
                          onClick={() => onFilterByOpponent(r.opponent_team_id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-sky-400/25 bg-navy-950 px-2 py-1 text-[11px] text-sky-300 hover:border-sky-400/50 transition"
                        >
                          <Filter className="h-3 w-3" />
                          Isolate
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </DnaSectionFrame>
      ) : (
        <DnaSectionFrame
          loading={venueLoading}
          error={venueError}
          onRetry={onRetryVenue}
          onSelectFormat={onSelectFormat}
          onSelectGender={onSelectGender}
          isEmpty={
            roleMode === 'batting' ? venueBatRows.length === 0 : venueBowlRows.length === 0
          }
          emptyTitle={`No ${roleMode === 'batting' ? 'Batting' : 'Bowling'} Venue Splits`}
          emptyMessage="No canonical ground records match this player and active filter combination."
        >
          <div className="cric-card p-5 overflow-x-auto">
            {roleMode === 'batting' ? (
              <table className="w-full text-left text-xs">
                <thead className="border-b border-sky-400/15 text-[11px] uppercase tracking-wider text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Venue</th>
                    <th className="py-2 px-3">Format</th>
                    <th className="py-2 px-3">Inns (NO)</th>
                    <th className="py-2 px-3">Runs (HS)</th>
                    <th className="py-2 px-3">Avg</th>
                    <th className="py-2 px-3">SR</th>
                    <th className="py-2 px-3">Sample</th>
                    <th className="py-2 pl-3 text-right">Focus</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-sky-400/10">
                  {venueBatRows.map((r) => (
                    <tr
                      key={`${r.venue_id}-${r.canonical_format}-${r.gender ?? ''}`}
                      className="hover:bg-sky-500/5"
                    >
                      <td className="py-2.5 pr-3 font-semibold text-slate-100">
                        {r.canonical_venue_name}
                      </td>
                      <td className="py-2.5 px-3 text-sky-300">{r.canonical_format}</td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                        {r.innings_batted} ({r.not_outs})
                      </td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-slate-100 font-semibold">
                        {formatCompactNumber(r.runs)} ({r.highest_score})
                      </td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                        {r.average !== null && r.average !== undefined ? r.average.toFixed(2) : '—'}
                      </td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-sky-300">
                        {r.strike_rate !== null && r.strike_rate !== undefined
                          ? r.strike_rate.toFixed(1)
                          : '—'}
                      </td>
                      <td className="py-2.5 px-3">
                        <DataStatusBadge status={r.data_status} />
                      </td>
                      <td className="py-2.5 pl-3 text-right">
                        <button
                          type="button"
                          onClick={() => onFilterByVenue(r.venue_id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-sky-400/25 bg-navy-950 px-2 py-1 text-[11px] text-sky-300 hover:border-sky-400/50 transition"
                        >
                          <Filter className="h-3 w-3" />
                          Isolate
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <table className="w-full text-left text-xs">
                <thead className="border-b border-sky-400/15 text-[11px] uppercase tracking-wider text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Venue</th>
                    <th className="py-2 px-3">Format</th>
                    <th className="py-2 px-3">Inns</th>
                    <th className="py-2 px-3">Overs / Wkts</th>
                    <th className="py-2 px-3">Bowl Avg</th>
                    <th className="py-2 px-3">Econ</th>
                    <th className="py-2 px-3">Sample</th>
                    <th className="py-2 pl-3 text-right">Focus</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-sky-400/10">
                  {venueBowlRows.map((r) => (
                    <tr
                      key={`${r.venue_id}-${r.canonical_format}-${r.gender ?? ''}`}
                      className="hover:bg-sky-500/5"
                    >
                      <td className="py-2.5 pr-3 font-semibold text-slate-100">
                        {r.canonical_venue_name}
                      </td>
                      <td className="py-2.5 px-3 text-sky-300">{r.canonical_format}</td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                        {r.innings_bowled}
                      </td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-slate-100 font-semibold">
                        {r.overs} / {r.wickets}
                      </td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-slate-300">
                        {r.bowling_average !== null && r.bowling_average !== undefined
                          ? r.bowling_average.toFixed(2)
                          : '—'}
                      </td>
                      <td className="py-2.5 px-3 tabular-nums-mono text-sky-300">
                        {r.economy !== null && r.economy !== undefined ? r.economy.toFixed(2) : '—'}
                      </td>
                      <td className="py-2.5 px-3">
                        <DataStatusBadge status={r.data_status} />
                      </td>
                      <td className="py-2.5 pl-3 text-right">
                        <button
                          type="button"
                          onClick={() => onFilterByVenue(r.venue_id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-sky-400/25 bg-navy-950 px-2 py-1 text-[11px] text-sky-300 hover:border-sky-400/50 transition"
                        >
                          <Filter className="h-3 w-3" />
                          Isolate
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </DnaSectionFrame>
      )}
    </div>
  );
}
