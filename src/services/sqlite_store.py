"""SQLite persistence service for Practice Tracker (Phase 4 Step 2.6)."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any, Iterator, Optional

from src.config.paths import DATA_DIR

DEFAULT_DB_PATH: Path = DATA_DIR / "app.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS practice_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_date TEXT NOT NULL,
    session_type TEXT NOT NULL CHECK (length(trim(session_type)) > 0),
    duration_minutes INTEGER NOT NULL CHECK (duration_minutes > 0 AND duration_minutes <= 1440),
    location TEXT,
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_practice_sessions_date
    ON practice_sessions(session_date);

CREATE TABLE IF NOT EXISTS practice_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES practice_sessions(id) ON DELETE CASCADE,
    skill_category TEXT NOT NULL CHECK (length(trim(skill_category)) > 0),
    drill_name TEXT NOT NULL CHECK (length(trim(drill_name)) > 0),
    target REAL CHECK (target IS NULL OR target >= 0),
    actual REAL CHECK (actual IS NULL OR actual >= 0),
    unit TEXT,
    rating INTEGER CHECK (rating IS NULL OR (rating >= 1 AND rating <= 5)),
    notes TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_practice_entries_session_id
    ON practice_entries(session_id);

CREATE TABLE IF NOT EXISTS user_goals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    description TEXT,
    goal_category TEXT NOT NULL CHECK (length(trim(goal_category)) > 0),
    target_value REAL NOT NULL CHECK (target_value > 0),
    current_value REAL NOT NULL DEFAULT 0 CHECK (current_value >= 0),
    unit TEXT NOT NULL CHECK (length(trim(unit)) > 0),
    start_date TEXT NOT NULL,
    target_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'completed', 'paused', 'abandoned', 'archived')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS goal_progress_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_id INTEGER NOT NULL REFERENCES user_goals(id) ON DELETE CASCADE,
    previous_value REAL,
    new_value REAL NOT NULL CHECK (new_value >= 0),
    previous_status TEXT,
    new_status TEXT NOT NULL,
    note TEXT,
    recorded_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_goal_progress_logs_goal_id
    ON goal_progress_logs(goal_id);

CREATE TABLE IF NOT EXISTS training_schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_date TEXT NOT NULL,
    entry_kind TEXT NOT NULL DEFAULT 'planned_session' CHECK (entry_kind IN ('planned_session', 'rest_day')),
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    session_type TEXT,
    training_focus TEXT,
    planned_duration_minutes INTEGER CHECK (planned_duration_minutes IS NULL OR (planned_duration_minutes >= 0 AND planned_duration_minutes <= 1440)),
    match_format TEXT,
    goal_id INTEGER REFERENCES user_goals(id) ON DELETE SET NULL,
    linked_session_id INTEGER REFERENCES practice_sessions(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'planned' CHECK (status IN ('planned', 'completed', 'skipped')),
    notes TEXT,
    schedule_fingerprint TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_training_schedules_date
    ON training_schedules(plan_date);

CREATE INDEX IF NOT EXISTS idx_training_schedules_status
    ON training_schedules(status);

CREATE UNIQUE INDEX IF NOT EXISTS idx_training_schedules_planned_fp
    ON training_schedules(schedule_fingerprint)
    WHERE status = 'planned';

CREATE INDEX IF NOT EXISTS idx_user_goals_status
    ON user_goals(status);

CREATE INDEX IF NOT EXISTS idx_user_goals_target_date
    ON user_goals(target_date);

CREATE TABLE IF NOT EXISTS tactical_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    description TEXT,
    plan_type TEXT NOT NULL CHECK (length(trim(plan_type)) > 0),
    match_format TEXT NOT NULL DEFAULT 'T20' CHECK (length(trim(match_format)) > 0),
    team_id TEXT,
    opponent_team_id TEXT,
    venue_id TEXT,
    season TEXT,
    plan_data TEXT NOT NULL CHECK (length(trim(plan_data)) >= 2),
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'active', 'completed', 'archived')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tactical_plans_status
    ON tactical_plans(status);

CREATE INDEX IF NOT EXISTS idx_tactical_plans_plan_type
    ON tactical_plans(plan_type);

CREATE INDEX IF NOT EXISTS idx_tactical_plans_created_at
    ON tactical_plans(created_at);

CREATE TABLE IF NOT EXISTS coaching_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_name TEXT NOT NULL CHECK (length(trim(profile_name)) > 0),
    linked_player_id TEXT,
    preferred_format TEXT,
    gender TEXT,
    self_reported_role TEXT CHECK (
        self_reported_role IS NULL OR self_reported_role IN ('batter', 'bowler', 'all_rounder', 'wicketkeeper_batter')
    ),
    batting_hand TEXT CHECK (batting_hand IS NULL OR batting_hand IN ('right', 'left')),
    bowling_style TEXT,
    weekly_practice_hours REAL CHECK (
        weekly_practice_hours IS NULL OR (weekly_practice_hours >= 0 AND weekly_practice_hours <= 60)
    ),
    constraints_notes TEXT,
    profile_fingerprint TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_coaching_profiles_player
    ON coaching_profiles(linked_player_id);

CREATE TABLE IF NOT EXISTS coaching_roadmaps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER REFERENCES coaching_profiles(id) ON DELETE CASCADE,
    linked_player_id TEXT NOT NULL CHECK (length(trim(linked_player_id)) > 0),
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    scope TEXT NOT NULL CHECK (length(trim(scope)) > 0),
    canonical_format TEXT,
    format_group TEXT NOT NULL CHECK (length(trim(format_group)) > 0),
    gender TEXT,
    focus_role TEXT NOT NULL CHECK (length(trim(focus_role)) > 0),
    roadmap_fingerprint TEXT NOT NULL,
    roadmap_data TEXT NOT NULL CHECK (length(trim(roadmap_data)) >= 2),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'completed', 'archived')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_coaching_roadmaps_player
    ON coaching_roadmaps(linked_player_id);

CREATE INDEX IF NOT EXISTS idx_coaching_roadmaps_profile
    ON coaching_roadmaps(profile_id);

CREATE INDEX IF NOT EXISTS idx_coaching_roadmaps_status
    ON coaching_roadmaps(status);

CREATE UNIQUE INDEX IF NOT EXISTS idx_coaching_roadmaps_active_fp
    ON coaching_roadmaps(roadmap_fingerprint)
    WHERE status = 'active';

CREATE TABLE IF NOT EXISTS tactical_plan_revisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id INTEGER NOT NULL REFERENCES tactical_plans(id) ON DELETE CASCADE,
    revision_number INTEGER NOT NULL CHECK (revision_number >= 1),
    title TEXT NOT NULL,
    description TEXT,
    plan_type TEXT NOT NULL,
    match_format TEXT NOT NULL,
    gender TEXT,
    competition TEXT,
    team_id TEXT,
    opponent_team_id TEXT,
    venue_id TEXT,
    season TEXT,
    status TEXT NOT NULL,
    plan_data TEXT NOT NULL,
    change_summary TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tactical_plan_revisions_plan
    ON tactical_plan_revisions(plan_id, revision_number DESC);
"""


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_connection(db_path: Path = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection with FK enforcement, transaction commit, and rollback on error."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_column(conn: sqlite3.Connection, table_name: str, col_name: str, col_ddl: str) -> None:
    """Safely add a nullable column if absent so migrations are additive and idempotent."""
    cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()}
    if col_name not in cols:
        conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {col_ddl}")


def _migrate_user_goals_abandoned_status(conn: sqlite3.Connection) -> None:
    """Safely allow 'abandoned' status on legacy user_goals tables while preserving all row IDs."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='user_goals'"
    ).fetchone()
    if row is None:
        return
    ddl = str(row["sql"] or "")
    if "'abandoned'" in ddl:
        return

    existing_cols = [r["name"] for r in conn.execute("PRAGMA table_info(user_goals)").fetchall()]
    col_list = ", ".join(existing_cols)
    conn.execute("PRAGMA foreign_keys = OFF;")
    try:
        conn.execute(
            """
            CREATE TABLE user_goals__migrated (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL CHECK (length(trim(title)) > 0),
                description TEXT,
                goal_category TEXT NOT NULL CHECK (length(trim(goal_category)) > 0),
                target_value REAL NOT NULL CHECK (target_value > 0),
                current_value REAL NOT NULL DEFAULT 0 CHECK (current_value >= 0),
                unit TEXT NOT NULL CHECK (length(trim(unit)) > 0),
                start_date TEXT NOT NULL,
                target_date TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'completed', 'paused', 'abandoned', 'archived')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                linked_player_id TEXT,
                baseline_value REAL,
                horizon TEXT,
                roadmap_id INTEGER REFERENCES coaching_roadmaps(id) ON DELETE SET NULL,
                source_goal_key TEXT
            )
            """
        )
        conn.execute(
            f"INSERT INTO user_goals__migrated ({col_list}) SELECT {col_list} FROM user_goals"
        )
        conn.execute("DROP TABLE user_goals")
        conn.execute("ALTER TABLE user_goals__migrated RENAME TO user_goals")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_user_goals_status ON user_goals(status)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_user_goals_target_date ON user_goals(target_date)")
    finally:
        conn.execute("PRAGMA foreign_keys = ON;")


def init_db(db_path: Path = DEFAULT_DB_PATH) -> Path:
    """Create Practice Tracker, Strategy Lab, and Personal Coach tables and migrations idempotently."""
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        _ensure_column(conn, "practice_sessions", "match_format", "match_format TEXT")
        _ensure_column(conn, "practice_sessions", "training_focus", "training_focus TEXT")
        _ensure_column(conn, "practice_sessions", "session_rating", "session_rating INTEGER")
        _ensure_column(conn, "practice_sessions", "difficulty", "difficulty TEXT")
        _ensure_column(
            conn,
            "practice_sessions",
            "goal_id",
            "goal_id INTEGER REFERENCES user_goals(id) ON DELETE SET NULL",
        )
        _ensure_column(conn, "practice_entries", "drill_id", "drill_id TEXT")
        _ensure_column(
            conn,
            "practice_entries",
            "goal_id",
            "goal_id INTEGER REFERENCES user_goals(id) ON DELETE SET NULL",
        )
        _ensure_column(conn, "user_goals", "linked_player_id", "linked_player_id TEXT")
        _ensure_column(conn, "user_goals", "baseline_value", "baseline_value REAL")
        _ensure_column(conn, "user_goals", "horizon", "horizon TEXT")
        _ensure_column(
            conn,
            "user_goals",
            "roadmap_id",
            "roadmap_id INTEGER REFERENCES coaching_roadmaps(id) ON DELETE SET NULL",
        )
        _ensure_column(conn, "user_goals", "source_goal_key", "source_goal_key TEXT")
        _ensure_column(conn, "tactical_plans", "gender", "gender TEXT")
        _ensure_column(conn, "tactical_plans", "competition", "competition TEXT")
        _ensure_column(conn, "tactical_plans", "revision_number", "revision_number INTEGER DEFAULT 1")
        _ensure_column(conn, "tactical_plans", "parent_plan_id", "parent_plan_id INTEGER")
        _migrate_user_goals_abandoned_status(conn)
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_user_goals_active_coach_key
                ON user_goals(linked_player_id, source_goal_key)
                WHERE status = 'active' AND source_goal_key IS NOT NULL
            """
        )
    return db_path


def _row_to_dict(row: Optional[sqlite3.Row]) -> Optional[dict[str, Any]]:
    return dict(row) if row is not None else None


# --- Practice Sessions ---

def create_session(
    db_path: Path,
    session_date: str,
    session_type: str,
    duration_minutes: int,
    location: Optional[str] = None,
    notes: Optional[str] = None,
    match_format: Optional[str] = None,
    entries: Optional[list[dict[str, Any]]] = None,
    training_focus: Optional[str] = None,
    session_rating: Optional[int] = None,
    difficulty: Optional[str] = None,
    goal_id: Optional[int] = None,
) -> dict[str, Any]:
    """Insert a practice session and optional initial entries in one atomic transaction."""
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO practice_sessions
                (session_date, session_type, duration_minutes, location, notes, match_format,
                 training_focus, session_rating, difficulty, goal_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_date,
                session_type,
                duration_minutes,
                location,
                notes,
                match_format,
                training_focus,
                session_rating,
                difficulty,
                goal_id,
                now,
                now,
            ),
        )
        session_id = int(cur.lastrowid)

        created_entries: list[dict[str, Any]] = []
        for entry in entries or []:
            e_cur = conn.execute(
                """
                INSERT INTO practice_entries
                    (session_id, skill_category, drill_name, target, actual, unit, rating, notes, drill_id, goal_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    entry["skill_category"],
                    entry["drill_name"],
                    entry.get("target"),
                    entry.get("actual"),
                    entry.get("unit"),
                    entry.get("rating"),
                    entry.get("notes"),
                    entry.get("drill_id"),
                    entry.get("goal_id"),
                    now,
                ),
            )
            e_row = conn.execute(
                "SELECT * FROM practice_entries WHERE id = ?", (int(e_cur.lastrowid),)
            ).fetchone()
            created_entries.append(dict(e_row))

        row = conn.execute("SELECT * FROM practice_sessions WHERE id = ?", (session_id,)).fetchone()
        result = dict(row)
        result["entries"] = created_entries
        return result


def list_sessions(
    db_path: Path,
    session_type: Optional[str] = None,
    match_format: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    page: int = 1,
    page_size: int = 25,
    training_focus: Optional[str] = None,
    difficulty: Optional[str] = None,
    goal_id: Optional[int] = None,
    q: Optional[str] = None,
) -> tuple[list[dict[str, Any]], int]:
    """Return paginated practice sessions matching optional filters."""
    clauses: list[str] = []
    params: list[Any] = []
    if session_type is not None:
        clauses.append("session_type = ?")
        params.append(session_type)
    if match_format is not None:
        clauses.append("match_format = ?")
        params.append(match_format)
    if date_from is not None:
        clauses.append("session_date >= ?")
        params.append(date_from)
    if date_to is not None:
        clauses.append("session_date <= ?")
        params.append(date_to)
    if training_focus is not None:
        clauses.append("training_focus = ?")
        params.append(training_focus)
    if difficulty is not None:
        clauses.append("difficulty = ?")
        params.append(difficulty)
    if goal_id is not None:
        clauses.append("goal_id = ?")
        params.append(goal_id)
    if q is not None and q.strip():
        like = f"%{q.strip().lower()}%"
        clauses.append(
            "(lower(coalesce(notes,'')) LIKE ? OR lower(coalesce(location,'')) LIKE ? "
            "OR lower(coalesce(training_focus,'')) LIKE ? OR lower(session_type) LIKE ?)"
        )
        params.extend([like, like, like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    offset = (page - 1) * page_size

    with get_connection(db_path) as conn:
        total = int(
            conn.execute(f"SELECT COUNT(*) FROM practice_sessions {where_sql}", params).fetchone()[0]
        )
        rows = conn.execute(
            f"""
            SELECT * FROM practice_sessions
            {where_sql}
            ORDER BY session_date DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()
    return [dict(r) for r in rows], total


def get_session(db_path: Path, session_id: int) -> Optional[dict[str, Any]]:
    """Return one practice session with its entries, or None if not found."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM practice_sessions WHERE id = ?", (session_id,)).fetchone()
        if row is None:
            return None
        entries = conn.execute(
            "SELECT * FROM practice_entries WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
        result = dict(row)
        result["entries"] = [dict(e) for e in entries]
        return result


def update_session(
    db_path: Path,
    session_id: int,
    session_date: str,
    session_type: str,
    duration_minutes: int,
    location: Optional[str] = None,
    notes: Optional[str] = None,
    match_format: Optional[str] = None,
    training_focus: Optional[str] = None,
    session_rating: Optional[int] = None,
    difficulty: Optional[str] = None,
    goal_id: Optional[int] = None,
) -> Optional[dict[str, Any]]:
    """Update an existing practice session; return None if missing."""
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE practice_sessions
            SET session_date = ?, session_type = ?, duration_minutes = ?,
                location = ?, notes = ?, match_format = ?, training_focus = ?,
                session_rating = ?, difficulty = ?, goal_id = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                session_date,
                session_type,
                duration_minutes,
                location,
                notes,
                match_format,
                training_focus,
                session_rating,
                difficulty,
                goal_id,
                now,
                session_id,
            ),
        )
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM practice_sessions WHERE id = ?", (session_id,)).fetchone()
        entries = conn.execute(
            "SELECT * FROM practice_entries WHERE session_id = ? ORDER BY id ASC", (session_id,)
        ).fetchall()
        result = dict(row)
        result["entries"] = [dict(e) for e in entries]
        return result


def delete_session(db_path: Path, session_id: int) -> Optional[dict[str, int]]:
    """Delete a session (cascading to entries); return deleted counts or None if missing."""
    with get_connection(db_path) as conn:
        exists = conn.execute("SELECT 1 FROM practice_sessions WHERE id = ?", (session_id,)).fetchone()
        if exists is None:
            return None
        entry_cnt = int(
            conn.execute(
                "SELECT COUNT(*) FROM practice_entries WHERE session_id = ?", (session_id,)
            ).fetchone()[0]
        )
        conn.execute("DELETE FROM practice_sessions WHERE id = ?", (session_id,))
        return {"deleted_session_id": session_id, "deleted_entries_count": entry_cnt}


# --- Practice Entries ---

def create_entry(
    db_path: Path,
    session_id: int,
    skill_category: str,
    drill_name: str,
    target: Optional[float] = None,
    actual: Optional[float] = None,
    unit: Optional[str] = None,
    rating: Optional[int] = None,
    notes: Optional[str] = None,
    drill_id: Optional[str] = None,
    goal_id: Optional[int] = None,
) -> dict[str, Any]:
    """Insert a practice entry under an existing session."""
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO practice_entries
                (session_id, skill_category, drill_name, target, actual, unit, rating, notes, drill_id, goal_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (session_id, skill_category, drill_name, target, actual, unit, rating, notes, drill_id, goal_id, now),
        )
        row = conn.execute(
            "SELECT * FROM practice_entries WHERE id = ?", (int(cur.lastrowid),)
        ).fetchone()
        return dict(row)


def list_entries_for_session(db_path: Path, session_id: int) -> Optional[list[dict[str, Any]]]:
    """List entries for a session, or return None if session does not exist."""
    with get_connection(db_path) as conn:
        exists = conn.execute("SELECT 1 FROM practice_sessions WHERE id = ?", (session_id,)).fetchone()
        if exists is None:
            return None
        rows = conn.execute(
            "SELECT * FROM practice_entries WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def update_entry(
    db_path: Path,
    entry_id: int,
    skill_category: str,
    drill_name: str,
    target: Optional[float] = None,
    actual: Optional[float] = None,
    unit: Optional[str] = None,
    rating: Optional[int] = None,
    notes: Optional[str] = None,
    drill_id: Optional[str] = None,
    goal_id: Optional[int] = None,
) -> Optional[dict[str, Any]]:
    """Update an existing practice entry; return None if missing."""
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE practice_entries
            SET skill_category = ?, drill_name = ?, target = ?, actual = ?,
                unit = ?, rating = ?, notes = ?, drill_id = ?, goal_id = ?
            WHERE id = ?
            """,
            (skill_category, drill_name, target, actual, unit, rating, notes, drill_id, goal_id, entry_id),
        )
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM practice_entries WHERE id = ?", (entry_id,)).fetchone()
        return _row_to_dict(row)


def delete_entry(db_path: Path, entry_id: int) -> bool:
    """Delete a practice entry; return False if missing."""
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM practice_entries WHERE id = ?", (entry_id,))
        return cur.rowcount > 0


# --- User Goals ---

def create_goal(
    db_path: Path,
    title: str,
    goal_category: str,
    target_value: float,
    unit: str,
    start_date: str,
    target_date: str,
    description: Optional[str] = None,
    current_value: float = 0.0,
    status: str = "active",
    linked_player_id: Optional[str] = None,
    baseline_value: Optional[float] = None,
    horizon: Optional[str] = None,
    roadmap_id: Optional[int] = None,
    source_goal_key: Optional[str] = None,
) -> dict[str, Any]:
    """Insert a user training goal."""
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO user_goals
                (title, description, goal_category, target_value, current_value, unit,
                 start_date, target_date, status, linked_player_id, baseline_value,
                 horizon, roadmap_id, source_goal_key, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                title,
                description,
                goal_category,
                target_value,
                current_value,
                unit,
                start_date,
                target_date,
                status,
                linked_player_id,
                baseline_value,
                horizon,
                roadmap_id,
                source_goal_key,
                now,
                now,
            ),
        )
        gid = int(cur.lastrowid)
        conn.execute(
            """
            INSERT INTO goal_progress_logs
                (goal_id, previous_value, new_value, previous_status, new_status, note, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (gid, baseline_value, current_value, None, status, "Goal created", now),
        )
        row = conn.execute("SELECT * FROM user_goals WHERE id = ?", (gid,)).fetchone()
        return dict(row)


def list_goals(
    db_path: Path,
    status: Optional[str] = None,
    goal_category: Optional[str] = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[dict[str, Any]], int]:
    """Return paginated user goals matching optional filters."""
    clauses: list[str] = []
    params: list[Any] = []
    if status is not None:
        clauses.append("status = ?")
        params.append(status)
    if goal_category is not None:
        clauses.append("goal_category = ?")
        params.append(goal_category)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    offset = (page - 1) * page_size

    with get_connection(db_path) as conn:
        total = int(conn.execute(f"SELECT COUNT(*) FROM user_goals {where_sql}", params).fetchone()[0])
        rows = conn.execute(
            f"""
            SELECT * FROM user_goals
            {where_sql}
            ORDER BY target_date ASC, id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()
    return [dict(r) for r in rows], total


def get_goal(db_path: Path, goal_id: int) -> Optional[dict[str, Any]]:
    """Return one goal by ID, or None if missing."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM user_goals WHERE id = ?", (goal_id,)).fetchone()
        return _row_to_dict(row)


def update_goal(
    db_path: Path,
    goal_id: int,
    title: str,
    goal_category: str,
    target_value: float,
    current_value: float,
    unit: str,
    start_date: str,
    target_date: str,
    status: str,
    description: Optional[str] = None,
    progress_note: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """Update an existing goal and append timestamped goal_progress_logs row; return None if missing."""
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        prev = conn.execute("SELECT current_value, status FROM user_goals WHERE id = ?", (goal_id,)).fetchone()
        if prev is None:
            return None
        cur = conn.execute(
            """
            UPDATE user_goals
            SET title = ?, description = ?, goal_category = ?, target_value = ?,
                current_value = ?, unit = ?, start_date = ?, target_date = ?,
                status = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                title,
                description,
                goal_category,
                target_value,
                current_value,
                unit,
                start_date,
                target_date,
                status,
                now,
                goal_id,
            ),
        )
        if cur.rowcount == 0:
            return None
        if float(prev["current_value"]) != float(current_value) or str(prev["status"]) != str(status) or progress_note:
            conn.execute(
                """
                INSERT INTO goal_progress_logs
                    (goal_id, previous_value, new_value, previous_status, new_status, note, recorded_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    goal_id,
                    float(prev["current_value"]),
                    float(current_value),
                    str(prev["status"]),
                    str(status),
                    progress_note or "Goal updated",
                    now,
                ),
            )
        row = conn.execute("SELECT * FROM user_goals WHERE id = ?", (goal_id,)).fetchone()
        return _row_to_dict(row)


def record_goal_progress(
    db_path: Path,
    goal_id: int,
    new_value: float,
    new_status: Optional[str] = None,
    note: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """Record a quick progress checkpoint on an existing goal with timestamped history."""
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        prev = conn.execute("SELECT * FROM user_goals WHERE id = ?", (goal_id,)).fetchone()
        if prev is None:
            return None
        target_status = new_status if new_status is not None else str(prev["status"])
        conn.execute(
            """
            UPDATE user_goals
            SET current_value = ?, status = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_value, target_status, now, goal_id),
        )
        conn.execute(
            """
            INSERT INTO goal_progress_logs
                (goal_id, previous_value, new_value, previous_status, new_status, note, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                goal_id,
                float(prev["current_value"]),
                float(new_value),
                str(prev["status"]),
                target_status,
                note or "Progress checkpoint",
                now,
            ),
        )
        row = conn.execute("SELECT * FROM user_goals WHERE id = ?", (goal_id,)).fetchone()
        return _row_to_dict(row)


def list_goal_progress_logs(db_path: Path, goal_id: int) -> Optional[list[dict[str, Any]]]:
    """Return timestamped progress logs for a goal, or None if goal is missing."""
    with get_connection(db_path) as conn:
        exists = conn.execute("SELECT 1 FROM user_goals WHERE id = ?", (goal_id,)).fetchone()
        if exists is None:
            return None
        rows = conn.execute(
            "SELECT * FROM goal_progress_logs WHERE goal_id = ? ORDER BY recorded_at DESC, id DESC",
            (goal_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def delete_goal(db_path: Path, goal_id: int) -> bool:
    """Delete a user goal; return False if missing."""
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM user_goals WHERE id = ?", (goal_id,))
        return cur.rowcount > 0


def export_practice_data(db_path: Path) -> dict[str, Any]:
    """Export all practice sessions, entries, and goals as structured JSON."""
    with get_connection(db_path) as conn:
        sessions = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM practice_sessions ORDER BY session_date DESC, id DESC"
            ).fetchall()
        ]
        entries = [
            dict(r)
            for r in conn.execute("SELECT * FROM practice_entries ORDER BY id ASC").fetchall()
        ]
        goals = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM user_goals ORDER BY target_date ASC, id DESC"
            ).fetchall()
        ]
    return {
        "exported_at_utc": utc_now_iso(),
        "counts": {
            "sessions": len(sessions),
            "entries": len(entries),
            "goals": len(goals),
        },
        "practice_sessions": sessions,
        "practice_entries": entries,
        "user_goals": goals,
    }


# --- Tactical Strategy Lab Plans ---

def _deserialize_plan_row(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["plan_data"] = json.loads(data["plan_data"])
    if data.get("revision_number") is None:
        data["revision_number"] = 1
    return data


def _record_tactical_plan_revision(
    conn: sqlite3.Connection,
    row_dict: dict[str, Any],
    revision_number: int,
    change_summary: Optional[str] = None,
) -> None:
    """Persist an immutable revision snapshot for a tactical plan inside the active transaction."""
    conn.execute(
        """
        INSERT INTO tactical_plan_revisions
            (plan_id, revision_number, title, description, plan_type, match_format,
             gender, competition, team_id, opponent_team_id, venue_id, season,
             status, plan_data, change_summary, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            int(row_dict["id"]),
            int(revision_number),
            row_dict["title"],
            row_dict.get("description"),
            row_dict["plan_type"],
            row_dict["match_format"],
            row_dict.get("gender"),
            row_dict.get("competition"),
            row_dict.get("team_id"),
            row_dict.get("opponent_team_id"),
            row_dict.get("venue_id"),
            row_dict.get("season"),
            row_dict["status"],
            json.dumps(row_dict["plan_data"]) if isinstance(row_dict["plan_data"], dict) else row_dict["plan_data"],
            change_summary,
            utc_now_iso(),
        ),
    )


def create_tactical_plan(
    db_path: Path,
    title: str,
    plan_type: str,
    plan_data: dict[str, Any],
    description: Optional[str] = None,
    match_format: str = "T20",
    gender: Optional[str] = None,
    competition: Optional[str] = None,
    team_id: Optional[str] = None,
    opponent_team_id: Optional[str] = None,
    venue_id: Optional[str] = None,
    season: Optional[str] = None,
    status: str = "draft",
    parent_plan_id: Optional[int] = None,
    change_summary: Optional[str] = "Initial plan created",
) -> dict[str, Any]:
    """Insert a tactical strategy plan with JSON-serialized plan_data and revision v1."""
    now = utc_now_iso()
    serialized = json.dumps(plan_data)
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO tactical_plans
                (title, description, plan_type, match_format, gender, competition,
                 team_id, opponent_team_id, venue_id, season, plan_data, status,
                 revision_number, parent_plan_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
            """,
            (
                title,
                description,
                plan_type,
                match_format,
                gender,
                competition,
                team_id,
                opponent_team_id,
                venue_id,
                season,
                serialized,
                status,
                parent_plan_id,
                now,
                now,
            ),
        )
        row = conn.execute(
            "SELECT * FROM tactical_plans WHERE id = ?", (int(cur.lastrowid),)
        ).fetchone()
        plan_out = _deserialize_plan_row(row)
        _record_tactical_plan_revision(conn, plan_out, 1, change_summary)
        return plan_out


def list_tactical_plans(
    db_path: Path,
    status: Optional[str] = None,
    plan_type: Optional[str] = None,
    match_format: Optional[str] = None,
    season: Optional[str] = None,
    gender: Optional[str] = None,
    competition: Optional[str] = None,
    team_id: Optional[str] = None,
    opponent_team_id: Optional[str] = None,
    q: Optional[str] = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[dict[str, Any]], int]:
    """Return paginated tactical plans matching optional filters."""
    clauses: list[str] = []
    params: list[Any] = []
    if status is not None:
        clauses.append("status = ?")
        params.append(status)
    if plan_type is not None:
        clauses.append("plan_type = ?")
        params.append(plan_type)
    if match_format is not None:
        clauses.append("match_format = ?")
        params.append(match_format)
    if season is not None:
        clauses.append("season = ?")
        params.append(season)
    if gender is not None:
        clauses.append("gender = ?")
        params.append(gender)
    if competition is not None:
        clauses.append("competition = ?")
        params.append(competition)
    if team_id is not None:
        clauses.append("team_id = ?")
        params.append(team_id)
    if opponent_team_id is not None:
        clauses.append("opponent_team_id = ?")
        params.append(opponent_team_id)
    if q is not None and q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(title LIKE ? OR COALESCE(description, '') LIKE ? OR plan_data LIKE ?)")
        params.extend([like, like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    offset = (page - 1) * page_size

    with get_connection(db_path) as conn:
        total = int(
            conn.execute(f"SELECT COUNT(*) FROM tactical_plans {where_sql}", params).fetchone()[0]
        )
        rows = conn.execute(
            f"""
            SELECT * FROM tactical_plans
            {where_sql}
            ORDER BY created_at DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()
    return [_deserialize_plan_row(r) for r in rows], total


def get_tactical_plan(db_path: Path, plan_id: int) -> Optional[dict[str, Any]]:
    """Return one tactical plan by ID, or None if missing."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM tactical_plans WHERE id = ?", (plan_id,)).fetchone()
        return _deserialize_plan_row(row) if row is not None else None


def update_tactical_plan(
    db_path: Path,
    plan_id: int,
    title: str,
    plan_type: str,
    plan_data: dict[str, Any],
    description: Optional[str] = None,
    match_format: str = "T20",
    gender: Optional[str] = None,
    competition: Optional[str] = None,
    team_id: Optional[str] = None,
    opponent_team_id: Optional[str] = None,
    venue_id: Optional[str] = None,
    season: Optional[str] = None,
    status: str = "draft",
    change_summary: Optional[str] = "Plan updated",
) -> Optional[dict[str, Any]]:
    """Update an existing tactical plan and append an immutable revision snapshot; return None if missing."""
    now = utc_now_iso()
    serialized = json.dumps(plan_data)
    with get_connection(db_path) as conn:
        existing = conn.execute("SELECT * FROM tactical_plans WHERE id = ?", (plan_id,)).fetchone()
        if existing is None:
            return None
        existing_dict = _deserialize_plan_row(existing)
        rev_count = int(
            conn.execute(
                "SELECT COUNT(*) FROM tactical_plan_revisions WHERE plan_id = ?", (plan_id,)
            ).fetchone()[0]
        )
        if rev_count == 0:
            _record_tactical_plan_revision(
                conn, existing_dict, int(existing_dict.get("revision_number") or 1), "Pre-upgrade baseline"
            )
        next_rev = int(existing_dict.get("revision_number") or 1) + 1
        conn.execute(
            """
            UPDATE tactical_plans
            SET title = ?, description = ?, plan_type = ?, match_format = ?,
                gender = ?, competition = ?, team_id = ?, opponent_team_id = ?,
                venue_id = ?, season = ?, plan_data = ?, status = ?,
                revision_number = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                title,
                description,
                plan_type,
                match_format,
                gender,
                competition,
                team_id,
                opponent_team_id,
                venue_id,
                season,
                serialized,
                status,
                next_rev,
                now,
                plan_id,
            ),
        )
        row = conn.execute("SELECT * FROM tactical_plans WHERE id = ?", (plan_id,)).fetchone()
        updated = _deserialize_plan_row(row)
        _record_tactical_plan_revision(conn, updated, next_rev, change_summary)
        return updated


def duplicate_tactical_plan(
    db_path: Path,
    plan_id: int,
    new_title: Optional[str] = None,
    status: str = "draft",
) -> Optional[dict[str, Any]]:
    """Clone an existing tactical plan into a fresh SQLite plan linked via parent_plan_id."""
    src = get_tactical_plan(db_path, plan_id)
    if src is None:
        return None
    title = (new_title.strip() if new_title and new_title.strip() else f"{src['title']} (Copy)")[:150]
    cloned_data = dict(src["plan_data"])
    return create_tactical_plan(
        db_path=db_path,
        title=title,
        description=src.get("description"),
        plan_type=src["plan_type"],
        match_format=src["match_format"],
        gender=src.get("gender"),
        competition=src.get("competition"),
        team_id=src.get("team_id"),
        opponent_team_id=src.get("opponent_team_id"),
        venue_id=src.get("venue_id"),
        season=src.get("season"),
        plan_data=cloned_data,
        status=status,
        parent_plan_id=plan_id,
        change_summary=f"Duplicated from plan #{plan_id}",
    )


def list_tactical_plan_revisions(db_path: Path, plan_id: int) -> Optional[list[dict[str, Any]]]:
    """Return descending revision history for a tactical plan, or None if plan does not exist."""
    with get_connection(db_path) as conn:
        exists = conn.execute("SELECT id FROM tactical_plans WHERE id = ?", (plan_id,)).fetchone()
        if exists is None:
            return None
        rows = conn.execute(
            """
            SELECT * FROM tactical_plan_revisions
            WHERE plan_id = ?
            ORDER BY revision_number DESC, id DESC
            """,
            (plan_id,),
        ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        item["plan_data"] = json.loads(item["plan_data"])
        out.append(item)
    return out


def restore_tactical_plan_revision(
    db_path: Path,
    plan_id: int,
    revision_id: int,
) -> Optional[dict[str, Any]]:
    """Restore an immutable revision snapshot as the latest active revision of the plan."""
    with get_connection(db_path) as conn:
        rev_row = conn.execute(
            "SELECT * FROM tactical_plan_revisions WHERE id = ? AND plan_id = ?",
            (revision_id, plan_id),
        ).fetchone()
    if rev_row is None:
        return None
    snap = dict(rev_row)
    snap_data = json.loads(snap["plan_data"])
    return update_tactical_plan(
        db_path=db_path,
        plan_id=plan_id,
        title=snap["title"],
        description=snap.get("description"),
        plan_type=snap["plan_type"],
        match_format=snap["match_format"],
        gender=snap.get("gender"),
        competition=snap.get("competition"),
        team_id=snap.get("team_id"),
        opponent_team_id=snap.get("opponent_team_id"),
        venue_id=snap.get("venue_id"),
        season=snap.get("season"),
        plan_data=snap_data,
        status=snap["status"],
        change_summary=f"Restored revision v{snap['revision_number']}",
    )


def delete_tactical_plan(db_path: Path, plan_id: int) -> bool:
    """Delete a tactical plan by ID; return False if missing."""
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM tactical_plans WHERE id = ?", (plan_id,))
        return cur.rowcount > 0


# --- Personal Cricket Coach Profiles, Roadmaps & Module 8 Bridge ---


def _profile_fingerprint(profile_name: str, linked_player_id: Optional[str]) -> str:
    return f"{profile_name.strip().lower()}::{(linked_player_id or '').strip().lower()}"


def upsert_coaching_profile(
    db_path: Path,
    *,
    profile_name: str,
    linked_player_id: Optional[str] = None,
    preferred_format: Optional[str] = None,
    gender: Optional[str] = None,
    self_reported_role: Optional[str] = None,
    batting_hand: Optional[str] = None,
    bowling_style: Optional[str] = None,
    weekly_practice_hours: Optional[float] = None,
    constraints_notes: Optional[str] = None,
    profile_id: Optional[int] = None,
) -> tuple[Optional[dict[str, Any]], bool]:
    """Create or update a coaching profile cleanly without duplicate profile fingerprints."""
    now = utc_now_iso()
    clean_name = profile_name.strip()
    fp = _profile_fingerprint(clean_name, linked_player_id)
    with get_connection(db_path) as conn:
        if profile_id is not None:
            cur = conn.execute(
                """
                UPDATE coaching_profiles
                SET profile_name = ?, linked_player_id = ?, preferred_format = ?, gender = ?,
                    self_reported_role = ?, batting_hand = ?, bowling_style = ?,
                    weekly_practice_hours = ?, constraints_notes = ?,
                    profile_fingerprint = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    clean_name,
                    linked_player_id,
                    preferred_format,
                    gender,
                    self_reported_role,
                    batting_hand,
                    bowling_style,
                    weekly_practice_hours,
                    constraints_notes,
                    fp,
                    now,
                    profile_id,
                ),
            )
            if cur.rowcount == 0:
                return None, False
            row = conn.execute("SELECT * FROM coaching_profiles WHERE id = ?", (profile_id,)).fetchone()
            return dict(row), False

        existing = conn.execute(
            "SELECT * FROM coaching_profiles WHERE profile_fingerprint = ?", (fp,)
        ).fetchone()
        if existing is not None:
            eid = int(existing["id"])
            conn.execute(
                """
                UPDATE coaching_profiles
                SET preferred_format = ?, gender = ?, self_reported_role = ?,
                    batting_hand = ?, bowling_style = ?, weekly_practice_hours = ?,
                    constraints_notes = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    preferred_format,
                    gender,
                    self_reported_role,
                    batting_hand,
                    bowling_style,
                    weekly_practice_hours,
                    constraints_notes,
                    now,
                    eid,
                ),
            )
            row = conn.execute("SELECT * FROM coaching_profiles WHERE id = ?", (eid,)).fetchone()
            return dict(row), False

        cur = conn.execute(
            """
            INSERT INTO coaching_profiles
                (profile_name, linked_player_id, preferred_format, gender,
                 self_reported_role, batting_hand, bowling_style,
                 weekly_practice_hours, constraints_notes, profile_fingerprint,
                 created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean_name,
                linked_player_id,
                preferred_format,
                gender,
                self_reported_role,
                batting_hand,
                bowling_style,
                weekly_practice_hours,
                constraints_notes,
                fp,
                now,
                now,
            ),
        )
        row = conn.execute(
            "SELECT * FROM coaching_profiles WHERE id = ?", (int(cur.lastrowid),)
        ).fetchone()
        return dict(row), True


def get_coaching_profile(db_path: Path, profile_id: int) -> Optional[dict[str, Any]]:
    """Return one coaching profile by ID, or None if missing."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM coaching_profiles WHERE id = ?", (profile_id,)).fetchone()
        return _row_to_dict(row)


def list_coaching_profiles(
    db_path: Path,
    linked_player_id: Optional[str] = None,
) -> list[dict[str, Any]]:
    """List coaching profiles ordered by most recently updated."""
    with get_connection(db_path) as conn:
        if linked_player_id is not None:
            rows = conn.execute(
                "SELECT * FROM coaching_profiles WHERE linked_player_id = ? ORDER BY updated_at DESC, id DESC",
                (linked_player_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM coaching_profiles ORDER BY updated_at DESC, id DESC"
            ).fetchall()
        return [dict(r) for r in rows]


def delete_coaching_profile(db_path: Path, profile_id: int) -> bool:
    """Delete a coaching profile (cascades to owned coaching_roadmaps)."""
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM coaching_profiles WHERE id = ?", (profile_id,))
        return cur.rowcount > 0


def _deserialize_roadmap_row(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["roadmap_data"] = json.loads(data["roadmap_data"])
    return data


def create_or_reuse_coaching_roadmap(
    db_path: Path,
    *,
    linked_player_id: str,
    title: str,
    scope: str,
    canonical_format: Optional[str],
    format_group: str,
    gender: Optional[str],
    focus_role: str,
    roadmap_fingerprint: str,
    roadmap_data: dict[str, Any],
    profile_id: Optional[int] = None,
    refresh_existing: bool = False,
) -> tuple[dict[str, Any], bool]:
    """Persist a coaching roadmap or return existing active roadmap when fingerprint matches."""
    now = utc_now_iso()
    serialized = json.dumps(roadmap_data)
    with get_connection(db_path) as conn:
        if profile_id is not None:
            p_exists = conn.execute(
                "SELECT 1 FROM coaching_profiles WHERE id = ?", (profile_id,)
            ).fetchone()
            if p_exists is None:
                raise ValueError(f"PROFILE_NOT_FOUND:{profile_id}")

        existing = conn.execute(
            "SELECT * FROM coaching_roadmaps WHERE roadmap_fingerprint = ? AND status = 'active'",
            (roadmap_fingerprint,),
        ).fetchone()
        if existing is not None:
            rid = int(existing["id"])
            if refresh_existing:
                conn.execute(
                    """
                    UPDATE coaching_roadmaps
                    SET title = ?, focus_role = ?, roadmap_data = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (title, focus_role, serialized, now, rid),
                )
                row = conn.execute("SELECT * FROM coaching_roadmaps WHERE id = ?", (rid,)).fetchone()
                return _deserialize_roadmap_row(row), False
            return _deserialize_roadmap_row(existing), False

        cur = conn.execute(
            """
            INSERT INTO coaching_roadmaps
                (profile_id, linked_player_id, title, scope, canonical_format,
                 format_group, gender, focus_role, roadmap_fingerprint,
                 roadmap_data, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)
            """,
            (
                profile_id,
                linked_player_id,
                title,
                scope,
                canonical_format,
                format_group,
                gender,
                focus_role,
                roadmap_fingerprint,
                serialized,
                now,
                now,
            ),
        )
        row = conn.execute(
            "SELECT * FROM coaching_roadmaps WHERE id = ?", (int(cur.lastrowid),)
        ).fetchone()
        return _deserialize_roadmap_row(row), True


def list_coaching_roadmaps(
    db_path: Path,
    *,
    player_id: Optional[str] = None,
    profile_id: Optional[int] = None,
    canonical_format: Optional[str] = None,
    gender: Optional[str] = None,
    status: Optional[str] = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[dict[str, Any]], int]:
    """List persisted coaching roadmaps with pagination and filters."""
    clauses: list[str] = []
    params: list[Any] = []
    if player_id is not None:
        clauses.append("linked_player_id = ?")
        params.append(player_id)
    if profile_id is not None:
        clauses.append("profile_id = ?")
        params.append(profile_id)
    if canonical_format is not None:
        clauses.append("canonical_format = ?")
        params.append(canonical_format)
    if gender is not None:
        clauses.append("gender = ?")
        params.append(gender)
    if status is not None:
        clauses.append("status = ?")
        params.append(status)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    offset = (page - 1) * page_size
    with get_connection(db_path) as conn:
        total = int(
            conn.execute(f"SELECT COUNT(*) FROM coaching_roadmaps {where_sql}", params).fetchone()[0]
        )
        rows = conn.execute(
            f"""
            SELECT * FROM coaching_roadmaps
            {where_sql}
            ORDER BY updated_at DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()
    return [_deserialize_roadmap_row(r) for r in rows], total


def get_coaching_roadmap(db_path: Path, roadmap_id: int) -> Optional[dict[str, Any]]:
    """Return one coaching roadmap by ID, or None if missing."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM coaching_roadmaps WHERE id = ?", (roadmap_id,)).fetchone()
        return _deserialize_roadmap_row(row) if row is not None else None


def update_coaching_roadmap(
    db_path: Path,
    roadmap_id: int,
    *,
    title: Optional[str] = None,
    status: Optional[str] = None,
    roadmap_data: Optional[dict[str, Any]] = None,
) -> Optional[dict[str, Any]]:
    """Update title, status, or serialized milestones of an existing coaching roadmap."""
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        existing = conn.execute("SELECT * FROM coaching_roadmaps WHERE id = ?", (roadmap_id,)).fetchone()
        if existing is None:
            return None
        new_title = title.strip() if title is not None else str(existing["title"])
        new_status = status if status is not None else str(existing["status"])
        new_data = json.dumps(roadmap_data) if roadmap_data is not None else str(existing["roadmap_data"])
        conn.execute(
            """
            UPDATE coaching_roadmaps
            SET title = ?, status = ?, roadmap_data = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_title, new_status, new_data, now, roadmap_id),
        )
        row = conn.execute("SELECT * FROM coaching_roadmaps WHERE id = ?", (roadmap_id,)).fetchone()
        return _deserialize_roadmap_row(row)


def delete_coaching_roadmap(db_path: Path, roadmap_id: int) -> bool:
    """Delete a coaching roadmap by ID; return False if missing."""
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM coaching_roadmaps WHERE id = ?", (roadmap_id,))
        return cur.rowcount > 0


def commit_coach_goals_transaction(
    db_path: Path,
    *,
    player_id: str,
    goal_items: list[dict[str, Any]],
    roadmap_id: Optional[int] = None,
    starter_session: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Atomically commit generated coach goals into user_goals (and optional starter practice logs)."""
    now = utc_now_iso()
    committed: list[dict[str, Any]] = []
    skipped_duplicates: list[dict[str, Any]] = []
    starter_session_row: Optional[dict[str, Any]] = None

    with get_connection(db_path) as conn:
        if roadmap_id is not None:
            rm_exists = conn.execute(
                "SELECT 1 FROM coaching_roadmaps WHERE id = ?", (roadmap_id,)
            ).fetchone()
            if rm_exists is None:
                raise ValueError(f"ROADMAP_NOT_FOUND:{roadmap_id}")

        goal_id_by_drill: dict[str, int] = {}
        for item in goal_items:
            src_key = str(item["source_goal_key"])
            existing = conn.execute(
                """
                SELECT * FROM user_goals
                WHERE linked_player_id = ? AND source_goal_key = ? AND status = 'active'
                """,
                (player_id, src_key),
            ).fetchone()
            if existing is not None:
                ex_dict = dict(existing)
                skipped_duplicates.append(ex_dict)
                if item.get("suggested_drill_id"):
                    goal_id_by_drill.setdefault(str(item["suggested_drill_id"]), int(ex_dict["id"]))
                continue

            cur = conn.execute(
                """
                INSERT INTO user_goals
                    (title, description, goal_category, target_value, current_value, unit,
                     start_date, target_date, status, linked_player_id, baseline_value,
                     horizon, roadmap_id, source_goal_key, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["title"],
                    item.get("description"),
                    item["goal_category"],
                    item["target_value"],
                    item["current_value"],
                    item["unit"],
                    item["start_date"],
                    item["target_date"],
                    player_id,
                    item.get("baseline_value"),
                    item.get("horizon"),
                    roadmap_id,
                    src_key,
                    now,
                    now,
                ),
            )
            created_row = dict(
                conn.execute("SELECT * FROM user_goals WHERE id = ?", (int(cur.lastrowid),)).fetchone()
            )
            conn.execute(
                """
                INSERT INTO goal_progress_logs
                    (goal_id, previous_value, new_value, previous_status, new_status, note, recorded_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(created_row["id"]),
                    item.get("baseline_value"),
                    item["current_value"],
                    None,
                    "active",
                    "Committed from Personal Cricket Coach",
                    now,
                ),
            )
            committed.append(created_row)
            if item.get("suggested_drill_id"):
                goal_id_by_drill.setdefault(str(item["suggested_drill_id"]), int(created_row["id"]))

        if starter_session is not None and len(committed) > 0:
            s_cur = conn.execute(
                """
                INSERT INTO practice_sessions
                    (session_date, session_type, duration_minutes, location, notes, match_format, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    starter_session["session_date"],
                    starter_session["session_type"],
                    starter_session["duration_minutes"],
                    starter_session.get("location"),
                    starter_session.get("notes"),
                    starter_session.get("match_format"),
                    now,
                    now,
                ),
            )
            sid = int(s_cur.lastrowid)
            created_entries: list[dict[str, Any]] = []
            for ent in starter_session.get("entries", []):
                linked_gid = ent.get("goal_id") or (
                    goal_id_by_drill.get(str(ent.get("drill_id"))) if ent.get("drill_id") else None
                )
                e_cur = conn.execute(
                    """
                    INSERT INTO practice_entries
                        (session_id, skill_category, drill_name, target, actual, unit,
                         rating, notes, drill_id, goal_id, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sid,
                        ent["skill_category"],
                        ent["drill_name"],
                        ent.get("target"),
                        ent.get("actual"),
                        ent.get("unit"),
                        ent.get("rating"),
                        ent.get("notes"),
                        ent.get("drill_id"),
                        linked_gid,
                        now,
                    ),
                )
                created_entries.append(
                    dict(conn.execute("SELECT * FROM practice_entries WHERE id = ?", (int(e_cur.lastrowid),)).fetchone())
                )
            starter_session_row = dict(
                conn.execute("SELECT * FROM practice_sessions WHERE id = ?", (sid,)).fetchone()
            )
            starter_session_row["entries"] = created_entries

    return {
        "committed_goals": committed,
        "skipped_duplicates": skipped_duplicates,
        "starter_session": starter_session_row,
    }


# --- Module 8 Weekly Training Planner & Rest Days ---


def _schedule_fingerprint(plan_date: str, entry_kind: str, title: str) -> str:
    return f"{plan_date.strip()}::{entry_kind.strip()}::{title.strip().lower()}"


def create_training_schedule(
    db_path: Path,
    *,
    plan_date: str,
    entry_kind: str,
    title: str,
    session_type: Optional[str] = None,
    training_focus: Optional[str] = None,
    planned_duration_minutes: Optional[int] = None,
    match_format: Optional[str] = None,
    goal_id: Optional[int] = None,
    notes: Optional[str] = None,
) -> tuple[dict[str, Any], bool]:
    """Create a user-authored planned session or rest day cleanly without duplicates."""
    now = utc_now_iso()
    clean_title = title.strip()
    fp = _schedule_fingerprint(plan_date, entry_kind, clean_title)
    with get_connection(db_path) as conn:
        if goal_id is not None:
            g_exists = conn.execute("SELECT 1 FROM user_goals WHERE id = ?", (goal_id,)).fetchone()
            if g_exists is None:
                raise ValueError(f"GOAL_NOT_FOUND:{goal_id}")

        existing = conn.execute(
            "SELECT * FROM training_schedules WHERE schedule_fingerprint = ? AND status = 'planned'",
            (fp,),
        ).fetchone()
        if existing is not None:
            return dict(existing), False

        cur = conn.execute(
            """
            INSERT INTO training_schedules
                (plan_date, entry_kind, title, session_type, training_focus,
                 planned_duration_minutes, match_format, goal_id, status,
                 notes, schedule_fingerprint, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'planned', ?, ?, ?, ?)
            """,
            (
                plan_date,
                entry_kind,
                clean_title,
                session_type,
                training_focus,
                planned_duration_minutes,
                match_format,
                goal_id,
                notes,
                fp,
                now,
                now,
            ),
        )
        row = conn.execute(
            "SELECT * FROM training_schedules WHERE id = ?", (int(cur.lastrowid),)
        ).fetchone()
        return dict(row), True


def list_training_schedules(
    db_path: Path,
    *,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    status: Optional[str] = None,
    goal_id: Optional[int] = None,
) -> list[dict[str, Any]]:
    """List user-authored planned sessions and rest days sorted chronologically."""
    clauses: list[str] = []
    params: list[Any] = []
    if date_from is not None:
        clauses.append("plan_date >= ?")
        params.append(date_from)
    if date_to is not None:
        clauses.append("plan_date <= ?")
        params.append(date_to)
    if status is not None:
        clauses.append("status = ?")
        params.append(status)
    if goal_id is not None:
        clauses.append("goal_id = ?")
        params.append(goal_id)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT * FROM training_schedules
            {where_sql}
            ORDER BY plan_date ASC, id ASC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def update_training_schedule(
    db_path: Path,
    schedule_id: int,
    *,
    status: Optional[str] = None,
    title: Optional[str] = None,
    plan_date: Optional[str] = None,
    notes: Optional[str] = None,
    planned_duration_minutes: Optional[int] = None,
) -> Optional[dict[str, Any]]:
    """Update a planner slot or rest day cleanly."""
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        existing = conn.execute("SELECT * FROM training_schedules WHERE id = ?", (schedule_id,)).fetchone()
        if existing is None:
            return None
        new_date = plan_date if plan_date is not None else str(existing["plan_date"])
        new_title = title.strip() if title is not None else str(existing["title"])
        new_status = status if status is not None else str(existing["status"])
        new_notes = notes if notes is not None else existing["notes"]
        new_dur = (
            planned_duration_minutes
            if planned_duration_minutes is not None
            else existing["planned_duration_minutes"]
        )
        new_fp = _schedule_fingerprint(new_date, str(existing["entry_kind"]), new_title)
        conn.execute(
            """
            UPDATE training_schedules
            SET plan_date = ?, title = ?, status = ?, notes = ?,
                planned_duration_minutes = ?, schedule_fingerprint = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_date, new_title, new_status, new_notes, new_dur, new_fp, now, schedule_id),
        )
        row = conn.execute("SELECT * FROM training_schedules WHERE id = ?", (schedule_id,)).fetchone()
        return _row_to_dict(row)


def complete_training_schedule_to_session(
    db_path: Path,
    schedule_id: int,
    *,
    duration_minutes: Optional[int] = None,
    session_rating: Optional[int] = None,
    difficulty: Optional[str] = None,
    notes: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """Convert a planned session atomically into a logged practice_session and link it."""
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        sched = conn.execute("SELECT * FROM training_schedules WHERE id = ?", (schedule_id,)).fetchone()
        if sched is None:
            return None
        if str(sched["entry_kind"]) == "rest_day":
            conn.execute(
                "UPDATE training_schedules SET status = 'completed', updated_at = ? WHERE id = ?",
                (now, schedule_id),
            )
            upd = dict(conn.execute("SELECT * FROM training_schedules WHERE id = ?", (schedule_id,)).fetchone())
            return {"schedule": upd, "created_session": None}

        if sched["linked_session_id"] is not None:
            existing_sess = conn.execute(
                "SELECT * FROM practice_sessions WHERE id = ?", (sched["linked_session_id"],)
            ).fetchone()
            return {
                "schedule": dict(sched),
                "created_session": dict(existing_sess) if existing_sess is not None else None,
            }

        eff_dur = int(duration_minutes or sched["planned_duration_minutes"] or 45)
        eff_dur = max(1, min(1440, eff_dur))
        eff_type = str(sched["session_type"] or "nets")
        eff_focus = sched["training_focus"]
        eff_fmt = sched["match_format"]
        eff_notes = notes if notes is not None else (sched["notes"] or f"Completed scheduled session: {sched['title']}")

        s_cur = conn.execute(
            """
            INSERT INTO practice_sessions
                (session_date, session_type, duration_minutes, location, notes, match_format,
                 training_focus, session_rating, difficulty, goal_id, created_at, updated_at)
            VALUES (?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sched["plan_date"],
                eff_type,
                eff_dur,
                eff_notes,
                eff_fmt,
                eff_focus,
                session_rating,
                difficulty,
                sched["goal_id"],
                now,
                now,
            ),
        )
        sid = int(s_cur.lastrowid)
        conn.execute(
            """
            UPDATE training_schedules
            SET status = 'completed', linked_session_id = ?, updated_at = ?
            WHERE id = ?
            """,
            (sid, now, schedule_id),
        )
        sess_row = dict(conn.execute("SELECT * FROM practice_sessions WHERE id = ?", (sid,)).fetchone())
        sess_row["entries"] = []
        sched_row = dict(conn.execute("SELECT * FROM training_schedules WHERE id = ?", (schedule_id,)).fetchone())
        return {"schedule": sched_row, "created_session": sess_row}


def delete_training_schedule(db_path: Path, schedule_id: int) -> bool:
    """Delete a scheduled training plan or rest day."""
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM training_schedules WHERE id = ?", (schedule_id,))
        return cur.rowcount > 0


def list_all_goal_progress_logs(db_path: Path, limit: int = 50) -> list[dict[str, Any]]:
    """Return recent goal progress events across all goals joined with goal titles."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT l.*, g.title AS goal_title, g.goal_category, g.unit
            FROM goal_progress_logs l
            JOIN user_goals g ON g.id = l.goal_id
            ORDER BY l.recorded_at DESC, l.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]
