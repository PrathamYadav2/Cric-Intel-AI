"""Match Explorer API endpoints (`/api/v1/matches` and `/api/v1/matches/{match_id}`)."""

from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Query
import pandas as pd
from pydantic import BaseModel

from src.analytics.data_loader import load_match_teams, load_matches
from src.api.filters import (
    CompetitionTierParam,
    FormatGroupParam,
    FormatParam,
    GenderParam,
    ScopeParam,
    TeamTypeParam,
    resolve_scope_and_validate,
)
from src.api.schemas import (
    ApiResponse,
    AppHTTPException,
    PaginationMeta,
    load_provenance,
)
from src.config.paths import PROCESSED_TABLES, UNIVERSAL_TABLES
from src.services.scorecard import MatchScorecard, build_match_scorecard

router = APIRouter(prefix="/matches", tags=["matches"])

IPL_MATCH_LIST_COLUMNS: list[str] = [
    "match_id",
    "season",
    "competition",
    "match_date",
    "end_date",
    "venue_id",
    "raw_venue_name",
    "city",
    "gender",
    "match_type",
    "balls_per_over",
    "overs_limit",
    "winner_team_id",
    "raw_winner",
    "outcome_result",
    "outcome_method",
    "eliminator_team_id",
    "innings_count",
]

UNIVERSAL_MATCH_LIST_COLUMNS: list[str] = IPL_MATCH_LIST_COLUMNS + [
    "canonical_format",
    "format_group",
    "competition_tier",
    "team_type",
    "bowl_out_team_id",
]

IPL_MATCH_DETAIL_COLUMNS: list[str] = [
    "match_id",
    "season",
    "competition",
    "match_number",
    "stage",
    "match_date",
    "end_date",
    "date_count",
    "venue_id",
    "raw_venue_name",
    "city",
    "balls_per_over",
    "overs_limit",
    "gender",
    "match_type",
    "toss_winner_team_id",
    "raw_toss_winner",
    "toss_decision",
    "winner_team_id",
    "raw_winner",
    "win_by_runs",
    "win_by_wickets",
    "outcome_result",
    "outcome_method",
    "eliminator_team_id",
    "raw_eliminator",
    "player_of_match_id",
    "raw_player_of_match",
    "innings_count",
]

UNIVERSAL_MATCH_DETAIL_COLUMNS: list[str] = IPL_MATCH_DETAIL_COLUMNS + [
    "canonical_format",
    "format_group",
    "competition_tier",
    "team_type",
    "win_by_innings",
    "bowl_out_team_id",
    "raw_bowl_out",
]


class MatchTeamSummary(BaseModel):
    """Participating team entry in match list."""

    team_id: str
    canonical_team_name: str
    raw_team_name: str
    team_order: int


class MatchSummary(BaseModel):
    """Summary representation of a single cricket match."""

    match_id: str
    season: str
    competition: Optional[str] = None
    competition_tier: Optional[str] = None
    canonical_format: Optional[str] = None
    format_group: Optional[str] = None
    gender: Optional[str] = None
    balls_per_over: int = 6
    overs_limit: Optional[int] = None
    match_date: str
    end_date: str
    venue_id: str
    canonical_venue_name: str
    raw_venue_name: str
    city: Optional[str] = None
    teams: list[MatchTeamSummary]
    winner_team_id: Optional[str] = None
    raw_winner: Optional[str] = None
    outcome_result: Optional[str] = None
    outcome_method: Optional[str] = None
    eliminator_team_id: Optional[str] = None
    innings_count: int
    has_super_over: bool


class MatchVenueDetail(BaseModel):
    """Venue details preserving canonical and raw source names."""

    venue_id: str
    canonical_venue_name: str
    unique_name: str
    raw_venue_name: str
    city: Optional[str] = None
    aliases: list[str]


class MatchTeamDetail(BaseModel):
    """Participating team details for a match."""

    team_id: str
    canonical_team_name: str
    raw_team_name: str
    team_order: int
    is_toss_winner: bool
    is_match_winner: bool


class MatchTossDetail(BaseModel):
    """Toss outcome information."""

    winner_team_id: str
    canonical_winner_name: str
    raw_toss_winner: str
    decision: str


class MatchOutcomeDetail(BaseModel):
    """Match result and margin details."""

    winner_team_id: Optional[str] = None
    canonical_winner_name: Optional[str] = None
    raw_winner: Optional[str] = None
    win_by_runs: Optional[int] = None
    win_by_wickets: Optional[int] = None
    win_by_innings: Optional[int] = None
    result: Optional[str] = None
    method: Optional[str] = None


class MatchPlayerOfMatch(BaseModel):
    """Player of the Match metadata."""

    player_id: str
    canonical_name: Optional[str] = None
    raw_name: str


class MatchSuperOverInfo(BaseModel):
    """Super Over metadata for a match."""

    has_super_over: bool
    innings_count: int
    super_over_innings_count: int
    eliminator_team_id: Optional[str] = None
    canonical_eliminator_name: Optional[str] = None
    raw_eliminator: Optional[str] = None


class MatchDetail(BaseModel):
    """Full metadata view for a single cricket match."""

    match_id: str
    season: str
    competition: str
    competition_tier: Optional[str] = None
    team_type: Optional[str] = None
    canonical_format: Optional[str] = None
    format_group: Optional[str] = None
    gender: Optional[str] = None
    balls_per_over: int = 6
    overs_limit: Optional[int] = None
    match_number: Optional[int] = None
    stage: Optional[str] = None
    match_date: str
    end_date: str
    date_count: int
    venue: MatchVenueDetail
    teams: list[MatchTeamDetail]
    toss: MatchTossDetail
    outcome: MatchOutcomeDetail
    player_of_match: Optional[MatchPlayerOfMatch] = None
    super_over: MatchSuperOverInfo


def _opt_str(val: Any) -> Optional[str]:
    return str(val) if pd.notna(val) else None


def _opt_int(val: Any) -> Optional[int]:
    return int(val) if pd.notna(val) else None


def _load_team_names(universal: bool = False) -> dict[str, str]:
    table_path = UNIVERSAL_TABLES["teams"] if universal else PROCESSED_TABLES["teams"]
    teams = pd.read_parquet(
        table_path,
        columns=["team_id", "canonical_team_name"],
    )
    return dict(zip(teams["team_id"], teams["canonical_team_name"]))


@router.get("", response_model=ApiResponse[list[MatchSummary]])
def list_matches(
    scope: Optional[ScopeParam] = Query(default=None),
    canonical_format: Optional[FormatParam] = Query(default=None),
    format_group: Optional[FormatGroupParam] = Query(default=None),
    gender: Optional[GenderParam] = Query(default=None),
    competition: Optional[str] = Query(default=None),
    competition_tier: Optional[CompetitionTierParam] = Query(default=None),
    team_type: Optional[TeamTypeParam] = Query(default=None),
    include_domestic: Optional[bool] = Query(default=None),
    season: Optional[str] = Query(default=None),
    team_id: Optional[str] = Query(default=None),
    venue_id: Optional[str] = Query(default=None),
    outcome_method: Optional[str] = Query(default=None),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> ApiResponse[list[MatchSummary]]:
    """Search and paginate cricket matches across IPL or universal multi-format datasets."""
    if date_from is not None and date_to is not None and date_from > date_to:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_DATE_RANGE",
            message="date_from cannot be later than date_to.",
        )

    use_uni, prov_scope = resolve_scope_and_validate(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    tables = UNIVERSAL_TABLES if use_uni else PROCESSED_TABLES
    cols = UNIVERSAL_MATCH_LIST_COLUMNS if use_uni else IPL_MATCH_LIST_COLUMNS

    matches = load_matches(
        columns=cols,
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

    if venue_id is not None:
        matches = matches[matches["venue_id"] == venue_id]
    if outcome_method is not None:
        target_method = outcome_method.strip().lower()
        matches = matches[
            matches["outcome_method"].fillna("").str.lower() == target_method
        ]
    if date_from is not None:
        matches = matches[matches["match_date"] >= date_from.isoformat()]
    if date_to is not None:
        matches = matches[matches["match_date"] <= date_to.isoformat()]

    mt = load_match_teams(universal=use_uni)[["match_id", "team_id", "raw_team_name", "team_order"]]
    if team_id is not None:
        team_mids = set(mt.loc[mt["team_id"] == team_id, "match_id"])
        matches = matches[matches["match_id"].isin(team_mids)]

    matches = matches.sort_values(["match_date", "match_id"], ascending=[True, True])
    total = len(matches)
    start = (page - 1) * page_size
    page_df = matches.iloc[start : start + page_size]

    if page_df.empty:
        return ApiResponse(
            data=[],
            meta=PaginationMeta(page=page, page_size=page_size, total=total),
            provenance=load_provenance(prov_scope),
        )

    page_mids = set(page_df["match_id"])
    team_names = _load_team_names(universal=use_uni)
    venues_df = pd.read_parquet(
        tables["venues"],
        columns=["venue_id", "canonical_venue_name"],
        filters=[("venue_id", "in", page_df["venue_id"].unique().tolist())],
    )
    venue_names = dict(zip(venues_df["venue_id"], venues_df["canonical_venue_name"]))

    page_mt = mt[mt["match_id"].isin(page_mids)].sort_values(["match_id", "team_order"])
    teams_by_match: dict[str, list[MatchTeamSummary]] = {}
    for row in page_mt.itertuples(index=False):
        teams_by_match.setdefault(row.match_id, []).append(
            MatchTeamSummary(
                team_id=row.team_id,
                canonical_team_name=team_names.get(row.team_id, row.team_id),
                raw_team_name=row.raw_team_name,
                team_order=int(row.team_order),
            )
        )

    items: list[MatchSummary] = []
    for row in page_df.itertuples(index=False):
        inn_count = int(row.innings_count)
        elim_id = _opt_str(row.eliminator_team_id)
        fmt_group = str(getattr(row, "format_group", "T20"))
        has_so = (fmt_group != "Test_FC") and ((inn_count > 2) or (elim_id is not None))
        items.append(
            MatchSummary(
                match_id=row.match_id,
                season=row.season,
                competition=_opt_str(row.competition),
                competition_tier=_opt_str(getattr(row, "competition_tier", "major_franchise" if not use_uni else None)),
                canonical_format=str(getattr(row, "canonical_format", row.match_type)),
                format_group=fmt_group,
                gender=_opt_str(row.gender),
                balls_per_over=int(row.balls_per_over) if pd.notna(row.balls_per_over) else 6,
                overs_limit=_opt_int(row.overs_limit),
                match_date=row.match_date,
                end_date=row.end_date,
                venue_id=row.venue_id,
                canonical_venue_name=venue_names.get(row.venue_id, row.raw_venue_name),
                raw_venue_name=row.raw_venue_name,
                city=_opt_str(row.city),
                teams=teams_by_match.get(row.match_id, []),
                winner_team_id=_opt_str(row.winner_team_id),
                raw_winner=_opt_str(row.raw_winner),
                outcome_result=_opt_str(row.outcome_result),
                outcome_method=_opt_str(row.outcome_method),
                eliminator_team_id=elim_id,
                innings_count=inn_count,
                has_super_over=has_so,
            )
        )

    return ApiResponse(
        data=items,
        meta=PaginationMeta(page=page, page_size=page_size, total=total),
        provenance=load_provenance(prov_scope),
    )


@router.get("/{match_id}", response_model=ApiResponse[MatchDetail])
def get_match_detail(
    match_id: str,
    scope: Optional[ScopeParam] = Query(default=None),
) -> ApiResponse[MatchDetail]:
    """Return full canonical and raw metadata for a single IPL or universal match."""
    use_uni = scope == "universal"
    match_df = pd.DataFrame()

    if scope != "universal":
        match_df = pd.read_parquet(
            PROCESSED_TABLES["matches"],
            columns=IPL_MATCH_DETAIL_COLUMNS,
            filters=[("match_id", "==", match_id)],
        )

    if match_df.empty and scope != "ipl" and UNIVERSAL_TABLES["matches"].is_file():
        use_uni = True
        match_df = pd.read_parquet(
            UNIVERSAL_TABLES["matches"],
            columns=UNIVERSAL_MATCH_DETAIL_COLUMNS,
            filters=[("match_id", "==", match_id)],
        )

    if match_df.empty:
        raise AppHTTPException(
            status_code=404,
            code="MATCH_NOT_FOUND",
            message=f"Match '{match_id}' was not found.",
        )

    tables = UNIVERSAL_TABLES if use_uni else PROCESSED_TABLES
    prov_scope = "universal" if use_uni else "ipl"
    row = match_df.iloc[0]
    team_names = _load_team_names(universal=use_uni)

    venue_df = pd.read_parquet(
        tables["venues"],
        columns=["venue_id", "canonical_venue_name", "unique_name", "raw_aliases"],
        filters=[("venue_id", "==", str(row["venue_id"]))],
    )
    if not venue_df.empty:
        v_row = venue_df.iloc[0]
        canonical_venue = str(v_row["canonical_venue_name"])
        unique_venue = str(v_row["unique_name"])
        venue_aliases = [str(a) for a in v_row["raw_aliases"]]
    else:
        canonical_venue = str(row["raw_venue_name"])
        unique_venue = str(row["raw_venue_name"])
        venue_aliases = [str(row["raw_venue_name"])]

    mt_df = pd.read_parquet(
        tables["match_teams"],
        columns=["team_id", "raw_team_name", "team_order", "is_toss_winner", "is_match_winner"],
        filters=[("match_id", "==", match_id)],
    ).sort_values("team_order")

    teams_list = [
        MatchTeamDetail(
            team_id=str(t["team_id"]),
            canonical_team_name=team_names.get(str(t["team_id"]), str(t["team_id"])),
            raw_team_name=str(t["raw_team_name"]),
            team_order=int(t["team_order"]),
            is_toss_winner=bool(t["is_toss_winner"]),
            is_match_winner=bool(t["is_match_winner"]),
        )
        for _, t in mt_df.iterrows()
    ]

    pom_id = _opt_str(row["player_of_match_id"])
    raw_pom = _opt_str(row["raw_player_of_match"])
    pom_detail: Optional[MatchPlayerOfMatch] = None
    if pom_id is not None and raw_pom is not None:
        first_pom_id = pom_id.split(";")[0].strip()
        p_df = pd.read_parquet(
            tables["players"],
            columns=["player_id", "name"],
            filters=[("player_id", "==", first_pom_id)],
        )
        canonical_pom_name = str(p_df.iloc[0]["name"]) if not p_df.empty else None
        pom_detail = MatchPlayerOfMatch(
            player_id=pom_id,
            canonical_name=canonical_pom_name,
            raw_name=raw_pom,
        )

    toss_winner_id = str(row["toss_winner_team_id"])
    winner_id = _opt_str(row["winner_team_id"])
    elim_id = _opt_str(row["eliminator_team_id"])
    inn_count = int(row["innings_count"])
    fmt_group = str(row["format_group"]) if "format_group" in row.index else "T20"
    has_so = (fmt_group != "Test_FC") and ((inn_count > 2) or (elim_id is not None))

    detail = MatchDetail(
        match_id=str(row["match_id"]),
        season=str(row["season"]),
        competition=str(row["competition"]),
        competition_tier=_opt_str(row["competition_tier"]) if "competition_tier" in row.index else "major_franchise",
        team_type=_opt_str(row["team_type"]) if "team_type" in row.index else "club",
        canonical_format=str(row["canonical_format"]) if "canonical_format" in row.index else str(row["match_type"]),
        format_group=fmt_group,
        gender=_opt_str(row["gender"]),
        balls_per_over=int(row["balls_per_over"]) if pd.notna(row["balls_per_over"]) else 6,
        overs_limit=_opt_int(row["overs_limit"]),
        match_number=_opt_int(row["match_number"]),
        stage=_opt_str(row["stage"]),
        match_date=str(row["match_date"]),
        end_date=str(row["end_date"]),
        date_count=int(row["date_count"]),
        venue=MatchVenueDetail(
            venue_id=str(row["venue_id"]),
            canonical_venue_name=canonical_venue,
            unique_name=unique_venue,
            raw_venue_name=str(row["raw_venue_name"]),
            city=_opt_str(row["city"]),
            aliases=venue_aliases,
        ),
        teams=teams_list,
        toss=MatchTossDetail(
            winner_team_id=toss_winner_id,
            canonical_winner_name=team_names.get(toss_winner_id, toss_winner_id),
            raw_toss_winner=str(row["raw_toss_winner"]),
            decision=str(row["toss_decision"]),
        ),
        outcome=MatchOutcomeDetail(
            winner_team_id=winner_id,
            canonical_winner_name=team_names.get(winner_id, winner_id) if winner_id else None,
            raw_winner=_opt_str(row["raw_winner"]),
            win_by_runs=_opt_int(row["win_by_runs"]),
            win_by_wickets=_opt_int(row["win_by_wickets"]),
            win_by_innings=_opt_int(row["win_by_innings"]) if "win_by_innings" in row.index else None,
            result=_opt_str(row["outcome_result"]),
            method=_opt_str(row["outcome_method"]),
        ),
        player_of_match=pom_detail,
        super_over=MatchSuperOverInfo(
            has_super_over=has_so,
            innings_count=inn_count,
            super_over_innings_count=max(0, inn_count - 2) if has_so else 0,
            eliminator_team_id=elim_id,
            canonical_eliminator_name=team_names.get(elim_id, elim_id) if elim_id else None,
            raw_eliminator=_opt_str(row["raw_eliminator"]),
        ),
    )

    return ApiResponse(
        data=detail,
        meta={"source": "universal_matches_parquet" if use_uni else "matches_parquet"},
        provenance=load_provenance(prov_scope),
    )


@router.get("/{match_id}/scorecard", response_model=ApiResponse[MatchScorecard])
def get_match_scorecard(
    match_id: str,
    scope: Optional[ScopeParam] = Query(default=None),
) -> ApiResponse[MatchScorecard]:
    """Return full reconciled batting, bowling, extras, and fall-of-wickets scorecard."""
    card = build_match_scorecard(match_id, scope=scope)
    return ApiResponse(
        data=card,
        meta={"innings_count": len(card.innings), "scope": card.provenance_scope},
        provenance=load_provenance(card.provenance_scope),
    )
