import { History, Link2, Sparkles, Target } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import type { PracticeGoalOut } from '../../api/coachingApi';
import { fetchPlayers } from '../../api/dashboardApi';
import type { PlayerSummary } from '../../types/api';
import {
  createPracticeGoal,
  deletePracticeGoal,
  fetchGoalProgressHistory,
  importCoachGoalsToTracker,
  recordGoalProgressCheckpoint,
  type GoalProgressLogOut,
  type GoalStatusType,
} from '../../api/practiceApi';
import { GoalStatusBadge, PracticeConfirmDelete, PracticeSectionFrame } from './PracticeShared';

const GOAL_CATEGORIES = ['batting', 'bowling', 'fielding', 'wicketkeeping', 'fitness'] as const;
const GOAL_STATUSES: GoalStatusType[] = ['active', 'completed', 'paused', 'abandoned', 'archived'];
const COACH_PRESET_PLAYERS: Array<{
  id: string;
  name: string;
  label: string;
  format: string;
  gender: 'male' | 'female';
}> = [
  { id: 'ba607b88', name: 'V Kohli', label: "V Kohli (Men's T20I)", format: 'T20I', gender: 'male' },
  { id: '14f96089', name: 'A Zampa', label: "A Zampa (Men's T20I)", format: 'T20I', gender: 'male' },
  { id: 'be150fc8', name: 'EA Perry', label: "EA Perry (Women's T20I)", format: 'T20I', gender: 'female' },
  { id: '52d1dbc8', name: 'BL Mooney', label: "BL Mooney (Women's Hundred)", format: 'Hundred', gender: 'female' },
];

function addDaysIso(days: number): string {
  const dt = new Date();
  dt.setDate(dt.getDate() + days);
  return dt.toISOString().slice(0, 10);
}

function computeGoalPct(goal: PracticeGoalOut): number {
  const base = goal.baseline_value ?? 0;
  const target = goal.target_value;
  const current = goal.current_value;
  if (Math.abs(target - base) < 1e-6) {
    return current >= target ? 100 : 0;
  }
  const pct = ((current - base) / (target - base)) * 100;
  return Math.max(0, Math.min(100, Number(pct.toFixed(1))));
}

export function PracticeGoalsAndMilestonesPanel({
  goals,
  onMutated,
}: {
  goals: PracticeGoalOut[];
  onMutated: (notice: string) => Promise<void> | void;
}) {
  // Custom goal form state
  const [title, setTitle] = useState('');
  const [goalCategory, setGoalCategory] = useState<string>('batting');
  const [horizon, setHorizon] = useState<'short_term' | 'long_term'>('short_term');
  const [baselineValue, setBaselineValue] = useState('0');
  const [currentValue, setCurrentValue] = useState('0');
  const [targetValue, setTargetValue] = useState('80');
  const [unit, setUnit] = useState('%');
  const [startDate, setStartDate] = useState(addDaysIso(0));
  const [targetDate, setTargetDate] = useState(addDaysIso(28));
  const [description, setDescription] = useState('');
  const [progressNote, setProgressNote] = useState('');
  const [savingGoal, setSavingGoal] = useState(false);
  const [goalError, setGoalError] = useState<string | null>(null);

  // Module 7 Coach goal import state
  const [coachPlayerId, setCoachPlayerId] = useState('ba607b88');
  const [coachPlayerLabel, setCoachPlayerLabel] = useState('V Kohli');
  const [coachSearch, setCoachSearch] = useState('');
  const [coachSearchResults, setCoachSearchResults] = useState<PlayerSummary[]>([]);
  const [coachFormat, setCoachFormat] = useState('T20I');
  const [coachGender, setCoachGender] = useState<'male' | 'female'>('male');
  const [coachHorizon, setCoachHorizon] = useState<'' | 'short_term' | 'long_term'>('');
  const [importing, setImporting] = useState(false);
  const [importNotice, setImportNotice] = useState<string | null>(null);

  // Filter + checkpoint + history state
  const [statusFilter, setStatusFilter] = useState<'all' | GoalStatusType>('all');
  const [checkpointGoalId, setCheckpointGoalId] = useState<number | null>(null);
  const [checkpointValue, setCheckpointValue] = useState('');
  const [checkpointStatus, setCheckpointStatus] = useState<GoalStatusType>('active');
  const [checkpointNote, setCheckpointNote] = useState('');
  const [historyMap, setHistoryMap] = useState<Record<number, GoalProgressLogOut[]>>({});
  const [openHistoryId, setOpenHistoryId] = useState<number | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);

  const handleCreateGoal = async (e: FormEvent) => {
    e.preventDefault();
    setGoalError(null);
    if (!title.trim()) {
      setGoalError('Goal title is required.');
      return;
    }
    const baseNum = Number(baselineValue);
    const currNum = Number(currentValue);
    const targetNum = Number(targetValue);
    if (!Number.isFinite(targetNum) || targetNum <= 0) {
      setGoalError('Target value must be greater than zero.');
      return;
    }
    setSavingGoal(true);
    try {
      await createPracticeGoal({
        title: title.trim(),
        description: description.trim() || undefined,
        goal_category: goalCategory,
        baseline_value: Number.isFinite(baseNum) ? baseNum : 0,
        current_value: Number.isFinite(currNum) ? currNum : 0,
        target_value: targetNum,
        unit: unit.trim() || 'pts',
        start_date: startDate,
        target_date: targetDate,
        status: 'active',
        horizon,
        progress_note: progressNote.trim() || undefined,
      });
      setTitle('');
      setDescription('');
      setProgressNote('');
      await onMutated('Custom training goal created.');
    } catch (err) {
      setGoalError(err instanceof Error ? err.message : 'Unable to create goal.');
    } finally {
      setSavingGoal(false);
    }
  };

  const handleSearchCoachPlayers = async (query: string) => {
    setCoachSearch(query);
    if (query.trim().length < 2) {
      setCoachSearchResults([]);
      return;
    }
    try {
      const res = await fetchPlayers({ q: query.trim(), scope: 'universal', pageSize: 6 });
      setCoachSearchResults(res.data);
    } catch {
      setCoachSearchResults([]);
    }
  };

  const handleImportCoachGoals = async () => {
    if (!coachPlayerId.trim()) return;
    setGoalError(null);
    setImportNotice(null);
    setImporting(true);
    try {
      const res = await importCoachGoalsToTracker({
        player_id: coachPlayerId.trim(),
        canonical_format: coachFormat,
        gender: coachGender,
        horizon: coachHorizon || undefined,
      });
      const d = res.data;
      setImportNotice(
        `Coach Import (${d.player_id}): ${d.committed_count} committed, ${d.skipped_duplicate_count} duplicate(s) skipped. ${d.goals_remain_active_notice}`,
      );
      await onMutated(`Imported ${d.committed_count} goal(s) from Personal Coach.`);
    } catch (err) {
      setGoalError(err instanceof Error ? err.message : 'Failed to import Personal Coach goals.');
    } finally {
      setImporting(false);
    }
  };

  const openCheckpoint = (goal: PracticeGoalOut) => {
    setCheckpointGoalId(goal.id);
    setCheckpointValue(String(goal.current_value));
    setCheckpointStatus((goal.status as GoalStatusType) || 'active');
    setCheckpointNote('');
  };

  const handleSaveCheckpoint = async (goalId: number) => {
    const val = Number(checkpointValue);
    if (!Number.isFinite(val)) return;
    setSavingGoal(true);
    try {
      await recordGoalProgressCheckpoint(goalId, {
        current_value: val,
        status: checkpointStatus,
        note: checkpointNote.trim() || undefined,
      });
      setCheckpointGoalId(null);
      const hist = await fetchGoalProgressHistory(goalId);
      setHistoryMap((prev) => ({ ...prev, [goalId]: hist.data }));
      await onMutated('Goal progress checkpoint recorded.');
    } catch (err) {
      setGoalError(err instanceof Error ? err.message : 'Failed to record checkpoint.');
    } finally {
      setSavingGoal(false);
    }
  };

  const toggleHistory = async (goalId: number) => {
    if (openHistoryId === goalId) {
      setOpenHistoryId(null);
      return;
    }
    setOpenHistoryId(goalId);
    try {
      const res = await fetchGoalProgressHistory(goalId);
      setHistoryMap((prev) => ({ ...prev, [goalId]: res.data }));
    } catch {
      setHistoryMap((prev) => ({ ...prev, [goalId]: [] }));
    }
  };

  const handleDeleteGoal = async (goalId: number) => {
    setSavingGoal(true);
    try {
      await deletePracticeGoal(goalId);
      setConfirmDeleteId(null);
      await onMutated('Goal deleted.');
    } catch (err) {
      setGoalError(err instanceof Error ? err.message : 'Failed to delete goal.');
    } finally {
      setSavingGoal(false);
    }
  };

  const filteredGoals =
    statusFilter === 'all' ? goals : goals.filter((g) => String(g.status) === statusFilter);

  return (
    <PracticeSectionFrame
      id="practice-goals-section"
      title="Goal Management, Milestones & Personal Coach Bridge"
      subtitle="Create custom targets, import goals generated by Module 7 Personal Coach (duplicate-safe), and record progress checkpoints without auto-completing from drills."
      badge={
        <span className="inline-flex items-center gap-1 rounded-full border border-emerald-400/25 bg-emerald-500/10 px-2.5 py-0.5 text-[10px] font-medium text-emerald-200">
          <Target className="h-3 w-3" /> {goals.length} Total Goals
        </span>
      }
      actions={
        <div className="flex flex-wrap gap-1">
          {(['all', ...GOAL_STATUSES] as const).map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setStatusFilter(st)}
              className={`rounded-lg border px-2 py-1 text-[11px] capitalize transition ${
                statusFilter === st
                  ? 'border-sky-400/40 bg-sky-500/20 text-white'
                  : 'border-sky-400/15 bg-navy-900/70 text-slate-400 hover:text-white'
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      }
    >
      {goalError && (
        <div className="rounded-lg border border-rose-400/35 bg-rose-500/15 px-3 py-2 text-xs text-rose-200">
          {goalError}
        </div>
      )}

      {importNotice && (
        <div className="rounded-lg border border-sky-400/30 bg-sky-500/10 px-3 py-2 text-xs text-sky-100">
          {importNotice}
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Left column: Create Custom Goal + Coach Import */}
        <div className="xl:col-span-5 space-y-4">
          <form
            onSubmit={handleCreateGoal}
            className="cric-panel p-4 space-y-3 border border-sky-400/15"
            aria-label="Custom goal form"
          >
            <h3 className="text-sm font-semibold text-white">Create Custom Goal</h3>
            <input
              type="text"
              required
              placeholder="Goal title (e.g., Raise powerplay boundary strike efficiency)"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="cric-input w-full text-xs"
            />
            <div className="grid grid-cols-2 gap-2.5">
              <label className="space-y-1 text-[11px] text-slate-300">
                <span>Category</span>
                <select
                  value={goalCategory}
                  onChange={(e) => setGoalCategory(e.target.value)}
                  className="cric-select w-full text-xs"
                >
                  {GOAL_CATEGORIES.map((cat) => (
                    <option key={cat} value={cat}>
                      {cat}
                    </option>
                  ))}
                </select>
              </label>
              <label className="space-y-1 text-[11px] text-slate-300">
                <span>Horizon</span>
                <select
                  value={horizon}
                  onChange={(e) => setHorizon(e.target.value as 'short_term' | 'long_term')}
                  className="cric-select w-full text-xs"
                >
                  <option value="short_term">Short Term (4-Week)</option>
                  <option value="long_term">Long Term (12-Week)</option>
                </select>
              </label>
            </div>

            <div className="grid grid-cols-4 gap-2">
              <label className="space-y-1 text-[11px] text-slate-300">
                <span>Baseline</span>
                <input
                  type="number"
                  step="any"
                  value={baselineValue}
                  onChange={(e) => setBaselineValue(e.target.value)}
                  className="cric-input w-full text-xs tabular-nums-mono"
                />
              </label>
              <label className="space-y-1 text-[11px] text-slate-300">
                <span>Current</span>
                <input
                  type="number"
                  step="any"
                  value={currentValue}
                  onChange={(e) => setCurrentValue(e.target.value)}
                  className="cric-input w-full text-xs tabular-nums-mono"
                />
              </label>
              <label className="space-y-1 text-[11px] text-slate-300">
                <span>Target</span>
                <input
                  type="number"
                  step="any"
                  required
                  value={targetValue}
                  onChange={(e) => setTargetValue(e.target.value)}
                  className="cric-input w-full text-xs tabular-nums-mono"
                />
              </label>
              <label className="space-y-1 text-[11px] text-slate-300">
                <span>Unit</span>
                <input
                  type="text"
                  required
                  value={unit}
                  onChange={(e) => setUnit(e.target.value)}
                  className="cric-input w-full text-xs"
                />
              </label>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <label className="space-y-1 text-[11px] text-slate-300">
                <span>Start Date</span>
                <input
                  type="date"
                  required
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                  className="cric-input w-full text-xs"
                />
              </label>
              <label className="space-y-1 text-[11px] text-slate-300">
                <span>Deadline</span>
                <input
                  type="date"
                  required
                  value={targetDate}
                  onChange={(e) => setTargetDate(e.target.value)}
                  className="cric-input w-full text-xs"
                />
              </label>
            </div>

            <input
              type="text"
              placeholder="Milestone criteria / initial progress note (optional)"
              value={progressNote}
              onChange={(e) => setProgressNote(e.target.value)}
              className="cric-input w-full text-xs"
            />

            <button
              type="submit"
              disabled={savingGoal}
              className="w-full rounded-xl bg-electric-500 px-4 py-2 text-xs font-semibold text-white hover:bg-electric-400 disabled:opacity-50"
            >
              {savingGoal ? 'Saving...' : 'Create Goal'}
            </button>
          </form>

          {/* Module 7 Import Panel */}
          <div className="cric-panel p-4 space-y-3 border border-sky-400/20">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-white flex items-center gap-1.5">
                <Sparkles className="h-3.5 w-3.5 text-sky-400" /> Import from Personal Coach
              </h3>
              <span className="text-[10px] text-sky-300 uppercase tracking-wider">Module 7 Bridge</span>
            </div>
            <p className="text-[11px] text-slate-400 leading-relaxed">
              Generate and import data-backed goals from Personal Cricket Coach directly into your tracker. Repeated
              imports skip existing duplicates automatically.
            </p>

            <div className="flex flex-wrap gap-1.5">
              {COACH_PRESET_PLAYERS.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => {
                    setCoachPlayerId(p.id);
                    setCoachPlayerLabel(p.name);
                    setCoachFormat(p.format);
                    setCoachGender(p.gender);
                    setCoachSearchResults([]);
                  }}
                  className={`rounded-lg border px-2 py-1 text-[11px] ${
                    coachPlayerId === p.id
                      ? 'border-sky-400/45 bg-sky-500/20 text-white'
                      : 'border-sky-400/15 bg-navy-900 text-slate-300'
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>

            <div className="space-y-1.5">
              <input
                type="search"
                aria-label="Search player for Coach goal import"
                placeholder="Search any player name (e.g., Bumrah, Mandhana)..."
                value={coachSearch}
                onChange={(e) => void handleSearchCoachPlayers(e.target.value)}
                className="cric-input w-full text-xs"
              />
              {coachSearchResults.length > 0 && (
                <div className="rounded-lg border border-sky-400/20 bg-navy-950/90 divide-y divide-sky-400/10 max-h-36 overflow-y-auto">
                  {coachSearchResults.map((pl) => (
                    <button
                      key={pl.player_id}
                      type="button"
                      onClick={() => {
                        setCoachPlayerId(pl.player_id);
                        setCoachPlayerLabel(pl.name);
                        setCoachGender(pl.has_female_matches && !pl.has_male_matches ? 'female' : 'male');
                        setCoachSearch(pl.name);
                        setCoachSearchResults([]);
                      }}
                      className="w-full px-2.5 py-1.5 text-left text-xs text-slate-200 hover:bg-sky-500/15 flex items-center justify-between gap-2"
                    >
                      <span>{pl.name}</span>
                      <span className="font-mono text-[10px] text-slate-400">{pl.player_id}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="grid grid-cols-3 gap-2">
              <input
                type="text"
                aria-label="Coach player ID"
                placeholder="Canonical ID (e.g. ba607b88)"
                title={`Selected: ${coachPlayerLabel}`}
                value={coachPlayerId}
                onChange={(e) => setCoachPlayerId(e.target.value)}
                className="cric-input text-xs font-mono"
              />
              <select
                aria-label="Coach import format"
                value={coachFormat}
                onChange={(e) => setCoachFormat(e.target.value)}
                className="cric-select text-xs"
              >
                {['T20I', 'T20', 'ODI', 'Test', 'Hundred', 'First-Class', 'List-A'].map((fmt) => (
                  <option key={fmt} value={fmt}>
                    {fmt}
                  </option>
                ))}
              </select>
              <select
                aria-label="Coach import gender"
                value={coachGender}
                onChange={(e) => setCoachGender(e.target.value as 'male' | 'female')}
                className="cric-select text-xs"
              >
                <option value="male">Men</option>
                <option value="female">Women</option>
              </select>
            </div>

            <div className="flex items-center gap-2">
              <select
                aria-label="Coach import horizon"
                value={coachHorizon}
                onChange={(e) => setCoachHorizon(e.target.value as '' | 'short_term' | 'long_term')}
                className="cric-select text-xs flex-1"
              >
                <option value="">Both 4-Week & 12-Week Goals</option>
                <option value="short_term">Short Term (4-Week) Only</option>
                <option value="long_term">Long Term (12-Week) Only</option>
              </select>
              <button
                type="button"
                disabled={importing || !coachPlayerId.trim()}
                onClick={handleImportCoachGoals}
                className="rounded-xl border border-sky-400/35 bg-sky-500/20 px-3.5 py-2 text-xs font-semibold text-white hover:bg-sky-500/30 disabled:opacity-50"
              >
                {importing ? 'Importing...' : 'Import Goals'}
              </button>
            </div>
          </div>
        </div>

        {/* Right column: Active, Paused, Completed & Abandoned Goals */}
        <div className="xl:col-span-7 space-y-2.5 max-h-[680px] overflow-y-auto pr-1">
          {filteredGoals.length === 0 ? (
            <div className="cric-panel p-6 text-center text-xs text-slate-400">
              No goals in this view yet. Create a custom goal or import from Personal Cricket Coach.
            </div>
          ) : (
            filteredGoals.map((goal) => {
              const pct = computeGoalPct(goal);
              const logs = historyMap[goal.id];
              return (
                <div key={goal.id} className="cric-panel p-3.5 space-y-2.5 border border-sky-400/15">
                  <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-2">
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h4 className="text-sm font-semibold text-white">{goal.title}</h4>
                        <GoalStatusBadge status={String(goal.status)} />
                        {goal.horizon && (
                          <span className="rounded-full border border-sky-400/20 bg-navy-900 px-2 py-0.5 text-[10px] text-sky-200">
                            {goal.horizon === 'short_term' ? '4-Week' : '12-Week'}
                          </span>
                        )}
                        {goal.linked_player_id && (
                          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-400/25 bg-emerald-500/10 px-2 py-0.5 text-[10px] text-emerald-200">
                            <Link2 className="h-2.5 w-2.5" /> Coach: {goal.linked_player_id}
                          </span>
                        )}
                      </div>
                      {goal.description && <p className="text-[11px] text-slate-400">{goal.description}</p>}
                      <div className="text-[11px] text-slate-300 tabular-nums-mono">
                        Baseline: {goal.baseline_value ?? 0} → Current:{' '}
                        <span className="font-semibold text-white">{goal.current_value}</span> / Target:{' '}
                        <span className="text-sky-300">{goal.target_value}</span> {goal.unit} ({pct}%)
                        <span className="text-slate-500 ml-2">
                          • Window: {goal.start_date} → {goal.target_date}
                        </span>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                      <button
                        type="button"
                        onClick={() => openCheckpoint(goal)}
                        className="rounded-lg border border-sky-400/30 bg-sky-500/15 px-2.5 py-1 text-[11px] font-medium text-sky-100 hover:bg-sky-500/25"
                      >
                        Update Progress
                      </button>
                      <button
                        type="button"
                        onClick={() => toggleHistory(goal.id)}
                        className="inline-flex items-center gap-1 rounded-lg border border-sky-400/20 bg-navy-900 px-2.5 py-1 text-[11px] text-slate-200 hover:text-white"
                      >
                        <History className="h-3 w-3" /> History
                      </button>
                      <PracticeConfirmDelete
                        confirming={confirmDeleteId === goal.id}
                        onToggle={(next) => setConfirmDeleteId(next ? goal.id : null)}
                        onConfirm={() => handleDeleteGoal(goal.id)}
                        disabled={savingGoal}
                      />
                    </div>
                  </div>

                  {/* Progress Bar */}
                  <div className="h-1.5 rounded-full bg-navy-950 overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all ${
                        String(goal.status) === 'completed'
                          ? 'bg-emerald-400'
                          : String(goal.status) === 'abandoned'
                            ? 'bg-rose-400'
                            : 'bg-electric-400'
                      }`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>

                  {/* Checkpoint form */}
                  {checkpointGoalId === goal.id && (
                    <div className="rounded-lg border border-sky-400/25 bg-navy-950/80 p-2.5 grid grid-cols-1 sm:grid-cols-5 gap-2 items-center">
                      <input
                        type="number"
                        step="any"
                        aria-label={`Checkpoint value for ${goal.title}`}
                        value={checkpointValue}
                        onChange={(e) => setCheckpointValue(e.target.value)}
                        className="cric-input text-xs tabular-nums-mono"
                      />
                      <select
                        aria-label={`Checkpoint status for ${goal.title}`}
                        value={checkpointStatus}
                        onChange={(e) => setCheckpointStatus(e.target.value as GoalStatusType)}
                        className="cric-select text-xs"
                      >
                        {GOAL_STATUSES.map((st) => (
                          <option key={st} value={st}>
                            {st}
                          </option>
                        ))}
                      </select>
                      <input
                        type="text"
                        placeholder="Milestone checkpoint note"
                        value={checkpointNote}
                        onChange={(e) => setCheckpointNote(e.target.value)}
                        className="cric-input sm:col-span-2 text-xs"
                      />
                      <div className="flex gap-1.5">
                        <button
                          type="button"
                          disabled={savingGoal}
                          onClick={() => handleSaveCheckpoint(goal.id)}
                          className="rounded-lg bg-electric-500 px-2.5 py-1.5 text-[11px] font-semibold text-white hover:bg-electric-400"
                        >
                          Save
                        </button>
                        <button
                          type="button"
                          onClick={() => setCheckpointGoalId(null)}
                          className="rounded-lg border border-slate-600 px-2 py-1.5 text-[11px] text-slate-300"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  )}

                  {/* Progress history timeline */}
                  {openHistoryId === goal.id && (
                    <div className="pt-2 border-t border-sky-400/10 space-y-1.5">
                      <div className="text-[11px] font-semibold text-sky-200 uppercase tracking-wider">
                        Timestamped Progress Logs
                      </div>
                      {!logs || logs.length === 0 ? (
                        <div className="text-[11px] text-slate-400">No checkpoint updates logged yet.</div>
                      ) : (
                        <ul className="space-y-1 text-[11px] text-slate-300 tabular-nums-mono">
                          {logs.map((entry) => (
                            <li
                              key={entry.id}
                              className="flex flex-wrap items-center justify-between gap-2 rounded bg-navy-950/60 px-2.5 py-1"
                            >
                              <span>
                                {entry.previous_value ?? '—'} → <strong className="text-white">{entry.new_value}</strong>{' '}
                                {goal.unit} ({entry.previous_status ?? 'new'} → {entry.new_status})
                                {entry.note ? ` — "${entry.note}"` : ''}
                              </span>
                              <span className="text-slate-500">{entry.recorded_at}</span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      </div>
    </PracticeSectionFrame>
  );
}
