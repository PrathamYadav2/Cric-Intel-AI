import { Calendar as CalendarIcon, CheckCircle2, ChevronLeft, ChevronRight, Moon } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import type { PracticeGoalOut } from '../../api/coachingApi';
import {
  completePlannerSlot,
  createPlannerSlot,
  deletePlannerSlot,
  updatePlannerSlot,
  type CalendarDayItem,
  type PracticeCalendarResponse,
  type ScheduleKindType,
} from '../../api/practiceApi';
import { PracticeConfirmDelete, PracticeSectionFrame } from './PracticeShared';

function shiftMonth(monthStr: string, delta: number): string {
  const [y, m] = monthStr.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m - 1 + delta, 1));
  return `${dt.getUTCFullYear()}-${String(dt.getUTCMonth() + 1).padStart(2, '0')}`;
}

function dayCellTone(status: CalendarDayItem['day_status']): string {
  if (status === 'completed' || status === 'completed_and_planned') {
    return 'border-emerald-400/35 bg-emerald-500/15 text-emerald-100';
  }
  if (status === 'planned') {
    return 'border-sky-400/35 bg-sky-500/15 text-sky-100';
  }
  if (status === 'rest') {
    return 'border-amber-400/30 bg-amber-500/10 text-amber-100';
  }
  return 'border-sky-400/10 bg-navy-950/60 text-slate-400';
}

export function PracticeCalendarAndPlannerPanel({
  calendar,
  activeMonth,
  onMonthChange,
  goals,
  onMutated,
}: {
  calendar: PracticeCalendarResponse;
  activeMonth: string;
  onMonthChange: (nextMonth: string) => void;
  goals: PracticeGoalOut[];
  onMutated: (notice: string) => Promise<void> | void;
}) {
  const [selectedDate, setSelectedDate] = useState<string>(
    calendar.days.find((d) => d.day_status !== 'empty')?.date || `${activeMonth}-01`,
  );
  const [planDate, setPlanDate] = useState<string>(new Date().toISOString().slice(0, 10));
  const [entryKind, setEntryKind] = useState<ScheduleKindType>('planned_session');
  const [title, setTitle] = useState('');
  const [trainingFocus, setTrainingFocus] = useState('batting');
  const [plannedDuration, setPlannedDuration] = useState('60');
  const [matchFormat, setMatchFormat] = useState('T20');
  const [goalId, setGoalId] = useState('');
  const [notes, setNotes] = useState('');
  const [saving, setSaving] = useState(false);
  const [plannerError, setPlannerError] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);

  const selectedDay = calendar.days.find((d) => d.date === selectedDate) ?? null;

  const handleCreateSlot = async (e: FormEvent) => {
    e.preventDefault();
    setPlannerError(null);
    if (!title.trim()) {
      setPlannerError('Please provide a title for the planned session or rest day.');
      return;
    }
    setSaving(true);
    try {
      await createPlannerSlot({
        plan_date: planDate,
        entry_kind: entryKind,
        title: title.trim(),
        session_type: entryKind === 'planned_session' ? 'nets' : undefined,
        training_focus: entryKind === 'planned_session' ? trainingFocus : 'rest',
        planned_duration_minutes:
          entryKind === 'planned_session' ? Number(plannedDuration) || 45 : 0,
        match_format: entryKind === 'planned_session' ? matchFormat || undefined : undefined,
        goal_id: goalId ? Number(goalId) : undefined,
        notes: notes.trim() || undefined,
      });
      setTitle('');
      setNotes('');
      setSelectedDate(planDate);
      await onMutated(
        entryKind === 'rest_day' ? `Rest day scheduled on ${planDate}.` : `Training slot scheduled on ${planDate}.`,
      );
    } catch (err) {
      setPlannerError(err instanceof Error ? err.message : 'Unable to save schedule slot.');
    } finally {
      setSaving(false);
    }
  };

  const handleCompleteSlot = async (scheduleId: number, defaultMinutes?: number | null) => {
    setPlannerError(null);
    setSaving(true);
    try {
      await completePlannerSlot(scheduleId, {
        duration_minutes: defaultMinutes || 45,
        session_rating: 4,
      });
      await onMutated('Planned workout completed and converted into a logged practice session.');
    } catch (err) {
      setPlannerError(err instanceof Error ? err.message : 'Failed to complete planned session.');
    } finally {
      setSaving(false);
    }
  };

  const handleSkipToggle = async (scheduleId: number, currentStatus: string) => {
    setSaving(true);
    try {
      await updatePlannerSlot(scheduleId, {
        status: currentStatus === 'skipped' ? 'planned' : 'skipped',
      });
      await onMutated('Planner status updated.');
    } catch (err) {
      setPlannerError(err instanceof Error ? err.message : 'Failed to update slot.');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteSlot = async (scheduleId: number) => {
    setSaving(true);
    try {
      await deletePlannerSlot(scheduleId);
      setConfirmDeleteId(null);
      await onMutated('Planner entry removed.');
    } catch (err) {
      setPlannerError(err instanceof Error ? err.message : 'Failed to remove planner entry.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <PracticeSectionFrame
      id="practice-calendar-section"
      title="Training Calendar & User-Authored Weekly Planner"
      subtitle="Plan future workouts, mark intentional rest days, compare planned vs completed adherence, and convert finished plans into real sessions."
      badge={
        <span className="inline-flex items-center gap-1 rounded-full border border-sky-400/25 bg-sky-500/10 px-2.5 py-0.5 text-[10px] font-medium text-sky-200">
          <CalendarIcon className="h-3 w-3" /> {calendar.auto_scheduled ? 'Auto' : 'Manual Schedule Only'}
        </span>
      }
      actions={
        <div className="inline-flex items-center gap-1.5 rounded-xl border border-sky-400/20 bg-navy-950 px-2 py-1 text-xs">
          <button
            type="button"
            aria-label="Previous month"
            onClick={() => onMonthChange(shiftMonth(activeMonth, -1))}
            className="p-1 text-slate-300 hover:text-white"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
          </button>
          <span className="font-mono text-xs text-white px-1">{activeMonth}</span>
          <button
            type="button"
            aria-label="Next month"
            onClick={() => onMonthChange(shiftMonth(activeMonth, 1))}
            className="p-1 text-slate-300 hover:text-white"
          >
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
        </div>
      }
    >
      {/* Adherence KPI Strip */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3 tabular-nums-mono">
        <div className="cric-panel p-3">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Planned Slots</div>
          <div className="text-base font-bold text-white">{calendar.planned_count}</div>
        </div>
        <div className="cric-panel p-3">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Completed Plans</div>
          <div className="text-base font-bold text-emerald-300">{calendar.completed_planned_count}</div>
        </div>
        <div className="cric-panel p-3">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Skipped Plans</div>
          <div className="text-base font-bold text-slate-300">{calendar.skipped_planned_count}</div>
        </div>
        <div className="cric-panel p-3">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Rest Days</div>
          <div className="text-base font-bold text-amber-200">{calendar.rest_days_count}</div>
        </div>
        <div className="cric-panel p-3">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Plan Adherence</div>
          <div className="text-base font-bold text-sky-300">
            {calendar.adherence_pct !== null && calendar.adherence_pct !== undefined
              ? `${calendar.adherence_pct}%`
              : '—'}
          </div>
        </div>
      </div>

      {plannerError && (
        <div className="rounded-lg border border-rose-400/35 bg-rose-500/15 px-3 py-2 text-xs text-rose-200">
          {plannerError}
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Left: Month Calendar Grid & Selected Day Inspector */}
        <div className="xl:col-span-7 space-y-3">
          <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
            <span className="inline-flex items-center gap-1">
              <span className="h-2.5 w-2.5 rounded-sm bg-emerald-400/70" /> Logged Session
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="h-2.5 w-2.5 rounded-sm bg-sky-400/70" /> Planned Workout
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="h-2.5 w-2.5 rounded-sm bg-amber-400/70" /> Rest Day
            </span>
          </div>

          <div className="grid grid-cols-7 gap-1.5">
            {calendar.days.map((day) => {
              const isSelected = selectedDate === day.date;
              const dayNum = day.date.slice(8, 10);
              return (
                <button
                  key={day.date}
                  type="button"
                  onClick={() => setSelectedDate(day.date)}
                  className={`rounded-lg border p-2 text-left transition min-h-[64px] ${dayCellTone(day.day_status)} ${
                    isSelected ? 'ring-2 ring-electric-400' : 'hover:border-sky-400/40'
                  }`}
                >
                  <div className="flex items-center justify-between text-[11px] font-semibold tabular-nums-mono">
                    <span>{dayNum}</span>
                    {day.total_completed_minutes > 0 && (
                      <span className="text-[10px] text-emerald-200">{day.total_completed_minutes}m</span>
                    )}
                  </div>
                  <div className="mt-1 space-y-0.5 text-[10px] truncate">
                    {day.completed_sessions.length > 0 && (
                      <div className="text-emerald-200 truncate">{day.completed_sessions.length} logged</div>
                    )}
                    {day.planned_sessions.length > 0 && (
                      <div className="text-sky-200 truncate">{day.planned_sessions.length} planned</div>
                    )}
                    {day.rest_days.length > 0 && <div className="text-amber-200 truncate">Rest</div>}
                  </div>
                </button>
              );
            })}
          </div>

          {selectedDay && (
            <div className="cric-panel p-3.5 space-y-2 border border-sky-400/15">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-semibold text-white">Selected Date: {selectedDay.date}</h4>
                <button
                  type="button"
                  onClick={() => setPlanDate(selectedDay.date)}
                  className="text-[11px] text-sky-300 hover:text-white underline"
                >
                  Schedule on {selectedDay.date}
                </button>
              </div>
              {selectedDay.completed_sessions.length === 0 &&
              selectedDay.planned_sessions.length === 0 &&
              selectedDay.rest_days.length === 0 ? (
                <p className="text-[11px] text-slate-400">No logged sessions, planned workouts, or rest days on this date.</p>
              ) : (
                <div className="space-y-1.5 text-[11px]">
                  {selectedDay.completed_sessions.map((cs) => (
                    <div key={`cs-${cs.id}`} className="text-emerald-200">
                      ✓ Logged: {cs.session_type} ({cs.training_focus || 'general'}) — {cs.duration_minutes} mins
                    </div>
                  ))}
                  {selectedDay.planned_sessions.map((ps) => (
                    <div key={`ps-${ps.id}`} className="text-sky-200">
                      • Plan [{ps.status}]: {ps.title} ({ps.planned_duration_minutes ?? 0} mins)
                    </div>
                  ))}
                  {selectedDay.rest_days.map((rd) => (
                    <div key={`rd-${rd.id}`} className="text-amber-200">
                      ☾ Rest Day: {rd.title}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Right: Schedule Form & Upcoming Queue */}
        <div className="xl:col-span-5 space-y-4">
          <form
            onSubmit={handleCreateSlot}
            className="cric-panel p-4 space-y-3 border border-sky-400/15"
            aria-label="Weekly planner form"
          >
            <h3 className="text-sm font-semibold text-white">Schedule Workout or Rest Day</h3>

            <div className="grid grid-cols-2 gap-2.5">
              <label className="space-y-1 text-[11px] text-slate-300">
                <span>Date</span>
                <input
                  type="date"
                  required
                  value={planDate}
                  onChange={(e) => setPlanDate(e.target.value)}
                  className="cric-input w-full text-xs"
                />
              </label>

              <label className="space-y-1 text-[11px] text-slate-300">
                <span>Entry Type</span>
                <select
                  value={entryKind}
                  onChange={(e) => setEntryKind(e.target.value as ScheduleKindType)}
                  className="cric-select w-full text-xs"
                >
                  <option value="planned_session">Planned Session</option>
                  <option value="rest_day">Rest Day</option>
                </select>
              </label>
            </div>

            <input
              type="text"
              required
              placeholder={
                entryKind === 'rest_day'
                  ? 'Rest title (e.g., Active Recovery & Mobility Rest Day)'
                  : 'Workout title (e.g., Powerplay Seam & Pace Net)'
              }
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="cric-input w-full text-xs"
            />

            {entryKind === 'planned_session' && (
              <div className="grid grid-cols-3 gap-2">
                <select
                  aria-label="Planner focus"
                  value={trainingFocus}
                  onChange={(e) => setTrainingFocus(e.target.value)}
                  className="cric-select text-xs"
                >
                  {['batting', 'bowling', 'fielding', 'wicketkeeping', 'fitness', 'mixed'].map((fc) => (
                    <option key={fc} value={fc}>
                      {fc}
                    </option>
                  ))}
                </select>
                <input
                  type="number"
                  min={5}
                  max={720}
                  aria-label="Planned duration minutes"
                  value={plannedDuration}
                  onChange={(e) => setPlannedDuration(e.target.value)}
                  className="cric-input text-xs tabular-nums-mono"
                />
                <select
                  aria-label="Planner format"
                  value={matchFormat}
                  onChange={(e) => setMatchFormat(e.target.value)}
                  className="cric-select text-xs"
                >
                  {['T20', 'T20I', 'ODI', 'Test', 'Hundred', 'First-Class', 'List-A'].map((fmt) => (
                    <option key={fmt} value={fmt}>
                      {fmt}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <select
                aria-label="Link planner slot to goal"
                value={goalId}
                onChange={(e) => setGoalId(e.target.value)}
                className="cric-select text-xs"
              >
                <option value="">Optional goal link</option>
                {goals.map((g) => (
                  <option key={g.id} value={String(g.id)}>
                    {g.title}
                  </option>
                ))}
              </select>
              <input
                type="text"
                placeholder="Notes (optional)"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                className="cric-input text-xs"
              />
            </div>

            <button
              type="submit"
              disabled={saving}
              className="w-full rounded-xl bg-electric-500 px-4 py-2 text-xs font-semibold text-white hover:bg-electric-400 disabled:opacity-50"
            >
              {saving ? 'Saving...' : entryKind === 'rest_day' ? 'Schedule Rest Day' : 'Add Planned Workout'}
            </button>
          </form>

          {/* Upcoming & Planned Queue */}
          <div className="cric-panel p-4 space-y-2.5 border border-sky-400/15">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-sky-200">
              Upcoming & Monthly Planner Slots ({calendar.upcoming_schedules.length})
            </h3>
            {calendar.upcoming_schedules.length === 0 ? (
              <p className="text-[11px] text-slate-400">
                No training slots or rest days scheduled yet. Add one above to track adherence.
              </p>
            ) : (
              <div className="space-y-2 max-h-[300px] overflow-y-auto pr-1">
                {calendar.upcoming_schedules.map((slot) => (
                  <div
                    key={slot.id}
                    className="rounded-lg border border-sky-400/15 bg-navy-950/75 p-2.5 text-xs space-y-1.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        {slot.entry_kind === 'rest_day' ? (
                          <Moon className="h-3.5 w-3.5 text-amber-300 shrink-0" />
                        ) : (
                          <CheckCircle2 className="h-3.5 w-3.5 text-sky-400 shrink-0" />
                        )}
                        <span className="font-semibold text-white truncate">{slot.title}</span>
                      </div>
                      <span className="rounded-full border border-sky-400/20 px-2 py-0.5 text-[10px] uppercase text-slate-200">
                        {slot.entry_kind === 'rest_day' ? 'Rest Day' : slot.status}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-400 tabular-nums-mono">
                      {slot.plan_date}
                      {slot.planned_duration_minutes ? ` • ${slot.planned_duration_minutes} mins` : ''}
                      {slot.training_focus && slot.entry_kind !== 'rest_day' ? ` • ${slot.training_focus}` : ''}
                      {slot.linked_session_id ? ` • Session #${slot.linked_session_id}` : ''}
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {slot.entry_kind === 'planned_session' && slot.status === 'planned' && (
                        <button
                          type="button"
                          disabled={saving}
                          onClick={() => handleCompleteSlot(slot.id, slot.planned_duration_minutes)}
                          className="rounded-lg border border-emerald-400/35 bg-emerald-500/20 px-2.5 py-1 text-[11px] font-medium text-emerald-100 hover:bg-emerald-500/30"
                        >
                          Complete & Log Session
                        </button>
                      )}
                      {slot.entry_kind === 'planned_session' && slot.status !== 'completed' && (
                        <button
                          type="button"
                          disabled={saving}
                          onClick={() => handleSkipToggle(slot.id, slot.status)}
                          className="rounded-lg border border-sky-400/20 bg-navy-900 px-2 py-1 text-[11px] text-slate-300 hover:text-white"
                        >
                          {slot.status === 'skipped' ? 'Restore Plan' : 'Mark Skipped'}
                        </button>
                      )}
                      <PracticeConfirmDelete
                        confirming={confirmDeleteId === slot.id}
                        onToggle={(next) => setConfirmDeleteId(next ? slot.id : null)}
                        onConfirm={() => handleDeleteSlot(slot.id)}
                        disabled={saving}
                      />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </PracticeSectionFrame>
  );
}
