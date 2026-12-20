"""Module 8 Practice & Progress Tracker analytics, streak rules, and calendar/planner builders."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from src.api.schemas import ProvenanceInfo, load_provenance
from src.services import sqlite_store

STREAK_RULE_DEFINITION = (
    "Consecutive calendar days anchored at the latest active day: days with at least one logged "
    "practice session count toward the streak, user-scheduled rest days bridge across without "
    "breaking the streak (and do not inflate active practice day count), and unlogged active gaps reset it."
)

CONSISTENCY_DISCLAIMER = (
    "Analytics reflect strictly recorded Practice Tracker logs, drill entries, and explicit user goals; "
    "training frequency alone never fabricates match performance improvements or auto-completes goals."
)


class PeriodConsistencyPoint(BaseModel):
    """Weekly or monthly logged training consistency point."""

    period: str
    sessions_count: int
    duration_minutes: int
    practice_hours: float
    entries_count: int
    avg_rating: Optional[float] = None


class SkillCategoryDistribution(BaseModel):
    """Measured practice volume & completion summary for one skill category."""

    skill_category: str
    sessions_count: int
    entries_count: int
    repetitions_target: float
    repetitions_completed: float
    completion_pct: Optional[float] = None
    share_pct: float
    avg_rating: Optional[float] = None


class TrainingStreakSummary(BaseModel):
    """Training streak summary computed strictly from session dates and scheduled rest days."""

    current_streak_days: int
    longest_streak_days: int
    active_training_days: int
    scheduled_rest_days: int
    last_session_date: Optional[str] = None
    streak_rule_definition: str = STREAK_RULE_DEFINITION


class PracticePersonalRecord(BaseModel):
    """Observed personal training milestone derived solely from recorded logs."""

    record_key: str
    label: str
    value: float | int | str
    unit: str
    context_date: Optional[str] = None
    detail: str


class PracticeAnalyticsReport(BaseModel):
    """Full Module 8 analytics report strictly grounded in SQLite practice records."""

    has_history: bool
    derived_from_logs_only: bool = True
    disclaimer: str = CONSISTENCY_DISCLAIMER
    total_sessions: int
    total_duration_minutes: int
    total_practice_hours: float
    total_entries: int
    drill_completion_rate_pct: Optional[float] = None
    avg_session_rating: Optional[float] = None
    avg_entry_rating: Optional[float] = None
    recent_7d_sessions: int
    prior_7d_sessions: int
    recent_7d_minutes: int
    prior_7d_minutes: int
    weekly_consistency: list[PeriodConsistencyPoint]
    monthly_consistency: list[PeriodConsistencyPoint]
    category_distribution: list[SkillCategoryDistribution]
    streaks: TrainingStreakSummary
    goals_summary: dict[str, Any]
    recent_goal_progress_logs: list[dict[str, Any]]
    personal_records: list[PracticePersonalRecord]
    provenance: ProvenanceInfo


class CalendarDayItem(BaseModel):
    """Single calendar day aggregating completed sessions, planned workouts, and rest days."""

    date: str
    completed_sessions: list[dict[str, Any]]
    planned_sessions: list[dict[str, Any]]
    rest_days: list[dict[str, Any]]
    total_completed_minutes: int
    day_status: Literal["completed", "planned", "rest", "completed_and_planned", "empty"]


class PracticeCalendarResponse(BaseModel):
    """Calendar history + weekly planner + planned vs completed adherence metrics."""

    month: Optional[str] = None
    date_from: str
    date_to: str
    days: list[CalendarDayItem]
    upcoming_schedules: list[dict[str, Any]]
    planned_count: int
    completed_planned_count: int
    skipped_planned_count: int
    rest_days_count: int
    adherence_pct: Optional[float] = None
    auto_scheduled: bool = False
    provenance: ProvenanceInfo


def _compute_streaks(session_dates: set[str], rest_dates: set[str]) -> TrainingStreakSummary:
    if not session_dates:
        return TrainingStreakSummary(
            current_streak_days=0,
            longest_streak_days=0,
            active_training_days=0,
            scheduled_rest_days=len(rest_dates),
            last_session_date=None,
        )

    parsed_sessions = sorted(date.fromisoformat(d) for d in session_dates)
    parsed_rest = {date.fromisoformat(d) for d in rest_dates}
    min_d = parsed_sessions[0]
    max_d = max(parsed_sessions[-1], date.today()) if parsed_sessions else date.today()
    last_sess = parsed_sessions[-1].isoformat()

    # Longest streak scan: rest days preserve streak count without incrementing active training count
    longest = 0
    running = 0
    cur = min_d
    sess_set = set(parsed_sessions)
    while cur <= parsed_sessions[-1]:
        if cur in sess_set:
            running += 1
            if running > longest:
                longest = running
        elif cur in parsed_rest:
            # Explicit rest day preserves current streak without inflating count
            pass
        else:
            running = 0
        cur += timedelta(days=1)

    # Current streak anchored at today (or yesterday if no session today / covered by rest day)
    anchor = max_d if (max_d in sess_set or max_d in parsed_rest) else parsed_sessions[-1]
    gap_from_today = (date.today() - parsed_sessions[-1]).days
    if gap_from_today > 1:
        # Check if intervening days are covered entirely by rest days
        cur_check = parsed_sessions[-1] + timedelta(days=1)
        bridged = True
        while cur_check < date.today():
            if cur_check not in parsed_rest:
                bridged = False
                break
            cur_check += timedelta(days=1)
        if not bridged:
            return TrainingStreakSummary(
                current_streak_days=0,
                longest_streak_days=longest,
                active_training_days=len(sess_set),
                scheduled_rest_days=len(parsed_rest),
                last_session_date=last_sess,
            )

    current = 0
    walk = anchor
    while walk >= min_d:
        if walk in sess_set:
            current += 1
        elif walk in parsed_rest:
            pass
        else:
            break
        walk -= timedelta(days=1)

    return TrainingStreakSummary(
        current_streak_days=current,
        longest_streak_days=max(longest, current),
        active_training_days=len(sess_set),
        scheduled_rest_days=len(parsed_rest),
        last_session_date=last_sess,
    )


def compute_practice_analytics(
    db_path: Path,
    *,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    match_format: Optional[str] = None,
) -> PracticeAnalyticsReport:
    """Compute strictly factual practice analytics, consistency series, streaks, and goal telemetry."""
    exported = sqlite_store.export_practice_data(db_path)
    all_sessions = exported["practice_sessions"]
    all_entries = exported["practice_entries"]
    all_goals = exported["user_goals"]
    schedules = sqlite_store.list_training_schedules(db_path)
    goal_logs = sqlite_store.list_all_goal_progress_logs(db_path, limit=30)

    sessions = []
    for s in all_sessions:
        sd = str(s["session_date"])
        if date_from and sd < date_from:
            continue
        if date_to and sd > date_to:
            continue
        if match_format and s.get("match_format") != match_format:
            continue
        sessions.append(s)

    session_ids = {int(s["id"]) for s in sessions}
    entries = [e for e in all_entries if int(e["session_id"]) in session_ids]
    sess_by_id = {int(s["id"]): s for s in sessions}

    total_minutes = sum(int(s.get("duration_minutes") or 0) for s in sessions)
    total_hours = round(total_minutes / 60.0, 2)
    sess_ratings = [float(s["session_rating"]) for s in sessions if s.get("session_rating") is not None]
    ent_ratings = [float(e["rating"]) for e in entries if e.get("rating") is not None]

    target_sum = 0.0
    actual_sum = 0.0
    for e in entries:
        t_v = e.get("target")
        a_v = e.get("actual")
        if t_v is not None and a_v is not None and float(t_v) > 0:
            target_sum += float(t_v)
            actual_sum += float(a_v)
    drill_completion_pct = round(min(100.0, (actual_sum / target_sum) * 100.0), 1) if target_sum > 0 else None

    # Weekly & Monthly buckets
    weekly_map: dict[str, dict[str, Any]] = {}
    monthly_map: dict[str, dict[str, Any]] = {}
    entries_by_sess: dict[int, list[dict[str, Any]]] = {}
    for e in entries:
        entries_by_sess.setdefault(int(e["session_id"]), []).append(e)

    today = date.today()
    cur_7_start = (today - timedelta(days=6)).isoformat()
    prev_7_start = (today - timedelta(days=13)).isoformat()
    prev_7_end = (today - timedelta(days=7)).isoformat()
    recent_7d_sessions = 0
    prior_7d_sessions = 0
    recent_7d_minutes = 0
    prior_7d_minutes = 0

    for s in sessions:
        sd = str(s["session_date"])
        dt = date.fromisoformat(sd)
        iso_y, iso_w, _ = dt.isocalendar()
        w_key = f"{iso_y}-W{iso_w:02d}"
        m_key = sd[:7]
        dur = int(s.get("duration_minutes") or 0)
        s_ents = entries_by_sess.get(int(s["id"]), [])
        s_rats = [float(e["rating"]) for e in s_ents if e.get("rating") is not None]
        if s.get("session_rating") is not None:
            s_rats.append(float(s["session_rating"]))

        for b_map, key in ((weekly_map, w_key), (monthly_map, m_key)):
            b = b_map.setdefault(
                key,
                {"sessions": 0, "minutes": 0, "entries": 0, "ratings": []},
            )
            b["sessions"] += 1
            b["minutes"] += dur
            b["entries"] += len(s_ents)
            b["ratings"].extend(s_rats)

        if cur_7_start <= sd <= today.isoformat():
            recent_7d_sessions += 1
            recent_7d_minutes += dur
        elif prev_7_start <= sd <= prev_7_end:
            prior_7d_sessions += 1
            prior_7d_minutes += dur

    weekly_consistency = [
        PeriodConsistencyPoint(
            period=k,
            sessions_count=v["sessions"],
            duration_minutes=v["minutes"],
            practice_hours=round(v["minutes"] / 60.0, 2),
            entries_count=v["entries"],
            avg_rating=round(sum(v["ratings"]) / len(v["ratings"]), 2) if v["ratings"] else None,
        )
        for k, v in sorted(weekly_map.items())[-12:]
    ]
    monthly_consistency = [
        PeriodConsistencyPoint(
            period=k,
            sessions_count=v["sessions"],
            duration_minutes=v["minutes"],
            practice_hours=round(v["minutes"] / 60.0, 2),
            entries_count=v["entries"],
            avg_rating=round(sum(v["ratings"]) / len(v["ratings"]), 2) if v["ratings"] else None,
        )
        for k, v in sorted(monthly_map.items())[-12:]
    ]

    # Skill category distribution
    cat_raw: dict[str, dict[str, Any]] = {}
    for e in entries:
        sc = str(e.get("skill_category") or "general").lower()
        b = cat_raw.setdefault(
            sc,
            {"sess_ids": set(), "entries": 0, "t_sum": 0.0, "a_sum": 0.0, "ratings": []},
        )
        b["sess_ids"].add(int(e["session_id"]))
        b["entries"] += 1
        if e.get("target") is not None and float(e["target"]) > 0:
            b["t_sum"] += float(e["target"])
            if e.get("actual") is not None:
                b["a_sum"] += float(e["actual"])
        if e.get("rating") is not None:
            b["ratings"].append(float(e["rating"]))

    # Also capture sessions that have training_focus but 0 drill entries cleanly
    for s in sessions:
        if int(s["id"]) not in entries_by_sess and s.get("training_focus"):
            sc = str(s["training_focus"]).lower()
            b = cat_raw.setdefault(
                sc,
                {"sess_ids": set(), "entries": 0, "t_sum": 0.0, "a_sum": 0.0, "ratings": []},
            )
            b["sess_ids"].add(int(s["id"]))

    total_cat_weight = sum(max(1, v["entries"]) for v in cat_raw.values())
    category_distribution = []
    for sc, v in sorted(cat_raw.items(), key=lambda kv: (kv[1]["entries"], len(kv[1]["sess_ids"])), reverse=True):
        weight = max(1, v["entries"])
        comp_pct = round(min(100.0, (v["a_sum"] / v["t_sum"]) * 100.0), 1) if v["t_sum"] > 0 else None
        category_distribution.append(
            SkillCategoryDistribution(
                skill_category=sc,
                sessions_count=len(v["sess_ids"]),
                entries_count=v["entries"],
                repetitions_target=round(v["t_sum"], 1),
                repetitions_completed=round(v["a_sum"], 1),
                completion_pct=comp_pct,
                share_pct=round((weight / float(total_cat_weight)) * 100.0, 1) if total_cat_weight > 0 else 0.0,
                avg_rating=round(sum(v["ratings"]) / len(v["ratings"]), 2) if v["ratings"] else None,
            )
        )

    sess_dates = {str(s["session_date"]) for s in sessions}
    rest_dates = {
        str(r["plan_date"])
        for r in schedules
        if r.get("entry_kind") == "rest_day" and r.get("status") != "skipped"
    }
    streaks = _compute_streaks(sess_dates, rest_dates)

    # Goal status breakdown
    status_counts = {"active": 0, "completed": 0, "paused": 0, "abandoned": 0, "archived": 0}
    comp_pcts: list[float] = []
    completed_history: list[dict[str, Any]] = []
    for g in all_goals:
        st = str(g.get("status") or "active")
        status_counts[st] = status_counts.get(st, 0) + 1
        tv = float(g.get("target_value") or 0)
        cv = float(g.get("current_value") or 0)
        if tv > 0:
            comp_pcts.append(round(min(100.0, max(0.0, (cv / tv) * 100.0)), 1))
        if st == "completed":
            completed_history.append(
                {
                    "goal_id": g["id"],
                    "title": g["title"],
                    "goal_category": g["goal_category"],
                    "target_value": tv,
                    "unit": g["unit"],
                    "completed_at": g.get("updated_at"),
                }
            )

    goals_summary = {
        "total_goals": len(all_goals),
        "status_counts": status_counts,
        "avg_completion_pct": round(sum(comp_pcts) / len(comp_pcts), 1) if comp_pcts else None,
        "completed_history": completed_history,
    }

    # Personal records derived solely from observed logs
    personal_records: list[PracticePersonalRecord] = []
    if sessions:
        longest_s = max(sessions, key=lambda x: int(x.get("duration_minutes") or 0))
        personal_records.append(
            PracticePersonalRecord(
                record_key="longest_session",
                label="Longest Logged Session",
                value=int(longest_s["duration_minutes"]),
                unit="minutes",
                context_date=str(longest_s["session_date"]),
                detail=f"{longest_s['session_type']} session on {longest_s['session_date']}.",
            )
        )
    if streaks.longest_streak_days > 0:
        personal_records.append(
            PracticePersonalRecord(
                record_key="longest_streak",
                label="Longest Practice Streak",
                value=streaks.longest_streak_days,
                unit="days",
                context_date=streaks.last_session_date,
                detail="Consecutive training days recorded (rest days preserved without inflation).",
            )
        )
    best_pct = None
    best_ent: Optional[dict[str, Any]] = None
    for e in entries:
        tv = e.get("target")
        av = e.get("actual")
        if tv is not None and av is not None and float(tv) > 0:
            pct = min(100.0, (float(av) / float(tv)) * 100.0)
            if best_pct is None or pct > best_pct:
                best_pct = pct
                best_ent = e
    if best_ent is not None and best_pct is not None:
        s_ref = sess_by_id.get(int(best_ent["session_id"]), {})
        personal_records.append(
            PracticePersonalRecord(
                record_key="top_drill_accuracy",
                label="Highest Drill Target Achievement",
                value=round(best_pct, 1),
                unit="pct",
                context_date=str(s_ref.get("session_date") or ""),
                detail=f"{best_ent['drill_name']} ({best_ent['actual']}/{best_ent['target']} {best_ent.get('unit') or 'reps'}).",
            )
        )

    return PracticeAnalyticsReport(
        has_history=bool(sessions or entries or all_goals),
        total_sessions=len(sessions),
        total_duration_minutes=total_minutes,
        total_practice_hours=total_hours,
        total_entries=len(entries),
        drill_completion_rate_pct=drill_completion_pct,
        avg_session_rating=round(sum(sess_ratings) / len(sess_ratings), 2) if sess_ratings else None,
        avg_entry_rating=round(sum(ent_ratings) / len(ent_ratings), 2) if ent_ratings else None,
        recent_7d_sessions=recent_7d_sessions,
        prior_7d_sessions=prior_7d_sessions,
        recent_7d_minutes=recent_7d_minutes,
        prior_7d_minutes=prior_7d_minutes,
        weekly_consistency=weekly_consistency,
        monthly_consistency=monthly_consistency,
        category_distribution=category_distribution,
        streaks=streaks,
        goals_summary=goals_summary,
        recent_goal_progress_logs=goal_logs,
        personal_records=personal_records,
        provenance=load_provenance("ipl"),
    )


def build_practice_calendar_and_planner(
    db_path: Path,
    *,
    month: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> PracticeCalendarResponse:
    """Aggregate practice history and user-authored schedules across a calendar window."""
    if month:
        y_str, m_str = month.split("-")
        y_i, m_i = int(y_str), int(m_str)
        first_d = date(y_i, m_i, 1)
        if m_i == 12:
            last_d = date(y_i + 1, 1, 1) - timedelta(days=1)
        else:
            last_d = date(y_i, m_i + 1, 1) - timedelta(days=1)
        eff_from = date_from or first_d.isoformat()
        eff_to = date_to or last_d.isoformat()
    else:
        today = date.today()
        eff_from = date_from or (today - timedelta(days=20)).isoformat()
        eff_to = date_to or (today + timedelta(days=14)).isoformat()

    sessions, _ = sqlite_store.list_sessions(
        db_path,
        date_from=eff_from,
        date_to=eff_to,
        page=1,
        page_size=250,
    )
    schedules = sqlite_store.list_training_schedules(
        db_path,
        date_from=eff_from,
        date_to=eff_to,
    )

    by_day: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for s in sessions:
        d = str(s["session_date"])
        by_day.setdefault(d, {"comp": [], "plan": [], "rest": []})["comp"].append(s)

    planned_cnt = 0
    comp_planned = 0
    skip_planned = 0
    rest_cnt = 0
    for sc in schedules:
        d = str(sc["plan_date"])
        bucket = by_day.setdefault(d, {"comp": [], "plan": [], "rest": []})
        if sc["entry_kind"] == "rest_day":
            bucket["rest"].append(sc)
            if sc["status"] != "skipped":
                rest_cnt += 1
        else:
            bucket["plan"].append(sc)
            planned_cnt += 1
            if sc["status"] == "completed":
                comp_planned += 1
            elif sc["status"] == "skipped":
                skip_planned += 1

    days: list[CalendarDayItem] = []
    cur = date.fromisoformat(eff_from)
    end_dt = date.fromisoformat(eff_to)
    while cur <= end_dt:
        ds = cur.isoformat()
        b = by_day.get(ds, {"comp": [], "plan": [], "rest": []})
        comp_l = b["comp"]
        plan_l = b["plan"]
        rest_l = b["rest"]
        if comp_l and plan_l:
            dstat: Literal["completed", "planned", "rest", "completed_and_planned", "empty"] = "completed_and_planned"
        elif comp_l:
            dstat = "completed"
        elif plan_l:
            dstat = "planned"
        elif rest_l:
            dstat = "rest"
        else:
            dstat = "empty"

        days.append(
            CalendarDayItem(
                date=ds,
                completed_sessions=comp_l,
                planned_sessions=plan_l,
                rest_days=rest_l,
                total_completed_minutes=sum(int(x.get("duration_minutes") or 0) for x in comp_l),
                day_status=dstat,
            )
        )
        cur += timedelta(days=1)

    upcoming = sqlite_store.list_training_schedules(
        db_path,
        date_from=date.today().isoformat(),
        status="planned",
    )
    adherence = round((comp_planned / float(planned_cnt)) * 100.0, 1) if planned_cnt > 0 else None

    return PracticeCalendarResponse(
        month=month,
        date_from=eff_from,
        date_to=eff_to,
        days=days,
        upcoming_schedules=upcoming,
        planned_count=planned_cnt,
        completed_planned_count=comp_planned,
        skipped_planned_count=skip_planned,
        rest_days_count=rest_cnt,
        adherence_pct=adherence,
        auto_scheduled=False,
        provenance=load_provenance("ipl"),
    )
