"""Pydantic v2 schemas for the eight canonical IPL Parquet tables."""

from typing import Optional
from pydantic import BaseModel, ConfigDict, Field

PIPELINE_VERSION = "0.2.0-phase2"


class _StrictRecord(BaseModel):
    """Base schema rejecting unexpected extra fields."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


class MatchRecord(_StrictRecord):
    """One row per IPL match (table: matches)."""

    match_id: str
    data_version: str
    created_date: str
    revision: int = Field(ge=1)
    season: str
    competition: str
    match_number: Optional[int] = Field(default=None, ge=1)
    stage: Optional[str] = None
    match_date: str
    end_date: str
    date_count: int = Field(ge=1)
    venue_id: str
    raw_venue_name: str
    city: Optional[str] = None
    balls_per_over: int = Field(ge=1)
    overs_limit: int = Field(ge=1)
    gender: str
    match_type: str
    toss_winner_team_id: str
    raw_toss_winner: str
    toss_decision: str
    winner_team_id: Optional[str] = None
    raw_winner: Optional[str] = None
    win_by_runs: Optional[int] = Field(default=None, ge=0)
    win_by_wickets: Optional[int] = Field(default=None, ge=0)
    outcome_result: Optional[str] = None
    outcome_method: Optional[str] = None
    eliminator_team_id: Optional[str] = None
    raw_eliminator: Optional[str] = None
    player_of_match_id: Optional[str] = None
    raw_player_of_match: Optional[str] = None
    innings_count: int = Field(ge=1)


class TeamRecord(_StrictRecord):
    """Canonical franchise definition (table: teams)."""

    team_id: str
    canonical_team_name: str
    raw_team_names: list[str]
    is_active: bool


class MatchTeamRecord(_StrictRecord):
    """Match-team participation row preserving raw team name (table: match_teams)."""

    match_id: str
    team_id: str
    raw_team_name: str
    team_order: int = Field(ge=1, le=2)
    is_toss_winner: bool
    is_match_winner: bool


class PlayerRecord(_StrictRecord):
    """Canonical player record sourced from people.csv (table: players)."""

    player_id: str
    name: str
    unique_name: str
    key_cricinfo: Optional[str] = None
    key_bcci: Optional[str] = None
    key_cricbuzz: Optional[str] = None
    is_ipl_player: bool


class PlayerAliasRecord(_StrictRecord):
    """Player name variants from names.csv and IPL match registries (table: player_aliases)."""

    player_id: str
    alias_name: str
    source: str


class VenueRecord(_StrictRecord):
    """Canonical stadium record sourced from venues.csv (table: venues)."""

    venue_id: str
    canonical_venue_name: str
    unique_name: str
    key_cricinfo: Optional[str] = None
    raw_aliases: list[str]
    is_ipl_venue: bool


class InningsRecord(_StrictRecord):
    """One row per innings including Super Overs (table: innings)."""

    innings_id: str
    match_id: str
    innings_number: int = Field(ge=1)
    batting_team_id: str
    raw_batting_team_name: str
    bowling_team_id: str
    raw_bowling_team_name: str
    is_super_over: bool
    target_runs: Optional[int] = Field(default=None, ge=0)
    target_overs: Optional[float] = Field(default=None, gt=0)
    has_powerplay_meta: bool
    powerplay_from: Optional[float] = None
    powerplay_to: Optional[float] = None
    has_miscounted_overs: bool
    absent_hurt_count: int = Field(ge=0)
    total_runs: int = Field(ge=0)
    total_extras: int = Field(ge=0)
    total_wickets: int = Field(ge=0)
    total_deliveries: int = Field(ge=0)
    legal_deliveries: int = Field(ge=0)


class DeliveryRecord(_StrictRecord):
    """Ball-by-ball delivery record (table: deliveries)."""

    delivery_id: str
    match_id: str
    innings_id: str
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
    wicket_kind: Optional[str] = None
    player_out_id: Optional[str] = None
    raw_player_out_name: Optional[str] = None
    fielder_names: list[str]
    has_review: bool
    has_replacement: bool
