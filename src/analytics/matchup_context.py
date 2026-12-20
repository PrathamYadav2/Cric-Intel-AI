"""Single-scan bounded-cache context loaders for Tactical Matchup Finder."""

from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock
from typing import Any, Iterable, Optional

import pandas as pd
import pyarrow.dataset as ds

from src.analytics.data_loader import (
    _normalize_str_set,
    is_universal_scope,
    load_deliveries,
    load_innings,
    load_matches,
    load_players_lookup,
    load_teams_lookup,
    load_venues_lookup,
)
from src.analytics.metrics_config import format_overs_count
from src.api.filters import FORMAT_TO_GROUP, resolve_scope_and_validate
from src.api.schemas import AppHTTPException
from src.config.paths import PROCESSED_TABLES, UNIVERSAL_TABLES

_DUEL_CTX_CACHE_MAX = 32
_BATCH_CTX_CACHE_MAX = 12
_MATCHUP_CACHE_LOCK = Lock()

MAX_MATRIX_PLAYERS = 11

MATCHUP_FINDER_DELIVERY_COLUMNS: list[str] = [
    "match_id",
    "innings_id",
    "innings_number",
    "delivery_seq",
    "phase",
    "batter_id",
    "bowler_id",
    "player_out_id",
    "runs_batter",
    "runs_total",
    "extras_wides",
    "extras_noballs",
    "is_legal_delivery",
    "is_wicket",
    "wicket_kind",
]


@dataclass(frozen=True)
class MatchupContext:
    """Single-scan enriched matchup match, innings, and delivery bundle."""

    cache_kind: str
    use_uni: bool
    prov_scope: str
    matches_df: pd.DataFrame
    innings_df: pd.DataFrame
    deliv_df: pd.DataFrame
    players_lookup: pd.DataFrame
    teams_lookup: pd.DataFrame
    venues_lookup: pd.DataFrame
    present_formats: tuple[str, ...]
    present_format_groups: tuple[str, ...]
    present_genders: tuple[str, ...]
    scans_executed: int = 1
    cache_hit: bool = False


_DUEL_CTX_CACHE: OrderedDict[tuple[Any, ...], MatchupContext] = OrderedDict()
_BATCH_CTX_CACHE: OrderedDict[tuple[Any, ...], MatchupContext] = OrderedDict()


def clear_matchup_caches() -> None:
    """Clear bounded matchup context caches."""
    with _MATCHUP_CACHE_LOCK:
        _DUEL_CTX_CACHE.clear()
        _BATCH_CTX_CACHE.clear()


def _norm_arg(val: Optional[str | Iterable[str]]) -> Optional[tuple[str, ...] | str]:
    if val is None or isinstance(val, str):
        return val
    return tuple(sorted(str(x) for x in val))


def verify_player_exists(player_id: str, universal: bool) -> str:
    """Verify canonical player existence in target players table and return display name."""
    table_path = UNIVERSAL_TABLES["players"] if universal else PROCESSED_TABLES["players"]
    df = pd.read_parquet(
        table_path,
        columns=["player_id", "name"],
        filters=[("player_id", "==", player_id)],
    )
    if df.empty:
        raise AppHTTPException(
            status_code=404,
            code="PLAYER_NOT_FOUND",
            message=f"Player '{player_id}' was not found in the {'universal' if universal else 'IPL'} registry.",
        )
    return str(df.iloc[0]["name"])


def verify_team_exists(team_id: str, universal: bool) -> str:
    """Verify canonical team existence and return display name."""
    table_path = UNIVERSAL_TABLES["teams"] if universal else PROCESSED_TABLES["teams"]
    df = pd.read_parquet(
        table_path,
        columns=["team_id", "canonical_team_name"],
        filters=[("team_id", "==", team_id)],
    )
    if df.empty:
        raise AppHTTPException(
            status_code=404,
            code="TEAM_NOT_FOUND",
            message=f"Team '{team_id}' was not found in the {'universal' if universal else 'IPL'} registry.",
        )
    return str(df.iloc[0]["canonical_team_name"])


def check_matchup_cohort_isolation(
    ctx: MatchupContext,
    canonical_format: Optional[str | Iterable[str]],
    format_group: Optional[str | Iterable[str]],
    gender: Optional[str | Iterable[str]],
) -> tuple[Optional[str], str, Optional[str]]:
    """Enforce format_group & gender isolation so incompatible cricket cohorts never mix."""
    if gender is None and len(ctx.present_genders) > 1:
        raise AppHTTPException(
            status_code=400,
            code="MIXED_GENDERS",
            message=(
                f"Selected matchup spans both men's and women's cricket ({list(ctx.present_genders)}). "
                "Specify `gender=male` or `gender=female` to inspect an isolated cohort."
            ),
            details={"present_genders": list(ctx.present_genders)},
        )

    eff_gender: Optional[str] = (
        gender
        if isinstance(gender, str)
        else (ctx.present_genders[0] if len(ctx.present_genders) == 1 else None)
    )

    if format_group is None and canonical_format is None:
        if len(ctx.present_format_groups) > 1 or (
            "Hundred" in ctx.present_formats and len(ctx.present_formats) > 1
        ):
            raise AppHTTPException(
                status_code=400,
                code="MIXED_INCOMPATIBLE_FORMATS",
                message=(
                    f"Selected matchup spans multiple incompatible formats ({list(ctx.present_formats)}). "
                    "Specify `canonical_format` or `format_group` so metrics and thresholds match cleanly."
                ),
                details={"present_formats": list(ctx.present_formats)},
            )

    if isinstance(canonical_format, str):
        eff_canon: Optional[str] = canonical_format
    elif len(ctx.present_formats) == 1:
        eff_canon = ctx.present_formats[0]
    else:
        eff_canon = None

    if isinstance(format_group, str):
        eff_group = format_group
    elif eff_canon and eff_canon in FORMAT_TO_GROUP:
        eff_group = FORMAT_TO_GROUP[eff_canon]
    elif len(ctx.present_format_groups) == 1:
        eff_group = ctx.present_format_groups[0]
    else:
        eff_group = "T20"

    return eff_canon, eff_group, eff_gender


def _enrich_matchup_deliveries(
    raw_deliv: pd.DataFrame,
    m_df: pd.DataFrame,
    inn_df: pd.DataFrame,
) -> pd.DataFrame:
    """Attach match/innings metadata and compact integer dtypes once after loading."""
    if raw_deliv.empty:
        return raw_deliv

    work = raw_deliv.copy()
    for cat_col in ("phase", "wicket_kind"):
        if cat_col in work.columns:
            work[cat_col] = work[cat_col].astype("category")
    for small_col in ("innings_number", "runs_batter", "runs_total", "extras_wides", "extras_noballs"):
        work[small_col] = pd.to_numeric(work[small_col], errors="coerce").fillna(0).astype("int16")
    work["delivery_seq"] = pd.to_numeric(work["delivery_seq"], errors="coerce").fillna(0).astype("int32")

    bpo_map = dict(
        zip(
            m_df["match_id"],
            pd.to_numeric(m_df["balls_per_over"], errors="coerce").fillna(6).astype("int8"),
        )
    )
    date_map = dict(zip(m_df["match_id"], m_df["match_date"]))
    fmt_map = dict(zip(m_df["match_id"], m_df["canonical_format"]))
    venue_map = dict(zip(m_df["match_id"], m_df["venue_id"]))
    comp_map = dict(zip(m_df["match_id"], m_df["competition"]))
    season_map = dict(zip(m_df["match_id"], m_df["season"]))

    work["balls_per_over"] = work["match_id"].map(bpo_map).fillna(6).astype("int8")
    work["match_date"] = work["match_id"].map(date_map)
    work["canonical_format"] = work["match_id"].map(fmt_map)
    work["venue_id"] = work["match_id"].map(venue_map)
    work["competition"] = work["match_id"].map(comp_map)
    work["season"] = work["match_id"].map(season_map)

    if not inn_df.empty:
        inn_unique = inn_df.drop_duplicates(subset=["innings_id"])
        bat_team_map = dict(zip(inn_unique["innings_id"], inn_unique["batting_team_id"]))
        bowl_team_map = dict(zip(inn_unique["innings_id"], inn_unique["bowling_team_id"]))
        work["batting_team_id"] = work["innings_id"].map(bat_team_map)
        work["bowling_team_id"] = work["innings_id"].map(bowl_team_map)

    return work


def _load_filtered_match_and_innings_metadata(
    *,
    matched_mids: set[str],
    use_uni: bool,
    scope: Optional[str],
    season: Optional[str | Iterable[str]],
    venue_id: Optional[str],
    canonical_format: Optional[str | Iterable[str]],
    format_group: Optional[str | Iterable[str]],
    gender: Optional[str | Iterable[str]],
    competition: Optional[str | Iterable[str]],
    competition_tier: Optional[str | Iterable[str]],
    team_type: Optional[str | Iterable[str]],
    include_domestic: Optional[bool],
    include_super_over: bool,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load match & innings metadata strictly for matched match IDs."""
    if not matched_mids:
        return pd.DataFrame(), pd.DataFrame()

    match_cols = [
        "match_id",
        "season",
        "competition",
        "match_date",
        "venue_id",
        "balls_per_over",
        "winner_team_id",
        "outcome_result",
        "innings_count",
    ] + (["canonical_format", "format_group", "gender"] if use_uni else [])

    m_df = load_matches(
        columns=match_cols,
        season=season,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    m_df = m_df[m_df["match_id"].isin(matched_mids)].copy()
    if venue_id is not None and not m_df.empty:
        m_df = m_df[m_df["venue_id"] == venue_id].copy()
    if not use_uni and not m_df.empty:
        m_df = m_df.assign(
            canonical_format="T20",
            format_group="T20",
            gender="male",
        )
    if m_df.empty:
        return m_df, pd.DataFrame()

    kept_mids = set(m_df["match_id"].astype(str))
    inn_df = load_innings(
        columns=[
            "innings_id",
            "match_id",
            "innings_number",
            "batting_team_id",
            "bowling_team_id",
            "target_runs",
            "total_runs",
            "is_super_over",
        ],
        match_ids=kept_mids,
        include_super_over=include_super_over,
        universal=use_uni,
    ).drop_duplicates(subset=["innings_id"])

    return m_df, inn_df


def load_matchup_duel_context(
    batter_id: str,
    bowler_id: str,
    *,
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
    opponent_team_id: Optional[str] = None,
    use_cache: bool = True,
) -> MatchupContext:
    """Load all matched deliveries, matches, and innings for one Batter vs Bowler pair in ONE scan."""
    use_uni, prov_scope = resolve_scope_and_validate(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        phase=phase,
    )

    cache_key = (
        batter_id,
        bowler_id,
        prov_scope,
        _norm_arg(canonical_format),
        _norm_arg(format_group),
        _norm_arg(gender),
        _norm_arg(competition),
        _norm_arg(competition_tier),
        _norm_arg(team_type),
        include_domestic,
        _norm_arg(season),
        venue_id,
        _norm_arg(phase),
        include_super_over,
        opponent_team_id,
    )
    if use_cache:
        with _MATCHUP_CACHE_LOCK:
            hit = _DUEL_CTX_CACHE.get(cache_key)
            if hit is not None:
                _DUEL_CTX_CACHE.move_to_end(cache_key)
                return MatchupContext(
                    cache_kind=hit.cache_kind,
                    use_uni=hit.use_uni,
                    prov_scope=hit.prov_scope,
                    matches_df=hit.matches_df,
                    innings_df=hit.innings_df,
                    deliv_df=hit.deliv_df,
                    players_lookup=hit.players_lookup,
                    teams_lookup=hit.teams_lookup,
                    venues_lookup=hit.venues_lookup,
                    present_formats=hit.present_formats,
                    present_format_groups=hit.present_format_groups,
                    present_genders=hit.present_genders,
                    scans_executed=0,
                    cache_hit=True,
                )

    verify_player_exists(batter_id, universal=use_uni)
    verify_player_exists(bowler_id, universal=use_uni)

    players_lookup = load_players_lookup(universal=use_uni)
    teams_lookup = load_teams_lookup(universal=use_uni)
    venues_lookup = load_venues_lookup(universal=use_uni)

    raw_deliv = load_deliveries(
        columns=MATCHUP_FINDER_DELIVERY_COLUMNS,
        season=season,
        venue_id=venue_id,
        phase=phase,
        include_super_over=include_super_over,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        batter_id=batter_id,
        bowler_id=bowler_id,
        opponent_team_id=opponent_team_id,
    )

    if raw_deliv.empty:
        ctx = MatchupContext(
            cache_kind="duel",
            use_uni=use_uni,
            prov_scope=prov_scope,
            matches_df=pd.DataFrame(),
            innings_df=pd.DataFrame(),
            deliv_df=raw_deliv,
            players_lookup=players_lookup,
            teams_lookup=teams_lookup,
            venues_lookup=venues_lookup,
            present_formats=(),
            present_format_groups=(),
            present_genders=(),
            scans_executed=1,
            cache_hit=False,
        )
    else:
        mids = set(raw_deliv["match_id"].astype(str).unique())
        m_df, inn_df = _load_filtered_match_and_innings_metadata(
            matched_mids=mids,
            use_uni=use_uni,
            scope=scope,
            season=season,
            venue_id=venue_id,
            canonical_format=canonical_format,
            format_group=format_group,
            gender=gender,
            competition=competition,
            competition_tier=competition_tier,
            team_type=team_type,
            include_domestic=include_domestic,
            include_super_over=include_super_over,
        )
        kept_mids = set(m_df["match_id"].astype(str)) if not m_df.empty else set()
        raw_deliv = raw_deliv[raw_deliv["match_id"].isin(kept_mids)]
        enriched = _enrich_matchup_deliveries(raw_deliv, m_df, inn_df)
        present_formats = tuple(sorted(m_df["canonical_format"].dropna().astype(str).unique())) if not m_df.empty else ()
        present_groups = tuple(sorted(m_df["format_group"].dropna().astype(str).unique())) if not m_df.empty else ()
        present_genders = tuple(sorted(m_df["gender"].dropna().astype(str).unique())) if not m_df.empty else ()
        ctx = MatchupContext(
            cache_kind="duel",
            use_uni=use_uni,
            prov_scope=prov_scope,
            matches_df=m_df,
            innings_df=inn_df,
            deliv_df=enriched,
            players_lookup=players_lookup,
            teams_lookup=teams_lookup,
            venues_lookup=venues_lookup,
            present_formats=present_formats,
            present_format_groups=present_groups,
            present_genders=present_genders,
            scans_executed=1,
            cache_hit=False,
        )

    if use_cache:
        with _MATCHUP_CACHE_LOCK:
            _DUEL_CTX_CACHE[cache_key] = ctx
            _DUEL_CTX_CACHE.move_to_end(cache_key)
            while len(_DUEL_CTX_CACHE) > _DUEL_CTX_CACHE_MAX:
                _DUEL_CTX_CACHE.popitem(last=False)
    return ctx


def load_matchup_batch_context(
    *,
    batter_ids: Optional[list[str]] = None,
    bowler_ids: Optional[list[str]] = None,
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
    use_cache: bool = True,
) -> MatchupContext:
    """Single-scan batch delivery loader for Bowler-vs-Lineup, Batter-vs-Attack, and <= 11x11 Matrix."""
    use_uni, prov_scope = resolve_scope_and_validate(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        phase=phase,
    )

    clean_batters = tuple(dict.fromkeys(str(x).strip() for x in (batter_ids or []) if str(x).strip()))
    clean_bowlers = tuple(dict.fromkeys(str(x).strip() for x in (bowler_ids or []) if str(x).strip()))

    if not clean_batters and not clean_bowlers:
        raise AppHTTPException(
            status_code=400,
            code="MATCHUP_PLAYERS_REQUIRED",
            message="Provide at least one batter or bowler list.",
        )
    if len(clean_batters) > MAX_MATRIX_PLAYERS or len(clean_bowlers) > MAX_MATRIX_PLAYERS:
        raise AppHTTPException(
            status_code=400,
            code="MATRIX_LIMIT_EXCEEDED",
            message=(
                f"Batch matchup queries are bounded to at most {MAX_MATRIX_PLAYERS} batters and "
                f"{MAX_MATRIX_PLAYERS} bowlers (11x11 max) for responsive CPU/RAM performance."
            ),
            details={"batters_count": len(clean_batters), "bowlers_count": len(clean_bowlers)},
        )

    cache_key = (
        clean_batters,
        clean_bowlers,
        prov_scope,
        _norm_arg(canonical_format),
        _norm_arg(format_group),
        _norm_arg(gender),
        _norm_arg(competition),
        _norm_arg(competition_tier),
        _norm_arg(team_type),
        include_domestic,
        _norm_arg(season),
        venue_id,
        _norm_arg(phase),
        include_super_over,
    )
    if use_cache:
        with _MATCHUP_CACHE_LOCK:
            hit = _BATCH_CTX_CACHE.get(cache_key)
            if hit is not None:
                _BATCH_CTX_CACHE.move_to_end(cache_key)
                return MatchupContext(
                    cache_kind=hit.cache_kind,
                    use_uni=hit.use_uni,
                    prov_scope=hit.prov_scope,
                    matches_df=hit.matches_df,
                    innings_df=hit.innings_df,
                    deliv_df=hit.deliv_df,
                    players_lookup=hit.players_lookup,
                    teams_lookup=hit.teams_lookup,
                    venues_lookup=hit.venues_lookup,
                    present_formats=hit.present_formats,
                    present_format_groups=hit.present_format_groups,
                    present_genders=hit.present_genders,
                    scans_executed=0,
                    cache_hit=True,
                )

    players_lookup = load_players_lookup(universal=use_uni)
    teams_lookup = load_teams_lookup(universal=use_uni)
    venues_lookup = load_venues_lookup(universal=use_uni)

    match_cols = [
        "match_id",
        "season",
        "competition",
        "match_date",
        "venue_id",
        "balls_per_over",
        "winner_team_id",
        "outcome_result",
        "innings_count",
    ] + (["canonical_format", "format_group", "gender"] if use_uni else [])

    m_df = load_matches(
        columns=match_cols,
        season=season,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    if venue_id is not None and not m_df.empty:
        m_df = m_df[m_df["venue_id"] == venue_id].copy()
    if not use_uni and not m_df.empty:
        m_df = m_df.assign(canonical_format="T20", format_group="T20", gender="male")

    if m_df.empty:
        empty = MatchupContext(
            cache_kind="batch",
            use_uni=use_uni,
            prov_scope=prov_scope,
            matches_df=m_df,
            innings_df=pd.DataFrame(),
            deliv_df=pd.DataFrame(),
            players_lookup=players_lookup,
            teams_lookup=teams_lookup,
            venues_lookup=venues_lookup,
            present_formats=(),
            present_format_groups=(),
            present_genders=(),
            scans_executed=0,
            cache_hit=False,
        )
        return empty

    table_path = UNIVERSAL_TABLES["deliveries"] if use_uni else PROCESSED_TABLES["deliveries"]
    dataset = ds.dataset(table_path, format="parquet", partitioning="hive" if use_uni else None)

    expr: Optional[ds.Expression] = None

    def _and(cond: ds.Expression) -> None:
        nonlocal expr
        expr = cond if expr is None else (expr & cond)

    if not include_super_over:
        _and(ds.field("is_super_over") == False)  # noqa: E712
    if use_uni:
        fg_vals = sorted(m_df["format_group"].dropna().astype(str).unique().tolist())
        g_vals = sorted(m_df["gender"].dropna().astype(str).unique().tolist())
        if fg_vals:
            _and(ds.field("format_group").isin(fg_vals))
        if g_vals:
            _and(ds.field("gender").isin(g_vals))
    if phase is not None:
        p_vals = _normalize_str_set(phase)
        if p_vals:
            _and(ds.field("phase").isin(p_vals))
    if clean_batters:
        if len(clean_batters) == 1:
            _and(ds.field("batter_id") == clean_batters[0])
        else:
            _and(ds.field("batter_id").isin(list(clean_batters)))
    if clean_bowlers:
        if len(clean_bowlers) == 1:
            _and(ds.field("bowler_id") == clean_bowlers[0])
        else:
            _and(ds.field("bowler_id").isin(list(clean_bowlers)))

    valid_mids = set(m_df["match_id"].astype(str))
    if len(valid_mids) <= 3500:
        _and(ds.field("match_id").isin(sorted(valid_mids)))

    raw_deliv = dataset.to_table(columns=MATCHUP_FINDER_DELIVERY_COLUMNS, filter=expr).to_pandas()
    if not raw_deliv.empty and len(valid_mids) > 3500:
        raw_deliv = raw_deliv[raw_deliv["match_id"].isin(valid_mids)]

    if raw_deliv.empty:
        m_used = pd.DataFrame(columns=m_df.columns)
        inn_df = pd.DataFrame()
        enriched = raw_deliv
        present_formats: tuple[str, ...] = ()
        present_groups: tuple[str, ...] = ()
        present_genders: tuple[str, ...] = ()
    else:
        kept_mids = set(raw_deliv["match_id"].astype(str).unique())
        m_used = m_df[m_df["match_id"].isin(kept_mids)].copy()
        inn_df = load_innings(
            columns=[
                "innings_id",
                "match_id",
                "innings_number",
                "batting_team_id",
                "bowling_team_id",
                "target_runs",
                "total_runs",
                "is_super_over",
            ],
            match_ids=kept_mids,
            include_super_over=include_super_over,
            universal=use_uni,
        ).drop_duplicates(subset=["innings_id"])
        enriched = _enrich_matchup_deliveries(raw_deliv, m_used, inn_df)
        present_formats = tuple(sorted(m_used["canonical_format"].dropna().astype(str).unique()))
        present_groups = tuple(sorted(m_used["format_group"].dropna().astype(str).unique()))
        present_genders = tuple(sorted(m_used["gender"].dropna().astype(str).unique()))

    ctx = MatchupContext(
        cache_kind="batch",
        use_uni=use_uni,
        prov_scope=prov_scope,
        matches_df=m_used,
        innings_df=inn_df,
        deliv_df=enriched,
        players_lookup=players_lookup,
        teams_lookup=teams_lookup,
        venues_lookup=venues_lookup,
        present_formats=present_formats,
        present_format_groups=present_groups,
        present_genders=present_genders,
        scans_executed=1,
        cache_hit=False,
    )
    if use_cache:
        with _MATCHUP_CACHE_LOCK:
            _BATCH_CTX_CACHE[cache_key] = ctx
            _BATCH_CTX_CACHE.move_to_end(cache_key)
            while len(_BATCH_CTX_CACHE) > _BATCH_CTX_CACHE_MAX:
                _BATCH_CTX_CACHE.popitem(last=False)
    return ctx


def resolve_team_active_players(
    team_id: str,
    *,
    role: str,
    limit: int = MAX_MATRIX_PLAYERS,
    season: Optional[str | Iterable[str]] = None,
    venue_id: Optional[str] = None,
    include_super_over: bool = False,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
) -> list[str]:
    """Select top active canonical batters or bowlers for a team in the filtered cohort."""
    from src.analytics.exploitation_context import load_team_exploitation_context

    cap = min(max(1, limit), MAX_MATRIX_PLAYERS)
    t_ctx = load_team_exploitation_context(
        team_id=team_id,
        season=season,
        venue_id=venue_id,
        include_super_over=include_super_over,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    if role == "batters":
        if t_ctx.bat_df.empty:
            return []
        ranked = (
            t_ctx.bat_df.groupby("batter_id", sort=False)["extras_wides"]
            .agg(balls=lambda s: int((s == 0).sum()))
            .sort_values("balls", ascending=False)
        )
        return [str(pid) for pid in ranked.head(cap).index.tolist()]
    if t_ctx.bowl_df.empty:
        return []
    ranked = (
        t_ctx.bowl_df.groupby("bowler_id", sort=False)["is_legal_delivery"]
        .agg(balls=lambda s: int(s.astype(bool).sum()))
        .sort_values("balls", ascending=False)
    )
    return [str(pid) for pid in ranked.head(cap).index.tolist()]


def overs_string_for_context(legal_balls: int, decimal_overs: float, balls_per_over: Optional[int]) -> str:
    """Format overs accurately supporting 5-ball Hundred, 6-ball cricket, and mixed decimal fallback."""
    if balls_per_over is not None and balls_per_over > 0:
        return format_overs_count(int(legal_balls), balls_per_over=int(balls_per_over))
    whole = int(decimal_overs // 1)
    rem = int(round((decimal_overs - whole) * 6.0))
    if rem >= 6:
        whole += 1
        rem = 0
    return f"{whole}.{rem}"
