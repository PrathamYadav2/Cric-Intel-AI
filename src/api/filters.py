"""Shared universal filter types, validation rules, and scope resolution for `/api/v1`."""

from typing import Literal, Optional

import pandas as pd

from src.analytics.data_loader import is_universal_scope
from src.api.schemas import AppHTTPException
from src.config.paths import PROCESSED_TABLES, UNIVERSAL_TABLES

ScopeParam = Literal["ipl", "universal"]
FormatParam = Literal["Test", "First-Class", "ODI", "List-A", "T20I", "T20", "Hundred"]
FormatGroupParam = Literal["T20", "ODI_LA", "Test_FC"]
GenderParam = Literal["male", "female"]
CompetitionTierParam = Literal["international", "major_franchise", "domestic"]
TeamTypeParam = Literal["international", "club"]
PhaseParam = Literal[
    "powerplay",
    "middle",
    "death",
    "shortened_post_powerplay",
    "super_over",
    "new_ball",
    "middle_overs",
    "late_innings",
]

FORMAT_TO_GROUP: dict[str, str] = {
    "Test": "Test_FC",
    "First-Class": "Test_FC",
    "ODI": "ODI_LA",
    "List-A": "ODI_LA",
    "T20I": "T20",
    "T20": "T20",
    "Hundred": "T20",
}

TEST_FC_PHASES: frozenset[str] = frozenset({"new_ball", "middle_overs", "late_innings"})
LIMITED_OVERS_PHASES: frozenset[str] = frozenset(
    {"powerplay", "middle", "death", "shortened_post_powerplay", "super_over"}
)


def resolve_scope_and_validate(
    scope: Optional[str] = None,
    canonical_format: Optional[str] = None,
    format_group: Optional[str] = None,
    gender: Optional[str] = None,
    competition: Optional[str] = None,
    competition_tier: Optional[str] = None,
    team_type: Optional[str] = None,
    include_domestic: Optional[bool] = None,
    phase: Optional[str] = None,
) -> tuple[bool, str]:
    """Validate universal filter combinations and return `(use_universal, provenance_scope)`."""
    if scope == "ipl":
        if canonical_format is not None and canonical_format != "T20":
            raise AppHTTPException(
                status_code=400,
                code="CONFLICTING_SCOPE_FILTERS",
                message=f"scope='ipl' cannot be combined with canonical_format={canonical_format!r}. Use scope='universal'.",
            )
        if format_group is not None and format_group != "T20":
            raise AppHTTPException(
                status_code=400,
                code="CONFLICTING_SCOPE_FILTERS",
                message=f"scope='ipl' cannot be combined with format_group={format_group!r}. Use scope='universal'.",
            )
        if gender is not None and gender != "male":
            raise AppHTTPException(
                status_code=400,
                code="CONFLICTING_SCOPE_FILTERS",
                message="scope='ipl' only covers men's IPL. Use scope='universal' with gender='female'.",
            )
        if competition is not None and competition != "Indian Premier League":
            raise AppHTTPException(
                status_code=400,
                code="CONFLICTING_SCOPE_FILTERS",
                message="scope='ipl' only covers Indian Premier League. Use scope='universal' for other competitions.",
            )
        if competition_tier is not None and competition_tier != "major_franchise":
            raise AppHTTPException(
                status_code=400,
                code="CONFLICTING_SCOPE_FILTERS",
                message="scope='ipl' only covers major_franchise IPL. Use scope='universal'.",
            )
        if team_type is not None and team_type != "club":
            raise AppHTTPException(
                status_code=400,
                code="CONFLICTING_SCOPE_FILTERS",
                message="scope='ipl' cannot be combined with team_type='international'. Use scope='universal'.",
            )

    if canonical_format is not None and format_group is not None:
        expected_group = FORMAT_TO_GROUP.get(canonical_format)
        if expected_group != format_group:
            raise AppHTTPException(
                status_code=400,
                code="CONFLICTING_FORMAT_FILTERS",
                message=(
                    f"canonical_format={canonical_format!r} belongs to format_group={expected_group!r}, "
                    f"not {format_group!r}."
                ),
            )

    if canonical_format == "T20I" and team_type == "club":
        raise AppHTTPException(
            status_code=400,
            code="CONFLICTING_FORMAT_FILTERS",
            message="canonical_format='T20I' requires international matches and cannot be combined with team_type='club'.",
        )
    if canonical_format in ("Test", "ODI") and team_type == "club":
        raise AppHTTPException(
            status_code=400,
            code="CONFLICTING_FORMAT_FILTERS",
            message=f"canonical_format={canonical_format!r} cannot be combined with team_type='club'.",
        )
    if canonical_format in ("First-Class", "List-A", "Hundred") and competition_tier == "international":
        # Note: Cricsheet has 17 international MDM and 506 international ODM matches, but Hundred is strictly club.
        if canonical_format == "Hundred":
            raise AppHTTPException(
                status_code=400,
                code="CONFLICTING_FORMAT_FILTERS",
                message="canonical_format='Hundred' is a club/franchise competition and has no international matches.",
            )

    if competition_tier == "international" and team_type == "club":
        raise AppHTTPException(
            status_code=400,
            code="CONFLICTING_COMPETITION_FILTERS",
            message="competition_tier='international' cannot be combined with team_type='club'.",
        )
    if competition_tier in ("major_franchise", "domestic") and team_type == "international":
        raise AppHTTPException(
            status_code=400,
            code="CONFLICTING_COMPETITION_FILTERS",
            message=f"competition_tier={competition_tier!r} cannot be combined with team_type='international'.",
        )
    if competition_tier == "domestic" and include_domestic is False:
        raise AppHTTPException(
            status_code=400,
            code="CONFLICTING_COMPETITION_FILTERS",
            message="competition_tier='domestic' cannot be combined with include_domestic=False.",
        )

    effective_group = format_group or (FORMAT_TO_GROUP.get(canonical_format) if canonical_format else None)
    if phase is not None and effective_group is not None:
        if effective_group == "Test_FC" and phase in LIMITED_OVERS_PHASES:
            raise AppHTTPException(
                status_code=400,
                code="INVALID_PHASE_FOR_FORMAT",
                message=(
                    f"Phase {phase!r} is only valid for limited-overs cricket; "
                    "Test/First-Class uses 'new_ball', 'middle_overs', or 'late_innings'."
                ),
            )
        if effective_group in ("T20", "ODI_LA") and phase in TEST_FC_PHASES:
            raise AppHTTPException(
                status_code=400,
                code="INVALID_PHASE_FOR_FORMAT",
                message=(
                    f"Phase {phase!r} is only valid for Test/First-Class cricket; "
                    "limited-overs uses 'powerplay', 'middle', 'death', 'shortened_post_powerplay', or 'super_over'."
                ),
            )

    use_universal = is_universal_scope(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    if not use_universal and phase in TEST_FC_PHASES:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_PHASE_FOR_FORMAT",
            message=f"Phase {phase!r} is only valid in universal scope with Test/First-Class cricket.",
        )

    return use_universal, ("universal" if use_universal else "ipl")


def infer_format_group_from_filters(
    canonical_format: Optional[str] = None,
    format_group: Optional[str] = None,
) -> Optional[str]:
    """Return effective format_group from explicit format filters."""
    if format_group is not None:
        return format_group
    if canonical_format is not None:
        return FORMAT_TO_GROUP.get(canonical_format)
    return None


def validate_venue_filter(
    venue_id: Optional[str],
    use_uni: bool,
    scope: Optional[str] = None,
) -> tuple[bool, Optional[str]]:
    """Verify `venue_id` against the venue registry and return `(use_universal, cleaned_venue_id)`."""
    if venue_id is None:
        return use_uni, None
    cleaned = venue_id.strip()
    if not cleaned:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_VENUE_FILTER",
            message="venue_id must be a non-empty venue identifier.",
        )

    target_path = UNIVERSAL_TABLES["venues"] if use_uni else PROCESSED_TABLES["venues"]
    cols = ["venue_id"] if use_uni else ["venue_id", "is_ipl_venue"]
    df = pd.read_parquet(target_path, columns=cols, filters=[("venue_id", "==", cleaned)])
    if not df.empty:
        if use_uni or bool(df.iloc[0]["is_ipl_venue"]):
            return use_uni, cleaned
        if scope == "ipl":
            raise AppHTTPException(
                status_code=400,
                code="CONFLICTING_SCOPE_FILTERS",
                message=f"Venue '{cleaned}' is not an IPL venue. Use scope='universal'.",
            )
        return True, cleaned

    if not use_uni and UNIVERSAL_TABLES["venues"].is_file():
        uni_df = pd.read_parquet(
            UNIVERSAL_TABLES["venues"],
            columns=["venue_id"],
            filters=[("venue_id", "==", cleaned)],
        )
        if not uni_df.empty:
            if scope == "ipl":
                raise AppHTTPException(
                    status_code=400,
                    code="CONFLICTING_SCOPE_FILTERS",
                    message=f"Venue '{cleaned}' is not in the IPL dataset. Use scope='universal'.",
                )
            return True, cleaned

    raise AppHTTPException(
        status_code=404,
        code="VENUE_NOT_FOUND",
        message=f"Venue '{cleaned}' was not found.",
    )


def validate_opponent_filter(
    opponent_team_id: Optional[str],
    use_uni: bool,
    scope: Optional[str] = None,
) -> tuple[bool, Optional[str]]:
    """Verify `opponent_team_id` against the team registry and return `(use_universal, cleaned_team_id)`."""
    if opponent_team_id is None:
        return use_uni, None
    cleaned = opponent_team_id.strip()
    if not cleaned:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_OPPONENT_FILTER",
            message="opponent_team_id must be a non-empty team identifier.",
        )

    target_path = UNIVERSAL_TABLES["teams"] if use_uni else PROCESSED_TABLES["teams"]
    df = pd.read_parquet(target_path, columns=["team_id"], filters=[("team_id", "==", cleaned)])
    if not df.empty:
        return use_uni, cleaned

    if not use_uni and UNIVERSAL_TABLES["teams"].is_file():
        uni_df = pd.read_parquet(
            UNIVERSAL_TABLES["teams"],
            columns=["team_id"],
            filters=[("team_id", "==", cleaned)],
        )
        if not uni_df.empty:
            if scope == "ipl":
                raise AppHTTPException(
                    status_code=400,
                    code="CONFLICTING_SCOPE_FILTERS",
                    message=f"Team '{cleaned}' is not in the IPL dataset. Use scope='universal'.",
                )
            return True, cleaned

    raise AppHTTPException(
        status_code=404,
        code="TEAM_NOT_FOUND",
        message=f"Team '{cleaned}' was not found.",
    )
