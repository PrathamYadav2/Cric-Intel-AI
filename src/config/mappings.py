"""Canonical team and venue mappings preserving raw source names."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CanonicalTeam:
    """Canonical representation of an IPL franchise."""

    team_id: str
    canonical_name: str
    is_active: bool


# Covers all 19 unique team name strings observed across 1,243 IPL matches.
# Original raw team names are always retained alongside canonical team_id.
TEAM_CANONICAL_MAP: dict[str, CanonicalTeam] = {
    "Chennai Super Kings": CanonicalTeam("csk", "Chennai Super Kings", True),
    "Deccan Chargers": CanonicalTeam("dc_deccan", "Deccan Chargers", False),
    "Delhi Capitals": CanonicalTeam("dc", "Delhi Capitals", True),
    "Delhi Daredevils": CanonicalTeam("dc", "Delhi Capitals", True),
    "Gujarat Lions": CanonicalTeam("gl", "Gujarat Lions", False),
    "Gujarat Titans": CanonicalTeam("gt", "Gujarat Titans", True),
    "Kings XI Punjab": CanonicalTeam("pbks", "Punjab Kings", True),
    "Kochi Tuskers Kerala": CanonicalTeam("ktk", "Kochi Tuskers Kerala", False),
    "Kolkata Knight Riders": CanonicalTeam("kkr", "Kolkata Knight Riders", True),
    "Lucknow Super Giants": CanonicalTeam("lsg", "Lucknow Super Giants", True),
    "Mumbai Indians": CanonicalTeam("mi", "Mumbai Indians", True),
    "Pune Warriors": CanonicalTeam("pw", "Pune Warriors", False),
    "Punjab Kings": CanonicalTeam("pbks", "Punjab Kings", True),
    "Rajasthan Royals": CanonicalTeam("rr", "Rajasthan Royals", True),
    "Rising Pune Supergiant": CanonicalTeam("rps", "Rising Pune Supergiant", False),
    "Rising Pune Supergiants": CanonicalTeam("rps", "Rising Pune Supergiant", False),
    "Royal Challengers Bangalore": CanonicalTeam("rcb", "Royal Challengers Bengaluru", True),
    "Royal Challengers Bengaluru": CanonicalTeam("rcb", "Royal Challengers Bengaluru", True),
    "Sunrisers Hyderabad": CanonicalTeam("srh", "Sunrisers Hyderabad", True),
}

# Explicit venue alias overrides for strings present in IPL JSONs
# but absent from venue_names.csv.
VENUE_ALIAS_OVERRIDES: dict[str, str] = {
    "Feroz Shah Kotla, Delhi": "eef26f35",  # Arun Jaitley Stadium, Delhi
}


def resolve_team(raw_team_name: str) -> CanonicalTeam:
    """Return canonical team metadata for a raw IPL team name."""
    if raw_team_name not in TEAM_CANONICAL_MAP:
        raise ValueError(f"Unmapped IPL team name encountered: {raw_team_name!r}")
    return TEAM_CANONICAL_MAP[raw_team_name]


def resolve_venue_id(raw_venue_name: str, registry_lookup: dict[str, str]) -> str:
    """Resolve a raw venue string to its canonical Cricsheet venue_id."""
    if raw_venue_name in registry_lookup:
        return registry_lookup[raw_venue_name]
    if raw_venue_name in VENUE_ALIAS_OVERRIDES:
        return VENUE_ALIAS_OVERRIDES[raw_venue_name]
    raise ValueError(f"Unmapped IPL venue name encountered: {raw_venue_name!r}")
