"""Provider-independent normalization, canonical resolution, and match signature utilities."""

from __future__ import annotations

import hashlib
import re
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field

from src.config.mappings import TEAM_CANONICAL_MAP
from src.config.universal_mappings import (
    MAJOR_FRANCHISE_COMPETITIONS,
    UNIVERSAL_TEAM_NAME_ALIASES,
    classify_competition,
    slugify_team_name,
)
from src.services.live_providers.base import (
    RawMatchStatus,
    RawProviderCreaseState,
    RawProviderInningsScore,
    RawProviderMatch,
    RawProviderScorecard,
    RawProviderTeam,
)

CanonicalFormatOrUnknown = Literal[
    "Test",
    "First-Class",
    "ODI",
    "List-A",
    "T20I",
    "T20",
    "Hundred",
    "Unknown",
]
NormalizedGender = Literal["male", "female", "unknown"]

_FORMAT_ALIASES: dict[str, tuple[str, Optional[str], int]] = {
    "test": ("Test", "Test_FC", 6),
    "tests": ("Test", "Test_FC", 6),
    "first-class": ("First-Class", "Test_FC", 6),
    "first class": ("First-Class", "Test_FC", 6),
    "firstclass": ("First-Class", "Test_FC", 6),
    "mdm": ("First-Class", "Test_FC", 6),
    "odi": ("ODI", "ODI_LA", 6),
    "odis": ("ODI", "ODI_LA", 6),
    "list-a": ("List-A", "ODI_LA", 6),
    "list a": ("List-A", "ODI_LA", 6),
    "lista": ("List-A", "ODI_LA", 6),
    "odm": ("List-A", "ODI_LA", 6),
    "t20i": ("T20I", "T20", 6),
    "it20": ("T20I", "T20", 6),
    "t20": ("T20", "T20", 6),
    "hundred": ("Hundred", "T20", 5),
    "the hundred": ("Hundred", "T20", 5),
    "the_hundred": ("Hundred", "T20", 5),
    "100-ball": ("Hundred", "T20", 5),
}

_WS_RE = re.compile(r"\s+")


def _clean_text(value: Optional[str]) -> str:
    return _WS_RE.sub(" ", (value or "").strip())


class NormalizedLiveTeam(BaseModel):
    """Normalized team representation preserving unknown external names without inventing IDs."""

    external_team_id: Optional[str] = None
    raw_team_name: str
    short_name: Optional[str] = None
    canonical_team_id: Optional[str] = None
    canonical_team_name: str
    mapping_source: Literal["entity_map", "ipl_map", "known_catalog", "unmapped"]


class NormalizedLiveMatch(BaseModel):
    """Canonicalized live, upcoming, or recently completed cricket match record."""

    live_match_id: str
    provider: str
    external_match_id: str
    is_mock: bool = False
    mock_notice: Optional[str] = None
    match_signature: str
    canonical_historical_match_id: Optional[str] = None
    status: RawMatchStatus
    status_detail: Optional[str] = None
    canonical_format: CanonicalFormatOrUnknown
    raw_format: str
    format_group: Optional[str] = None
    gender: NormalizedGender
    team_type: Optional[Literal["international", "club"]] = None
    competition: str
    competition_tier: Optional[Literal["international", "major_franchise", "domestic"]] = None
    season: Optional[str] = None
    match_date: str
    scheduled_start_utc: Optional[str] = None
    venue_id: Optional[str] = None
    venue_name: Optional[str] = None
    city: Optional[str] = None
    balls_per_over: int = 6
    overs_limit: Optional[int] = None
    team1: NormalizedLiveTeam
    team2: NormalizedLiveTeam
    toss_winner_name: Optional[str] = None
    toss_decision: Optional[str] = None
    winner_team_name: Optional[str] = None
    result_text: Optional[str] = None
    innings_scores: list[RawProviderInningsScore] = Field(default_factory=list)
    crease_state: Optional[RawProviderCreaseState] = None
    provider_updated_at_utc: Optional[str] = None


class NormalizedLiveScorecard(BaseModel):
    """Normalized live/recent scorecard preserving provider provenance and mock status."""

    live_match_id: str
    provider: str
    external_match_id: str
    is_mock: bool = False
    mock_notice: Optional[str] = None
    canonical_format: CanonicalFormatOrUnknown
    balls_per_over: int = 6
    innings: list[dict[str, Any]] = Field(default_factory=list)
    recent_deliveries: list[dict[str, Any]] = Field(default_factory=list)
    provider_updated_at_utc: Optional[str] = None


def normalize_live_format(
    raw_format: str,
    balls_per_over: Optional[int] = None,
    team_type: Optional[str] = None,
) -> tuple[CanonicalFormatOrUnknown, Optional[str], int]:
    """Map provider format string into `(canonical_format, format_group, balls_per_over)`."""
    key = _clean_text(raw_format).lower().replace("_", " ")
    if balls_per_over == 5 or "hundred" in key:
        return ("Hundred", "T20", 5)

    if key in _FORMAT_ALIASES:
        cf, fg, bpo = _FORMAT_ALIASES[key]
        if cf == "T20" and team_type == "international":
            cf = "T20I"
        return (cf, fg, balls_per_over or bpo)  # type: ignore[return-value]

    return ("Unknown", None, balls_per_over or 6)


def normalize_live_gender(
    raw_gender: Optional[str],
    competition: Optional[str] = None,
    team_names: Optional[list[str]] = None,
) -> NormalizedGender:
    """Normalize provider gender without guessing when absent or ambiguous."""
    if raw_gender:
        g = _clean_text(raw_gender).lower()
        if g in ("male", "m", "men", "mens", "man"):
            return "male"
        if g in ("female", "f", "women", "womens", "woman", "ladies"):
            return "female"

    comp_lower = _clean_text(competition).lower()
    if any(tok in comp_lower for tok in ("women's", "womens", "women", "wbbl", "wpl", "wcpl")):
        return "female"

    for name in team_names or []:
        if "women" in _clean_text(name).lower():
            return "female"

    return "unknown"


def normalize_provider_team(
    team: RawProviderTeam,
    gender: NormalizedGender,
    competition: str,
    team_type: Optional[Literal["international", "club"]],
    entity_mappings: Optional[dict[str, str]] = None,
    known_teams_catalog: Optional[dict[tuple[str, str], tuple[str, str]]] = None,
) -> NormalizedLiveTeam:
    """Resolve an external team using explicit mappings or known canonical tables.

    Unknown external team names are preserved verbatim with `canonical_team_id=None`
    rather than inventing synthetic canonical IDs.
    """
    raw_name = _clean_text(team.name) or "Unknown Team"
    ext_map = entity_mappings or {}

    if team.external_team_id:
        ext_id_clean = team.external_team_id.strip()
        mapped_id = ext_map.get(ext_id_clean) or ext_map.get(ext_id_clean.lower())
        if mapped_id:
            return NormalizedLiveTeam(
                external_team_id=team.external_team_id,
                raw_team_name=raw_name,
                short_name=team.short_name,
                canonical_team_id=mapped_id,
                canonical_team_name=raw_name,
                mapping_source="entity_map",
            )

    if raw_name.lower() in ext_map:
        mapped_id = ext_map[raw_name.lower()]
        return NormalizedLiveTeam(
            external_team_id=team.external_team_id,
            raw_team_name=raw_name,
            short_name=team.short_name,
            canonical_team_id=mapped_id,
            canonical_team_name=raw_name,
            mapping_source="entity_map",
        )

    # Check men's IPL canonical map
    if gender == "male" and competition == "Indian Premier League" and raw_name in TEAM_CANONICAL_MAP:
        ipl_team = TEAM_CANONICAL_MAP[raw_name]
        return NormalizedLiveTeam(
            external_team_id=team.external_team_id,
            raw_team_name=raw_name,
            short_name=team.short_name,
            canonical_team_id=ipl_team.team_id,
            canonical_team_name=ipl_team.canonical_name,
            mapping_source="ipl_map",
        )

    # Check gender-scoped alias override (e.g., Royal Challengers Bangalore -> Bengaluru)
    aliased_name = (
        UNIVERSAL_TEAM_NAME_ALIASES.get((gender, raw_name), raw_name)
        if gender in ("male", "female")
        else raw_name
    )

    # Check optional verified catalog loaded from teams.parquet
    if known_teams_catalog and gender in ("male", "female"):
        hit = known_teams_catalog.get((gender, aliased_name.lower())) or known_teams_catalog.get(
            (gender, raw_name.lower())
        )
        if hit:
            return NormalizedLiveTeam(
                external_team_id=team.external_team_id,
                raw_team_name=raw_name,
                short_name=team.short_name,
                canonical_team_id=hit[0],
                canonical_team_name=hit[1],
                mapping_source="known_catalog",
            )

    # Well-known major franchise or explicit international team resolution
    if gender in ("male", "female") and team_type == "international":
        # Strip trailing "Women" for canonical international slug matching when gender is known
        clean_intl = re.sub(r"\s+women$", "", aliased_name, flags=re.IGNORECASE).strip()
        if known_teams_catalog:
            intl_hit = known_teams_catalog.get((gender, clean_intl.lower()))
            if intl_hit:
                return NormalizedLiveTeam(
                    external_team_id=team.external_team_id,
                    raw_team_name=raw_name,
                    short_name=team.short_name,
                    canonical_team_id=intl_hit[0],
                    canonical_team_name=intl_hit[1],
                    mapping_source="known_catalog",
                )

    return NormalizedLiveTeam(
        external_team_id=team.external_team_id,
        raw_team_name=raw_name,
        short_name=team.short_name,
        canonical_team_id=None,
        canonical_team_name=aliased_name,
        mapping_source="unmapped",
    )


def build_match_signature(
    match_date: str,
    canonical_format: str,
    gender: str,
    team1_key: str,
    team2_key: str,
    competition: Optional[str] = None,
    venue_name: Optional[str] = None,
) -> str:
    """Build a deterministic, order-independent, collision-resistant match signature."""
    date_part = _clean_text(match_date)[:10]
    fmt_part = _clean_text(canonical_format).lower()
    gen_part = _clean_text(gender).lower() or "unknown"
    teams_sorted = sorted([slugify_team_name(team1_key), slugify_team_name(team2_key)])
    comp_part = slugify_team_name(competition) if competition else "any_comp"
    venue_part = slugify_team_name(venue_name) if venue_name else "any_venue"
    raw_sig = f"{date_part}|{fmt_part}|{gen_part}|{teams_sorted[0]}|{teams_sorted[1]}|{comp_part}|{venue_part}"
    digest = hashlib.sha256(raw_sig.encode("utf-8")).hexdigest()[:24]
    return f"sig_{digest}"


def build_live_match_id(provider: str, external_match_id: str) -> str:
    """Build deterministic internal primary key for SQLite `live_matches`."""
    prov_slug = slugify_team_name(provider)
    ext_clean = re.sub(r"[^a-zA-Z0-9._-]+", "_", external_match_id.strip())
    return f"{prov_slug}:{ext_clean}"


def normalize_provider_match(
    raw: RawProviderMatch,
    team_mappings: Optional[dict[str, str]] = None,
    venue_mappings: Optional[dict[str, str]] = None,
    match_mappings: Optional[dict[str, str]] = None,
    known_teams_catalog: Optional[dict[tuple[str, str], tuple[str, str]]] = None,
) -> NormalizedLiveMatch:
    """Normalize a `RawProviderMatch` without mutating or inventing canonical records."""
    competition = _clean_text(raw.competition) or "Unknown Competition"
    gender = normalize_live_gender(raw.raw_gender, competition, [raw.team1.name, raw.team2.name])

    inferred_team_type = raw.team_type
    cf_prelim, fg_prelim, bpo_prelim = normalize_live_format(
        raw.raw_format, raw.balls_per_over, inferred_team_type
    )
    if inferred_team_type is None:
        if cf_prelim in ("Test", "ODI", "T20I"):
            inferred_team_type = "international"
        elif cf_prelim == "Hundred" or competition in MAJOR_FRANCHISE_COMPETITIONS:
            inferred_team_type = "club"

    cf, fg, bpo = normalize_live_format(raw.raw_format, raw.balls_per_over, inferred_team_type)

    comp_tier: Optional[Literal["international", "major_franchise", "domestic"]] = None
    if inferred_team_type in ("international", "club"):
        tier_str, _, _, _ = classify_competition(competition, inferred_team_type)
        comp_tier = tier_str  # type: ignore[assignment]

    norm_t1 = normalize_provider_team(
        raw.team1,
        gender=gender,
        competition=competition,
        team_type=inferred_team_type,
        entity_mappings=team_mappings,
        known_teams_catalog=known_teams_catalog,
    )
    norm_t2 = normalize_provider_team(
        raw.team2,
        gender=gender,
        competition=competition,
        team_type=inferred_team_type,
        entity_mappings=team_mappings,
        known_teams_catalog=known_teams_catalog,
    )

    v_map = venue_mappings or {}
    venue_clean = _clean_text(raw.venue_name) or None
    resolved_venue_id: Optional[str] = None
    if raw.external_venue_id:
        ext_vid_clean = raw.external_venue_id.strip()
        resolved_venue_id = v_map.get(ext_vid_clean) or v_map.get(ext_vid_clean.lower())
    if resolved_venue_id is None and venue_clean and venue_clean.lower() in v_map:
        resolved_venue_id = v_map[venue_clean.lower()]

    m_map = match_mappings or {}
    historical_match_id = m_map.get(raw.external_match_id) or m_map.get(
        raw.external_match_id.strip().lower()
    )

    t1_sig_key = norm_t1.canonical_team_id or norm_t1.canonical_team_name
    t2_sig_key = norm_t2.canonical_team_id or norm_t2.canonical_team_name
    sig = build_match_signature(
        match_date=raw.match_date,
        canonical_format=cf,
        gender=gender,
        team1_key=t1_sig_key,
        team2_key=t2_sig_key,
        competition=competition,
        venue_name=venue_clean,
    )

    return NormalizedLiveMatch(
        live_match_id=build_live_match_id(raw.provider, raw.external_match_id),
        provider=raw.provider,
        external_match_id=raw.external_match_id,
        is_mock=raw.is_mock,
        mock_notice=raw.mock_notice,
        match_signature=sig,
        canonical_historical_match_id=historical_match_id,
        status=raw.status,
        status_detail=raw.status_detail,
        canonical_format=cf,
        raw_format=raw.raw_format,
        format_group=fg,
        gender=gender,
        team_type=inferred_team_type,
        competition=competition,
        competition_tier=comp_tier,
        season=raw.season,
        match_date=raw.match_date,
        scheduled_start_utc=raw.scheduled_start_utc,
        venue_id=resolved_venue_id,
        venue_name=venue_clean,
        city=_clean_text(raw.city) or None,
        balls_per_over=bpo,
        overs_limit=raw.overs_limit,
        team1=norm_t1,
        team2=norm_t2,
        toss_winner_name=_clean_text(raw.toss_winner_name) or None,
        toss_decision=_clean_text(raw.toss_decision) or None,
        winner_team_name=_clean_text(raw.winner_team_name) or None,
        result_text=_clean_text(raw.result_text) or None,
        innings_scores=list(raw.innings_scores),
        crease_state=raw.crease_state,
        provider_updated_at_utc=raw.provider_updated_at_utc,
    )


def normalize_provider_scorecard(
    raw: RawProviderScorecard,
    canonical_format: CanonicalFormatOrUnknown = "Unknown",
    balls_per_over: int = 6,
) -> NormalizedLiveScorecard:
    """Normalize a `RawProviderScorecard` for SQLite persistence."""
    return NormalizedLiveScorecard(
        live_match_id=build_live_match_id(raw.provider, raw.external_match_id),
        provider=raw.provider,
        external_match_id=raw.external_match_id,
        is_mock=raw.is_mock,
        mock_notice=raw.mock_notice,
        canonical_format=canonical_format,
        balls_per_over=5 if canonical_format == "Hundred" else balls_per_over,
        innings=[inn.model_dump() for inn in raw.innings],
        recent_deliveries=[d.model_dump() for d in raw.recent_deliveries],
        provider_updated_at_utc=raw.provider_updated_at_utc,
    )
