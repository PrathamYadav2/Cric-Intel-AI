"""Pydantic v2 and PyArrow schemas for the eight universal multi-format Parquet tables."""

from typing import Optional
from pydantic import BaseModel, ConfigDict, Field
import pyarrow as pa

UNIVERSAL_PIPELINE_VERSION = "0.3.0-universal"


class _StrictRecord(BaseModel):
    """Base schema rejecting unexpected extra fields."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


class UniversalMatchRecord(_StrictRecord):
    """One row per match across Test, ODI, T20I, Hundred, and franchise/domestic leagues."""

    match_id: str
    data_version: str
    created_date: str
    revision: int = Field(ge=1)
    season: str
    competition: str
    competition_tier: str
    is_international: bool
    is_major_franchise: bool
    is_domestic: bool
    team_type: str
    match_number: Optional[int] = Field(default=None, ge=1)
    stage: Optional[str] = None
    match_date: str
    end_date: str
    date_count: int = Field(ge=1)
    venue_id: str
    raw_venue_name: str
    city: Optional[str] = None
    balls_per_over: int = Field(ge=1)
    overs_limit: Optional[int] = Field(default=None, ge=1)
    gender: str
    match_type: str
    canonical_format: str
    format_group: str
    toss_winner_team_id: str
    raw_toss_winner: str
    toss_decision: str
    winner_team_id: Optional[str] = None
    raw_winner: Optional[str] = None
    win_by_runs: Optional[int] = Field(default=None, ge=0)
    win_by_wickets: Optional[int] = Field(default=None, ge=0)
    win_by_innings: Optional[int] = Field(default=None, ge=0)
    outcome_result: Optional[str] = None
    outcome_method: Optional[str] = None
    eliminator_team_id: Optional[str] = None
    raw_eliminator: Optional[str] = None
    bowl_out_team_id: Optional[str] = None
    raw_bowl_out: Optional[str] = None
    player_of_match_id: Optional[str] = None
    raw_player_of_match: Optional[str] = None
    innings_count: int = Field(ge=0)


class UniversalTeamRecord(_StrictRecord):
    """Canonical gender-aware team record (table: teams)."""

    team_id: str
    canonical_team_name: str
    raw_team_names: list[str]
    gender: str
    team_type: str
    is_active: bool


class UniversalMatchTeamRecord(_StrictRecord):
    """Match-team participation row preserving raw team name (table: match_teams)."""

    match_id: str
    team_id: str
    raw_team_name: str
    team_order: int = Field(ge=1, le=2)
    is_toss_winner: bool
    is_match_winner: bool


class UniversalPlayerRecord(_StrictRecord):
    """Canonical player record sourced from people.csv with format/gender participation flags."""

    player_id: str
    name: str
    unique_name: str
    key_cricinfo: Optional[str] = None
    key_bcci: Optional[str] = None
    key_cricbuzz: Optional[str] = None
    is_ipl_player: bool
    has_male_matches: bool
    has_female_matches: bool
    has_international_matches: bool


class UniversalPlayerAliasRecord(_StrictRecord):
    """Player name variants from names.csv and match registry.people dictionaries."""

    player_id: str
    alias_name: str
    source: str


class UniversalVenueRecord(_StrictRecord):
    """Canonical stadium record sourced from venues.csv."""

    venue_id: str
    canonical_venue_name: str
    unique_name: str
    key_cricinfo: Optional[str] = None
    raw_aliases: list[str]
    is_ipl_venue: bool
    match_count: int = Field(ge=0)


class UniversalInningsRecord(_StrictRecord):
    """One row per innings across Test, ODI, T20, Hundred, and Super Overs."""

    innings_id: str
    match_id: str
    innings_number: int = Field(ge=1)
    batting_team_id: str
    raw_batting_team_name: str
    bowling_team_id: str
    raw_bowling_team_name: str
    is_super_over: bool
    is_declared: bool
    is_forfeited: bool
    target_runs: Optional[int] = Field(default=None, ge=0)
    target_overs: Optional[float] = Field(default=None, gt=0)
    has_powerplay_meta: bool
    powerplay_count: int = Field(ge=0)
    powerplay_from: Optional[float] = None
    powerplay_to: Optional[float] = None
    has_miscounted_overs: bool
    absent_hurt_count: int = Field(ge=0)
    penalty_runs_pre: int = Field(ge=0)
    penalty_runs_post: int = Field(ge=0)
    delivery_runs: int = Field(ge=0)
    total_runs: int = Field(ge=0)
    total_extras: int = Field(ge=0)
    total_wickets: int = Field(ge=0)
    total_deliveries: int = Field(ge=0)
    legal_deliveries: int = Field(ge=0)


class UniversalDeliveryRecord(_StrictRecord):
    """Ball-by-ball delivery record supporting all formats and multi-wicket events."""

    delivery_id: str
    match_id: str
    innings_id: str
    format_group: str
    gender: str
    innings_number: int = Field(ge=1)
    over_number: int = Field(ge=0)
    ball_in_over: int = Field(ge=1)
    delivery_seq: int = Field(ge=1)
    actual_delivery: str
    phase: str
    is_super_over: bool
    batter_id: str
    raw_batter_name: str
    bowler_id: str
    raw_bowler_name: str
    non_striker_id: str
    raw_non_striker_name: str
    runs_batter: int = Field(ge=0)
    runs_extras: int = Field(ge=0)
    runs_total: int = Field(ge=0)
    extras_wides: int = Field(ge=0)
    extras_noballs: int = Field(ge=0)
    extras_byes: int = Field(ge=0)
    extras_legbyes: int = Field(ge=0)
    extras_penalty: int = Field(ge=0)
    is_legal_delivery: bool
    is_wicket: bool
    wicket_count: int = Field(ge=0)
    wicket_kind: Optional[str] = None
    player_out_id: Optional[str] = None
    raw_player_out_name: Optional[str] = None
    fielder_names: list[str]
    additional_wickets_json: Optional[str] = None
    has_review: bool
    has_replacement: bool


UNIVERSAL_TABLE_SCHEMAS: dict[str, pa.Schema] = {
    "matches": pa.schema([
        ("match_id", pa.string()),
        ("data_version", pa.string()),
        ("created_date", pa.string()),
        ("revision", pa.int32()),
        ("season", pa.string()),
        ("competition", pa.string()),
        ("competition_tier", pa.string()),
        ("is_international", pa.bool_()),
        ("is_major_franchise", pa.bool_()),
        ("is_domestic", pa.bool_()),
        ("team_type", pa.string()),
        ("match_number", pa.int32()),
        ("stage", pa.string()),
        ("match_date", pa.string()),
        ("end_date", pa.string()),
        ("date_count", pa.int32()),
        ("venue_id", pa.string()),
        ("raw_venue_name", pa.string()),
        ("city", pa.string()),
        ("balls_per_over", pa.int32()),
        ("overs_limit", pa.int32()),
        ("gender", pa.string()),
        ("match_type", pa.string()),
        ("canonical_format", pa.string()),
        ("format_group", pa.string()),
        ("toss_winner_team_id", pa.string()),
        ("raw_toss_winner", pa.string()),
        ("toss_decision", pa.string()),
        ("winner_team_id", pa.string()),
        ("raw_winner", pa.string()),
        ("win_by_runs", pa.int32()),
        ("win_by_wickets", pa.int32()),
        ("win_by_innings", pa.int32()),
        ("outcome_result", pa.string()),
        ("outcome_method", pa.string()),
        ("eliminator_team_id", pa.string()),
        ("raw_eliminator", pa.string()),
        ("bowl_out_team_id", pa.string()),
        ("raw_bowl_out", pa.string()),
        ("player_of_match_id", pa.string()),
        ("raw_player_of_match", pa.string()),
        ("innings_count", pa.int32()),
    ]),
    "teams": pa.schema([
        ("team_id", pa.string()),
        ("canonical_team_name", pa.string()),
        ("raw_team_names", pa.list_(pa.string())),
        ("gender", pa.string()),
        ("team_type", pa.string()),
        ("is_active", pa.bool_()),
    ]),
    "match_teams": pa.schema([
        ("match_id", pa.string()),
        ("team_id", pa.string()),
        ("raw_team_name", pa.string()),
        ("team_order", pa.int32()),
        ("is_toss_winner", pa.bool_()),
        ("is_match_winner", pa.bool_()),
    ]),
    "players": pa.schema([
        ("player_id", pa.string()),
        ("name", pa.string()),
        ("unique_name", pa.string()),
        ("key_cricinfo", pa.string()),
        ("key_bcci", pa.string()),
        ("key_cricbuzz", pa.string()),
        ("is_ipl_player", pa.bool_()),
        ("has_male_matches", pa.bool_()),
        ("has_female_matches", pa.bool_()),
        ("has_international_matches", pa.bool_()),
    ]),
    "player_aliases": pa.schema([
        ("player_id", pa.string()),
        ("alias_name", pa.string()),
        ("source", pa.string()),
    ]),
    "venues": pa.schema([
        ("venue_id", pa.string()),
        ("canonical_venue_name", pa.string()),
        ("unique_name", pa.string()),
        ("key_cricinfo", pa.string()),
        ("raw_aliases", pa.list_(pa.string())),
        ("is_ipl_venue", pa.bool_()),
        ("match_count", pa.int32()),
    ]),
    "innings": pa.schema([
        ("innings_id", pa.string()),
        ("match_id", pa.string()),
        ("innings_number", pa.int32()),
        ("batting_team_id", pa.string()),
        ("raw_batting_team_name", pa.string()),
        ("bowling_team_id", pa.string()),
        ("raw_bowling_team_name", pa.string()),
        ("is_super_over", pa.bool_()),
        ("is_declared", pa.bool_()),
        ("is_forfeited", pa.bool_()),
        ("target_runs", pa.int32()),
        ("target_overs", pa.float64()),
        ("has_powerplay_meta", pa.bool_()),
        ("powerplay_count", pa.int32()),
        ("powerplay_from", pa.float64()),
        ("powerplay_to", pa.float64()),
        ("has_miscounted_overs", pa.bool_()),
        ("absent_hurt_count", pa.int32()),
        ("penalty_runs_pre", pa.int32()),
        ("penalty_runs_post", pa.int32()),
        ("delivery_runs", pa.int32()),
        ("total_runs", pa.int32()),
        ("total_extras", pa.int32()),
        ("total_wickets", pa.int32()),
        ("total_deliveries", pa.int32()),
        ("legal_deliveries", pa.int32()),
    ]),
    "deliveries": pa.schema([
        ("delivery_id", pa.string()),
        ("match_id", pa.string()),
        ("innings_id", pa.string()),
        ("format_group", pa.string()),
        ("gender", pa.string()),
        ("innings_number", pa.int32()),
        ("over_number", pa.int32()),
        ("ball_in_over", pa.int32()),
        ("delivery_seq", pa.int32()),
        ("actual_delivery", pa.string()),
        ("phase", pa.string()),
        ("is_super_over", pa.bool_()),
        ("batter_id", pa.string()),
        ("raw_batter_name", pa.string()),
        ("bowler_id", pa.string()),
        ("raw_bowler_name", pa.string()),
        ("non_striker_id", pa.string()),
        ("raw_non_striker_name", pa.string()),
        ("runs_batter", pa.int32()),
        ("runs_extras", pa.int32()),
        ("runs_total", pa.int32()),
        ("extras_wides", pa.int32()),
        ("extras_noballs", pa.int32()),
        ("extras_byes", pa.int32()),
        ("extras_legbyes", pa.int32()),
        ("extras_penalty", pa.int32()),
        ("is_legal_delivery", pa.bool_()),
        ("is_wicket", pa.bool_()),
        ("wicket_count", pa.int32()),
        ("wicket_kind", pa.string()),
        ("player_out_id", pa.string()),
        ("raw_player_out_name", pa.string()),
        ("fielder_names", pa.list_(pa.string())),
        ("additional_wickets_json", pa.string()),
        ("has_review", pa.bool_()),
        ("has_replacement", pa.bool_()),
    ]),
}

# Partitioned Parquet files omit `format_group` and `gender` inside the leaf file
# because Hive partition directories (`format_group=.../gender=.../`) supply them automatically.
UNIVERSAL_DELIVERY_FILE_SCHEMA: pa.Schema = pa.schema(
    [field for field in UNIVERSAL_TABLE_SCHEMAS["deliveries"] if field.name not in ("format_group", "gender")]
)
