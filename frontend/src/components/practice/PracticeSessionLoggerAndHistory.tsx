import { ChevronDown, ChevronUp, ClipboardList, Edit3, Plus, Search, Trash2 } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import type { CuratedDrill, PracticeGoalOut, PracticeSessionEntryOut } from '../../api/coachingApi';
import {
  addPracticeEntry,
  createPracticeSession,
  deletePracticeEntry,
  deletePracticeSession,
  fetchPracticeSessionDetail,
  updatePracticeEntry,
  updatePracticeSession,
  type PracticeEntryCreatePayload,
  type PracticeSessionDetailExt,
  type PracticeSessionSummaryExt,
  type SessionDifficultyType,
} from '../../api/practiceApi';
import { PracticeConfirmDelete, PracticeSectionFrame } from './PracticeShared';

const SESSION_TYPES = ['nets', 'match_sim', 'skill_drill', 'fitness', 'fielding', 'video_review'] as const;
const FOCUS_CATEGORIES = ['batting', 'bowling', 'fielding', 'wicketkeeping', 'fitness', 'mixed'] as const;
const ENTRY_CATEGORIES = ['batting', 'bowling', 'fielding', 'wicketkeeping', 'fitness'] as const;
const FORMAT_OPTIONS = ['', 'T20', 'T20I', 'ODI', 'Test', 'Hundred', 'First-Class', 'List-A'] as const;
const DIFFICULTIES: SessionDifficultyType[] = ['foundational', 'intermediate', 'advanced'];

function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

interface DraftEntryRow {
  localKey: string;
  skill_category: string;
  drill_id: string;
  drill_name: string;
  target: string;
  actual: string;
  unit: string;
  rating: string;
  notes: string;
}

function makeEmptyEntryRow(defaultCategory = 'batting'): DraftEntryRow {
  return {
    localKey: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    skill_category: defaultCategory,
    drill_id: '',
    drill_name: '',
    target: '30',
    actual: '24',
    unit: 'reps',
    rating: '4',
    notes: '',
  };
}

export interface SessionFilterState {
  q: string;
  trainingFocus: string;
  matchFormat: string;
  difficulty: '' | SessionDifficultyType;
  goalId: string;
}

export function PracticeSessionLoggerAndHistory({
  sessions,
  goals,
  drills,
  filters,
  onFiltersChange,
  onMutated,
}: {
  sessions: PracticeSessionSummaryExt[];
  goals: PracticeGoalOut[];
  drills: CuratedDrill[];
  filters: SessionFilterState;
  onFiltersChange: (next: SessionFilterState) => void;
  onMutated: (notice: string) => Promise<void> | void;
}) {
  const [editingSessionId, setEditingSessionId] = useState<number | null>(null);
  const [sessionDate, setSessionDate] = useState<string>(todayIso());
  const [durationMinutes, setDurationMinutes] = useState<string>('60');
  const [sessionType, setSessionType] = useState<string>('nets');
  const [trainingFocus, setTrainingFocus] = useState<string>('batting');
  const [matchFormat, setMatchFormat] = useState<string>('T20');
  const [sessionRating, setSessionRating] = useState<string>('4');
  const [difficulty, setDifficulty] = useState<SessionDifficultyType>('intermediate');
  const [goalId, setGoalId] = useState<string>('');
  const [location, setLocation] = useState<string>('');
  const [notes, setNotes] = useState<string>('');
  const [draftEntries, setDraftEntries] = useState<DraftEntryRow[]>([makeEmptyEntryRow('batting')]);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // Expanded session inspection + entry editing
  const [expandedSessionId, setExpandedSessionId] = useState<number | null>(null);
  const [expandedDetail, setExpandedDetail] = useState<PracticeSessionDetailExt | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);

  // Inline add-entry state for expanded session
  const [newEntryRow, setNewEntryRow] = useState<DraftEntryRow>(makeEmptyEntryRow('batting'));
  const [editingEntryId, setEditingEntryId] = useState<number | null>(null);
  const [editEntryDraft, setEditEntryDraft] = useState<DraftEntryRow | null>(null);

  const resetForm = () => {
    setEditingSessionId(null);
    setSessionDate(todayIso());
    setDurationMinutes('60');
    setSessionType('nets');
    setTrainingFocus('batting');
    setMatchFormat('T20');
    setSessionRating('4');
    setDifficulty('intermediate');
    setGoalId('');
    setLocation('');
    setNotes('');
    setDraftEntries([makeEmptyEntryRow('batting')]);
    setFormError(null);
  };

  const startEditSession = (session: PracticeSessionSummaryExt) => {
    setEditingSessionId(session.id);
    setSessionDate(session.session_date);
    setDurationMinutes(String(session.duration_minutes));
    setSessionType(session.session_type);
    setTrainingFocus(session.training_focus || 'batting');
    setMatchFormat(session.match_format || '');
    setSessionRating(session.session_rating ? String(session.session_rating) : '4');
    setDifficulty((session.difficulty as SessionDifficultyType) || 'intermediate');
    setGoalId(session.goal_id ? String(session.goal_id) : '');
    setLocation(session.location || '');
    setNotes(session.notes || '');
    setFormError(null);
  };

  const handleSelectCuratedDrill = (
    drillId: string,
    updater: (fn: (prev: DraftEntryRow) => DraftEntryRow) => void,
  ) => {
    const picked = drills.find((d) => d.drill_id === drillId);
    updater((prev) => ({
      ...prev,
      drill_id: drillId,
      drill_name: picked ? picked.title : prev.drill_name,
      skill_category: picked
        ? picked.skill_category === 'pressure'
          ? 'batting'
          : picked.skill_category
        : prev.skill_category,
    }));
  };

  const buildEntryPayload = (row: DraftEntryRow, linkedGoalId?: number): PracticeEntryCreatePayload => {
    const targetNum = row.target.trim() !== '' ? Number(row.target) : undefined;
    const actualNum = row.actual.trim() !== '' ? Number(row.actual) : undefined;
    const ratingNum = row.rating.trim() !== '' ? Number(row.rating) : undefined;
    return {
      skill_category: row.skill_category,
      drill_name: row.drill_name.trim(),
      target: targetNum !== undefined && !Number.isNaN(targetNum) ? targetNum : undefined,
      actual: actualNum !== undefined && !Number.isNaN(actualNum) ? actualNum : undefined,
      unit: row.unit.trim() || undefined,
      rating: ratingNum !== undefined && !Number.isNaN(ratingNum) ? ratingNum : undefined,
      notes: row.notes.trim() || undefined,
      drill_id: row.drill_id || undefined,
      goal_id: linkedGoalId,
    };
  };

  const handleSaveSession = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    const parsedDuration = Number(durationMinutes);
    if (!Number.isFinite(parsedDuration) || parsedDuration < 1 || parsedDuration > 720) {
      setFormError('Duration must be between 1 and 720 minutes.');
      return;
    }
    const parsedGoalId = goalId ? Number(goalId) : undefined;
    const parsedRating = sessionRating ? Number(sessionRating) : undefined;

    setSaving(true);
    try {
      if (editingSessionId !== null) {
        await updatePracticeSession(editingSessionId, {
          session_date: sessionDate,
          session_type: sessionType,
          duration_minutes: parsedDuration,
          location: location.trim() || undefined,
          notes: notes.trim() || undefined,
          match_format: matchFormat || undefined,
          training_focus: trainingFocus,
          session_rating: parsedRating,
          difficulty,
          goal_id: parsedGoalId,
        });
        if (expandedSessionId === editingSessionId) {
          const detail = await fetchPracticeSessionDetail(editingSessionId);
          setExpandedDetail(detail.data);
        }
        resetForm();
        await onMutated('Practice session updated.');
      } else {
        const cleanEntries = draftEntries
          .filter((row) => row.drill_name.trim().length > 0)
          .map((row) => buildEntryPayload(row, parsedGoalId));
        await createPracticeSession({
          session_date: sessionDate,
          session_type: sessionType,
          duration_minutes: parsedDuration,
          location: location.trim() || undefined,
          notes: notes.trim() || undefined,
          match_format: matchFormat || undefined,
          training_focus: trainingFocus,
          session_rating: parsedRating,
          difficulty,
          goal_id: parsedGoalId,
          entries: cleanEntries,
        });
        resetForm();
        await onMutated(`Practice session logged (${cleanEntries.length} drill record(s)).`);
      }
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Unable to save practice session.');
    } finally {
      setSaving(false);
    }
  };

  const toggleExpandSession = async (sessionId: number) => {
    if (expandedSessionId === sessionId) {
      setExpandedSessionId(null);
      setExpandedDetail(null);
      setEditingEntryId(null);
      return;
    }
    setExpandedSessionId(sessionId);
    setDetailLoading(true);
    try {
      const res = await fetchPracticeSessionDetail(sessionId);
      setExpandedDetail(res.data);
    } catch {
      setExpandedDetail(null);
    } finally {
      setDetailLoading(false);
    }
  };

  const handleAddInlineEntry = async (session: PracticeSessionDetailExt) => {
    if (!newEntryRow.drill_name.trim()) return;
    setSaving(true);
    try {
      await addPracticeEntry(
        session.id,
        buildEntryPayload(newEntryRow, session.goal_id ?? undefined),
      );
      setNewEntryRow(makeEmptyEntryRow(session.training_focus || 'batting'));
      await onMutated('Drill record added to session.');
      const refreshed = await fetchPracticeSessionDetail(session.id);
      setExpandedDetail(refreshed.data);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Failed to add drill entry.');
    } finally {
      setSaving(false);
    }
  };

  const startEditEntry = (entry: PracticeSessionEntryOut) => {
    setEditingEntryId(entry.id);
    setEditEntryDraft({
      localKey: String(entry.id),
      skill_category: entry.skill_category,
      drill_id: entry.drill_id || '',
      drill_name: entry.drill_name,
      target: entry.target !== null && entry.target !== undefined ? String(entry.target) : '',
      actual: entry.actual !== null && entry.actual !== undefined ? String(entry.actual) : '',
      unit: entry.unit || 'reps',
      rating: entry.rating !== null && entry.rating !== undefined ? String(entry.rating) : '4',
      notes: entry.notes || '',
    });
  };

  const handleSaveEntryEdit = async (sessionId: number, entryId: number) => {
    if (!editEntryDraft || !editEntryDraft.drill_name.trim()) return;
    setSaving(true);
    try {
      await updatePracticeEntry(entryId, buildEntryPayload(editEntryDraft));
      setEditingEntryId(null);
      setEditEntryDraft(null);
      await onMutated('Drill record updated.');
      const refreshed = await fetchPracticeSessionDetail(sessionId);
      setExpandedDetail(refreshed.data);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Failed to update drill entry.');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteEntry = async (sessionId: number, entryId: number) => {
    setSaving(true);
    try {
      await deletePracticeEntry(entryId);
      await onMutated('Drill record removed.');
      const refreshed = await fetchPracticeSessionDetail(sessionId);
      setExpandedDetail(refreshed.data);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Failed to delete drill entry.');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteSession = async (sessionId: number) => {
    setSaving(true);
    try {
      await deletePracticeSession(sessionId);
      setConfirmDeleteId(null);
      if (expandedSessionId === sessionId) {
        setExpandedSessionId(null);
        setExpandedDetail(null);
      }
      if (editingSessionId === sessionId) resetForm();
      await onMutated('Practice session deleted.');
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Failed to delete practice session.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <PracticeSectionFrame
      id="practice-sessions-section"
      title="Practice Session Management & Drill Log"
      subtitle="Log training sessions across batting, bowling, fielding, wicketkeeping & fitness. Pick curated Coach drills or custom exercises."
      badge={
        <span className="inline-flex items-center gap-1 rounded-full border border-sky-400/25 bg-sky-500/10 px-2.5 py-0.5 text-[10px] font-medium text-sky-200">
          <ClipboardList className="h-3 w-3" /> {sessions.length} Shown
        </span>
      }
    >
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Session Create / Edit Form */}
        <form
          onSubmit={handleSaveSession}
          className="xl:col-span-5 cric-panel p-4 space-y-3 border border-sky-400/15"
          aria-label="Practice session form"
        >
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-white">
              {editingSessionId !== null ? `Edit Session #${editingSessionId}` : 'Log New Practice Session'}
            </h3>
            {editingSessionId !== null && (
              <button
                type="button"
                onClick={resetForm}
                className="text-[11px] text-sky-300 hover:text-white underline"
              >
                Cancel Edit
              </button>
            )}
          </div>

          {formError && (
            <div className="rounded-lg border border-rose-400/35 bg-rose-500/15 px-3 py-2 text-xs text-rose-200">
              {formError}
            </div>
          )}

          <div className="grid grid-cols-2 gap-2.5">
            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Training Date</span>
              <input
                type="date"
                required
                value={sessionDate}
                onChange={(e) => setSessionDate(e.target.value)}
                className="cric-input w-full text-xs"
              />
            </label>
            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Duration (mins)</span>
              <input
                type="number"
                min={1}
                max={720}
                required
                value={durationMinutes}
                onChange={(e) => setDurationMinutes(e.target.value)}
                className="cric-input w-full text-xs tabular-nums-mono"
              />
            </label>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Session Type</span>
              <select
                value={sessionType}
                onChange={(e) => setSessionType(e.target.value)}
                className="cric-select w-full text-xs"
              >
                {SESSION_TYPES.map((st) => (
                  <option key={st} value={st}>
                    {st.replace('_', ' ')}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Training Focus</span>
              <select
                value={trainingFocus}
                onChange={(e) => setTrainingFocus(e.target.value)}
                className="cric-select w-full text-xs"
              >
                {FOCUS_CATEGORIES.map((fc) => (
                  <option key={fc} value={fc}>
                    {fc}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Match Format</span>
              <select
                value={matchFormat}
                onChange={(e) => setMatchFormat(e.target.value)}
                className="cric-select w-full text-xs"
              >
                <option value="">General / All</option>
                {FORMAT_OPTIONS.filter(Boolean).map((fmt) => (
                  <option key={fmt} value={fmt}>
                    {fmt}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Difficulty</span>
              <select
                value={difficulty}
                onChange={(e) => setDifficulty(e.target.value as SessionDifficultyType)}
                className="cric-select w-full text-xs"
              >
                {DIFFICULTIES.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Rating (1–5)</span>
              <select
                value={sessionRating}
                onChange={(e) => setSessionRating(e.target.value)}
                className="cric-select w-full text-xs"
              >
                {[1, 2, 3, 4, 5].map((r) => (
                  <option key={r} value={String(r)}>
                    {r} / 5
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1 text-[11px] text-slate-300 col-span-2 sm:col-span-1">
              <span>Linked Goal</span>
              <select
                value={goalId}
                onChange={(e) => setGoalId(e.target.value)}
                className="cric-select w-full text-xs"
              >
                <option value="">No goal link</option>
                {goals.map((g) => (
                  <option key={g.id} value={String(g.id)}>
                    {g.title} ({g.status})
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Location (optional)</span>
              <input
                type="text"
                placeholder="Indoor nets / turf centre"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                className="cric-input w-full text-xs"
              />
            </label>
            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Session Notes</span>
              <input
                type="text"
                placeholder="Key takeaway or fatigue note"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                className="cric-input w-full text-xs"
              />
            </label>
          </div>

          {editingSessionId === null && (
            <div className="space-y-2.5 pt-2 border-t border-sky-400/10">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-sky-200">
                  Drill Execution Entries
                </span>
                <button
                  type="button"
                  onClick={() =>
                    setDraftEntries((prev) => [...prev, makeEmptyEntryRow(trainingFocus === 'mixed' ? 'batting' : trainingFocus)])
                  }
                  className="inline-flex items-center gap-1 rounded-lg border border-sky-400/30 bg-sky-500/10 px-2 py-1 text-[11px] text-sky-200 hover:bg-sky-500/20"
                >
                  <Plus className="h-3 w-3" /> Add Drill Row
                </button>
              </div>

              {draftEntries.map((row, idx) => (
                <div key={row.localKey} className="rounded-lg border border-sky-400/15 bg-navy-950/70 p-2.5 space-y-2">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    <select
                      aria-label={`Drill category ${idx + 1}`}
                      value={row.skill_category}
                      onChange={(e) =>
                        setDraftEntries((prev) =>
                          prev.map((item) =>
                            item.localKey === row.localKey ? { ...item, skill_category: e.target.value } : item,
                          ),
                        )
                      }
                      className="cric-select text-xs"
                    >
                      {ENTRY_CATEGORIES.map((cat) => (
                        <option key={cat} value={cat}>
                          {cat}
                        </option>
                      ))}
                    </select>

                    <select
                      aria-label={`Curated drill picker ${idx + 1}`}
                      value={row.drill_id}
                      onChange={(e) =>
                        handleSelectCuratedDrill(e.target.value, (fn) =>
                          setDraftEntries((prev) =>
                            prev.map((item) => (item.localKey === row.localKey ? fn(item) : item)),
                          ),
                        )
                      }
                      className="cric-select text-xs"
                    >
                      <option value="">Pick Curated Coach Drill (optional)</option>
                      {drills.map((d) => (
                        <option key={d.drill_id} value={d.drill_id}>
                          [{d.skill_category}] {d.title}
                        </option>
                      ))}
                    </select>
                  </div>

                  <input
                    type="text"
                    aria-label={`Drill name ${idx + 1}`}
                    placeholder="Drill name (e.g., Powerplay Boundary Clearing)"
                    value={row.drill_name}
                    onChange={(e) =>
                      setDraftEntries((prev) =>
                        prev.map((item) =>
                          item.localKey === row.localKey ? { ...item, drill_name: e.target.value } : item,
                        ),
                      )
                    }
                    className="cric-input w-full text-xs"
                  />

                  <div className="grid grid-cols-4 gap-2">
                    <input
                      type="number"
                      min={0}
                      step="any"
                      placeholder="Target"
                      aria-label={`Target reps ${idx + 1}`}
                      value={row.target}
                      onChange={(e) =>
                        setDraftEntries((prev) =>
                          prev.map((item) =>
                            item.localKey === row.localKey ? { ...item, target: e.target.value } : item,
                          ),
                        )
                      }
                      className="cric-input text-xs tabular-nums-mono"
                    />
                    <input
                      type="number"
                      min={0}
                      step="any"
                      placeholder="Success"
                      aria-label={`Successful attempts ${idx + 1}`}
                      value={row.actual}
                      onChange={(e) =>
                        setDraftEntries((prev) =>
                          prev.map((item) =>
                            item.localKey === row.localKey ? { ...item, actual: e.target.value } : item,
                          ),
                        )
                      }
                      className="cric-input text-xs tabular-nums-mono"
                    />
                    <input
                      type="text"
                      placeholder="Unit"
                      value={row.unit}
                      onChange={(e) =>
                        setDraftEntries((prev) =>
                          prev.map((item) =>
                            item.localKey === row.localKey ? { ...item, unit: e.target.value } : item,
                          ),
                        )
                      }
                      className="cric-input text-xs"
                    />
                    <div className="flex items-center gap-1">
                      <input
                        type="number"
                        min={1}
                        max={5}
                        placeholder="Rate"
                        aria-label={`Drill rating ${idx + 1}`}
                        value={row.rating}
                        onChange={(e) =>
                          setDraftEntries((prev) =>
                            prev.map((item) =>
                              item.localKey === row.localKey ? { ...item, rating: e.target.value } : item,
                            ),
                          )
                        }
                        className="cric-input w-full text-xs tabular-nums-mono"
                      />
                      {draftEntries.length > 1 && (
                        <button
                          type="button"
                          aria-label={`Remove drill row ${idx + 1}`}
                          onClick={() =>
                            setDraftEntries((prev) => prev.filter((item) => item.localKey !== row.localKey))
                          }
                          className="rounded border border-rose-400/25 p-1 text-rose-300 hover:bg-rose-500/20"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          <p className="text-[11px] text-slate-400 leading-relaxed">
            Logging a drill or practice session records completed training work only; linked goals remain active until
            you update a goal checkpoint or mark it completed.
          </p>

          <button
            type="submit"
            disabled={saving}
            className="w-full rounded-xl bg-electric-500 px-4 py-2 text-xs font-semibold text-white hover:bg-electric-400 disabled:opacity-50 transition"
          >
            {saving ? 'Saving...' : editingSessionId !== null ? 'Save Session Changes' : 'Log Practice Session'}
          </button>
        </form>

        {/* Chronological Session History & Filters */}
        <div className="xl:col-span-7 space-y-3">
          <div className="cric-panel p-3 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2">
            <label className="relative lg:col-span-2">
              <Search className="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-2.5" />
              <input
                type="search"
                aria-label="Search practice sessions"
                placeholder="Search focus, drill, notes..."
                value={filters.q}
                onChange={(e) => onFiltersChange({ ...filters, q: e.target.value })}
                className="cric-input w-full pl-8 text-xs"
              />
            </label>

            <select
              aria-label="Filter by training focus"
              value={filters.trainingFocus}
              onChange={(e) => onFiltersChange({ ...filters, trainingFocus: e.target.value })}
              className="cric-select text-xs"
            >
              <option value="">All Focuses</option>
              {FOCUS_CATEGORIES.map((fc) => (
                <option key={fc} value={fc}>
                  {fc}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter by match format"
              value={filters.matchFormat}
              onChange={(e) => onFiltersChange({ ...filters, matchFormat: e.target.value })}
              className="cric-select text-xs"
            >
              <option value="">All Formats</option>
              {FORMAT_OPTIONS.filter(Boolean).map((fmt) => (
                <option key={fmt} value={fmt}>
                  {fmt}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter by difficulty"
              value={filters.difficulty}
              onChange={(e) =>
                onFiltersChange({ ...filters, difficulty: e.target.value as '' | SessionDifficultyType })
              }
              className="cric-select text-xs"
            >
              <option value="">All Levels</option>
              {DIFFICULTIES.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </div>

          {sessions.length === 0 ? (
            <div className="cric-panel p-6 text-center text-xs text-slate-400">
              No practice sessions match your current filters yet. Log a training session on the left to start tracking.
            </div>
          ) : (
            <div className="space-y-2.5 max-h-[640px] overflow-y-auto pr-1">
              {sessions.map((session) => {
                const isExpanded = expandedSessionId === session.id;
                const linkedGoal = goals.find((g) => g.id === session.goal_id);
                return (
                  <div key={session.id} className="cric-panel p-3.5 space-y-2.5 border border-sky-400/15">
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                      <div className="space-y-1 min-w-0">
                        <div className="flex flex-wrap items-center gap-2 text-xs">
                          <span className="font-semibold text-white tabular-nums-mono">{session.session_date}</span>
                          <span className="rounded-full border border-sky-400/25 bg-sky-500/10 px-2 py-0.5 text-[10px] uppercase text-sky-200">
                            {session.session_type.replace('_', ' ')}
                          </span>
                          {session.training_focus && (
                            <span className="rounded-full border border-emerald-400/25 bg-emerald-500/10 px-2 py-0.5 text-[10px] uppercase text-emerald-200">
                              {session.training_focus}
                            </span>
                          )}
                          {session.match_format && (
                            <span className="rounded-full border border-slate-500/35 bg-navy-900 px-2 py-0.5 text-[10px] text-slate-300">
                              {session.match_format}
                            </span>
                          )}
                          {session.difficulty && (
                            <span className="text-[10px] text-slate-400 capitalize">{session.difficulty}</span>
                          )}
                        </div>
                        <div className="text-[11px] text-slate-300 flex flex-wrap gap-3 tabular-nums-mono">
                          <span>Duration: {session.duration_minutes} mins</span>
                          {session.session_rating != null && <span>Rating: {session.session_rating}/5</span>}
                          {session.location && <span className="text-slate-400">@ {session.location}</span>}
                        </div>
                        {linkedGoal && (
                          <div className="text-[11px] text-sky-300 truncate">
                            Linked Goal: {linkedGoal.title}
                          </div>
                        )}
                        {session.notes && <p className="text-[11px] text-slate-400">{session.notes}</p>}
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                        <button
                          type="button"
                          onClick={() => toggleExpandSession(session.id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-sky-400/25 bg-navy-900 px-2.5 py-1 text-[11px] text-sky-200 hover:text-white"
                        >
                          {isExpanded ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
                          Drills
                        </button>
                        <button
                          type="button"
                          onClick={() => startEditSession(session)}
                          className="inline-flex items-center gap-1 rounded-lg border border-sky-400/25 bg-navy-900 px-2.5 py-1 text-[11px] text-slate-200 hover:text-white"
                        >
                          <Edit3 className="h-3 w-3" /> Edit
                        </button>
                        <PracticeConfirmDelete
                          confirming={confirmDeleteId === session.id}
                          onToggle={(next) => setConfirmDeleteId(next ? session.id : null)}
                          onConfirm={() => handleDeleteSession(session.id)}
                          disabled={saving}
                        />
                      </div>
                    </div>

                    {isExpanded && (
                      <div className="pt-2.5 border-t border-sky-400/10 space-y-2.5">
                        {detailLoading || !expandedDetail || expandedDetail.id !== session.id ? (
                          <div className="text-[11px] text-slate-400">Loading drill details...</div>
                        ) : (
                          <>
                            {expandedDetail.entries.length === 0 ? (
                              <div className="text-[11px] text-slate-400">No drills logged for this session yet.</div>
                            ) : (
                              <div className="space-y-2">
                                {expandedDetail.entries.map((entry) => (
                                  <div
                                    key={entry.id}
                                    className="rounded-lg border border-sky-400/15 bg-navy-950/75 p-2.5 text-xs space-y-1.5"
                                  >
                                    {editingEntryId === entry.id && editEntryDraft ? (
                                      <div className="grid grid-cols-1 sm:grid-cols-5 gap-2 items-center">
                                        <input
                                          type="text"
                                          value={editEntryDraft.drill_name}
                                          onChange={(e) =>
                                            setEditEntryDraft({ ...editEntryDraft, drill_name: e.target.value })
                                          }
                                          className="cric-input sm:col-span-2 text-xs"
                                        />
                                        <input
                                          type="number"
                                          step="any"
                                          value={editEntryDraft.target}
                                          onChange={(e) =>
                                            setEditEntryDraft({ ...editEntryDraft, target: e.target.value })
                                          }
                                          placeholder="Target"
                                          className="cric-input text-xs"
                                        />
                                        <input
                                          type="number"
                                          step="any"
                                          value={editEntryDraft.actual}
                                          onChange={(e) =>
                                            setEditEntryDraft({ ...editEntryDraft, actual: e.target.value })
                                          }
                                          placeholder="Actual"
                                          className="cric-input text-xs"
                                        />
                                        <div className="flex gap-1">
                                          <button
                                            type="button"
                                            onClick={() => handleSaveEntryEdit(session.id, entry.id)}
                                            className="rounded bg-electric-500 px-2 py-1 text-[11px] text-white"
                                          >
                                            Save
                                          </button>
                                          <button
                                            type="button"
                                            onClick={() => setEditingEntryId(null)}
                                            className="rounded border border-slate-600 px-2 py-1 text-[11px] text-slate-300"
                                          >
                                            Cancel
                                          </button>
                                        </div>
                                      </div>
                                    ) : (
                                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                                        <div>
                                          <div className="font-medium text-white">
                                            [{entry.skill_category}] {entry.drill_name}
                                          </div>
                                          <div className="text-[11px] text-slate-400 tabular-nums-mono">
                                            {entry.actual ?? '—'} / {entry.target ?? '—'} {entry.unit || 'reps'}
                                            {entry.rating != null ? ` • Rating ${entry.rating}/5` : ''}
                                            {entry.drill_id ? ` • Curated: ${entry.drill_id}` : ''}
                                          </div>
                                        </div>
                                        <div className="flex items-center gap-1.5">
                                          <button
                                            type="button"
                                            onClick={() => startEditEntry(entry)}
                                            className="rounded border border-sky-400/20 px-2 py-0.5 text-[11px] text-sky-200 hover:text-white"
                                          >
                                            Edit Drill
                                          </button>
                                          <button
                                            type="button"
                                            onClick={() => handleDeleteEntry(session.id, entry.id)}
                                            className="rounded border border-rose-400/25 px-2 py-0.5 text-[11px] text-rose-200 hover:bg-rose-500/20"
                                          >
                                            Remove
                                          </button>
                                        </div>
                                      </div>
                                    )}
                                  </div>
                                ))}
                              </div>
                            )}

                            {/* Inline quick add drill */}
                            <div className="rounded-lg border border-sky-400/15 bg-navy-900/60 p-2.5 grid grid-cols-1 sm:grid-cols-6 gap-2 items-center">
                              <select
                                value={newEntryRow.skill_category}
                                onChange={(e) => setNewEntryRow({ ...newEntryRow, skill_category: e.target.value })}
                                className="cric-select text-xs"
                              >
                                {ENTRY_CATEGORIES.map((cat) => (
                                  <option key={cat} value={cat}>
                                    {cat}
                                  </option>
                                ))}
                              </select>
                              <input
                                type="text"
                                placeholder="Add drill to session..."
                                value={newEntryRow.drill_name}
                                onChange={(e) => setNewEntryRow({ ...newEntryRow, drill_name: e.target.value })}
                                className="cric-input sm:col-span-2 text-xs"
                              />
                              <input
                                type="number"
                                step="any"
                                placeholder="Target"
                                value={newEntryRow.target}
                                onChange={(e) => setNewEntryRow({ ...newEntryRow, target: e.target.value })}
                                className="cric-input text-xs"
                              />
                              <input
                                type="number"
                                step="any"
                                placeholder="Actual"
                                value={newEntryRow.actual}
                                onChange={(e) => setNewEntryRow({ ...newEntryRow, actual: e.target.value })}
                                className="cric-input text-xs"
                              />
                              <button
                                type="button"
                                disabled={saving || !newEntryRow.drill_name.trim()}
                                onClick={() => handleAddInlineEntry(expandedDetail)}
                                className="rounded-lg bg-electric-500 px-2.5 py-1.5 text-[11px] font-semibold text-white hover:bg-electric-400 disabled:opacity-40"
                              >
                                + Add Drill
                              </button>
                            </div>
                          </>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </PracticeSectionFrame>
  );
}
