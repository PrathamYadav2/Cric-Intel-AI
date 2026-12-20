"""Universal format, competition-tier, and gender-scoped team canonicalization."""

from dataclasses import dataclass
import re

from src.config.mappings import TEAM_CANONICAL_MAP

VALID_FORMAT_GROUPS: tuple[str, ...] = ("T20", "ODI_LA", "Test_FC")
VALID_COMPETITION_TIERS: tuple[str, ...] = ("international", "major_franchise", "domestic")

# Major Men's and Women's franchise leagues (non-domestic club T20 / 100-ball leagues).
# Domestic club leagues (e.g., Vitality Blast, Syed Mushtaq Ali, County Championship,
# Royal London One-Day Cup, Rachael Heyhoe Flint Trophy) are classified as `domestic`
# so they remain queryable while keeping `is_domestic=True` filtering clean.
MAJOR_FRANCHISE_COMPETITIONS: frozenset[str] = frozenset({
    # Men's major franchise leagues
    "Indian Premier League",
    "Big Bash League",
    "Pakistan Super League",
    "Caribbean Premier League",
    "Bangladesh Premier League",
    "SA20",
    "International League T20",
    "Lanka Premier League",
    "Major League Cricket",
    "The Hundred Men's Competition",
    "Mzansi Super League",
    "Nepal Premier League",
    "European T20 Premier League",
    # Women's major franchise leagues
    "Women's Premier League",
    "Women's Big Bash League",
    "The Hundred Women's Competition",
    "Women's Caribbean Premier League",
    "Women's Cricket Super League",
    "FairBreak Invitational Tournament",
    "Women's T20 Challenge",
    "Women's T20 Challenge Match",
})

# Explicit non-IPL franchise/team rebrands (scoped by (gender, raw_name) -> canonical_name)
UNIVERSAL_TEAM_NAME_ALIASES: dict[tuple[str, str], str] = {
    ("female", "Royal Challengers Bangalore"): "Royal Challengers Bengaluru",
    ("male", "Rising Pune Supergiants"): "Rising Pune Supergiant",
    ("male", "Delhi Daredevils"): "Delhi Capitals",
    ("male", "Kings XI Punjab"): "Punjab Kings",
    ("male", "Royal Challengers Bangalore"): "Royal Challengers Bengaluru",
    ("male", "Barbados Tridents"): "Barbados Royals",
    ("male", "St Kitts and Nevis Patriots"): "St Kitts and Nevis Patriots",
    ("male", "St Lucia Zouks"): "St Lucia Kings",
    ("male", "St Lucia Stars"): "St Lucia Kings",
    ("male", "Chittagong Vikings"): "Chattogram Challengers",
    ("male", "Chittagong Kings"): "Chittagong Kings",
}

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True)
class UniversalCanonicalTeam:
    """Canonical representation of a team scoped by gender and competition context."""

    team_id: str
    canonical_name: str
    gender: str
    team_type: str
    is_active: bool


def slugify_team_name(name: str) -> str:
    """Convert a canonical team name into a deterministic ASCII slug."""
    slug = _NON_ALNUM_RE.sub("_", name.strip().lower()).strip("_")
    return slug or "unknown_team"


def normalize_format(
    raw_match_type: str,
    team_type: str,
    balls_per_over: int,
) -> tuple[str, str]:
    """Map raw Cricsheet match_type + team_type + balls_per_over to (canonical_format, format_group)."""
    mt = raw_match_type.strip()
    if mt == "Test":
        return ("Test", "Test_FC")
    if mt == "MDM":
        return ("First-Class", "Test_FC")
    if mt == "ODI":
        return ("ODI", "ODI_LA")
    if mt == "ODM":
        return ("List-A", "ODI_LA")
    if mt in ("T20", "IT20"):
        if balls_per_over == 5:
            return ("Hundred", "T20")
        if team_type == "international":
            return ("T20I", "T20")
        return ("T20", "T20")
    raise ValueError(f"Unsupported Cricsheet match_type: {raw_match_type!r}")


def classify_competition(
    competition_name: str,
    team_type: str,
) -> tuple[str, bool, bool, bool]:
    """Classify competition into (competition_tier, is_international, is_major_franchise, is_domestic)."""
    if team_type == "international":
        return ("international", True, False, False)
    if competition_name in MAJOR_FRANCHISE_COMPETITIONS:
        return ("major_franchise", False, True, False)
    return ("domestic", False, False, True)


def resolve_universal_team(
    raw_team_name: str,
    gender: str,
    team_type: str,
    competition: str = "",
) -> UniversalCanonicalTeam:
    """Resolve a raw team string into a gender-aware canonical team record.

    Preserves exact Phase 2 IPL team_ids (`csk`, `dc`, `mi`, `rcb`, etc.) for men's IPL
    so existing IPL analytics and URLs remain 100% backward compatible, while scoping
    international and women's teams cleanly so men's and women's teams never collide.
    """
    if gender == "male" and competition == "Indian Premier League" and raw_team_name in TEAM_CANONICAL_MAP:
        ipl_team = TEAM_CANONICAL_MAP[raw_team_name]
        return UniversalCanonicalTeam(
            team_id=ipl_team.team_id,
            canonical_name=ipl_team.canonical_name,
            gender="male",
            team_type="club",
            is_active=ipl_team.is_active,
        )

    canonical_name = UNIVERSAL_TEAM_NAME_ALIASES.get((gender, raw_team_name), raw_team_name)
    slug = slugify_team_name(canonical_name)
    prefix = f"{gender}_{'intl' if team_type == 'international' else 'club'}"
    team_id = f"{prefix}_{slug}"
    return UniversalCanonicalTeam(
        team_id=team_id,
        canonical_name=canonical_name,
        gender=gender,
        team_type=team_type,
        is_active=True,
    )
