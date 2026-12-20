"""Dynamic format, gender, competition, and season discovery endpoints (`/api/v1`)."""

from typing import Optional

from fastapi import APIRouter, Query
import pandas as pd
from pydantic import BaseModel

from src.analytics.data_loader import load_matches
from src.api.filters import (
    CompetitionTierParam,
    FormatGroupParam,
    FormatParam,
    GenderParam,
    ScopeParam,
    TeamTypeParam,
    resolve_scope_and_validate,
)
from src.api.schemas import ApiResponse, PaginationMeta, load_provenance

router = APIRouter(tags=["discovery"])


class FormatCoverageItem(BaseModel):
    """Discovered cricket format summary from universal matches."""

    canonical_format: str
    format_group: str
    matches_count: int
    genders: list[str]
    competition_tiers: list[str]
    competitions_count: int
    first_match_date: str
    last_match_date: str


class GenderCoverageItem(BaseModel):
    """Discovered gender coverage summary from universal matches."""

    gender: str
    matches_count: int
    formats: list[str]
    competitions_count: int
    first_match_date: str
    last_match_date: str


class CompetitionCoverageItem(BaseModel):
    """Discovered competition/league/tournament summary from universal matches."""

    competition: str
    competition_tier: str
    team_type: str
    is_international: bool
    is_major_franchise: bool
    is_domestic: bool
    matches_count: int
    seasons_count: int
    genders: list[str]
    formats: list[str]
    first_match_date: str
    last_match_date: str


class SeasonCoverageItem(BaseModel):
    """Discovered season summary for universal or IPL datasets."""

    season: str
    matches_count: int
    formats: list[str]
    genders: list[str]
    competitions_count: int
    first_match_date: str
    last_match_date: str


@router.get("/formats", response_model=ApiResponse[list[FormatCoverageItem]])
def list_formats(
    gender: Optional[GenderParam] = Query(default=None),
    competition_tier: Optional[CompetitionTierParam] = Query(default=None),
    team_type: Optional[TeamTypeParam] = Query(default=None),
    include_domestic: bool = Query(default=True),
) -> ApiResponse[list[FormatCoverageItem]]:
    """Discover all cricket formats present in the validated universal dataset."""
    resolve_scope_and_validate(
        scope="universal",
        gender=gender,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    df = load_matches(
        columns=[
            "match_id",
            "canonical_format",
            "format_group",
            "gender",
            "competition_tier",
            "competition",
            "match_date",
        ],
        scope="universal",
        gender=gender,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    if df.empty:
        return ApiResponse(data=[], meta={"total": 0}, provenance=load_provenance("universal"))

    items: list[FormatCoverageItem] = []
    for (cf, fg), grp in df.groupby(["canonical_format", "format_group"], sort=False):
        items.append(
            FormatCoverageItem(
                canonical_format=str(cf),
                format_group=str(fg),
                matches_count=int(len(grp)),
                genders=sorted(grp["gender"].dropna().astype(str).unique().tolist()),
                competition_tiers=sorted(grp["competition_tier"].dropna().astype(str).unique().tolist()),
                competitions_count=int(grp["competition"].replace("", pd.NA).dropna().nunique()),
                first_match_date=str(grp["match_date"].min()),
                last_match_date=str(grp["match_date"].max()),
            )
        )
    items.sort(key=lambda x: (-x.matches_count, x.canonical_format))
    return ApiResponse(
        data=items,
        meta={"total": len(items), "include_domestic": include_domestic},
        provenance=load_provenance("universal"),
    )


@router.get("/genders", response_model=ApiResponse[list[GenderCoverageItem]])
def list_genders(
    canonical_format: Optional[FormatParam] = Query(default=None),
    format_group: Optional[FormatGroupParam] = Query(default=None),
    competition_tier: Optional[CompetitionTierParam] = Query(default=None),
    include_domestic: bool = Query(default=True),
) -> ApiResponse[list[GenderCoverageItem]]:
    """Discover men's and women's cricket coverage from the universal dataset."""
    resolve_scope_and_validate(
        scope="universal",
        canonical_format=canonical_format,
        format_group=format_group,
        competition_tier=competition_tier,
        include_domestic=include_domestic,
    )
    df = load_matches(
        columns=["match_id", "gender", "canonical_format", "competition", "match_date"],
        scope="universal",
        canonical_format=canonical_format,
        format_group=format_group,
        competition_tier=competition_tier,
        include_domestic=include_domestic,
    )
    if df.empty:
        return ApiResponse(data=[], meta={"total": 0}, provenance=load_provenance("universal"))

    items: list[GenderCoverageItem] = []
    for gender_val, grp in df.groupby("gender", sort=False):
        items.append(
            GenderCoverageItem(
                gender=str(gender_val),
                matches_count=int(len(grp)),
                formats=sorted(grp["canonical_format"].dropna().astype(str).unique().tolist()),
                competitions_count=int(grp["competition"].replace("", pd.NA).dropna().nunique()),
                first_match_date=str(grp["match_date"].min()),
                last_match_date=str(grp["match_date"].max()),
            )
        )
    items.sort(key=lambda x: (-x.matches_count, x.gender))
    return ApiResponse(
        data=items,
        meta={"total": len(items), "include_domestic": include_domestic},
        provenance=load_provenance("universal"),
    )


@router.get("/competitions", response_model=ApiResponse[list[CompetitionCoverageItem]])
def list_competitions(
    canonical_format: Optional[FormatParam] = Query(default=None),
    format_group: Optional[FormatGroupParam] = Query(default=None),
    gender: Optional[GenderParam] = Query(default=None),
    competition_tier: Optional[CompetitionTierParam] = Query(default=None),
    team_type: Optional[TeamTypeParam] = Query(default=None),
    include_domestic: bool = Query(default=True),
    q: Optional[str] = Query(default=None, min_length=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
) -> ApiResponse[list[CompetitionCoverageItem]]:
    """Dynamically discover all competitions, leagues, and ICC tournaments in the dataset."""
    resolve_scope_and_validate(
        scope="universal",
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    df = load_matches(
        columns=[
            "match_id",
            "competition",
            "competition_tier",
            "team_type",
            "is_international",
            "is_major_franchise",
            "is_domestic",
            "season",
            "gender",
            "canonical_format",
            "match_date",
        ],
        scope="universal",
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    df["competition_label"] = df["competition"].fillna("").astype(str).str.strip()
    df = df[df["competition_label"] != ""]
    if q is not None:
        needle = q.strip().lower()
        df = df[df["competition_label"].str.lower().str.contains(needle, regex=False)]

    if df.empty:
        return ApiResponse(
            data=[],
            meta=PaginationMeta(page=page, page_size=page_size, total=0),
            provenance=load_provenance("universal"),
        )

    items: list[CompetitionCoverageItem] = []
    for (comp_name, tier, ttype), grp in df.groupby(
        ["competition_label", "competition_tier", "team_type"], sort=False
    ):
        items.append(
            CompetitionCoverageItem(
                competition=str(comp_name),
                competition_tier=str(tier),
                team_type=str(ttype),
                is_international=bool(grp["is_international"].iloc[0]),
                is_major_franchise=bool(grp["is_major_franchise"].iloc[0]),
                is_domestic=bool(grp["is_domestic"].iloc[0]),
                matches_count=int(len(grp)),
                seasons_count=int(grp["season"].nunique()),
                genders=sorted(grp["gender"].dropna().astype(str).unique().tolist()),
                formats=sorted(grp["canonical_format"].dropna().astype(str).unique().tolist()),
                first_match_date=str(grp["match_date"].min()),
                last_match_date=str(grp["match_date"].max()),
            )
        )
    items.sort(key=lambda x: (-x.matches_count, x.competition))
    total = len(items)
    start = (page - 1) * page_size
    return ApiResponse(
        data=items[start : start + page_size],
        meta=PaginationMeta(page=page, page_size=page_size, total=total),
        provenance=load_provenance("universal"),
    )


@router.get("/seasons", response_model=ApiResponse[list[SeasonCoverageItem]])
def list_seasons(
    scope: Optional[ScopeParam] = Query(default=None),
    canonical_format: Optional[FormatParam] = Query(default=None),
    format_group: Optional[FormatGroupParam] = Query(default=None),
    gender: Optional[GenderParam] = Query(default=None),
    competition: Optional[str] = Query(default=None),
    competition_tier: Optional[CompetitionTierParam] = Query(default=None),
    team_type: Optional[TeamTypeParam] = Query(default=None),
    include_domestic: Optional[bool] = Query(default=None),
) -> ApiResponse[list[SeasonCoverageItem]]:
    """Discover all historical seasons covered under IPL or universal scope."""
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
    cols = (
        ["match_id", "season", "canonical_format", "gender", "competition", "match_date"]
        if use_uni
        else ["match_id", "season", "match_type", "gender", "competition", "match_date"]
    )
    df = load_matches(
        columns=cols,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    if df.empty:
        return ApiResponse(data=[], meta={"total": 0}, provenance=load_provenance(prov_scope))

    fmt_col = "canonical_format" if use_uni else "match_type"
    items: list[SeasonCoverageItem] = []
    for season_val, grp in df.groupby("season", sort=False):
        items.append(
            SeasonCoverageItem(
                season=str(season_val),
                matches_count=int(len(grp)),
                formats=sorted(grp[fmt_col].dropna().astype(str).unique().tolist()),
                genders=sorted(grp["gender"].dropna().astype(str).unique().tolist()),
                competitions_count=int(grp["competition"].replace("", pd.NA).dropna().nunique()),
                first_match_date=str(grp["match_date"].min()),
                last_match_date=str(grp["match_date"].max()),
            )
        )
    items.sort(key=lambda x: x.season)
    return ApiResponse(
        data=items,
        meta={"total": len(items), "scope": prov_scope},
        provenance=load_provenance(prov_scope),
    )
