"""Column-pruned, partition-pruned, low-memory Parquet loaders for Phase 3 analytics."""

from typing import Iterable, Optional
import pandas as pd

from src.config.paths import PROCESSED_TABLES, UNIVERSAL_TABLES


def _normalize_str_set(value: Optional[str | Iterable[str]]) -> Optional[list[str]]:
    """Normalize optional single string or iterable of strings into a sorted list."""
    if value is None:
        return None
    if isinstance(value, str):
        return [value]
    return sorted({str(v) for v in value})


def is_universal_scope(
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
) -> bool:
    """Return True if universal multi-format dataset should be queried instead of IPL baseline."""
    if scope is not None:
        norm = scope.strip().lower()
        if norm == "universal":
            return True
        if norm != "ipl":
            raise ValueError(f"Unsupported dataset scope: {scope!r} (expected 'ipl' or 'universal')")
    return any(
        val is not None
        for val in (
            canonical_format,
            format_group,
            gender,
            competition,
            competition_tier,
            team_type,
            include_domestic,
        )
    )


def load_matches(
    columns: Optional[list[str]] = None,
    season: Optional[str | Iterable[str]] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
) -> pd.DataFrame:
    """Load `matches.parquet` with optional column projection and format/competition filtering."""
    universal = is_universal_scope(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    table_path = UNIVERSAL_TABLES["matches"] if universal else PROCESSED_TABLES["matches"]

    seasons = _normalize_str_set(season)
    req_cols = list(dict.fromkeys(columns)) if columns is not None else None
    filter_cols: list[str] = []
    if req_cols is not None:
        if seasons is not None and "season" not in req_cols:
            filter_cols.append("season")
        if universal:
            for arg, col in (
                (canonical_format, "canonical_format"),
                (format_group, "format_group"),
                (gender, "gender"),
                (competition, "competition"),
                (competition_tier, "competition_tier"),
                (team_type, "team_type"),
            ):
                if arg is not None and col not in req_cols and col not in filter_cols:
                    filter_cols.append(col)
            if include_domestic is False and "is_domestic" not in req_cols and "is_domestic" not in filter_cols:
                filter_cols.append("is_domestic")

    read_cols = (req_cols + filter_cols) if req_cols is not None else None
    filters: list[tuple[str, str, object]] = []
    if seasons is not None:
        filters.append(("season", "in", seasons))
    if universal:
        for arg, col in (
            (canonical_format, "canonical_format"),
            (format_group, "format_group"),
            (gender, "gender"),
            (competition, "competition"),
            (competition_tier, "competition_tier"),
            (team_type, "team_type"),
        ):
            vals = _normalize_str_set(arg)
            if vals is not None:
                filters.append((col, "in", vals))
        if include_domestic is False:
            filters.append(("is_domestic", "==", False))

    df = pd.read_parquet(table_path, columns=read_cols, filters=filters if filters else None)
    if columns is not None:
        df = df[list(dict.fromkeys(columns))]
    return df


def load_innings(
    columns: Optional[list[str]] = None,
    match_ids: Optional[set[str]] = None,
    include_super_over: bool = False,
    universal: bool = False,
) -> pd.DataFrame:
    """Load `innings.parquet` with column pruning and optional super-over filtering."""
    table_path = UNIVERSAL_TABLES["innings"] if universal else PROCESSED_TABLES["innings"]
    req_cols = list(dict.fromkeys(columns)) if columns is not None else None
    if req_cols is not None:
        if match_ids is not None and "match_id" not in req_cols:
            req_cols.append("match_id")
        if not include_super_over and "is_super_over" not in req_cols:
            req_cols.append("is_super_over")

    filters: list[tuple[str, str, object]] = []
    if not include_super_over:
        filters.append(("is_super_over", "==", False))
    if match_ids is not None and len(match_ids) <= 2000:
        filters.append(("match_id", "in", sorted(match_ids)))

    df = pd.read_parquet(table_path, columns=req_cols, filters=filters if filters else None)
    if match_ids is not None and len(match_ids) > 2000:
        df = df[df["match_id"].isin(match_ids)].copy()
    if columns is not None:
        df = df[list(dict.fromkeys(columns))]
    return df


def load_match_balls_per_over(
    match_ids: Optional[Iterable[str]] = None,
    universal: bool = False,
) -> dict[str, int]:
    """Return mapping of `match_id -> balls_per_over` (5 for Hundred, 6 otherwise)."""
    table_path = UNIVERSAL_TABLES["matches"] if universal else PROCESSED_TABLES["matches"]
    mids = _normalize_str_set(match_ids)
    filters = [("match_id", "in", mids)] if mids is not None and len(mids) <= 5000 else None
    df = pd.read_parquet(table_path, columns=["match_id", "balls_per_over"], filters=filters)
    if mids is not None and len(mids) > 5000:
        mids_set = set(mids)
        df = df[df["match_id"].isin(mids_set)]
    if df.empty:
        return {}
    return {
        str(mid): int(bpo) if pd.notna(bpo) and int(bpo) > 0 else 6
        for mid, bpo in zip(df["match_id"], df["balls_per_over"])
    }


def load_deliveries(
    columns: list[str],
    season: Optional[str | Iterable[str]] = None,
    venue_id: Optional[str] = None,
    phase: Optional[str | Iterable[str]] = None,
    include_super_over: bool = False,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
    player_batting_id: Optional[str] = None,
    player_any_id: Optional[str] = None,
    batter_id: Optional[str] = None,
    bowler_id: Optional[str] = None,
    opponent_team_id: Optional[str] = None,
) -> pd.DataFrame:
    """Load `deliveries` using column pruning, Hive partition pruning, and PyArrow filters."""
    universal = is_universal_scope(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    table_path = UNIVERSAL_TABLES["deliveries"] if universal else PROCESSED_TABLES["deliveries"]

    req_cols = list(dict.fromkeys(columns))
    and_filters: list[tuple[str, str, object]] = []

    if not include_super_over:
        and_filters.append(("is_super_over", "==", False))

    if phase is not None:
        phases = _normalize_str_set(phase)
        if phases is not None:
            and_filters.append(("phase", "in", phases))

    if batter_id is not None:
        and_filters.append(("batter_id", "==", batter_id))
    if bowler_id is not None:
        and_filters.append(("bowler_id", "==", bowler_id))

    opp_mids: Optional[set[str]] = None
    if opponent_team_id is not None:
        mt_path = UNIVERSAL_TABLES["match_teams"] if universal else PROCESSED_TABLES["match_teams"]
        mt_df = pd.read_parquet(
            mt_path,
            columns=["match_id"],
            filters=[("team_id", "==", opponent_team_id)],
        )
        opp_mids = set(mt_df["match_id"].tolist())
        if not opp_mids:
            return pd.DataFrame(columns=req_cols)

    if universal:
        fg_vals = _normalize_str_set(format_group)
        g_vals = _normalize_str_set(gender)
        need_match_lookup = any(
            val is not None
            for val in (season, venue_id, canonical_format, competition, competition_tier, team_type)
        ) or (include_domestic is False) or (opp_mids is not None)

        if need_match_lookup:
            m_df = load_matches(
                columns=["match_id", "venue_id", "format_group", "gender"],
                season=season,
                scope="universal",
                canonical_format=canonical_format,
                format_group=format_group,
                gender=gender,
                competition=competition,
                competition_tier=competition_tier,
                team_type=team_type,
                include_domestic=include_domestic,
            )
            if venue_id is not None:
                m_df = m_df[m_df["venue_id"] == venue_id]
            if opp_mids is not None:
                m_df = m_df[m_df["match_id"].isin(opp_mids)]
            if m_df.empty:
                return pd.DataFrame(columns=req_cols)

            fg_vals = sorted(m_df["format_group"].dropna().unique().tolist())
            g_vals = sorted(m_df["gender"].dropna().unique().tolist())
            match_ids = m_df["match_id"].tolist()
            # Only push down `match_id in ...` when not trivially all matches of the partitions
            if len(match_ids) <= 5000:
                and_filters.append(("match_id", "in", match_ids))
                post_filter_mids: Optional[set[str]] = None
            else:
                post_filter_mids = set(match_ids)
        else:
            post_filter_mids = None

        if fg_vals is not None:
            and_filters.append(("format_group", "in", fg_vals))
        if g_vals is not None:
            and_filters.append(("gender", "in", g_vals))
    else:
        post_filter_mids = None
        if season is not None or venue_id is not None or opp_mids is not None:
            m_df = load_matches(columns=["match_id", "season", "venue_id"], season=season)
            if venue_id is not None:
                m_df = m_df[m_df["venue_id"] == venue_id]
            if opp_mids is not None:
                m_df = m_df[m_df["match_id"].isin(opp_mids)]
            match_ids = m_df["match_id"].tolist()
            if not match_ids:
                return pd.DataFrame(columns=req_cols)
            and_filters.append(("match_id", "in", match_ids))

    if player_any_id is not None:
        dnf_filters: list[list[tuple[str, str, object]]] = [
            and_filters + [("batter_id", "==", player_any_id)],
            and_filters + [("non_striker_id", "==", player_any_id)],
            and_filters + [("player_out_id", "==", player_any_id)],
            and_filters + [("bowler_id", "==", player_any_id)],
        ]
        effective_filters: object = dnf_filters
    elif player_batting_id is not None:
        dnf_filters = [
            and_filters + [("batter_id", "==", player_batting_id)],
            and_filters + [("non_striker_id", "==", player_batting_id)],
            and_filters + [("player_out_id", "==", player_batting_id)],
        ]
        effective_filters = dnf_filters
    else:
        effective_filters = and_filters if and_filters else None

    if post_filter_mids is not None and "match_id" not in req_cols:
        read_cols = req_cols + ["match_id"]
    else:
        read_cols = req_cols

    df = pd.read_parquet(table_path, columns=read_cols, filters=effective_filters)
    if post_filter_mids is not None and not df.empty:
        df = df[df["match_id"].isin(post_filter_mids)]
    if read_cols != req_cols:
        df = df[req_cols]
    return df


def load_players_lookup(universal: bool = False) -> pd.DataFrame:
    """Load minimal player lookup (`player_id`, `name`, `unique_name`, `is_ipl_player`)."""
    table_path = UNIVERSAL_TABLES["players"] if universal else PROCESSED_TABLES["players"]
    return pd.read_parquet(
        table_path,
        columns=["player_id", "name", "unique_name", "is_ipl_player"],
    )


def load_teams_lookup(universal: bool = False) -> pd.DataFrame:
    """Load canonical team lookup."""
    table_path = UNIVERSAL_TABLES["teams"] if universal else PROCESSED_TABLES["teams"]
    cols = (
        ["team_id", "canonical_team_name", "gender", "team_type", "is_active"]
        if universal
        else ["team_id", "canonical_team_name", "is_active"]
    )
    return pd.read_parquet(table_path, columns=cols)


def load_venues_lookup(universal: bool = False) -> pd.DataFrame:
    """Load canonical venue lookup."""
    table_path = UNIVERSAL_TABLES["venues"] if universal else PROCESSED_TABLES["venues"]
    return pd.read_parquet(
        table_path,
        columns=["venue_id", "canonical_venue_name", "unique_name", "is_ipl_venue"],
    )


def load_match_teams(universal: bool = False) -> pd.DataFrame:
    """Load match-team participation table."""
    table_path = UNIVERSAL_TABLES["match_teams"] if universal else PROCESSED_TABLES["match_teams"]
    return pd.read_parquet(
        table_path,
        columns=["match_id", "team_id", "raw_team_name", "team_order", "is_toss_winner", "is_match_winner"],
    )
