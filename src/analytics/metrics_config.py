"""Shared cricket constants, dismissal sets, and sample-size warning helpers."""

import numpy as np
import pandas as pd

# Official cricket bowler-credited dismissal kinds (excludes run out, retired hurt/out, obstructing)
BOWLER_CREDITED_WICKET_KINDS: frozenset[str] = frozenset({
    "bowled",
    "caught",
    "caught and bowled",
    "lbw",
    "stumped",
    "hit wicket",
})

# Dismissals that do NOT count as an "out" for batting average
NON_DISMISSAL_WICKET_KINDS: frozenset[str] = frozenset({
    "retired hurt",
    "retired not out",
})

# Minimum sample thresholds before statistics are considered reliable (T20 / IPL defaults)
MIN_BATTING_BALLS = 30
MIN_BATTING_INNINGS = 3
MIN_BOWLING_LEGAL_BALLS = 24  # 4 overs
MIN_BOWLING_INNINGS = 3
MIN_PHASE_BATTING_BALLS = 20
MIN_PHASE_BOWLING_LEGAL_BALLS = 18  # 3 overs
MIN_MATCHUP_BALLS = 12  # 2 overs
MIN_VENUE_COMPLETED_MATCHES = 5
MIN_TEAM_DECIDED_MATCHES = 3

# Format-group-specific sample thresholds
FORMAT_SAMPLE_THRESHOLDS: dict[str, dict[str, int]] = {
    "T20": {
        "batting_balls": 30,
        "batting_innings": 3,
        "bowling_legal_balls": 24,
        "bowling_innings": 3,
        "phase_batting_balls": 20,
        "phase_bowling_legal_balls": 18,
        "matchup_balls": 12,
    },
    "ODI_LA": {
        "batting_balls": 60,
        "batting_innings": 3,
        "bowling_legal_balls": 60,
        "bowling_innings": 3,
        "phase_batting_balls": 30,
        "phase_bowling_legal_balls": 30,
        "matchup_balls": 24,
    },
    "Test_FC": {
        "batting_balls": 100,
        "batting_innings": 3,
        "bowling_legal_balls": 120,
        "bowling_innings": 2,
        "phase_batting_balls": 40,
        "phase_bowling_legal_balls": 48,
        "matchup_balls": 30,
    },
}

VALID_PHASES: tuple[str, ...] = (
    "powerplay",
    "middle",
    "death",
    "shortened_post_powerplay",
    "super_over",
    "new_ball",
    "middle_overs",
    "late_innings",
)


def get_format_thresholds(format_group: str | None) -> dict[str, int]:
    """Return sample-size thresholds tailored to T20, ODI/List-A, or Test/First-Class."""
    if format_group in FORMAT_SAMPLE_THRESHOLDS:
        return FORMAT_SAMPLE_THRESHOLDS[format_group]
    return FORMAT_SAMPLE_THRESHOLDS["T20"]


def format_overs_count(legal_balls: int, balls_per_over: int = 6) -> str:
    """Format legal ball count into standard overs notation (supports 6-ball & 5-ball Hundred)."""
    bpo = balls_per_over if balls_per_over > 0 else 6
    return f"{legal_balls // bpo}.{legal_balls % bpo}"


def apply_sample_warning(
    df: pd.DataFrame,
    low_sample_mask: pd.Series,
    warning_message: str,
) -> pd.DataFrame:
    """Attach boolean `is_low_sample` and `sample_warning` columns without mutating input."""
    out = df.copy()
    mask = low_sample_mask.fillna(True).astype(bool)
    out["is_low_sample"] = mask
    out["sample_warning"] = pd.Series(
        [warning_message if is_low else None for is_low in mask],
        index=out.index,
        dtype="object",
    )
    return out


def safe_pct(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    """Compute percentage safely, returning NaN where denominator is zero."""
    num = numerator.astype("float64")
    den = denominator.astype("float64")
    return pd.Series(
        np.where(den > 0, (num / den) * 100.0, np.nan),
        index=numerator.index,
        dtype="float64",
    ).round(2)


def safe_ratio(numerator: pd.Series, denominator: pd.Series, scale: float = 1.0) -> pd.Series:
    """Compute scaled ratio safely, returning NaN where denominator is zero."""
    num = numerator.astype("float64")
    den = denominator.astype("float64")
    return pd.Series(
        np.where(den > 0, (num / den) * scale, np.nan),
        index=numerator.index,
        dtype="float64",
    ).round(2)
