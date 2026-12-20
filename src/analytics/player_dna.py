"""Single-scan, memory-efficient player delivery aggregation engine for Cricket DNA."""

from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock
from typing import Any, Iterable, Optional

import pandas as pd

from src.analytics.batting import BATTING_COLUMNS, _aggregate_batting, _infer_format_group
from src.analytics.bowling import BOWLING_COLUMNS, _aggregate_bowling
from src.analytics.data_loader import (
    is_universal_scope,
    load_deliveries,
    load_innings,
    load_matches,
    load_players_lookup,
)
from src.config.paths import PROCESSED_TABLES, UNIVERSAL_TABLES

# Minimal column union needed across batting, bowling, progression, consistency, and format splits.
PLAYER_DNA_COLUMNS: list[str] = list(
    dict.fromkeys(
        BATTING_COLUMNS
        + BOWLING_COLUMNS
        + [
            "innings_number",
            "delivery_seq",
            "extras_byes",
            "extras_legbyes",
            "extras_penalty",
        ]
    )
)

_DNA_CACHE_MAX_SIZE = 64
_CTX_CACHE_MAX_SIZE = 12
_DNA_CACHE_LOCK = Lock()
_DNA_CACHE: OrderedDict[tuple[Any, ...], "PlayerDNABundle"] = OrderedDict()
_CTX_CACHE: OrderedDict[tuple[Any, ...], "PlayerDNAContext"] = OrderedDict()


@dataclass(frozen=True)
class FormatSliceStats:
    """Computed batting and bowling aggregates for one canonical format."""

    canonical_format: str
    batting: Optional[pd.Series]
    bowling: Optional[pd.Series]


@dataclass(frozen=True)
class PlayerDNAContext:
    """Single-scan enriched player batting and bowling delivery slices shared by D.1 and D.2."""

    player_id: str
    use_uni: bool
    prov_scope: str
    players_lookup: pd.DataFrame
    bat_df: pd.DataFrame
    bowl_df: pd.DataFrame
    present_formats: tuple[str, ...]
    present_format_groups: tuple[str, ...]
    present_genders: tuple[str, ...]
    scans_executed: int = 1
    cache_hit: bool = False


@dataclass(frozen=True)
class PlayerDNABundle:
    """All career, phase, and format aggregates produced from a single player delivery scan."""

    player_id: str
    scope: str
    career_batting: Optional[pd.Series]
    career_bowling: Optional[pd.Series]
    phase_batting: pd.DataFrame
    phase_bowling: pd.DataFrame
    format_breakdown: Optional[list[FormatSliceStats]]
    scans_executed: int = 1
    cache_hit: bool = False


def clear_player_dna_cache() -> None:
    """Clear the bounded in-memory Player DNA aggregate and context caches."""
    with _DNA_CACHE_LOCK:
        _DNA_CACHE.clear()
        _CTX_CACHE.clear()


def _normalize_cache_arg(val: Optional[str | Iterable[str]]) -> Optional[tuple[str, ...] | str]:
    if val is None or isinstance(val, str):
        return val
    return tuple(sorted(str(x) for x in val))


def _resolve_single_player_lookup(
    player_id: str,
    universal: bool,
    p_row: Optional[pd.Series],
) -> pd.DataFrame:
    if p_row is not None:
        return pd.DataFrame(
            [
                {
                    "player_id": str(p_row["player_id"]),
                    "name": str(p_row["name"]),
                    "unique_name": str(p_row["unique_name"]),
                }
            ]
        )
    all_p = load_players_lookup(universal=universal)
    matched = all_p[all_p["player_id"] == player_id]
    if not matched.empty:
        return matched[["player_id", "name", "unique_name"]].reset_index(drop=True)
    return pd.DataFrame(columns=["player_id", "name", "unique_name"])


def _candidate_formats_for_filters(
    team_type: Optional[str | Iterable[str]],
    competition_tier: Optional[str | Iterable[str]],
    include_domestic: Optional[bool],
) -> list[str]:
    if team_type == "international" or competition_tier == "international":
        formats = ["Test", "ODI", "T20I", "First-Class", "List-A"]
    elif competition_tier == "major_franchise":
        formats = ["T20", "Hundred"]
    else:
        formats = ["Test", "ODI", "T20I", "T20", "Hundred", "First-Class", "List-A"]

    if include_domestic is False and competition_tier != "international":
        formats = [fmt for fmt in formats if fmt not in ("First-Class", "List-A")]
    return formats


def load_player_dna_context(
    player_id: str,
    p_row: Optional[pd.Series] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
    season: Optional[str | Iterable[str]] = None,
    venue_id: Optional[str] = None,
    opponent_team_id: Optional[str] = None,
    include_super_over: bool = False,
    use_cache: bool = True,
) -> PlayerDNAContext:
    """Load filtered batting & bowling delivery slices for a single player in one Parquet scan."""
    use_uni = is_universal_scope(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    prov_scope = "universal" if use_uni else "ipl"
    tables = UNIVERSAL_TABLES if use_uni else PROCESSED_TABLES

    cache_key = (
        str(tables["deliveries"]),
        str(tables["matches"]),
        player_id,
        prov_scope,
        _normalize_cache_arg(canonical_format),
        _normalize_cache_arg(format_group),
        _normalize_cache_arg(gender),
        _normalize_cache_arg(competition),
        _normalize_cache_arg(competition_tier),
        _normalize_cache_arg(team_type),
        include_domestic,
        _normalize_cache_arg(season),
        venue_id,
        opponent_team_id,
        include_super_over,
    )

    if use_cache:
        with _DNA_CACHE_LOCK:
            cached_ctx = _CTX_CACHE.get(cache_key)
            if cached_ctx is not None:
                _CTX_CACHE.move_to_end(cache_key)
                return PlayerDNAContext(
                    player_id=cached_ctx.player_id,
                    use_uni=cached_ctx.use_uni,
                    prov_scope=cached_ctx.prov_scope,
                    players_lookup=cached_ctx.players_lookup,
                    bat_df=cached_ctx.bat_df,
                    bowl_df=cached_ctx.bowl_df,
                    present_formats=cached_ctx.present_formats,
                    present_format_groups=cached_ctx.present_format_groups,
                    present_genders=cached_ctx.present_genders,
                    scans_executed=0,
                    cache_hit=True,
                )

    players_lookup = _resolve_single_player_lookup(player_id, universal=use_uni, p_row=p_row)

    # Prune Hive gender partitions safely when universal player metadata proves single-gender participation.
    scan_gender = gender
    no_deliveries_possible = False
    if use_uni and scan_gender is None and p_row is not None:
        has_m = bool(p_row.get("has_male_matches", False))
        has_f = bool(p_row.get("has_female_matches", False))
        if has_m and not has_f:
            scan_gender = "male"
        elif has_f and not has_m:
            scan_gender = "female"
        elif not has_m and not has_f:
            no_deliveries_possible = True

    if no_deliveries_possible:
        ctx = PlayerDNAContext(
            player_id=player_id,
            use_uni=use_uni,
            prov_scope=prov_scope,
            players_lookup=players_lookup,
            bat_df=pd.DataFrame(),
            bowl_df=pd.DataFrame(),
            present_formats=(),
            present_format_groups=(),
            present_genders=(),
            scans_executed=0,
            cache_hit=False,
        )
        if use_cache:
            with _DNA_CACHE_LOCK:
                _CTX_CACHE[cache_key] = ctx
                _CTX_CACHE.move_to_end(cache_key)
                while len(_CTX_CACHE) > _CTX_CACHE_MAX_SIZE:
                    _CTX_CACHE.popitem(last=False)
        return ctx

    raw_df = load_deliveries(
        columns=PLAYER_DNA_COLUMNS,
        season=season,
        venue_id=venue_id,
        include_super_over=include_super_over,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=scan_gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        player_any_id=player_id,
        opponent_team_id=opponent_team_id,
    )

    if raw_df.empty:
        ctx = PlayerDNAContext(
            player_id=player_id,
            use_uni=use_uni,
            prov_scope=prov_scope,
            players_lookup=players_lookup,
            bat_df=pd.DataFrame(),
            bowl_df=pd.DataFrame(),
            present_formats=(),
            present_format_groups=(),
            present_genders=(),
            scans_executed=1,
            cache_hit=False,
        )
        if use_cache:
            with _DNA_CACHE_LOCK:
                _CTX_CACHE[cache_key] = ctx
                _CTX_CACHE.move_to_end(cache_key)
                while len(_CTX_CACHE) > _CTX_CACHE_MAX_SIZE:
                    _CTX_CACHE.popitem(last=False)
        return ctx

    match_cols = [
        "match_id",
        "balls_per_over",
        "match_date",
        "season",
        "venue_id",
        "overs_limit",
        "winner_team_id",
        "win_by_runs",
        "win_by_wickets",
        "outcome_result",
        "stage",
    ] + (["canonical_format", "format_group", "gender"] if use_uni else [])
    m_df = load_matches(
        columns=match_cols,
        season=season,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=scan_gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    player_mids = set(raw_df["match_id"].dropna().astype(str).unique())
    m_df = m_df[m_df["match_id"].isin(player_mids)].drop_duplicates(subset=["match_id"])
    if not use_uni:
        m_df = m_df.assign(canonical_format="T20", format_group="T20", gender="male")

    inn_df = load_innings(
        columns=["innings_id", "batting_team_id", "bowling_team_id", "target_runs", "target_overs"],
        match_ids=player_mids,
        include_super_over=include_super_over,
        universal=use_uni,
    ).drop_duplicates(subset=["innings_id"])

    enriched_df = raw_df.merge(m_df, on="match_id", how="left").merge(inn_df, on="innings_id", how="left")

    bat_mask = (
        (enriched_df["batter_id"] == player_id)
        | (enriched_df["non_striker_id"] == player_id)
        | (enriched_df["player_out_id"] == player_id)
    )
    bowl_mask = enriched_df["bowler_id"] == player_id

    bat_df = enriched_df.loc[bat_mask].copy()
    bowl_df = enriched_df.loc[bowl_mask].copy()

    if opponent_team_id is not None:
        bat_df = bat_df[bat_df["bowling_team_id"] == opponent_team_id]
        bowl_df = bowl_df[bowl_df["batting_team_id"] == opponent_team_id]

    active_df = pd.concat([bat_df[["canonical_format", "format_group", "gender"]], bowl_df[["canonical_format", "format_group", "gender"]]], ignore_index=True)
    present_formats = tuple(sorted(active_df["canonical_format"].dropna().astype(str).unique()))
    present_format_groups = tuple(sorted(active_df["format_group"].dropna().astype(str).unique()))
    present_genders = tuple(sorted(active_df["gender"].dropna().astype(str).unique()))

    ctx = PlayerDNAContext(
        player_id=player_id,
        use_uni=use_uni,
        prov_scope=prov_scope,
        players_lookup=players_lookup,
        bat_df=bat_df,
        bowl_df=bowl_df,
        present_formats=present_formats,
        present_format_groups=present_format_groups,
        present_genders=present_genders,
        scans_executed=1,
        cache_hit=False,
    )
    if use_cache:
        with _DNA_CACHE_LOCK:
            _CTX_CACHE[cache_key] = ctx
            _CTX_CACHE.move_to_end(cache_key)
            while len(_CTX_CACHE) > _CTX_CACHE_MAX_SIZE:
                _CTX_CACHE.popitem(last=False)
    return ctx


def _compute_bundle_uncached(
    player_id: str,
    p_row: Optional[pd.Series],
    use_uni: bool,
    prov_scope: str,
    scope: Optional[str],
    canonical_format: Optional[str | Iterable[str]],
    format_group: Optional[str | Iterable[str]],
    gender: Optional[str | Iterable[str]],
    competition: Optional[str | Iterable[str]],
    competition_tier: Optional[str | Iterable[str]],
    team_type: Optional[str | Iterable[str]],
    include_domestic: Optional[bool],
    season: Optional[str | Iterable[str]],
    venue_id: Optional[str],
    opponent_team_id: Optional[str],
    include_super_over: bool,
    use_cache: bool = True,
) -> PlayerDNABundle:
    include_format_breakdown = (
        use_uni and canonical_format is None and format_group is None
    )

    ctx = load_player_dna_context(
        player_id=player_id,
        p_row=p_row,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=venue_id,
        opponent_team_id=opponent_team_id,
        include_super_over=include_super_over,
        use_cache=use_cache,
    )

    bat_df = ctx.bat_df
    bowl_df = ctx.bowl_df
    if bat_df.empty and bowl_df.empty:
        return PlayerDNABundle(
            player_id=player_id,
            scope=prov_scope,
            career_batting=None,
            career_bowling=None,
            phase_batting=pd.DataFrame(),
            phase_bowling=pd.DataFrame(),
            format_breakdown=[] if include_format_breakdown else None,
            scans_executed=ctx.scans_executed,
            cache_hit=ctx.cache_hit,
        )

    players_lookup = ctx.players_lookup
    thresh_group = _infer_format_group(format_group, canonical_format)
    default_bpo = 5 if canonical_format == "Hundred" else 6

    bat_agg = (
        _aggregate_batting(
            bat_df,
            group_by_phase=False,
            universal=use_uni,
            threshold_group=thresh_group,
            players_df=players_lookup,
        )
        if not bat_df.empty
        else pd.DataFrame()
    )
    bat_ph_agg = (
        _aggregate_batting(
            bat_df,
            group_by_phase=True,
            universal=use_uni,
            threshold_group=thresh_group,
            players_df=players_lookup,
        )
        if not bat_df.empty
        else pd.DataFrame()
    )
    bowl_agg = (
        _aggregate_bowling(
            bowl_df,
            group_by_phase=False,
            universal=use_uni,
            threshold_group=thresh_group,
            balls_per_over=default_bpo,
            players_df=players_lookup,
        )
        if not bowl_df.empty
        else pd.DataFrame()
    )
    bowl_ph_agg = (
        _aggregate_bowling(
            bowl_df,
            group_by_phase=True,
            universal=use_uni,
            threshold_group=thresh_group,
            balls_per_over=default_bpo,
            players_df=players_lookup,
        )
        if not bowl_df.empty
        else pd.DataFrame()
    )

    career_bat = bat_agg[bat_agg["player_id"] == player_id].iloc[0] if not bat_agg.empty and not bat_agg[bat_agg["player_id"] == player_id].empty else None
    career_bowl = bowl_agg[bowl_agg["player_id"] == player_id].iloc[0] if not bowl_agg.empty and not bowl_agg[bowl_agg["player_id"] == player_id].empty else None

    if not bat_ph_agg.empty:
        bat_ph_agg = bat_ph_agg[bat_ph_agg["player_id"] == player_id].reset_index(drop=True)
    if not bowl_ph_agg.empty:
        bowl_ph_agg = bowl_ph_agg[bowl_ph_agg["player_id"] == player_id].reset_index(drop=True)

    fmt_breakdown: Optional[list[FormatSliceStats]] = None
    if include_format_breakdown:
        fmt_breakdown = []
        cand_formats = _candidate_formats_for_filters(
            team_type=team_type,
            competition_tier=competition_tier,
            include_domestic=include_domestic,
        )
        present_bat_formats = set(bat_df["canonical_format"].dropna().unique()) if not bat_df.empty else set()
        present_bowl_formats = set(bowl_df["canonical_format"].dropna().unique()) if not bowl_df.empty else set()
        present_formats = present_bat_formats | present_bowl_formats

        for fmt in cand_formats:
            if fmt not in present_formats:
                continue
            fmt_thresh = _infer_format_group(None, fmt)
            fmt_bpo = 5 if fmt == "Hundred" else 6

            f_bat_row: Optional[pd.Series] = None
            if fmt in present_bat_formats:
                f_bat_df = bat_df[bat_df["canonical_format"] == fmt]
                f_bat_agg = _aggregate_batting(
                    f_bat_df,
                    group_by_phase=False,
                    universal=True,
                    threshold_group=fmt_thresh,
                    players_df=players_lookup,
                )
                f_bat_agg = f_bat_agg[f_bat_agg["player_id"] == player_id]
                if not f_bat_agg.empty:
                    f_bat_row = f_bat_agg.iloc[0]

            f_bowl_row: Optional[pd.Series] = None
            if fmt in present_bowl_formats:
                f_bowl_df = bowl_df[bowl_df["canonical_format"] == fmt]
                f_bowl_agg = _aggregate_bowling(
                    f_bowl_df,
                    group_by_phase=False,
                    universal=True,
                    threshold_group=fmt_thresh,
                    balls_per_over=fmt_bpo,
                    players_df=players_lookup,
                )
                f_bowl_agg = f_bowl_agg[f_bowl_agg["player_id"] == player_id]
                if not f_bowl_agg.empty:
                    f_bowl_row = f_bowl_agg.iloc[0]

            if f_bat_row is not None or f_bowl_row is not None:
                fmt_breakdown.append(
                    FormatSliceStats(
                        canonical_format=fmt,
                        batting=f_bat_row,
                        bowling=f_bowl_row,
                    )
                )

    return PlayerDNABundle(
        player_id=player_id,
        scope=prov_scope,
        career_batting=career_bat,
        career_bowling=career_bowl,
        phase_batting=bat_ph_agg,
        phase_bowling=bowl_ph_agg,
        format_breakdown=fmt_breakdown,
        scans_executed=ctx.scans_executed,
        cache_hit=False,
    )


def build_player_dna_bundle(
    player_id: str,
    p_row: Optional[pd.Series] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
    season: Optional[str | Iterable[str]] = None,
    venue_id: Optional[str] = None,
    opponent_team_id: Optional[str] = None,
    include_super_over: bool = False,
    use_cache: bool = True,
) -> PlayerDNABundle:
    """Compute complete Cricket DNA profile aggregates using a single player delivery scan."""
    use_uni = is_universal_scope(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    prov_scope = "universal" if use_uni else "ipl"
    tables = UNIVERSAL_TABLES if use_uni else PROCESSED_TABLES

    cache_key = (
        str(tables["deliveries"]),
        str(tables["matches"]),
        player_id,
        prov_scope,
        _normalize_cache_arg(canonical_format),
        _normalize_cache_arg(format_group),
        _normalize_cache_arg(gender),
        _normalize_cache_arg(competition),
        _normalize_cache_arg(competition_tier),
        _normalize_cache_arg(team_type),
        include_domestic,
        _normalize_cache_arg(season),
        venue_id,
        opponent_team_id,
        include_super_over,
    )

    if use_cache:
        with _DNA_CACHE_LOCK:
            cached = _DNA_CACHE.get(cache_key)
            if cached is not None:
                _DNA_CACHE.move_to_end(cache_key)
                return PlayerDNABundle(
                    player_id=cached.player_id,
                    scope=cached.scope,
                    career_batting=cached.career_batting,
                    career_bowling=cached.career_bowling,
                    phase_batting=cached.phase_batting,
                    phase_bowling=cached.phase_bowling,
                    format_breakdown=cached.format_breakdown,
                    scans_executed=0,
                    cache_hit=True,
                )

    bundle = _compute_bundle_uncached(
        player_id=player_id,
        p_row=p_row,
        use_uni=use_uni,
        prov_scope=prov_scope,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=venue_id,
        opponent_team_id=opponent_team_id,
        include_super_over=include_super_over,
        use_cache=use_cache,
    )

    if use_cache:
        with _DNA_CACHE_LOCK:
            _DNA_CACHE[cache_key] = bundle
            _DNA_CACHE.move_to_end(cache_key)
            while len(_DNA_CACHE) > _DNA_CACHE_MAX_SIZE:
                _DNA_CACHE.popitem(last=False)

    return bundle
