"""Deterministic MockFixtureProvider covering multi-format, dual-gender, and all status states."""

from __future__ import annotations

from typing import Optional

from src.services.live_providers.base import (
    RawProviderBattingRow,
    RawProviderBowlingRow,
    RawProviderCreaseState,
    RawProviderDelivery,
    RawProviderExtras,
    RawProviderFow,
    RawProviderInningsCard,
    RawProviderInningsScore,
    RawProviderMatch,
    RawProviderScorecard,
    RawProviderTeam,
)

MOCK_DATA_NOTICE = (
    "SYNTHETIC MOCK FIXTURE: Generated deterministically by MockFixtureProvider for "
    "Phase A testing and local development; not real-time match telemetry."
)


class MockFixtureProvider:
    """Deterministic in-memory mock provider implementing `LiveCricketProvider`."""

    provider_name: str = "mock"
    is_mock: bool = True

    def __init__(self, raise_error: Optional[Exception] = None) -> None:
        self._raise_error = raise_error
        self.call_count = 0
        self._matches, self._scorecards = _build_deterministic_fixtures()

    def _maybe_raise(self) -> None:
        self.call_count += 1
        if self._raise_error is not None:
            raise self._raise_error

    def fetch_live_matches(self) -> list[RawProviderMatch]:
        self._maybe_raise()
        return [m.model_copy(deep=True) for m in self._matches if m.status in ("live", "innings_break")]

    def fetch_upcoming_fixtures(self) -> list[RawProviderMatch]:
        self._maybe_raise()
        return [m.model_copy(deep=True) for m in self._matches if m.status == "scheduled"]

    def fetch_recent_matches(self) -> list[RawProviderMatch]:
        self._maybe_raise()
        return [
            m.model_copy(deep=True)
            for m in self._matches
            if m.status in ("completed", "abandoned", "no_result")
        ]

    def fetch_match_scorecard(self, external_match_id: str) -> Optional[RawProviderScorecard]:
        self._maybe_raise()
        card = self._scorecards.get(external_match_id)
        return card.model_copy(deep=True) if card is not None else None


def _build_deterministic_fixtures() -> tuple[list[RawProviderMatch], dict[str, RawProviderScorecard]]:
    ts = "2026-12-09T14:30:00+00:00"

    matches: list[RawProviderMatch] = [
        # 1. Men's IPL T20 — Live 2nd Innings Chase
        RawProviderMatch(
            external_match_id="mock_ipl_t20_live_001",
            provider="mock",
            is_mock=True,
            mock_notice=MOCK_DATA_NOTICE,
            status="live",
            status_detail="[MOCK] Royal Challengers Bengaluru need 34 runs in 18 balls",
            raw_format="T20",
            raw_gender="male",
            team_type="club",
            competition="Indian Premier League",
            season="2026",
            match_date="2026-12-09",
            scheduled_start_utc="2026-12-09T14:00:00+00:00",
            venue_name="Wankhede Stadium",
            city="Mumbai",
            balls_per_over=6,
            overs_limit=20,
            team1=RawProviderTeam(external_team_id="mock_t_mi", name="Mumbai Indians", short_name="MI"),
            team2=RawProviderTeam(
                external_team_id="mock_t_rcb",
                name="Royal Challengers Bangalore",
                short_name="RCB",
            ),
            toss_winner_name="Royal Challengers Bangalore",
            toss_decision="field",
            innings_scores=[
                RawProviderInningsScore(
                    innings_number=1,
                    batting_team_name="Mumbai Indians",
                    runs=196,
                    wickets=5,
                    overs="20.0",
                ),
                RawProviderInningsScore(
                    innings_number=2,
                    batting_team_name="Royal Challengers Bangalore",
                    runs=163,
                    wickets=4,
                    overs="17.0",
                    target_runs=197,
                ),
            ],
            crease_state=RawProviderCreaseState(
                striker_name="Virat Kohli",
                striker_runs=72,
                striker_balls=44,
                non_striker_name="Rajat Patidar",
                non_striker_runs=28,
                non_striker_balls=16,
                bowler_name="Jasprit Bumrah",
                bowler_overs="3.0",
                bowler_runs_conceded=21,
                bowler_wickets=2,
                current_run_rate=9.59,
                required_run_rate=11.33,
                runs_needed=34,
                balls_remaining=18,
                recent_balls=["1", "4", "0", "6", "1", "2"],
            ),
            provider_updated_at_utc=ts,
        ),
        # 2. Women's International ODI — Innings Break
        RawProviderMatch(
            external_match_id="mock_wodi_break_002",
            provider="mock",
            is_mock=True,
            mock_notice=MOCK_DATA_NOTICE,
            status="innings_break",
            status_detail="[MOCK] Innings Break — Australia Women need 279 runs",
            raw_format="ODI",
            raw_gender="female",
            team_type="international",
            competition="ICC Women's Championship",
            season="2026/27",
            match_date="2026-12-09",
            scheduled_start_utc="2026-12-09T09:00:00+00:00",
            venue_name="M Chinnaswamy Stadium",
            city="Bengaluru",
            balls_per_over=6,
            overs_limit=50,
            team1=RawProviderTeam(external_team_id="mock_t_indw", name="India", short_name="IND-W"),
            team2=RawProviderTeam(external_team_id="mock_t_ausw", name="Australia", short_name="AUS-W"),
            toss_winner_name="India",
            toss_decision="bat",
            innings_scores=[
                RawProviderInningsScore(
                    innings_number=1,
                    batting_team_name="India",
                    runs=278,
                    wickets=7,
                    overs="50.0",
                ),
            ],
            provider_updated_at_utc=ts,
        ),
        # 3. Men's International Test — Live Multi-Innings
        RawProviderMatch(
            external_match_id="mock_test_live_003",
            provider="mock",
            is_mock=True,
            mock_notice=MOCK_DATA_NOTICE,
            status="live",
            status_detail="[MOCK] Day 3 · India lead by 142 runs",
            raw_format="Test",
            raw_gender="male",
            team_type="international",
            competition="ICC World Test Championship",
            season="2026/27",
            match_date="2026-12-07",
            scheduled_start_utc="2026-12-07T04:00:00+00:00",
            venue_name="Lord's",
            city="London",
            balls_per_over=6,
            team1=RawProviderTeam(external_team_id="mock_t_eng", name="England", short_name="ENG"),
            team2=RawProviderTeam(external_team_id="mock_t_ind", name="India", short_name="IND"),
            toss_winner_name="India",
            toss_decision="bat",
            innings_scores=[
                RawProviderInningsScore(
                    innings_number=1,
                    batting_team_name="India",
                    runs=388,
                    wickets=10,
                    overs="106.4",
                ),
                RawProviderInningsScore(
                    innings_number=2,
                    batting_team_name="England",
                    runs=340,
                    wickets=10,
                    overs="89.2",
                ),
                RawProviderInningsScore(
                    innings_number=3,
                    batting_team_name="India",
                    runs=94,
                    wickets=2,
                    overs="24.0",
                ),
            ],
            crease_state=RawProviderCreaseState(
                striker_name="Shubman Gill",
                striker_runs=42,
                striker_balls=61,
                non_striker_name="Rishabh Pant",
                non_striker_runs=19,
                non_striker_balls=22,
                bowler_name="Mark Wood",
                bowler_overs="5.0",
                bowler_runs_conceded=24,
                bowler_wickets=1,
                current_run_rate=3.92,
                recent_balls=["0", "0", "4", "1", "0", "W"],
            ),
            provider_updated_at_utc=ts,
        ),
        # 4. Women's The Hundred (5-ball overs) — Completed Recent
        RawProviderMatch(
            external_match_id="mock_hundred_w_done_004",
            provider="mock",
            is_mock=True,
            mock_notice=MOCK_DATA_NOTICE,
            status="completed",
            status_detail="[MOCK] Oval Invincibles won by 11 runs",
            raw_format="Hundred",
            raw_gender="female",
            team_type="club",
            competition="The Hundred Women's Competition",
            season="2026",
            match_date="2026-12-08",
            scheduled_start_utc="2026-12-08T14:30:00+00:00",
            venue_name="Kennington Oval",
            city="London",
            balls_per_over=5,
            overs_limit=20,
            team1=RawProviderTeam(name="Oval Invincibles", short_name="OI"),
            team2=RawProviderTeam(name="Southern Brave", short_name="SB"),
            toss_winner_name="Oval Invincibles",
            toss_decision="bat",
            winner_team_name="Oval Invincibles",
            result_text="[MOCK] Oval Invincibles won by 11 runs",
            innings_scores=[
                RawProviderInningsScore(
                    innings_number=1,
                    batting_team_name="Oval Invincibles",
                    runs=146,
                    wickets=4,
                    overs="20.0",
                ),
                RawProviderInningsScore(
                    innings_number=2,
                    batting_team_name="Southern Brave",
                    runs=135,
                    wickets=6,
                    overs="20.0",
                    target_runs=147,
                ),
            ],
            provider_updated_at_utc=ts,
        ),
        # 5. Men's T20I — Scheduled Upcoming
        RawProviderMatch(
            external_match_id="mock_t20i_sched_005",
            provider="mock",
            is_mock=True,
            mock_notice=MOCK_DATA_NOTICE,
            status="scheduled",
            status_detail="[MOCK] Starts 2026-12-11 13:30 UTC",
            raw_format="T20I",
            raw_gender="male",
            team_type="international",
            competition="New Zealand vs Pakistan T20I Series",
            season="2026/27",
            match_date="2026-12-11",
            scheduled_start_utc="2026-12-11T13:30:00+00:00",
            venue_name="Eden Park",
            city="Auckland",
            balls_per_over=6,
            overs_limit=20,
            team1=RawProviderTeam(name="New Zealand", short_name="NZ"),
            team2=RawProviderTeam(name="Pakistan", short_name="PAK"),
            provider_updated_at_utc=ts,
        ),
        # 6. Women's Franchise T20 — Scheduled Upcoming
        RawProviderMatch(
            external_match_id="mock_wpl_sched_006",
            provider="mock",
            is_mock=True,
            mock_notice=MOCK_DATA_NOTICE,
            status="scheduled",
            status_detail="[MOCK] Starts 2026-12-12 14:00 UTC",
            raw_format="T20",
            raw_gender="female",
            team_type="club",
            competition="Women's Premier League",
            season="2026",
            match_date="2026-12-12",
            scheduled_start_utc="2026-12-12T14:00:00+00:00",
            venue_name="Brabourne Stadium",
            city="Mumbai",
            balls_per_over=6,
            overs_limit=20,
            team1=RawProviderTeam(name="Delhi Capitals", short_name="DC"),
            team2=RawProviderTeam(name="UP Warriorz", short_name="UPW"),
            provider_updated_at_utc=ts,
        ),
    ]

    scorecards: dict[str, RawProviderScorecard] = {
        "mock_ipl_t20_live_001": RawProviderScorecard(
            external_match_id="mock_ipl_t20_live_001",
            provider="mock",
            is_mock=True,
            mock_notice=MOCK_DATA_NOTICE,
            provider_updated_at_utc=ts,
            innings=[
                RawProviderInningsCard(
                    innings_number=1,
                    batting_team_name="Mumbai Indians",
                    bowling_team_name="Royal Challengers Bangalore",
                    total_runs=196,
                    total_wickets=5,
                    overs="20.0",
                    batting=[
                        RawProviderBattingRow(
                            name="Rohit Sharma",
                            runs=62,
                            balls_faced=38,
                            fours=6,
                            sixes=3,
                            strike_rate=163.16,
                            dismissal_status="out",
                            dismissal_text="c Patidar b Siraj",
                        ),
                        RawProviderBattingRow(
                            name="Suryakumar Yadav",
                            runs=71,
                            balls_faced=36,
                            fours=7,
                            sixes=4,
                            strike_rate=197.22,
                            dismissal_status="not out",
                            dismissal_text="not out",
                        ),
                    ],
                    bowling=[
                        RawProviderBowlingRow(
                            name="Mohammed Siraj",
                            overs="4.0",
                            maidens=0,
                            runs_conceded=36,
                            wickets=2,
                            economy=9.0,
                            wides=2,
                        )
                    ],
                    extras=RawProviderExtras(total=9, wides=4, noballs=1, legbyes=4),
                    fall_of_wickets=[
                        RawProviderFow(
                            wicket_number=1,
                            score_at_fall=84,
                            over_ball="8.3",
                            player_out_name="Rohit Sharma",
                            wicket_kind="caught",
                        )
                    ],
                ),
                RawProviderInningsCard(
                    innings_number=2,
                    batting_team_name="Royal Challengers Bangalore",
                    bowling_team_name="Mumbai Indians",
                    total_runs=163,
                    total_wickets=4,
                    overs="17.0",
                    target_runs=197,
                    batting=[
                        RawProviderBattingRow(
                            name="Virat Kohli",
                            runs=72,
                            balls_faced=44,
                            fours=6,
                            sixes=2,
                            strike_rate=163.64,
                            dismissal_status="not out",
                            dismissal_text="not out",
                        ),
                        RawProviderBattingRow(
                            name="Rajat Patidar",
                            runs=28,
                            balls_faced=16,
                            fours=2,
                            sixes=2,
                            strike_rate=175.0,
                            dismissal_status="not out",
                            dismissal_text="not out",
                        ),
                    ],
                    bowling=[
                        RawProviderBowlingRow(
                            name="Jasprit Bumrah",
                            overs="3.0",
                            maidens=0,
                            runs_conceded=21,
                            wickets=2,
                            economy=7.0,
                        )
                    ],
                    extras=RawProviderExtras(total=6, wides=3, legbyes=3),
                ),
            ],
            recent_deliveries=[
                RawProviderDelivery(
                    innings_number=2,
                    over_ball="16.4",
                    batter_name="Virat Kohli",
                    bowler_name="Jasprit Bumrah",
                    runs_total=6,
                    is_boundary=True,
                    summary_text="[MOCK] Six over deep square leg",
                ),
                RawProviderDelivery(
                    innings_number=2,
                    over_ball="16.5",
                    batter_name="Virat Kohli",
                    bowler_name="Jasprit Bumrah",
                    runs_total=1,
                    summary_text="[MOCK] Single to long-on",
                ),
            ],
        ),
        "mock_hundred_w_done_004": RawProviderScorecard(
            external_match_id="mock_hundred_w_done_004",
            provider="mock",
            is_mock=True,
            mock_notice=MOCK_DATA_NOTICE,
            provider_updated_at_utc=ts,
            innings=[
                RawProviderInningsCard(
                    innings_number=1,
                    batting_team_name="Oval Invincibles",
                    bowling_team_name="Southern Brave",
                    total_runs=146,
                    total_wickets=4,
                    overs="20.0",
                    batting=[
                        RawProviderBattingRow(
                            name="Alice Capsey",
                            runs=58,
                            balls_faced=35,
                            fours=7,
                            sixes=1,
                            strike_rate=165.71,
                            dismissal_status="out",
                            dismissal_text="b Lauren Bell",
                        )
                    ],
                    bowling=[
                        RawProviderBowlingRow(
                            name="Lauren Bell",
                            overs="4.0",
                            maidens=0,
                            runs_conceded=24,
                            wickets=2,
                            economy=6.0,
                        )
                    ],
                    extras=RawProviderExtras(total=5, wides=3, legbyes=2),
                    fall_of_wickets=[
                        RawProviderFow(
                            wicket_number=1,
                            score_at_fall=42,
                            over_ball="5.4",  # 5-ball over notation
                            player_out_name="Lauren Winfield-Hill",
                            wicket_kind="lbw",
                        )
                    ],
                ),
            ],
        ),
    }

    return matches, scorecards
