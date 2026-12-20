"""Provider-independent protocol and raw DTO contracts for live cricket feeds."""

from __future__ import annotations

from typing import Literal, Optional, Protocol, runtime_checkable
from pydantic import BaseModel, Field

RawMatchStatus = Literal[
    "live",
    "innings_break",
    "completed",
    "scheduled",
    "abandoned",
    "no_result",
]


class LiveProviderError(RuntimeError):
    """Structured upstream provider error supporting rate-limit backoff metadata."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: Optional[int] = None,
        retry_after_seconds: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retry_after_seconds = retry_after_seconds


class RawProviderTeam(BaseModel):
    """Unnormalized participating team identity from an external cricket feed."""

    external_team_id: Optional[str] = None
    name: str
    short_name: Optional[str] = None


class RawProviderInningsScore(BaseModel):
    """Compact innings score summary attached to a match listing or header."""

    innings_number: int = Field(ge=1)
    batting_team_name: str
    runs: int = Field(ge=0)
    wickets: Optional[int] = Field(default=None, ge=0)
    overs: Optional[str] = None
    is_declared: bool = False
    target_runs: Optional[int] = Field(default=None, ge=0)


class RawProviderCreaseState(BaseModel):
    """Active live match crease and chase equation snapshot."""

    striker_name: Optional[str] = None
    striker_runs: Optional[int] = None
    striker_balls: Optional[int] = None
    non_striker_name: Optional[str] = None
    non_striker_runs: Optional[int] = None
    non_striker_balls: Optional[int] = None
    bowler_name: Optional[str] = None
    bowler_overs: Optional[str] = None
    bowler_runs_conceded: Optional[int] = None
    bowler_wickets: Optional[int] = None
    current_run_rate: Optional[float] = None
    required_run_rate: Optional[float] = None
    runs_needed: Optional[int] = None
    balls_remaining: Optional[int] = None
    recent_balls: list[str] = Field(default_factory=list)


class RawProviderMatch(BaseModel):
    """Unnormalized live, recently completed, or upcoming match record from a provider."""

    external_match_id: str
    provider: str
    is_mock: bool = False
    mock_notice: Optional[str] = None
    status: RawMatchStatus
    status_detail: Optional[str] = None
    raw_format: str
    raw_gender: Optional[str] = None
    team_type: Optional[Literal["international", "club"]] = None
    competition: str
    season: Optional[str] = None
    match_date: str
    scheduled_start_utc: Optional[str] = None
    venue_name: Optional[str] = None
    external_venue_id: Optional[str] = None
    city: Optional[str] = None
    balls_per_over: Optional[int] = None
    overs_limit: Optional[int] = None
    team1: RawProviderTeam
    team2: RawProviderTeam
    toss_winner_name: Optional[str] = None
    toss_decision: Optional[str] = None
    winner_team_name: Optional[str] = None
    result_text: Optional[str] = None
    innings_scores: list[RawProviderInningsScore] = Field(default_factory=list)
    crease_state: Optional[RawProviderCreaseState] = None
    provider_updated_at_utc: Optional[str] = None


class RawProviderBattingRow(BaseModel):
    """Single batting entry from a provider scorecard."""

    external_player_id: Optional[str] = None
    name: str
    runs: int = Field(ge=0)
    balls_faced: int = Field(ge=0)
    fours: int = Field(ge=0)
    sixes: int = Field(ge=0)
    strike_rate: Optional[float] = None
    dismissal_status: str
    dismissal_text: str


class RawProviderBowlingRow(BaseModel):
    """Single bowling entry from a provider scorecard."""

    external_player_id: Optional[str] = None
    name: str
    overs: str
    maidens: int = 0
    runs_conceded: int = Field(ge=0)
    wickets: int = Field(ge=0)
    economy: Optional[float] = None
    wides: int = 0
    noballs: int = 0


class RawProviderExtras(BaseModel):
    """Extras breakdown for one innings."""

    total: int = 0
    wides: int = 0
    noballs: int = 0
    byes: int = 0
    legbyes: int = 0
    penalty: int = 0


class RawProviderFow(BaseModel):
    """Fall-of-wicket entry from a provider scorecard."""

    wicket_number: int = Field(ge=1)
    score_at_fall: int = Field(ge=0)
    over_ball: str
    player_out_name: str
    wicket_kind: Optional[str] = None


class RawProviderDelivery(BaseModel):
    """Optional recent ball-by-ball delivery event from a live provider."""

    innings_number: int = Field(ge=1)
    over_ball: str
    batter_name: str
    bowler_name: str
    runs_total: int = Field(ge=0)
    is_boundary: bool = False
    is_wicket: bool = False
    summary_text: Optional[str] = None


class RawProviderInningsCard(BaseModel):
    """Single innings scorecard from a provider."""

    innings_number: int = Field(ge=1)
    batting_team_name: str
    bowling_team_name: str
    is_super_over: bool = False
    is_declared: bool = False
    total_runs: int = Field(ge=0)
    total_wickets: int = Field(ge=0)
    overs: str
    target_runs: Optional[int] = None
    batting: list[RawProviderBattingRow] = Field(default_factory=list)
    bowling: list[RawProviderBowlingRow] = Field(default_factory=list)
    extras: Optional[RawProviderExtras] = None
    fall_of_wickets: list[RawProviderFow] = Field(default_factory=list)


class RawProviderScorecard(BaseModel):
    """Full provider scorecard response with optional recent deliveries."""

    external_match_id: str
    provider: str
    is_mock: bool = False
    mock_notice: Optional[str] = None
    innings: list[RawProviderInningsCard] = Field(default_factory=list)
    recent_deliveries: list[RawProviderDelivery] = Field(default_factory=list)
    provider_updated_at_utc: Optional[str] = None


@runtime_checkable
class LiveCricketProvider(Protocol):
    """Provider-independent interface for live, upcoming, and recent cricket feeds."""

    provider_name: str
    is_mock: bool

    def fetch_live_matches(self) -> list[RawProviderMatch]:
        """Return currently live or innings-break matches."""
        ...

    def fetch_upcoming_fixtures(self) -> list[RawProviderMatch]:
        """Return scheduled upcoming fixtures."""
        ...

    def fetch_recent_matches(self) -> list[RawProviderMatch]:
        """Return recently completed, abandoned, or no-result matches."""
        ...

    def fetch_match_scorecard(self, external_match_id: str) -> Optional[RawProviderScorecard]:
        """Return full scorecard for one external match ID, or None if unavailable."""
        ...
