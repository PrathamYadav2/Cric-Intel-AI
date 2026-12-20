"""Format-aware match scorecard builder reading filtered deliveries and innings from Parquet."""

from collections import defaultdict
import json
from typing import Any, Optional

import pandas as pd
from pydantic import BaseModel

from src.analytics.metrics_config import (
    BOWLER_CREDITED_WICKET_KINDS,
    NON_DISMISSAL_WICKET_KINDS,
    format_overs_count,
)
from src.api.schemas import AppHTTPException
from src.config.paths import PROCESSED_TABLES, UNIVERSAL_TABLES

SCORECARD_DELIVERY_COLUMNS: list[str] = [
    "innings_number",
    "over_number",
    "delivery_seq",
    "actual_delivery",
    "batter_id",
    "raw_batter_name",
    "bowler_id",
    "raw_bowler_name",
    "non_striker_id",
    "raw_non_striker_name",
    "runs_batter",
    "runs_extras",
    "runs_total",
    "extras_wides",
    "extras_noballs",
    "extras_byes",
    "extras_legbyes",
    "extras_penalty",
    "is_legal_delivery",
    "is_wicket",
    "wicket_kind",
    "player_out_id",
    "raw_player_out_name",
    "fielder_names",
]

UNIVERSAL_EXTRA_DELIVERY_COLUMNS: list[str] = [
    "wicket_count",
    "additional_wickets_json",
]


class BattingScorecardRow(BaseModel):
    """Single batter row in an innings batting card."""

    batting_position: int
    player_id: str
    name: str
    runs: int
    balls_faced: int
    fours: int
    sixes: int
    strike_rate: Optional[float] = None
    dismissal_status: str  # "not out", "out", or "retired hurt"
    dismissal_text: str


class ExtrasSummary(BaseModel):
    """Extras breakdown for an innings."""

    total: int
    wides: int
    noballs: int
    byes: int
    legbyes: int
    penalty: int


class FallOfWicketEntry(BaseModel):
    """Fall-of-wicket event ordered by exact delivery sequence."""

    wicket_number: int
    score_at_fall: int
    over_ball: str
    delivery_seq: int
    player_out_id: str
    player_out_name: str
    wicket_kind: str


class BowlingScorecardRow(BaseModel):
    """Single bowler row in an innings bowling card."""

    player_id: str
    name: str
    overs: str
    legal_balls: int
    maidens: int
    runs_conceded: int
    wickets: int
    economy: Optional[float] = None
    wides: int
    noballs: int


class InningsScorecard(BaseModel):
    """Complete scorecard for one innings across Test, ODI, T20, Hundred, and Super Overs."""

    innings_number: int
    batting_team_id: str
    batting_team_name: str
    raw_batting_team_name: str
    bowling_team_id: str
    bowling_team_name: str
    raw_bowling_team_name: str
    is_super_over: bool
    is_declared: bool = False
    is_forfeited: bool = False
    penalty_runs_pre: int = 0
    penalty_runs_post: int = 0
    delivery_runs: int = 0
    total_runs: int
    total_wickets: int
    retired_hurt_count: int
    raw_wicket_events: int
    overs: str
    legal_balls: int
    target_runs: Optional[int] = None
    target_overs: Optional[float] = None
    batting: list[BattingScorecardRow]
    extras: ExtrasSummary
    fall_of_wickets: list[FallOfWicketEntry]
    bowling: list[BowlingScorecardRow]


class MatchScorecard(BaseModel):
    """Full match scorecard spanning all innings of a cricket match."""

    match_id: str
    season: str
    match_date: str
    canonical_format: Optional[str] = None
    format_group: Optional[str] = None
    gender: Optional[str] = None
    competition: Optional[str] = None
    balls_per_over: int = 6
    overs_limit: Optional[int] = None
    outcome_result: Optional[str] = None
    outcome_method: Optional[str] = None
    innings: list[InningsScorecard]
    provenance_scope: str = "ipl"


def _format_overs(legal_balls: int, balls_per_over: int = 6) -> str:
    return format_overs_count(legal_balls, balls_per_over)


def _format_dismissal_text(
    wicket_kind: str,
    bowler_name: str,
    fielder_names: list[str],
) -> str:
    """Format standard cricket dismissal description from Cricsheet fields."""
    if wicket_kind == "bowled":
        return f"b {bowler_name}"
    if wicket_kind == "lbw":
        return f"lbw b {bowler_name}"
    if wicket_kind == "caught and bowled":
        return f"c & b {bowler_name}"
    if wicket_kind == "hit wicket":
        return f"hit wicket b {bowler_name}"
    if wicket_kind == "caught":
        if fielder_names:
            return f"c {' / '.join(fielder_names)} b {bowler_name}"
        return f"c (sub) b {bowler_name}"
    if wicket_kind == "stumped":
        if fielder_names:
            return f"st {' / '.join(fielder_names)} b {bowler_name}"
        return f"st b {bowler_name}"
    if wicket_kind == "run out":
        if fielder_names:
            return f"run out ({' / '.join(fielder_names)})"
        return "run out"
    return wicket_kind


def _opt_str(val: Any) -> Optional[str]:
    return str(val) if pd.notna(val) else None


def _opt_int(val: Any) -> Optional[int]:
    return int(val) if pd.notna(val) else None


def _opt_float(val: Any) -> Optional[float]:
    return float(val) if pd.notna(val) else None


def _build_innings_scorecard(
    inn_row: pd.Series,
    inn_delivs: pd.DataFrame,
    player_names: dict[str, str],
    team_names: dict[str, str],
    balls_per_over: int = 6,
) -> InningsScorecard:
    """Build batting, extras, FOW, and bowling sections for a single innings."""
    delivs = inn_delivs.sort_values("delivery_seq", ascending=True) if not inn_delivs.empty else inn_delivs

    batting_order: list[str] = []
    bat_stats: dict[str, dict[str, Any]] = {}

    def _ensure_batter(pid: str, raw_name: str) -> dict[str, Any]:
        if pid not in bat_stats:
            batting_order.append(pid)
            bat_stats[pid] = {
                "name": player_names.get(pid, raw_name),
                "runs": 0,
                "balls_faced": 0,
                "fours": 0,
                "sixes": 0,
                "dismissal_status": "not out",
                "dismissal_text": "not out",
            }
        return bat_stats[pid]

    bowling_order: list[str] = []
    bowl_stats: dict[str, dict[str, Any]] = {}
    over_stats: dict[tuple[str, int], dict[str, int]] = defaultdict(
        lambda: {"legal_balls": 0, "runs_conceded": 0}
    )

    extras_wides = 0
    extras_noballs = 0
    extras_byes = 0
    extras_legbyes = 0
    extras_penalty = 0
    extras_total = 0

    penalty_pre = int(inn_row["penalty_runs_pre"]) if "penalty_runs_pre" in inn_row.index and pd.notna(inn_row["penalty_runs_pre"]) else 0
    penalty_post = int(inn_row["penalty_runs_post"]) if "penalty_runs_post" in inn_row.index and pd.notna(inn_row["penalty_runs_post"]) else 0
    running_score = penalty_pre
    delivery_runs = 0
    total_legal_balls = 0
    retired_hurt_count = 0
    raw_wicket_events = 0
    fow_list: list[FallOfWicketEntry] = []

    has_extra_wkt_col = "additional_wickets_json" in delivs.columns

    for row in delivs.itertuples(index=False):
        batter_entry = _ensure_batter(row.batter_id, row.raw_batter_name)
        _ensure_batter(row.non_striker_id, row.raw_non_striker_name)

        if row.bowler_id not in bowl_stats:
            bowling_order.append(row.bowler_id)
            bowl_stats[row.bowler_id] = {
                "name": player_names.get(row.bowler_id, row.raw_bowler_name),
                "legal_balls": 0,
                "runs_conceded": 0,
                "wickets": 0,
                "wides": 0,
                "noballs": 0,
            }
        b_entry = bowl_stats[row.bowler_id]

        if int(row.extras_wides) == 0:
            batter_entry["balls_faced"] += 1
        r_bat = int(row.runs_batter)
        batter_entry["runs"] += r_bat
        if r_bat == 4:
            batter_entry["fours"] += 1
        elif r_bat == 6:
            batter_entry["sixes"] += 1

        wides = int(row.extras_wides)
        noballs = int(row.extras_noballs)
        byes = int(row.extras_byes)
        legbyes = int(row.extras_legbyes)
        penalty = int(row.extras_penalty)

        extras_wides += wides
        extras_noballs += noballs
        extras_byes += byes
        extras_legbyes += legbyes
        extras_penalty += penalty
        extras_total += int(row.runs_extras)

        bowler_conceded = r_bat + wides + noballs
        b_entry["runs_conceded"] += bowler_conceded
        if wides > 0:
            b_entry["wides"] += 1
        if noballs > 0:
            b_entry["noballs"] += 1

        is_legal = bool(row.is_legal_delivery)
        if is_legal:
            b_entry["legal_balls"] += 1
            total_legal_balls += 1

        over_rec = over_stats[(row.bowler_id, int(row.over_number))]
        if is_legal:
            over_rec["legal_balls"] += 1
        over_rec["runs_conceded"] += bowler_conceded

        r_tot = int(row.runs_total)
        delivery_runs += r_tot
        running_score += r_tot

        if bool(row.is_wicket):
            bowler_name = player_names.get(row.bowler_id, row.raw_bowler_name)
            wicket_events: list[tuple[str, str, str, list[str]]] = [
                (
                    str(row.wicket_kind),
                    str(row.player_out_id),
                    str(row.raw_player_out_name),
                    [str(f) for f in list(row.fielder_names)],
                )
            ]
            if has_extra_wkt_col and row.additional_wickets_json is not None and pd.notna(row.additional_wickets_json):
                for ew in json.loads(str(row.additional_wickets_json)):
                    wicket_events.append((
                        str(ew["kind"]),
                        str(ew["player_out_id"]),
                        str(ew["raw_player_out_name"]),
                        [str(f) for f in ew.get("fielder_names", [])],
                    ))

            for w_kind, p_out_id, p_out_raw, fielders in wicket_events:
                raw_wicket_events += 1
                out_entry = _ensure_batter(p_out_id, p_out_raw)
                d_text = _format_dismissal_text(w_kind, bowler_name, fielders)

                if w_kind in NON_DISMISSAL_WICKET_KINDS:
                    retired_hurt_count += 1
                    out_entry["dismissal_status"] = w_kind
                    out_entry["dismissal_text"] = d_text
                else:
                    out_entry["dismissal_status"] = "out"
                    out_entry["dismissal_text"] = d_text
                    fow_list.append(
                        FallOfWicketEntry(
                            wicket_number=len(fow_list) + 1,
                            score_at_fall=running_score,
                            over_ball=str(row.actual_delivery),
                            delivery_seq=int(row.delivery_seq),
                            player_out_id=p_out_id,
                            player_out_name=player_names.get(p_out_id, p_out_raw),
                            wicket_kind=w_kind,
                        )
                    )

                if w_kind in BOWLER_CREDITED_WICKET_KINDS:
                    b_entry["wickets"] += 1

    bpo = balls_per_over if balls_per_over > 0 else 6
    batting_rows = []
    for pos, pid in enumerate(batting_order, start=1):
        st = bat_stats[pid]
        bf = st["balls_faced"]
        sr = round((st["runs"] / bf) * 100.0, 2) if bf > 0 else None
        batting_rows.append(
            BattingScorecardRow(
                batting_position=pos,
                player_id=pid,
                name=st["name"],
                runs=st["runs"],
                balls_faced=bf,
                fours=st["fours"],
                sixes=st["sixes"],
                strike_rate=sr,
                dismissal_status=st["dismissal_status"],
                dismissal_text=st["dismissal_text"],
            )
        )

    maidens_by_bowler: dict[str, int] = defaultdict(int)
    for (bid, _over_num), o_rec in over_stats.items():
        if o_rec["legal_balls"] == bpo and o_rec["runs_conceded"] == 0:
            maidens_by_bowler[bid] += 1

    bowling_rows = []
    for bid in bowling_order:
        st = bowl_stats[bid]
        lb = st["legal_balls"]
        econ = round(st["runs_conceded"] / (lb / float(bpo)), 2) if lb > 0 else None
        bowling_rows.append(
            BowlingScorecardRow(
                player_id=bid,
                name=st["name"],
                overs=_format_overs(lb, bpo),
                legal_balls=lb,
                maidens=maidens_by_bowler[bid],
                runs_conceded=st["runs_conceded"],
                wickets=st["wickets"],
                economy=econ,
                wides=st["wides"],
                noballs=st["noballs"],
            )
        )

    bat_tid = str(inn_row["batting_team_id"])
    bowl_tid = str(inn_row["bowling_team_id"])
    return InningsScorecard(
        innings_number=int(inn_row["innings_number"]),
        batting_team_id=bat_tid,
        batting_team_name=team_names.get(bat_tid, str(inn_row["raw_batting_team_name"])),
        raw_batting_team_name=str(inn_row["raw_batting_team_name"]),
        bowling_team_id=bowl_tid,
        bowling_team_name=team_names.get(bowl_tid, str(inn_row["raw_bowling_team_name"])),
        raw_bowling_team_name=str(inn_row["raw_bowling_team_name"]),
        is_super_over=bool(inn_row["is_super_over"]),
        is_declared=bool(inn_row["is_declared"]) if "is_declared" in inn_row.index else False,
        is_forfeited=bool(inn_row["is_forfeited"]) if "is_forfeited" in inn_row.index else False,
        penalty_runs_pre=penalty_pre,
        penalty_runs_post=penalty_post,
        delivery_runs=delivery_runs,
        total_runs=delivery_runs + penalty_pre + penalty_post,
        total_wickets=len(fow_list),
        retired_hurt_count=retired_hurt_count,
        raw_wicket_events=raw_wicket_events,
        overs=_format_overs(total_legal_balls, bpo),
        legal_balls=total_legal_balls,
        target_runs=_opt_int(inn_row["target_runs"]),
        target_overs=_opt_float(inn_row["target_overs"]),
        batting=batting_rows,
        extras=ExtrasSummary(
            total=extras_total,
            wides=extras_wides,
            noballs=extras_noballs,
            byes=extras_byes,
            legbyes=extras_legbyes,
            penalty=extras_penalty,
        ),
        fall_of_wickets=fow_list,
        bowling=bowling_rows,
    )


def build_match_scorecard(match_id: str, scope: Optional[str] = None) -> MatchScorecard:
    """Build complete multi-innings scorecard for one match across IPL or universal tables."""
    use_universal = scope == "universal"
    match_df = pd.DataFrame()

    if scope != "universal":
        match_df = pd.read_parquet(
            PROCESSED_TABLES["matches"],
            columns=[
                "match_id",
                "season",
                "match_date",
                "competition",
                "gender",
                "match_type",
                "balls_per_over",
                "overs_limit",
                "outcome_result",
                "outcome_method",
            ],
            filters=[("match_id", "==", match_id)],
        )

    if match_df.empty and scope != "ipl" and UNIVERSAL_TABLES["matches"].is_file():
        use_universal = True
        match_df = pd.read_parquet(
            UNIVERSAL_TABLES["matches"],
            columns=[
                "match_id",
                "season",
                "match_date",
                "competition",
                "gender",
                "match_type",
                "canonical_format",
                "format_group",
                "balls_per_over",
                "overs_limit",
                "outcome_result",
                "outcome_method",
            ],
            filters=[("match_id", "==", match_id)],
        )

    if match_df.empty:
        raise AppHTTPException(
            status_code=404,
            code="MATCH_NOT_FOUND",
            message=f"Match '{match_id}' was not found.",
        )

    m_row = match_df.iloc[0]
    tables = UNIVERSAL_TABLES if use_universal else PROCESSED_TABLES
    prov_scope = "universal" if use_universal else "ipl"
    bpo = int(m_row["balls_per_over"]) if pd.notna(m_row["balls_per_over"]) else 6

    inn_cols = [
        "innings_number",
        "batting_team_id",
        "raw_batting_team_name",
        "bowling_team_id",
        "raw_bowling_team_name",
        "is_super_over",
        "target_runs",
        "target_overs",
    ]
    if use_universal:
        inn_cols.extend(["is_declared", "is_forfeited", "penalty_runs_pre", "penalty_runs_post"])

    innings_df = pd.read_parquet(
        tables["innings"],
        columns=inn_cols,
        filters=[("match_id", "==", match_id)],
    ).sort_values("innings_number")

    deliv_cols = list(SCORECARD_DELIVERY_COLUMNS)
    deliv_filters: list[tuple[str, str, object]] = [("match_id", "==", match_id)]
    if use_universal:
        deliv_cols.extend(UNIVERSAL_EXTRA_DELIVERY_COLUMNS)
        deliv_filters = [
            ("format_group", "==", str(m_row["format_group"])),
            ("gender", "==", str(m_row["gender"])),
            ("match_id", "==", match_id),
        ]

    delivs_df = pd.read_parquet(
        tables["deliveries"],
        columns=deliv_cols,
        filters=deliv_filters,
    )

    player_ids = sorted(
        set(delivs_df["batter_id"].dropna())
        | set(delivs_df["non_striker_id"].dropna())
        | set(delivs_df["bowler_id"].dropna())
        | set(delivs_df["player_out_id"].dropna())
    )
    if player_ids:
        players_df = pd.read_parquet(
            tables["players"],
            columns=["player_id", "name"],
            filters=[("player_id", "in", player_ids)],
        )
        player_names = dict(zip(players_df["player_id"], players_df["name"]))
    else:
        player_names = {}

    teams_df = pd.read_parquet(
        tables["teams"],
        columns=["team_id", "canonical_team_name"],
    )
    team_names = dict(zip(teams_df["team_id"], teams_df["canonical_team_name"]))

    innings_cards = [
        _build_innings_scorecard(
            inn_row,
            delivs_df[delivs_df["innings_number"] == int(inn_row["innings_number"])],
            player_names,
            team_names,
            balls_per_over=bpo,
        )
        for _, inn_row in innings_df.iterrows()
    ]

    return MatchScorecard(
        match_id=str(m_row["match_id"]),
        season=str(m_row["season"]),
        match_date=str(m_row["match_date"]),
        canonical_format=str(m_row["canonical_format"]) if "canonical_format" in m_row.index else str(m_row["match_type"]),
        format_group=str(m_row["format_group"]) if "format_group" in m_row.index else "T20",
        gender=_opt_str(m_row["gender"]),
        competition=_opt_str(m_row["competition"]),
        balls_per_over=bpo,
        overs_limit=_opt_int(m_row["overs_limit"]),
        outcome_result=_opt_str(m_row["outcome_result"]),
        outcome_method=_opt_str(m_row["outcome_method"]),
        innings=innings_cards,
        provenance_scope=prov_scope,
    )
