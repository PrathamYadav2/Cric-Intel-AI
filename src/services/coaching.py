"""Personal Cricket Coach service: single-scan assessment reuse, >=20 skill drills, goals, and roadmap."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal, Optional

import pandas as pd
from pydantic import BaseModel, Field, field_validator

from src.analytics.coaching_assessment import (
    CoachingEpistemicDisclaimer,
    ManualCoachingInputPrompt,
    PersonalPlayerAssessment,
    PlayerRoleClassification,
    build_personal_player_assessment,
)
from src.analytics.data_loader import load_players_lookup
from src.analytics.dna_profiles import (
    BattingDNAProfile,
    BowlingDNAProfile,
    UnsupportedMetricNotice,
    build_batting_dna_profile,
    build_bowling_dna_profile,
)
from src.analytics.exploitation_rules import compute_confidence_score
from src.analytics.player_dna import load_player_dna_context
from src.api.filters import FORMAT_TO_GROUP, resolve_scope_and_validate
from src.api.schemas import AppHTTPException, ProvenanceInfo, load_provenance
from src.services import sqlite_store

COACHING_DISCLAIMER = (
    "Curated general cricket skill recommendation based on historical statistics; "
    "not validated video feedback and not medical, injury, or fitness advice."
)

# Strictly technical non-medical cricket skill drill catalog (>= 20 drills across 5 categories).
CURATED_DRILLS: list[dict[str, Any]] = [
    # --- BATTING (6 drills) ---
    {
        "drill_id": "bat_strike_rotation",
        "skill_category": "batting",
        "phase": "middle",
        "format_focus": "limited_overs",
        "suitable_roles": ["batter", "all_rounder", "wicketkeeper_batter", "all"],
        "difficulty": "intermediate",
        "suggested_duration": "30 mins (3 x 12-ball blocks)",
        "title": "Single-Manipulation Gap Placement Nets",
        "objective": "Reduce consecutive scoreless deliveries by picking low-risk singles off both pace and spin.",
        "description": "Face 36 deliveries targeting soft hands and placement into cover, midwicket, and third-man gaps.",
        "instructions": [
            "Place two marker cones inside the 30-yard ring representing ring fielders on cover and midwicket.",
            "Face 3 blocks of 12 deliveries alternating between full straight lines and back-of-a-length lines.",
            "Play strictly with soft bottom hand to steer balls past the cones for single-rotation calls.",
        ],
        "measurable_target": "Score off >= 70% of balls faced (dot-ball rate <= 30%)",
        "measurable_completion_criteria": "Complete 36 legal net deliveries with <= 11 dot balls and clean single calls.",
    },
    {
        "drill_id": "bat_boundary_intent",
        "skill_category": "batting",
        "phase": "all",
        "format_focus": "T20",
        "suitable_roles": ["batter", "all_rounder", "wicketkeeper_batter", "all"],
        "difficulty": "intermediate",
        "suggested_duration": "25 mins (30-ball net blocks)",
        "title": "Targeted Zone Boundary Execution",
        "objective": "Convert loose half-volleys and short deliveries into controlled aerial or ground boundaries.",
        "description": "Practice clean bat swing and extension against full and back-of-length deliveries toward straight and square boundaries.",
        "instructions": [
            "Nominate two boundary target corridors before each 10-ball block (straight V and square off-side).",
            "Maintain still head alignment through impact without pre-meditating across the line.",
            "Track boundary conversion percentage against hit-to-zone targets.",
        ],
        "measurable_target": "Achieve >= 18% boundary balls across 30-ball net blocks",
        "measurable_completion_criteria": "Produce >= 6 boundary-quality hits across 30 deliveries with balanced shape.",
    },
    {
        "drill_id": "bat_death_finishing",
        "skill_category": "batting",
        "phase": "death",
        "format_focus": "limited_overs",
        "suitable_roles": ["batter", "all_rounder", "wicketkeeper_batter", "all"],
        "difficulty": "advanced",
        "suggested_duration": "30 mins (3 x 12-ball scenarios)",
        "title": "Death-Over Yorker & Slow-Ball Counter Drill",
        "objective": "Improve late-innings scoring rate against yorkers, wide lines, and pace-off variations.",
        "description": "Simulate overs 16-20 using mixed full-toss, yorker, and slower-ball feeds with deep-field scenarios.",
        "instructions": [
            "Mark imaginary deep midwicket, long-on, and deep point boundary riders using net target boards.",
            "Receive unpredictable mixes of base-of-stump yorkers and into-the-pitch slower balls.",
            "Practice waiting deep in the crease for slower balls and getting under yorkers for straight elevation.",
        ],
        "measurable_target": "Maintain >= 145.0 strike rate over three 12-ball death simulations",
        "measurable_completion_criteria": "Score >= 52 scenario runs across 36 balls with <= 2 dismissals.",
    },
    {
        "drill_id": "bat_powerplay_shape",
        "skill_category": "batting",
        "phase": "powerplay",
        "format_focus": "limited_overs",
        "suitable_roles": ["batter", "wicketkeeper_batter", "all_rounder", "all"],
        "difficulty": "intermediate",
        "suggested_duration": "25 mins (24-ball blocks)",
        "title": "Powerplay Field-Restriction Loft & Drive Drill",
        "objective": "Capitalize on powerplay inner-ring gaps while limiting early-entry risky shots.",
        "description": "Practice controlled lofted drives over the inner ring while keeping head still at ball contact.",
        "instructions": [
            "Set a 30-yard target string or cones to reward lofted elevation cleanly over infielders.",
            "Prioritize playing straight through the line on full deliveries before opening square angles.",
            "Reset pre-ball routine after every edge or play-and-miss.",
        ],
        "measurable_target": "Achieve >= 135.0 strike rate in 24-ball powerplay blocks with <= 1 dismissal",
        "measurable_completion_criteria": "Achieve >= 32 simulated runs per 24-ball set with <= 1 out.",
    },
    {
        "drill_id": "bat_red_ball_leave_defence",
        "skill_category": "batting",
        "phase": "new_ball",
        "format_focus": "Test_FC",
        "suitable_roles": ["batter", "wicketkeeper_batter", "all_rounder", "all"],
        "difficulty": "foundational",
        "suggested_duration": "35 mins (48-ball new-ball block)",
        "title": "New-Ball Channel Judgment & Soft-Hand Defence Drill",
        "objective": "Strengthen off-stump awareness and reduce early-innings dismissals probing outside off.",
        "description": "Face 48 new-ball seam deliveries focusing on leaving outside-off fourth-stump lines and playing under the eyes.",
        "instructions": [
            "Place a chalk or tape line extending along fourth-stump channel on the crease.",
            "Watch release point closely and make decisive late leaves on balls clearing off stump.",
            "Defend straight deliveries directly beneath eyes with soft hands so edges drop short.",
        ],
        "measurable_target": "Complete 48-ball session with >= 85% controlled leaves/defences and <= 1 false shot",
        "measurable_completion_criteria": "Record >= 41 controlled leaves/blocks across 48 new-ball feeds.",
    },
    {
        "drill_id": "bat_odi_middle_gears",
        "skill_category": "batting",
        "phase": "middle",
        "format_focus": "ODI_LA",
        "suitable_roles": ["batter", "all_rounder", "wicketkeeper_batter", "all"],
        "difficulty": "intermediate",
        "suggested_duration": "30 mins (3 x 30-ball blocks)",
        "title": "ODI Middle-Overs Tempo & Boundary-Option Drill",
        "objective": "Sustain >= 5.5 RPO in overs 11-40 via zero-risk singles paired with one safe boundary per over.",
        "description": "Rotate strike for four balls per over while identifying one low-risk boundary option against spin/seam.",
        "instructions": [
            "Run three 5-over scenario sets where each over requires at least three singles plus one 2+ shot.",
            "Punish overpitched or short width only when ball meets predetermined length zone.",
            "Track false shots to enforce risk control.",
        ],
        "measurable_target": "Score >= 5.5 runs per over across three 5-over simulation blocks",
        "measurable_completion_criteria": "Average >= 28 runs per 5-over block with >= 65% scoring-shot frequency.",
    },
    # --- BOWLING (6 drills) ---
    {
        "drill_id": "bowl_dot_channel",
        "skill_category": "bowling",
        "phase": "all",
        "format_focus": "all",
        "suitable_roles": ["bowler", "all_rounder", "all"],
        "difficulty": "foundational",
        "suggested_duration": "25 mins (24-36 legal balls)",
        "title": "Channel & Top-of-Off Target Corridor Drill",
        "objective": "Increase dot-ball pressure and lower boundary leakage through consistent length and off-stump channel accuracy.",
        "description": "Bowl at a marked target mat outside off-stump to reinforce consistent release and line discipline.",
        "instructions": [
            "Place a flat rubber target mat covering top-of-off good length outside off stump.",
            "Bowl 4 sets of 6 legal balls aiming to pitch cleanly inside the rectangle on 5 of every 6 deliveries.",
            "Rehearse gather alignment slowly between overs if drifting onto leg side.",
        ],
        "measurable_target": "Land >= 20 of 24 legal balls in the target corridor (>= 40% dot balls)",
        "measurable_completion_criteria": "Hit target zone >= 20/24 balls with <= 1 boundary ball per 6-ball set.",
    },
    {
        "drill_id": "bowl_death_yorker",
        "skill_category": "bowling",
        "phase": "death",
        "format_focus": "limited_overs",
        "suitable_roles": ["bowler", "all_rounder", "all"],
        "difficulty": "advanced",
        "suggested_duration": "30 mins (24 death balls)",
        "title": "Death-Over Wide-Line & Yorker Execution",
        "objective": "Lower death-overs economy by mastering wide-line blockhole and pace-off variations under pressure.",
        "description": "Alternate wide-yorker and slower-bouncer deliveries to a set cone target near the popping crease.",
        "instructions": [
            "Set a bright cone 10 cm inside the tramline near popping crease for wide-yorker calibration.",
            "Call each variation aloud before running in (wide yorker, stump yorker, back-of-hand slower ball).",
            "Maintain full release commitment rather than easing run-up pace.",
        ],
        "measurable_target": "Hit target zone on >= 18 of 24 balls while keeping wides <= 1",
        "measurable_completion_criteria": "Achieve >= 75% zone accuracy across 24 balls with <= 1 extra.",
    },
    {
        "drill_id": "bowl_extras_control",
        "skill_category": "bowling",
        "phase": "all",
        "format_focus": "all",
        "suitable_roles": ["bowler", "all_rounder", "all"],
        "difficulty": "foundational",
        "suggested_duration": "20 mins (24 legal balls)",
        "title": "Crease-Marker Release & No-Ball Control Drill",
        "objective": "Eliminate front-foot overstepping no-balls and leg-side wides that gift free deliveries and runs.",
        "description": "Use a front-foot crease marker and target stumps to tighten line and eliminate overstepping extras.",
        "instructions": [
            "Place a flat disc 5 cm behind popping crease for non-intrusive visual feedback on front foot landing.",
            "Bowl 24 deliveries aiming exclusively within outside-off to off-stump channel.",
            "Log any wide or no-ball immediately and repeat a clean walk-in rhythm ball before resuming.",
        ],
        "measurable_target": "Bowl 24 consecutive balls with 0 no-balls and <= 1 wide",
        "measurable_completion_criteria": "24/24 clean front-foot landings behind crease line with <= 1 wide.",
    },
    {
        "drill_id": "bowl_powerplay_control",
        "skill_category": "bowling",
        "phase": "powerplay",
        "format_focus": "limited_overs",
        "suitable_roles": ["bowler", "all_rounder", "all"],
        "difficulty": "intermediate",
        "suggested_duration": "25 mins (4-over simulation)",
        "title": "Powerplay Tight-Line Containment Drill",
        "objective": "Restrict powerplay scoring shots while challenging both edges of the bat.",
        "description": "Practice attacking stumps and top-of-off lines against aggressive powerplay footwork.",
        "instructions": [
            "Place ring field markers simulating 2 fielders outside the 30-yard circle.",
            "Bowl four simulated overs mixing full seam/drift lines with subtle crease-width changes.",
            "Score imaginary runs conservatively against batter/coach callouts to simulate real economy.",
        ],
        "measurable_target": "Keep simulated 4-over powerplay economy <= 7.50",
        "measurable_completion_criteria": "Concede <= 30 simulated runs across 24 legal balls (or 20 legal balls in Hundred 5-ball sets).",
    },
    {
        "drill_id": "bowl_long_spell_corridor",
        "skill_category": "bowling",
        "phase": "new_ball",
        "format_focus": "Test_FC",
        "suitable_roles": ["bowler", "all_rounder", "all"],
        "difficulty": "intermediate",
        "suggested_duration": "40 mins (2 x 6-over spells)",
        "title": "Red-Ball Multi-Spell Seam & Patience Drill",
        "objective": "Build repeatable spell-to-spell accuracy and fourth-stump discipline for Test and First-Class innings.",
        "description": "Bowl two 6-over spells with consistent seam presentation on a fourth-stump channel target.",
        "instructions": [
            "Bowl Spell 1 (36 balls) focusing strictly on hitting fourth-stump mat and driving batter forward.",
            "Take a 10-minute active rest interval replicating change-of-ends wait, then bowl Spell 2.",
            "Evaluate accuracy consistency between overs 1-3 vs 10-12.",
        ],
        "measurable_target": "Hit channel mat >= 75% across 72 legal balls while maintaining <= 3.0 simulated economy",
        "measurable_completion_criteria": "Record >= 54/72 target-corridor deliveries across both 6-over spells.",
    },
    {
        "drill_id": "bowl_middle_variations",
        "skill_category": "bowling",
        "phase": "middle",
        "format_focus": "limited_overs",
        "suitable_roles": ["bowler", "all_rounder", "all"],
        "difficulty": "intermediate",
        "suggested_duration": "25 mins (30 legal balls)",
        "title": "Middle-Overs Pace-Off & Trajectory Change Drill",
        "objective": "Disrupt batter rhythm during middle overs by pairing stock delivery consistency with disguised pace/flight changes.",
        "description": "Alternate 4 stock channel balls with 2 subtle pace, length, or trajectory variations per over.",
        "instructions": [
            "Bowl four disciplined stock balls to enforce a defensive mindset before introducing variation ball 5 or 6.",
            "Keep run-up rhythm and follow-through speed identical on variations.",
            "Measure how many variations land cleanly in desired length zone without drifting short/wide.",
        ],
        "measurable_target": "Land >= 80% of stock and variation deliveries inside planned length boxes across 30 balls",
        "measurable_completion_criteria": "Complete 5 overs with >= 24/30 target hits and >= 45% dot-ball rate.",
    },
    # --- FIELDING (4 drills) ---
    {
        "drill_id": "field_high_catch_tracking",
        "skill_category": "fielding",
        "phase": "all",
        "format_focus": "all",
        "suitable_roles": ["batter", "bowler", "all_rounder", "wicketkeeper_batter", "all"],
        "difficulty": "foundational",
        "suggested_duration": "20 mins (24 high catches)",
        "title": "High Ball Trajectory & Soft-Hand Cup Catching",
        "objective": "Improve aerial judgment, footwork positioning under swirling high balls, and soft-hand cushioning.",
        "description": "Receive high skyers from different angles with rapid settling beneath the ball before securing with fingers together.",
        "instructions": [
            "Sprint quickly into landing zone early so final two steps are balanced and head level stays steady.",
            "Lock elbows subtly flexed and receive ball softly in reverse-cup or orthodox cup above eye line.",
            "Complete three sets of 8 catches alternating left-to-right crosswind angles.",
        ],
        "measurable_target": "Complete >= 21 of 24 high catches cleanly without juggling",
        "measurable_completion_criteria": "Convert >= 87.5% (21/24) of high sky feeds cleanly on first contact.",
    },
    {
        "drill_id": "field_close_slip_reflex",
        "skill_category": "fielding",
        "phase": "new_ball",
        "format_focus": "Test_FC",
        "suitable_roles": ["batter", "all_rounder", "wicketkeeper_batter", "all"],
        "difficulty": "advanced",
        "suggested_duration": "20 mins (30 reaction feeds)",
        "title": "Close-Catching Slip Cordon Reflex Drill",
        "objective": "Sharpen reaction speed and low-hand timing for edges in slip and close-in catcher positions.",
        "description": "React to rapid deflected bat-pad and Katchet-board edge feeds from 7-9 meters while holding balanced low posture.",
        "instructions": [
            "Stay low and relaxed in balanced wide stance until feeder contact rather than rising early.",
            "Track ball directly off deflection edge with quiet head and soft relaxed fingers.",
            "Alternate waist-high, shin-high, and dive-extension reactions in sets of 10.",
        ],
        "measurable_target": "Hold >= 24 of 30 close reaction edge catches cleanly",
        "measurable_completion_criteria": "Successfully pouch >= 80% of 30 deflection edge feeds across left/right sides.",
    },
    {
        "drill_id": "field_inner_ring_pick_and_throw",
        "skill_category": "fielding",
        "phase": "powerplay",
        "format_focus": "limited_overs",
        "suitable_roles": ["batter", "bowler", "all_rounder", "all"],
        "difficulty": "intermediate",
        "suggested_duration": "20 mins (20 pick-and-throw reps)",
        "title": "Inner-Ring Attacking One-Hand Pick & Direct-Hit Throw",
        "objective": "Cut down quick singles and convert run-out opportunities inside the 30-yard circle.",
        "description": "Attack rolling ground balls aggressively from ring distance, transferring smoothly into balanced underarm or overarm release.",
        "instructions": [
            "Sprint smoothly onto ball line, decelerate last two steps into balanced low gather outside right/left foot.",
            "Release cleanly toward a single-stump target at bowler's or striker's end without upright pause.",
            "Alternate forehand and backhand sliding gathers.",
        ],
        "measurable_target": "Hit stump or glove-zone target on >= 16 of 20 throws within < 2.2s transfer",
        "measurable_completion_criteria": "16+ accurate throws hitting target mat/stump out of 20 attacking approaches.",
    },
    {
        "drill_id": "field_boundary_relay_footwork",
        "skill_category": "fielding",
        "phase": "death",
        "format_focus": "limited_overs",
        "suitable_roles": ["batter", "bowler", "all_rounder", "all"],
        "difficulty": "intermediate",
        "suggested_duration": "20 mins (16 deep-rope reps)",
        "title": "Boundary Rope Intercept & Flat-Throw Relay Drill",
        "objective": "Save extra twos on the boundary edge and deliver flat, accurate relay throws to the keeper's gloves.",
        "description": "Track deep angled drives near boundary rope cones, intercept cleanly before crossing, and fire flat throws over keeper bails.",
        "instructions": [
            "Run tight interception angle to cut ball before rope rather than trailing directly behind it.",
            "Plant strong outer foot to brake cleanly clear of rope marker before gathering.",
            "Deliver crisp one-bounce flat throw directly over wicketkeeper target.",
        ],
        "measurable_target": "Complete >= 13 of 16 boundary stops inside cones with flat keeper-height throws",
        "measurable_completion_criteria": "13+/16 clean stops prior to rope line paired with on-target relay throws.",
    },
    # --- WICKETKEEPING (3 drills) ---
    {
        "drill_id": "wk_standing_up_gather",
        "skill_category": "wicketkeeping",
        "phase": "middle",
        "format_focus": "all",
        "suitable_roles": ["wicketkeeper_batter", "all"],
        "difficulty": "intermediate",
        "suggested_duration": "25 mins (36 spin-keeping feeds)",
        "title": "Standing-Up to Spin Blind-Sight & Stumping Drill",
        "objective": "Improve clean glove gather through batter's swing and lightning stumping release speed against turn and bounce.",
        "description": "Work standing up to angled spinning deliveries around leg and off stump with a stationary batter creating sight disruption.",
        "instructions": [
            "Stay crouched low until ball passes bat/pad line so hands rise strictly with bounce trajectory.",
            "Maintain soft absorbing fingers and move whole head/feet laterally on wide drifting balls.",
            "Sweep gloves cleanly through bails in one compact motion on front-foot misses.",
        ],
        "measurable_target": "Achieve >= 32 clean first-time gathers out of 36 feeds with <= 1 fumble",
        "measurable_completion_criteria": "32+/36 clean takes across off-spin and leg-spin angles plus 10/10 tidy bails breaks.",
    },
    {
        "drill_id": "wk_standing_back_lateral_footwork",
        "skill_category": "wicketkeeping",
        "phase": "powerplay",
        "format_focus": "all",
        "suitable_roles": ["wicketkeeper_batter", "all"],
        "difficulty": "intermediate",
        "suggested_duration": "25 mins (30 seam feeds)",
        "title": "Standing-Back Pace Seam Wobble & Late-Swing Take",
        "objective": "Eliminate leg-side byes and late-swerving drops standing back to seam bowling.",
        "description": "Track wobbling and swinging deliveries past off and leg stumps using balanced lateral hop footwork.",
        "instructions": [
            "Track ball quietly through late swing off the pitch without locking knees.",
            "Drive inside foot across quickly on wide/leg-side balls so head finishes behind the ball.",
            "Keep wrists supple at impact to let fast deliveries pocket smoothly inside webbing.",
        ],
        "measurable_target": "Zero byes conceded across 30 fast/swinging feeds (>= 27 clean catches)",
        "measurable_completion_criteria": "Catch >= 90% cleanly behind stumps without dropping down-leg takes.",
    },
    {
        "drill_id": "wk_deflection_reaction_gloves",
        "skill_category": "wicketkeeping",
        "phase": "all",
        "format_focus": "all",
        "suitable_roles": ["wicketkeeper_batter", "all"],
        "difficulty": "advanced",
        "suggested_duration": "20 mins (24 edge deflections)",
        "title": "Glove-Only Inside-Edge Deflection Reaction Drill",
        "objective": "Convert sharp inside/outside edges standing up or back by keeping eyes on contact and delaying rising early.",
        "description": "React cleanly to unpredictable deflection-board or angled-bat edges across varying heights.",
        "instructions": [
            "Hold steady knee flex and neutral glove height pointing fingers down cleanly.",
            "Focus strictly on ball path off edge board rather than guessing side prior to strike.",
            "Record catches held vs cleanly parried vs missed across 24 feeds.",
        ],
        "measurable_target": "Hold >= 18 of 24 unpredictable deflection edges cleanly",
        "measurable_completion_criteria": "Convert >= 75% (18+/24) sharp edge deflections with clean balanced finish.",
    },
    # --- PRESSURE SITUATIONS (3 drills) ---
    {
        "drill_id": "press_chasing_target_over_simulation",
        "skill_category": "pressure",
        "phase": "death",
        "format_focus": "limited_overs",
        "suitable_roles": ["batter", "all_rounder", "wicketkeeper_batter", "all"],
        "difficulty": "advanced",
        "suggested_duration": "25 mins (3 x 12-run over chases)",
        "title": "Scoreboard Chase Countdown Target Simulation",
        "objective": "Sharpen calm decision-making and execution when required run rate rises sharply in the final two overs.",
        "description": "Simulate chasing 24 runs off 12 balls with realistic 1-wicket handicap consequences per scenario set.",
        "instructions": [
            "Set a strict live scoreboard tally before ball 1 (24 required from 12 balls; wicket adds 4-run penalty).",
            "Take 15 seconds between deliveries to execute exact pre-ball breathing reset and clear option commit.",
            "Review percentage of successful target completions across 4 scenario repeats.",
        ],
        "measurable_target": "Successfully complete >= 2 of 4 simulated high-RRR chases with positive net runs",
        "measurable_completion_criteria": "Win >= 2/4 high-pressure 12-ball simulations while keeping penalty outs <= 1.",
    },
    {
        "drill_id": "press_super_over_execution",
        "skill_category": "pressure",
        "phase": "death",
        "format_focus": "T20",
        "suitable_roles": ["bowler", "batter", "all_rounder", "wicketkeeper_batter", "all"],
        "difficulty": "advanced",
        "suggested_duration": "25 mins (4 x 6-ball Super Overs)",
        "title": "6-Ball Super-Over Margin Execution Drill",
        "objective": "Strengthen clarity under extreme single-over match pressure for both batters and death bowlers.",
        "description": "Execute head-to-head 6-ball Super Over contests alternating bowling defense (defend 10 runs) and batting chase roles.",
        "instructions": [
            "Nominate exact bowler plan and field placement before ball 1; no mid-ball hesitation.",
            "Enforce wide/no-ball extra double-penalty in simulation to reinforce calm precision.",
            "Debrief shot/ball commitment immediately after each 6-ball block.",
        ],
        "measurable_target": "Defend <= 10 runs (bowlers) or chase >= 11 runs (batters) in >= 3 of 4 Super Overs",
        "measurable_completion_criteria": "Hit execution success on >= 3 of 4 6-ball pressure blocks with zero unforced extras.",
    },
    {
        "drill_id": "press_collapse_rebuilding_pair",
        "skill_category": "pressure",
        "phase": "middle",
        "format_focus": "all",
        "suitable_roles": ["batter", "all_rounder", "wicketkeeper_batter", "all"],
        "difficulty": "intermediate",
        "suggested_duration": "30 mins (30-ball rebuild block)",
        "title": "Post-Wicket Cluster Rebuild & Partnership Consolidation",
        "objective": "Stabilize innings scoring tempo immediately after 2-3 quick wickets fall without stalling into boundary-free dots.",
        "description": "Begin 30-ball innings scenarios from '20/3' simulated match trouble prioritizing soft rotation and zero cluster wickets.",
        "instructions": [
            "First 12 balls emphasize risk-free straight bat judgment and quick single communication.",
            "Overs 3-5 balance steady rotation (>= 4 singles/over) with punishing clear bad balls only.",
            "Goal is zero wickets lost across first 24 deliveries while maintaining >= 5.5 RPO (white-ball) or calm session survival (red-ball).",
        ],
        "measurable_target": "Survive 30 balls without dismissal while maintaining >= 55% scoring-shot rate",
        "measurable_completion_criteria": "Complete 30-ball consolidation block unbeaten with <= 13 consecutive/total dot balls.",
    },
]


class CuratedDrill(BaseModel):
    """Structured technical skill drill definition (strictly non-medical)."""

    drill_id: str
    skill_category: str
    phase: str
    format_focus: str = "all"
    title: str
    description: str
    measurable_target: str
    suitable_roles: list[str] = Field(default_factory=lambda: ["all"])
    objective: str = ""
    instructions: list[str] = Field(default_factory=list)
    suggested_duration: str = "20-30 mins"
    difficulty: Literal["foundational", "intermediate", "advanced"] = "intermediate"
    measurable_completion_criteria: str = ""
    advice_type: Literal["evidence_backed", "curated_general"] = "curated_general"


class CoachingRecommendation(BaseModel):
    """Single coaching recommendation cleanly separating telemetry evidence from general guidance."""

    improvement_area: str
    skill_category: str
    phase: str
    supporting_evidence: dict[str, Any]
    suggested_drill: CuratedDrill
    measurable_target: str
    relevance_explanation: str
    is_low_sample: bool
    sample_warning: Optional[str] = None
    advice_type: Literal["evidence_backed", "curated_general"] = "evidence_backed"
    confidence_score: Optional[float] = None
    evidence_strength: Optional[str] = None


class PlayerCoachingPlan(BaseModel):
    """Backward-compatible coaching recommendation bundle powered by single-scan DNA context."""

    player_id: str
    player_name: str
    focus: str
    scope: str = "ipl"
    canonical_format: Optional[str] = None
    advice_type: str = "curated_general"
    disclaimer: str = COACHING_DISCLAIMER
    recommendations: list[CoachingRecommendation]
    provenance: ProvenanceInfo


class CoachGoalItem(BaseModel):
    """Quantitative short-term or long-term cricket skill goal grounded in player baseline."""

    goal_id: str
    skill_category: str
    metric_name: str
    title: str
    horizon: Literal["short_term", "long_term"]
    timeline_weeks: int
    baseline_value: float
    target_value: float
    measurement_unit: str
    direction: Literal["increase", "decrease"]
    rationale: str
    evidence_summary: dict[str, Any]
    confidence_score: float
    evidence_strength: str
    advice_type: Literal["evidence_backed", "curated_general"] = "evidence_backed"
    suggested_drill_id: str
    sqlite_goal_payload: dict[str, Any]


class CoachGoalsBundle(BaseModel):
    """Collection of measurable short-term and long-term coaching goals (suppressed on low samples)."""

    player_id: str
    player_name: str
    scope: str
    canonical_format: Optional[str] = None
    format_group: str
    gender: Optional[str] = None
    role: str
    data_status: Literal["available", "low_sample", "insufficient_data"]
    suppressed_reason: Optional[str] = None
    short_term_goals: list[CoachGoalItem]
    long_term_goals: list[CoachGoalItem]
    disclaimer: CoachingEpistemicDisclaimer = Field(default_factory=CoachingEpistemicDisclaimer)
    provenance: ProvenanceInfo


class RoadmapPrioritySkill(BaseModel):
    """Ranked training priority distinguishing telemetry-backed areas from general skill drills."""

    rank: int
    skill_category: str
    focus_area: str
    priority_level: Literal["high", "medium", "maintenance"]
    advice_type: Literal["evidence_backed", "curated_general"]
    evidence_basis: str
    confidence_score: float
    recommended_drill_ids: list[str]


class RoadmapMilestone(BaseModel):
    """Measurable milestone derived from generated coaching goals."""

    milestone_id: str
    horizon: Literal["short_term", "long_term"]
    target_week: int
    title: str
    metric_name: str
    baseline_value: float
    target_value: float
    unit: str
    completion_criteria: str


class ReassessmentCheckpoint(BaseModel):
    """Scheduled review gate combining Practice Tracker logs with upcoming match metrics."""

    checkpoint_week: int
    label: str
    metrics_to_review: list[str]
    practice_tracker_criteria: str
    match_sample_criteria: str


class PracticeProgressSummary(BaseModel):
    """Aggregated progress report computed from SQLite Practice Tracker records."""

    has_history: bool
    total_sessions: int
    total_duration_minutes: int
    total_entries: int
    sessions_by_type: dict[str, int]
    sessions_by_format: dict[str, int] = Field(default_factory=dict)
    skill_breakdown: dict[str, dict[str, Any]]
    goals_summary: dict[str, Any]
    recent_sessions: list[dict[str, Any]]
    provenance: ProvenanceInfo


class DevelopmentRoadmap(BaseModel):
    """Full personalized coaching development roadmap aligned with Module 8 Practice Tracker."""

    player_id: str
    player_name: str
    scope: str
    canonical_format: Optional[str] = None
    format_group: str
    gender: Optional[str] = None
    role: PlayerRoleClassification
    data_status: Literal["available", "low_sample", "insufficient_data"]
    suppressed_reason: Optional[str] = None
    priority_skills: list[RoadmapPrioritySkill]
    recommended_drills: list[CuratedDrill]
    measurable_milestones: list[RoadmapMilestone]
    reassessment_points: list[ReassessmentCheckpoint]
    weekly_practice_structure: list[dict[str, Any]]
    practice_tracker_alignment: Optional[PracticeProgressSummary] = None
    manual_inputs_needed: list[ManualCoachingInputPrompt]
    unsupported_telemetry: list[UnsupportedMetricNotice]
    disclaimer: CoachingEpistemicDisclaimer = Field(default_factory=CoachingEpistemicDisclaimer)
    provenance: ProvenanceInfo


def _opt_float(val: Any) -> Optional[float]:
    return None if val is None or pd.isna(val) else round(float(val), 2)


def _drill_by_id(drill_id: str, advice_type: Literal["evidence_backed", "curated_general"] = "curated_general") -> CuratedDrill:
    for d in CURATED_DRILLS:
        if d["drill_id"] == drill_id:
            payload = dict(d)
            payload["advice_type"] = advice_type
            return CuratedDrill(**payload)
    raise KeyError(f"Unknown curated drill_id: {drill_id}")


def list_curated_drills(
    skill_category: Optional[str] = None,
    phase: Optional[str] = None,
    format_focus: Optional[str] = None,
    role: Optional[str] = None,
    difficulty: Optional[str] = None,
) -> list[CuratedDrill]:
    """Return curated non-medical skill drills filtered by category, phase, format, role, or difficulty."""
    out = []
    for d in CURATED_DRILLS:
        if skill_category and d["skill_category"] != skill_category:
            continue
        if phase and d["phase"] != phase:
            continue
        if format_focus and d["format_focus"] != format_focus:
            continue
        if role and role != "all":
            roles = d.get("suitable_roles", ["all"])
            if role not in roles and "all" not in roles:
                continue
        if difficulty and d.get("difficulty") != difficulty:
            continue
        out.append(CuratedDrill(**d))
    return out


def _batting_recommendations_from_dna(
    bat_dna: BattingDNAProfile,
    fmt_group: str,
) -> list[CoachingRecommendation]:
    """Compute batting recommendations cleanly from cached BattingDNAProfile (0 extra scans)."""
    sp = bat_dna.scoring_profile
    bat_balls = int(sp.balls_faced.value or 0)
    bat_inns = int(sp.innings_batted.value or 0)
    runs = int(sp.total_runs.value or 0)
    if bat_inns == 0 and bat_balls == 0:
        return []

    min_gate = 45 if fmt_group == "ODI_LA" else (60 if fmt_group == "Test_FC" else 30)
    is_low = bat_balls < min_gate or bat_dna.data_status != "available"
    warning = (
        bat_dna.sample_warning
        or bat_dna.status_reason
        or (f"Low batting sample ({bat_balls} balls faced across {bat_inns} innings)." if is_low else None)
    )
    sr = _opt_float(sp.strike_rate.value)
    avg = _opt_float(sp.batting_average.value)
    dot_pct = _opt_float(sp.dot_ball_pct.value)
    bnd_pct = _opt_float(sp.boundary_pct.value)

    conf, ev_strength, _, _ = compute_confidence_score(
        observed_sample=bat_balls,
        minimum_gate=min_gate,
        high_target=min_gate * 8,
        effect_magnitude_norm=0.65 if not is_low else 0.25,
        recency_share=0.75,
    )

    recs: list[CoachingRecommendation] = []
    if fmt_group == "Test_FC":
        if avg is not None and avg < 32.0:
            drill = _drill_by_id("bat_red_ball_leave_defence", "evidence_backed")
            recs.append(
                CoachingRecommendation(
                    improvement_area="Red-ball dismissal control & crease occupation",
                    skill_category="batting",
                    phase="new_ball",
                    supporting_evidence={
                        "innings_batted": bat_inns,
                        "runs": runs,
                        "average": avg,
                        "strike_rate": sr,
                    },
                    suggested_drill=drill,
                    measurable_target=drill.measurable_target,
                    relevance_explanation=(
                        f"Observed red-ball average is {avg} across {bat_inns} innings; "
                        "new-ball channel judgment drills reinforce early-innings survival."
                    ),
                    is_low_sample=is_low,
                    sample_warning=warning,
                    advice_type="evidence_backed",
                    confidence_score=conf,
                    evidence_strength=ev_strength,
                )
            )
        if sr is not None and sr < 36.0:
            drill = _drill_by_id("bat_odi_middle_gears", "evidence_backed")
            recs.append(
                CoachingRecommendation(
                    improvement_area="Red-ball strike rotation & scoring outlets",
                    skill_category="batting",
                    phase="middle",
                    supporting_evidence={
                        "balls_faced": bat_balls,
                        "strike_rate": sr,
                        "dot_pct": dot_pct,
                    },
                    suggested_drill=drill,
                    measurable_target=drill.measurable_target,
                    relevance_explanation=(
                        f"Observed strike rate is {sr}; controlled single-manipulation drills help rotate strike "
                        "without high-risk strokes."
                    ),
                    is_low_sample=is_low,
                    sample_warning=warning,
                    advice_type="evidence_backed",
                    confidence_score=conf,
                    evidence_strength=ev_strength,
                )
            )
        if not recs:
            drill = _drill_by_id("bat_red_ball_leave_defence", "curated_general")
            recs.append(
                CoachingRecommendation(
                    improvement_area="Sustain Test/First-Class new-ball discipline",
                    skill_category="batting",
                    phase="new_ball",
                    supporting_evidence={
                        "runs": runs,
                        "average": avg,
                        "strike_rate": sr,
                    },
                    suggested_drill=drill,
                    measurable_target=drill.measurable_target,
                    relevance_explanation=(
                        "Observed red-ball metrics meet baseline benchmarks; channel-leave drills maintain consistency."
                    ),
                    is_low_sample=is_low,
                    sample_warning=warning,
                    advice_type="curated_general",
                    confidence_score=conf,
                    evidence_strength=ev_strength,
                )
            )
        return recs

    dot_thresh = 55.0 if fmt_group == "ODI_LA" else 38.0
    sr_thresh = 78.0 if fmt_group == "ODI_LA" else 125.0
    bnd_thresh = 8.0 if fmt_group == "ODI_LA" else 14.0
    death_sr_thresh = 110.0 if fmt_group == "ODI_LA" else 140.0

    if dot_pct is not None and dot_pct >= dot_thresh:
        drill = _drill_by_id("bat_strike_rotation", "evidence_backed")
        recs.append(
            CoachingRecommendation(
                improvement_area="High dot-ball percentage / strike rotation",
                skill_category="batting",
                phase="middle",
                supporting_evidence={
                    "balls_faced": bat_balls,
                    "dot_pct": dot_pct,
                    "strike_rate": sr,
                },
                suggested_drill=drill,
                measurable_target=drill.measurable_target,
                relevance_explanation=(
                    f"Observed dot-ball rate is {dot_pct}%, so gap-placement and single-rotation drills "
                    "target reducing consecutive scoreless deliveries."
                ),
                is_low_sample=is_low,
                sample_warning=warning,
                advice_type="evidence_backed",
                confidence_score=conf,
                evidence_strength=ev_strength,
            )
        )

    if (sr is not None and sr < sr_thresh) or (bnd_pct is not None and bnd_pct < bnd_thresh):
        drill = _drill_by_id("bat_odi_middle_gears" if fmt_group == "ODI_LA" else "bat_boundary_intent", "evidence_backed")
        recs.append(
            CoachingRecommendation(
                improvement_area="Boundary frequency & scoring tempo",
                skill_category="batting",
                phase=drill.phase,
                supporting_evidence={
                    "balls_faced": bat_balls,
                    "strike_rate": sr,
                    "boundary_ball_pct": bnd_pct,
                },
                suggested_drill=drill,
                measurable_target=drill.measurable_target,
                relevance_explanation=(
                    f"Observed strike rate ({sr}) or boundary rate ({bnd_pct}%) indicates room to develop "
                    "controlled scoring options."
                ),
                is_low_sample=is_low,
                sample_warning=warning,
                advice_type="evidence_backed",
                confidence_score=conf,
                evidence_strength=ev_strength,
            )
        )

    for ph in bat_dna.scoring_progression.phases:
        if ph.phase != "death" or ph.balls_faced <= 0:
            continue
        d_sr = _opt_float(ph.strike_rate)
        d_low = bool(ph.is_low_sample)
        d_warn = ph.sample_warning
        if d_sr is not None and d_sr < death_sr_thresh:
            d_conf, d_ev, _, _ = compute_confidence_score(
                observed_sample=ph.balls_faced,
                minimum_gate=12,
                high_target=90,
                effect_magnitude_norm=0.60 if not d_low else 0.25,
                recency_share=0.75,
            )
            drill = _drill_by_id("bat_death_finishing", "evidence_backed")
            recs.append(
                CoachingRecommendation(
                    improvement_area="Death-overs scoring acceleration",
                    skill_category="batting",
                    phase="death",
                    supporting_evidence={
                        "phase": "death",
                        "balls_faced": ph.balls_faced,
                        "strike_rate": d_sr,
                    },
                    suggested_drill=drill,
                    measurable_target=drill.measurable_target,
                    relevance_explanation=(
                        f"Death-phase strike rate is {d_sr} across {ph.balls_faced} balls; "
                        "yorker/slower-ball finishing drills build late-innings scoring range."
                    ),
                    is_low_sample=d_low,
                    sample_warning=d_warn,
                    advice_type="evidence_backed",
                    confidence_score=d_conf,
                    evidence_strength=d_ev,
                )
            )

    if not recs:
        drill = _drill_by_id("bat_odi_middle_gears" if fmt_group == "ODI_LA" else "bat_powerplay_shape", "curated_general")
        recs.append(
            CoachingRecommendation(
                improvement_area="Maintain scoring tempo and consistency",
                skill_category="batting",
                phase=drill.phase,
                supporting_evidence={
                    "runs": runs,
                    "balls_faced": bat_balls,
                    "strike_rate": sr,
                    "dot_pct": dot_pct,
                },
                suggested_drill=drill,
                measurable_target=drill.measurable_target,
                relevance_explanation=(
                    "Overall batting rates meet baseline benchmarks; scenario drills help maintain timing and shot selection."
                ),
                is_low_sample=is_low,
                sample_warning=warning,
                advice_type="curated_general",
                confidence_score=conf,
                evidence_strength=ev_strength,
            )
        )
    return recs


def _bowling_recommendations_from_dna(
    bowl_dna: BowlingDNAProfile,
    fmt_group: str,
) -> list[CoachingRecommendation]:
    """Compute bowling recommendations cleanly from cached BowlingDNAProfile (0 extra scans)."""
    bp = bowl_dna.bowling_profile
    lb = int(bp.legal_balls.value or 0)
    inns = int(bowl_dna.consistency_profile.innings_bowled or 0)
    if lb == 0 and inns == 0:
        return []

    min_gate = 48 if fmt_group == "ODI_LA" else (60 if fmt_group == "Test_FC" else 24)
    is_low = lb < min_gate or bowl_dna.data_status != "available"
    warning = (
        bowl_dna.sample_warning
        or bowl_dna.status_reason
        or (f"Low bowling sample ({lb} legal balls across {inns} innings)." if is_low else None)
    )
    econ = _opt_float(bp.economy_rate.value)
    dot_pct = _opt_float(bp.dot_ball_pct.value)
    bowl_sr = _opt_float(bp.bowling_strike_rate.value)
    wickets = int(bp.wickets.value or 0)
    overs_str = str(bp.overs.value or "0.0")
    ex = bp.extras_breakdown
    extras_cnt = int(ex.wides + ex.noballs)
    extras_rate = round((extras_cnt / lb) * 100.0, 2) if lb > 0 else 0.0

    conf, ev_strength, _, _ = compute_confidence_score(
        observed_sample=lb,
        minimum_gate=min_gate,
        high_target=min_gate * 8,
        effect_magnitude_norm=0.65 if not is_low else 0.25,
        recency_share=0.75,
    )

    recs: list[CoachingRecommendation] = []
    if fmt_group == "Test_FC":
        if (econ is not None and econ >= 3.6) or (bowl_sr is not None and bowl_sr >= 68.0):
            drill = _drill_by_id("bowl_long_spell_corridor", "evidence_backed")
            recs.append(
                CoachingRecommendation(
                    improvement_area="Red-ball channel discipline & strike rate",
                    skill_category="bowling",
                    phase="new_ball",
                    supporting_evidence={
                        "legal_balls": lb,
                        "economy": econ,
                        "bowling_strike_rate": bowl_sr,
                        "wickets": wickets,
                    },
                    suggested_drill=drill,
                    measurable_target=drill.measurable_target,
                    relevance_explanation=(
                        f"Observed economy ({econ}) or bowling SR ({bowl_sr}) suggests multi-spell channel accuracy drills."
                    ),
                    is_low_sample=is_low,
                    sample_warning=warning,
                    advice_type="evidence_backed",
                    confidence_score=conf,
                    evidence_strength=ev_strength,
                )
            )
        if extras_rate >= 3.0:
            drill = _drill_by_id("bowl_extras_control", "evidence_backed")
            recs.append(
                CoachingRecommendation(
                    improvement_area="Reducing no-balls and wide extras in long spells",
                    skill_category="bowling",
                    phase="all",
                    supporting_evidence={"legal_balls": lb, "wides": ex.wides, "noballs": ex.noballs},
                    suggested_drill=drill,
                    measurable_target=drill.measurable_target,
                    relevance_explanation=(
                        f"Recorded {extras_cnt} wides/no-balls across {overs_str} overs ({extras_rate}% rate)."
                    ),
                    is_low_sample=is_low,
                    sample_warning=warning,
                    advice_type="evidence_backed",
                    confidence_score=conf,
                    evidence_strength=ev_strength,
                )
            )
        if not recs:
            drill = _drill_by_id("bowl_long_spell_corridor", "curated_general")
            recs.append(
                CoachingRecommendation(
                    improvement_area="Sustain Test/First-Class spell accuracy",
                    skill_category="bowling",
                    phase="new_ball",
                    supporting_evidence={"wickets": wickets, "overs": overs_str, "economy": econ},
                    suggested_drill=drill,
                    measurable_target=drill.measurable_target,
                    relevance_explanation="Overall red-ball bowling metrics meet baseline benchmarks.",
                    is_low_sample=is_low,
                    sample_warning=warning,
                    advice_type="curated_general",
                    confidence_score=conf,
                    evidence_strength=ev_strength,
                )
            )
        return recs

    dot_thresh = 48.0 if fmt_group == "ODI_LA" else 33.0
    econ_thresh = 6.0 if fmt_group == "ODI_LA" else 8.5
    death_econ_thresh = 7.5 if fmt_group == "ODI_LA" else 9.5

    if (dot_pct is not None and dot_pct < dot_thresh) or (econ is not None and econ >= econ_thresh):
        drill = _drill_by_id("bowl_dot_channel", "evidence_backed")
        recs.append(
            CoachingRecommendation(
                improvement_area="Run containment & dot-ball pressure",
                skill_category="bowling",
                phase="all",
                supporting_evidence={
                    "legal_balls": lb,
                    "economy": econ,
                    "dot_pct": dot_pct,
                },
                suggested_drill=drill,
                measurable_target=drill.measurable_target,
                relevance_explanation=(
                    f"Observed economy is {econ} with {dot_pct}% dot balls; corridor target bowling reinforces consistent length."
                ),
                is_low_sample=is_low,
                sample_warning=warning,
                advice_type="evidence_backed",
                confidence_score=conf,
                evidence_strength=ev_strength,
            )
        )

    if extras_rate >= 5.0:
        drill = _drill_by_id("bowl_extras_control", "evidence_backed")
        recs.append(
            CoachingRecommendation(
                improvement_area="Reducing wides and no-ball extras",
                skill_category="bowling",
                phase="all",
                supporting_evidence={
                    "legal_balls": lb,
                    "wides": ex.wides,
                    "noballs": ex.noballs,
                    "extras_per_100_legal_balls": extras_rate,
                },
                suggested_drill=drill,
                measurable_target=drill.measurable_target,
                relevance_explanation=(
                    f"Recorded {extras_cnt} wides/no-balls in {overs_str} overs ({extras_rate}% rate); "
                    "crease-marker target drills help tighten line and front-foot control."
                ),
                is_low_sample=is_low,
                sample_warning=warning,
                advice_type="evidence_backed",
                confidence_score=conf,
                evidence_strength=ev_strength,
            )
        )

    for ph in bowl_dna.phase_analysis:
        if ph.phase != "death" or ph.legal_balls <= 0:
            continue
        d_econ = _opt_float(ph.economy)
        d_low = bool(ph.is_low_sample)
        d_warn = ph.sample_warning
        if d_econ is not None and d_econ >= death_econ_thresh:
            d_conf, d_ev, _, _ = compute_confidence_score(
                observed_sample=ph.legal_balls,
                minimum_gate=12,
                high_target=90,
                effect_magnitude_norm=0.60 if not d_low else 0.25,
                recency_share=0.75,
            )
            drill = _drill_by_id("bowl_death_yorker", "evidence_backed")
            recs.append(
                CoachingRecommendation(
                    improvement_area="Death-overs economy & yorker execution",
                    skill_category="bowling",
                    phase="death",
                    supporting_evidence={
                        "phase": "death",
                        "legal_balls": ph.legal_balls,
                        "economy": d_econ,
                    },
                    suggested_drill=drill,
                    measurable_target=drill.measurable_target,
                    relevance_explanation=(
                        f"Death-phase economy is {d_econ} across {ph.overs} overs; "
                        "wide-yorker and slower-ball spot drills target boundary prevention."
                    ),
                    is_low_sample=d_low,
                    sample_warning=d_warn,
                    advice_type="evidence_backed",
                    confidence_score=d_conf,
                    evidence_strength=d_ev,
                )
            )

    if not recs:
        drill = _drill_by_id("bowl_powerplay_control", "curated_general")
        recs.append(
            CoachingRecommendation(
                improvement_area="Maintain new-ball / phase bowling control",
                skill_category="bowling",
                phase="powerplay",
                supporting_evidence={
                    "wickets": wickets,
                    "overs": overs_str,
                    "economy": econ,
                },
                suggested_drill=drill,
                measurable_target=drill.measurable_target,
                relevance_explanation=(
                    "Overall bowling metrics meet baseline benchmarks; target-line drills sustain accuracy."
                ),
                is_low_sample=is_low,
                sample_warning=warning,
                advice_type="curated_general",
                confidence_score=conf,
                evidence_strength=ev_strength,
            )
        )
    return recs


def build_player_coaching(
    player_id: str,
    focus: str = "all",
    season: Optional[str] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str] = None,
    format_group: Optional[str] = None,
    gender: Optional[str] = None,
    competition: Optional[str] = None,
    competition_tier: Optional[str] = None,
    team_type: Optional[str] = None,
    include_domestic: Optional[bool] = None,
) -> PlayerCoachingPlan:
    """Single-scan rule-based coaching recommendations reusing Module 2 PlayerDNAContext."""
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
    ctx = load_player_dna_context(
        player_id=player_id,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        use_cache=True,
    )
    if ctx.players_lookup.empty:
        raise AppHTTPException(
            status_code=404,
            code="PLAYER_NOT_FOUND",
            message=f"Player '{player_id}' was not found.",
        )
    eff_group = format_group or (FORMAT_TO_GROUP.get(canonical_format) if canonical_format else None)
    if eff_group is None:
        eff_group = ctx.present_format_groups[0] if len(ctx.present_format_groups) == 1 else "T20"

    player_name = str(ctx.players_lookup.iloc[0]["name"]) if not ctx.players_lookup.empty else player_id
    recs: list[CoachingRecommendation] = []

    if focus in ("all", "batting") and not ctx.bat_df.empty:
        bat_dna, _, _ = build_batting_dna_profile(
            player_id=player_id,
            scope=scope,
            canonical_format=canonical_format,
            format_group=format_group or (eff_group if (canonical_format is None and len(ctx.present_format_groups) > 1) else None),
            gender=gender or (ctx.present_genders[0] if len(ctx.present_genders) > 1 else None),
            competition=competition,
            competition_tier=competition_tier,
            team_type=team_type,
            include_domestic=include_domestic,
            season=season,
            use_cache=True,
        )
        recs.extend(_batting_recommendations_from_dna(bat_dna, eff_group))

    if focus in ("all", "bowling") and not ctx.bowl_df.empty:
        bowl_dna, _, _ = build_bowling_dna_profile(
            player_id=player_id,
            scope=scope,
            canonical_format=canonical_format,
            format_group=format_group or (eff_group if (canonical_format is None and len(ctx.present_format_groups) > 1) else None),
            gender=gender or (ctx.present_genders[0] if len(ctx.present_genders) > 1 else None),
            competition=competition,
            competition_tier=competition_tier,
            team_type=team_type,
            include_domestic=include_domestic,
            season=season,
            use_cache=True,
        )
        recs.extend(_bowling_recommendations_from_dna(bowl_dna, eff_group))

    return PlayerCoachingPlan(
        player_id=player_id,
        player_name=player_name,
        focus=focus,
        scope=prov_scope,
        canonical_format=canonical_format,
        recommendations=recs,
        provenance=load_provenance(prov_scope),
    )


def _make_goal_item(
    *,
    goal_id: str,
    skill_category: str,
    metric_name: str,
    title: str,
    horizon: Literal["short_term", "long_term"],
    baseline: float,
    target: float,
    unit: str,
    direction: Literal["increase", "decrease"],
    rationale: str,
    evidence_summary: dict[str, Any],
    confidence_score: float,
    evidence_strength: str,
    suggested_drill_id: str,
    advice_type: Literal["evidence_backed", "curated_general"] = "evidence_backed",
) -> CoachGoalItem:
    weeks = 4 if horizon == "short_term" else 12
    start_str = date.today().isoformat()
    deadline_str = (date.today() + timedelta(days=weeks * 7)).isoformat()
    b_r = round(float(baseline), 2)
    t_r = round(float(target), 2)
    return CoachGoalItem(
        goal_id=goal_id,
        skill_category=skill_category,
        metric_name=metric_name,
        title=title,
        horizon=horizon,
        timeline_weeks=weeks,
        baseline_value=b_r,
        target_value=t_r,
        measurement_unit=unit,
        direction=direction,
        rationale=rationale,
        evidence_summary=evidence_summary,
        confidence_score=confidence_score,
        evidence_strength=evidence_strength,
        advice_type=advice_type,
        suggested_drill_id=suggested_drill_id,
        sqlite_goal_payload={
            "title": title,
            "description": rationale,
            "goal_category": skill_category,
            "target_value": t_r,
            "current_value": b_r,
            "unit": unit,
            "start_date": start_str,
            "target_date": deadline_str,
            "status": "active",
        },
    )


def generate_coach_goals(
    assessment: PersonalPlayerAssessment,
) -> CoachGoalsBundle:
    """Generate measurable short-term and long-term goals from validated player baselines & cohorts."""
    role = assessment.role_classification.role
    fmt_group = assessment.format_group
    if role == "insufficient_data" or assessment.data_status == "insufficient_data":
        return CoachGoalsBundle(
            player_id=assessment.player_id,
            player_name=assessment.player_name,
            scope=assessment.scope,
            canonical_format=assessment.canonical_format,
            format_group=fmt_group,
            gender=assessment.gender,
            role=role,
            data_status="insufficient_data",
            suppressed_reason=(
                "Quantitative targets are suppressed because observed match participation falls below "
                f"minimum sample thresholds for {fmt_group}."
            ),
            short_term_goals=[],
            long_term_goals=[],
            provenance=assessment.provenance,
        )

    short_goals: list[CoachGoalItem] = []
    long_goals: list[CoachGoalItem] = []

    comp_map = {
        c["metric_key"]: c
        for c in assessment.statistical_inference.get("cohort_comparisons", [])
        if c.get("player_value") is not None
    }
    bat = assessment.measured_performance.get("batting", {})
    bowl = assessment.measured_performance.get("bowling", {})

    bat_balls = int(bat.get("balls_faced") or 0)
    bowl_lb = int(bowl.get("legal_balls") or 0)
    conf_base = assessment.role_classification.confidence_score
    ev_str = "strong" if conf_base >= 70.0 else ("moderate" if conf_base >= 45.0 else "weak")

    # 1. Batting goals (eligible for batters, wicketkeeper-batters, and all-rounders)
    if bat_balls >= (60 if fmt_group == "Test_FC" else (45 if fmt_group == "ODI_LA" else 30)):
        dot = bat.get("dot_pct")
        sr = bat.get("strike_rate")
        avg = bat.get("average")

        if dot is not None:
            dot_f = float(dot)
            floor_dot = 50.0 if fmt_group == "Test_FC" else (34.0 if fmt_group == "ODI_LA" else 18.0)
            c_dot = comp_map.get("batting_dot_pct", {})
            c_mean = c_dot.get("cohort_mean")
            st_target = max(floor_dot, dot_f - (3.5 if dot_f > floor_dot + 8.0 else 1.5))
            lt_target = max(floor_dot, min(dot_f - 3.0, float(c_mean) if c_mean and float(c_mean) < dot_f else dot_f - 5.5))
            if st_target < dot_f:
                short_goals.append(
                    _make_goal_item(
                        goal_id="goal_bat_dot_pct_st",
                        skill_category="batting",
                        metric_name="batting_dot_pct",
                        title=f"Reduce {fmt_group} Batting Dot-Ball Pressure",
                        horizon="short_term",
                        baseline=dot_f,
                        target=st_target,
                        unit="pct",
                        direction="decrease",
                        rationale=f"Observed dot-ball percentage is {dot_f:.2f}% across {bat_balls} balls faced.",
                        evidence_summary={"balls_faced": bat_balls, "cohort_mean": c_mean},
                        confidence_score=conf_base,
                        evidence_strength=ev_str,
                        suggested_drill_id="bat_strike_rotation",
                    )
                )
                long_goals.append(
                    _make_goal_item(
                        goal_id="goal_bat_dot_pct_lt",
                        skill_category="batting",
                        metric_name="batting_dot_pct",
                        title=f"Sustain Lower {fmt_group} Dot-Ball Percentage Over Season",
                        horizon="long_term",
                        baseline=dot_f,
                        target=lt_target,
                        unit="pct",
                        direction="decrease",
                        rationale=f"Target long-term rotation benchmark anchored to {fmt_group} peer baseline ({c_mean or 'player baseline'}%).",
                        evidence_summary={"balls_faced": bat_balls, "cohort_mean": c_mean},
                        confidence_score=conf_base,
                        evidence_strength=ev_str,
                        suggested_drill_id="bat_strike_rotation",
                    )
                )

        if fmt_group == "Test_FC" and avg is not None:
            avg_f = float(avg)
            c_avg = comp_map.get("batting_average", {}).get("cohort_mean")
            st_avg = avg_f + (3.5 if avg_f < 35.0 else 2.0)
            lt_avg = max(st_avg + 2.5, float(c_avg) if c_avg and float(c_avg) > avg_f else avg_f + 5.5)
            short_goals.append(
                _make_goal_item(
                    goal_id="goal_bat_red_avg_st",
                    skill_category="batting",
                    metric_name="batting_average",
                    title="Increase Red-Ball Batting Average Through Channel Discipline",
                    horizon="short_term",
                    baseline=avg_f,
                    target=st_avg,
                    unit="runs/dismissal",
                    direction="increase",
                    rationale=f"Observed average is {avg_f:.2f} across {bat.get('innings', 0)} innings.",
                    evidence_summary={"innings": bat.get("innings", 0), "cohort_mean": c_avg},
                    confidence_score=conf_base,
                    evidence_strength=ev_str,
                    suggested_drill_id="bat_red_ball_leave_defence",
                )
            )
            long_goals.append(
                _make_goal_item(
                    goal_id="goal_bat_red_avg_lt",
                    skill_category="batting",
                    metric_name="batting_average",
                    title="Long-Term Red-Ball Consistency & Big-Innings Conversion",
                    horizon="long_term",
                    baseline=avg_f,
                    target=lt_avg,
                    unit="runs/dismissal",
                    direction="increase",
                    rationale="Extend new-ball leave discipline into conversion benchmarks.",
                    evidence_summary={"innings": bat.get("innings", 0), "cohort_mean": c_avg},
                    confidence_score=conf_base,
                    evidence_strength=ev_str,
                    suggested_drill_id="bat_red_ball_leave_defence",
                )
            )
        elif sr is not None:
            sr_f = float(sr)
            c_sr = comp_map.get("batting_strike_rate", {}).get("cohort_mean")
            delta_st = 6.5 if fmt_group == "T20" else 4.0
            delta_lt = 13.0 if fmt_group == "T20" else 8.0
            st_sr = sr_f + delta_st
            lt_sr = max(st_sr + 3.0, float(c_sr) if c_sr and float(c_sr) > sr_f else sr_f + delta_lt)
            short_goals.append(
                _make_goal_item(
                    goal_id="goal_bat_sr_st",
                    skill_category="batting",
                    metric_name="batting_strike_rate",
                    title=f"Lift {fmt_group} Batting Strike Rate",
                    horizon="short_term",
                    baseline=sr_f,
                    target=st_sr,
                    unit="runs/100 balls",
                    direction="increase",
                    rationale=f"Observed strike rate is {sr_f:.2f} over {bat_balls} balls.",
                    evidence_summary={"balls_faced": bat_balls, "cohort_mean": c_sr},
                    confidence_score=conf_base,
                    evidence_strength=ev_str,
                    suggested_drill_id="bat_boundary_intent" if fmt_group == "T20" else "bat_odi_middle_gears",
                )
            )
            long_goals.append(
                _make_goal_item(
                    goal_id="goal_bat_sr_lt",
                    skill_category="batting",
                    metric_name="batting_strike_rate",
                    title=f"Season {fmt_group} Scoring Tempo Target",
                    horizon="long_term",
                    baseline=sr_f,
                    target=lt_sr,
                    unit="runs/100 balls",
                    direction="increase",
                    rationale="Combine boundary intent and rotation across middle and death phases.",
                    evidence_summary={"balls_faced": bat_balls, "cohort_mean": c_sr},
                    confidence_score=conf_base,
                    evidence_strength=ev_str,
                    suggested_drill_id="bat_death_finishing",
                )
            )

    # 2. Bowling goals (eligible for bowlers and all-rounders)
    if bowl_lb >= (60 if fmt_group == "Test_FC" else (48 if fmt_group == "ODI_LA" else 24)):
        econ = bowl.get("economy")
        bowl_dot = bowl.get("dot_pct")
        if econ is not None:
            econ_f = float(econ)
            floor_econ = 2.3 if fmt_group == "Test_FC" else (4.1 if fmt_group == "ODI_LA" else 5.8)
            c_econ = comp_map.get("bowling_economy", {}).get("cohort_mean")
            step_st = 0.20 if fmt_group == "Test_FC" else 0.40
            step_lt = 0.40 if fmt_group == "Test_FC" else 0.80
            st_econ = max(floor_econ, econ_f - step_st)
            lt_econ = max(floor_econ, min(st_econ - 0.15, float(c_econ) if c_econ and float(c_econ) < econ_f else econ_f - step_lt))
            if st_econ < econ_f:
                short_goals.append(
                    _make_goal_item(
                        goal_id="goal_bowl_econ_st",
                        skill_category="bowling",
                        metric_name="bowling_economy",
                        title=f"Tighten {fmt_group} Bowling Economy Rate",
                        horizon="short_term",
                        baseline=econ_f,
                        target=st_econ,
                        unit="runs/over",
                        direction="decrease",
                        rationale=f"Observed economy is {econ_f:.2f} RPO across {bowl_lb} legal balls.",
                        evidence_summary={"legal_balls": bowl_lb, "cohort_mean": c_econ},
                        confidence_score=conf_base,
                        evidence_strength=ev_str,
                        suggested_drill_id="bowl_long_spell_corridor" if fmt_group == "Test_FC" else "bowl_dot_channel",
                    )
                )
                long_goals.append(
                    _make_goal_item(
                        goal_id="goal_bowl_econ_lt",
                        skill_category="bowling",
                        metric_name="bowling_economy",
                        title=f"Long-Term {fmt_group} Run-Containment Benchmark",
                        horizon="long_term",
                        baseline=econ_f,
                        target=lt_econ,
                        unit="runs/over",
                        direction="decrease",
                        rationale="Sustain tight channel accuracy and phase variations over extended fixtures.",
                        evidence_summary={"legal_balls": bowl_lb, "cohort_mean": c_econ},
                        confidence_score=conf_base,
                        evidence_strength=ev_str,
                        suggested_drill_id="bowl_death_yorker" if fmt_group != "Test_FC" else "bowl_long_spell_corridor",
                    )
                )

        if bowl_dot is not None:
            bdot_f = float(bowl_dot)
            ceil_dot = 82.0 if fmt_group == "Test_FC" else (65.0 if fmt_group == "ODI_LA" else 55.0)
            st_bdot = min(ceil_dot, bdot_f + 3.0)
            lt_bdot = min(ceil_dot, bdot_f + 6.0)
            if st_bdot > bdot_f:
                short_goals.append(
                    _make_goal_item(
                        goal_id="goal_bowl_dot_st",
                        skill_category="bowling",
                        metric_name="bowling_dot_pct",
                        title="Increase Bowling Dot-Ball Pressure Percentage",
                        horizon="short_term",
                        baseline=bdot_f,
                        target=st_bdot,
                        unit="pct",
                        direction="increase",
                        rationale=f"Observed bowling dot-ball percentage is {bdot_f:.2f}%.",
                        evidence_summary={"legal_balls": bowl_lb},
                        confidence_score=conf_base,
                        evidence_strength=ev_str,
                        suggested_drill_id="bowl_dot_channel",
                    )
                )
                long_goals.append(
                    _make_goal_item(
                        goal_id="goal_bowl_dot_lt",
                        skill_category="bowling",
                        metric_name="bowling_dot_pct",
                        title="Long-Term Dot-Ball Channel Control",
                        horizon="long_term",
                        baseline=bdot_f,
                        target=lt_bdot,
                        unit="pct",
                        direction="increase",
                        rationale="Build repeatable top-of-off corridor hit rates across spells.",
                        evidence_summary={"legal_balls": bowl_lb},
                        confidence_score=conf_base,
                        evidence_strength=ev_str,
                        suggested_drill_id="bowl_middle_variations",
                    )
                )

        extras_pct = round(((int(bowl.get("wides") or 0) + int(bowl.get("noballs") or 0)) / float(bowl_lb)) * 100.0, 2)
        if extras_pct >= 3.5:
            short_goals.append(
                _make_goal_item(
                    goal_id="goal_bowl_extras_st",
                    skill_category="discipline",
                    metric_name="extras_per_100_legal_balls",
                    title="Cut Wides & No-Balls Per 100 Legal Balls",
                    horizon="short_term",
                    baseline=extras_pct,
                    target=max(1.0, round(extras_pct * 0.72, 2)),
                    unit="pct",
                    direction="decrease",
                    rationale=f"Observed extras rate is {extras_pct:.2f}% across {bowl_lb} legal balls.",
                    evidence_summary={"wides": bowl.get("wides"), "noballs": bowl.get("noballs")},
                    confidence_score=conf_base,
                    evidence_strength=ev_str,
                    suggested_drill_id="bowl_extras_control",
                )
            )

    return CoachGoalsBundle(
        player_id=assessment.player_id,
        player_name=assessment.player_name,
        scope=assessment.scope,
        canonical_format=assessment.canonical_format,
        format_group=fmt_group,
        gender=assessment.gender,
        role=role,
        data_status=assessment.data_status,
        short_term_goals=short_goals[:5],
        long_term_goals=long_goals[:5],
        provenance=assessment.provenance,
    )


def _select_drill_id_for_weakness(metric_key: str, category: str, fmt_group: str) -> str:
    mk = metric_key.lower()
    if "death" in mk and category == "batting":
        return "bat_death_finishing"
    if "death" in mk and category == "bowling":
        return "bowl_death_yorker"
    if "powerplay" in mk and category == "batting":
        return "bat_powerplay_shape"
    if "powerplay" in mk and category == "bowling":
        return "bowl_powerplay_control"
    if "early_entry" in mk or ("average" in mk and fmt_group == "Test_FC"):
        return "bat_red_ball_leave_defence"
    if "dot_pct" in mk and category == "batting":
        return "bat_strike_rotation"
    if "strike_rate" in mk or "boundary" in mk:
        return "bat_odi_middle_gears" if fmt_group == "ODI_LA" else ("bat_red_ball_leave_defence" if fmt_group == "Test_FC" else "bat_boundary_intent")
    if "extras" in mk:
        return "bowl_extras_control"
    if category == "bowling":
        return "bowl_long_spell_corridor" if fmt_group == "Test_FC" else "bowl_dot_channel"
    if category == "wicketkeeping":
        return "wk_standing_up_gather"
    if category == "fielding":
        return "field_high_catch_tracking"
    return "press_chasing_target_over_simulation"


def build_development_roadmap(
    assessment: PersonalPlayerAssessment,
    *,
    practice_db_path: Optional[Path] = None,
) -> DevelopmentRoadmap:
    """Build ranked priority skills, drill plan, milestones, and reassessment gates from assessment."""
    goals_bundle = generate_coach_goals(assessment)
    role = assessment.role_classification.role
    fmt_group = assessment.format_group

    priorities: list[RoadmapPrioritySkill] = []
    chosen_drills: dict[str, CuratedDrill] = {}

    # 1. Telemetry-backed weakness priorities first (`evidence_backed`)
    for wk in assessment.weaknesses:
        d_id = _select_drill_id_for_weakness(wk.metric_key, wk.category, fmt_group)
        if d_id not in chosen_drills:
            chosen_drills[d_id] = _drill_by_id(d_id, advice_type="evidence_backed")
        priorities.append(
            RoadmapPrioritySkill(
                rank=len(priorities) + 1,
                skill_category=wk.category,
                focus_area=wk.title,
                priority_level="high" if wk.confidence_score >= 55.0 else "medium",
                advice_type="evidence_backed",
                evidence_basis=wk.summary,
                confidence_score=wk.confidence_score,
                recommended_drill_ids=[d_id],
            )
        )

    # 2. Matchup-backed priority (where applicable)
    if assessment.matchup_vulnerabilities:
        top_m = assessment.matchup_vulnerabilities[0]
        m_drill = "press_chasing_target_over_simulation" if top_m.duel_role == "vs_bowler" else "bowl_middle_variations"
        if m_drill not in chosen_drills:
            chosen_drills[m_drill] = _drill_by_id(m_drill, advice_type="evidence_backed")
        priorities.append(
            RoadmapPrioritySkill(
                rank=len(priorities) + 1,
                skill_category="matchup",
                focus_area=f"Tactical Adaptation ({top_m.opponent_name})",
                priority_level="medium",
                advice_type="evidence_backed",
                evidence_basis=top_m.summary,
                confidence_score=top_m.confidence_score,
                recommended_drill_ids=[m_drill],
            )
        )

    # 3. Role-specific curated general skill additions (e.g., wicketkeeping, fielding, pressure)
    role_general_drills: list[tuple[str, str, str]] = [
        ("fielding", "Safe Aerial & Ring Fielding Standards", "field_high_catch_tracking"),
    ]
    if role == "wicketkeeper_batter":
        role_general_drills.insert(0, ("wicketkeeping", "Wicketkeeping Glovework (Spin & Seam)", "wk_standing_up_gather"))
        role_general_drills.append(("wicketkeeping", "Edge Deflection Reaction Consistency", "wk_deflection_reaction_gloves"))
    elif role == "all_rounder":
        role_general_drills.append(("pressure", "Dual-Role Transition & Chase Execution", "press_chasing_target_over_simulation"))
    elif role == "bowler":
        role_general_drills.append(("pressure", "Closing Overs Defense Execution", "press_super_over_execution"))
    else:
        role_general_drills.append(("pressure", "Rebuild & Target-Chase Composure", "press_collapse_rebuilding_pair"))

    for cat, area, d_id in role_general_drills:
        if d_id not in chosen_drills:
            chosen_drills[d_id] = _drill_by_id(d_id, advice_type="curated_general")
        priorities.append(
            RoadmapPrioritySkill(
                rank=len(priorities) + 1,
                skill_category=cat,
                focus_area=area,
                priority_level="maintenance",
                advice_type="curated_general",
                evidence_basis=(
                    f"Curated general skill block recommended for {role} role; delivery telemetry lacks "
                    "dropped catches, ground fielding saves, and biomechanical cues."
                ),
                confidence_score=40.0,
                recommended_drill_ids=[d_id],
            )
        )

    milestones = [
        RoadmapMilestone(
            milestone_id=g.goal_id,
            horizon=g.horizon,
            target_week=g.timeline_weeks,
            title=g.title,
            metric_name=g.metric_name,
            baseline_value=g.baseline_value,
            target_value=g.target_value,
            unit=g.measurement_unit,
            completion_criteria=(
                f"Reach {g.target_value} {g.measurement_unit} (from {g.baseline_value} baseline) "
                f"with >= 3 supporting Practice Tracker logs for {g.suggested_drill_id}."
            ),
        )
        for g in (goals_bundle.short_term_goals + goals_bundle.long_term_goals)
    ]

    reassessment_points = [
        ReassessmentCheckpoint(
            checkpoint_week=4,
            label="Week 4 Short-Term Skill Review",
            metrics_to_review=[g.metric_name for g in goals_bundle.short_term_goals] or ["execution_rating", "session_consistency"],
            practice_tracker_criteria="Log >= 6 focused drill sessions across Week 1-4 in SQLite Practice Tracker.",
            match_sample_criteria=f"Accumulate fresh competitive {fmt_group} deliveries before recalculating Z-scores.",
        ),
        ReassessmentCheckpoint(
            checkpoint_week=12,
            label="Week 12 Full Telemetry Re-Assessment",
            metrics_to_review=[g.metric_name for g in goals_bundle.long_term_goals] or ["cohort_z_score", "phase_execution"],
            practice_tracker_criteria="Review Practice Tracker skill execution trend and completed User Goals.",
            match_sample_criteria=f"Compare updated season {fmt_group} cohort percentile and phase breakdown.",
        ),
    ]

    weekly_structure = [
        {
            "block": "Core Priority Technical Block (2 sessions/week)",
            "focus": priorities[0].focus_area if priorities else "Primary skill foundation",
            "drill_ids": priorities[0].recommended_drill_ids if priorities else ["bat_strike_rotation"],
            "advice_type": priorities[0].advice_type if priorities else "curated_general",
            "suggested_minutes": 45,
        },
        {
            "block": "Secondary & Scenario Pressure Block (1-2 sessions/week)",
            "focus": priorities[1].focus_area if len(priorities) > 1 else "Match scenario pressure",
            "drill_ids": priorities[1].recommended_drill_ids if len(priorities) > 1 else ["press_chasing_target_over_simulation"],
            "advice_type": priorities[1].advice_type if len(priorities) > 1 else "curated_general",
            "suggested_minutes": 35,
        },
        {
            "block": "General Fielding / Keeping Maintenance (1 session/week)",
            "focus": "Fielding/keeping readiness",
            "drill_ids": ["wk_standing_up_gather" if role == "wicketkeeper_batter" else "field_high_catch_tracking"],
            "advice_type": "curated_general",
            "suggested_minutes": 25,
        },
    ]

    practice_summary = build_practice_progress(practice_db_path) if practice_db_path is not None else None

    return DevelopmentRoadmap(
        player_id=assessment.player_id,
        player_name=assessment.player_name,
        scope=assessment.scope,
        canonical_format=assessment.canonical_format,
        format_group=fmt_group,
        gender=assessment.gender,
        role=assessment.role_classification,
        data_status=assessment.data_status,
        suppressed_reason=goals_bundle.suppressed_reason,
        priority_skills=priorities[:8],
        recommended_drills=list(chosen_drills.values()),
        measurable_milestones=milestones,
        reassessment_points=reassessment_points,
        weekly_practice_structure=weekly_structure,
        practice_tracker_alignment=practice_summary,
        manual_inputs_needed=assessment.manual_inputs_needed,
        unsupported_telemetry=assessment.unsupported_telemetry,
        provenance=assessment.provenance,
    )


def build_practice_progress(db_path: Path) -> PracticeProgressSummary:
    """Summarize practice consistency, drill ratings, and goal progress from SQLite."""
    exported = sqlite_store.export_practice_data(db_path)
    sessions = exported["practice_sessions"]
    entries = exported["practice_entries"]
    goals = exported["user_goals"]

    if not sessions and not entries and not goals:
        return PracticeProgressSummary(
            has_history=False,
            total_sessions=0,
            total_duration_minutes=0,
            total_entries=0,
            sessions_by_type={},
            sessions_by_format={},
            skill_breakdown={},
            goals_summary={
                "total_goals": 0,
                "active_goals": 0,
                "completed_goals": 0,
                "avg_completion_pct": None,
                "goals": [],
            },
            recent_sessions=[],
            provenance=load_provenance("ipl"),
        )

    sessions_by_type: dict[str, int] = {}
    sessions_by_format: dict[str, int] = {}
    total_duration = 0
    for s in sessions:
        total_duration += int(s.get("duration_minutes") or 0)
        st = str(s.get("session_type") or "other")
        sessions_by_type[st] = sessions_by_type.get(st, 0) + 1
        mf = str(s.get("match_format") or "T20")
        sessions_by_format[mf] = sessions_by_format.get(mf, 0) + 1

    skill_raw: dict[str, dict[str, Any]] = {}
    for e in entries:
        sc = str(e.get("skill_category") or "general")
        bucket = skill_raw.setdefault(
            sc,
            {"entries": 0, "ratings": [], "target_pcts": []},
        )
        bucket["entries"] += 1
        if e.get("rating") is not None:
            bucket["ratings"].append(float(e["rating"]))
        t_val = e.get("target")
        a_val = e.get("actual")
        if t_val is not None and a_val is not None and float(t_val) > 0:
            bucket["target_pcts"].append(min(100.0, (float(a_val) / float(t_val)) * 100.0))

    skill_breakdown: dict[str, dict[str, Any]] = {}
    for sc, b in skill_raw.items():
        ratings = b["ratings"]
        tpcts = b["target_pcts"]
        skill_breakdown[sc] = {
            "entries": b["entries"],
            "avg_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
            "avg_target_achievement_pct": round(sum(tpcts) / len(tpcts), 1) if tpcts else None,
        }

    goal_items: list[dict[str, Any]] = []
    completion_pcts: list[float] = []
    active_count = 0
    completed_count = 0
    for g in goals:
        status = str(g.get("status") or "active")
        if status == "completed":
            completed_count += 1
        elif status == "active":
            active_count += 1
        tv = float(g.get("target_value") or 0)
        cv = float(g.get("current_value") or 0)
        pct = round(min(100.0, max(0.0, (cv / tv) * 100.0)), 1) if tv > 0 else None
        if pct is not None:
            completion_pcts.append(pct)
        goal_items.append(
            {
                "goal_id": g["id"],
                "title": g["title"],
                "goal_category": g.get("goal_category") or "general",
                "current_value": cv,
                "target_value": tv,
                "unit": g.get("unit") or "",
                "status": status,
                "completion_pct": pct,
            }
        )

    return PracticeProgressSummary(
        has_history=True,
        total_sessions=len(sessions),
        total_duration_minutes=total_duration,
        total_entries=len(entries),
        sessions_by_type=sessions_by_type,
        sessions_by_format=sessions_by_format,
        skill_breakdown=skill_breakdown,
        goals_summary={
            "total_goals": len(goals),
            "active_goals": active_count,
            "completed_goals": completed_count,
            "avg_completion_pct": round(sum(completion_pcts) / len(completion_pcts), 1)
            if completion_pcts
            else None,
            "goals": goal_items,
        },
        recent_sessions=sessions[:5],
        provenance=load_provenance("ipl"),
    )


# --- Phase I.3: Persistence, Profile CRUD, Roadmaps & Module 8 Bridge ---

CoachingProfileRole = Literal["batter", "bowler", "all_rounder", "wicketkeeper_batter"]
CoachingRoadmapStatus = Literal["active", "completed", "archived"]


class CoachingProfilePayload(BaseModel):
    """Manual coaching profile input storing self-reported training traits (non-medical)."""

    profile_id: Optional[int] = Field(default=None, ge=1)
    profile_name: str = Field(min_length=1, max_length=120)
    linked_player_id: Optional[str] = Field(default=None, max_length=40)
    preferred_format: Optional[str] = Field(default=None, max_length=30)
    gender: Optional[Literal["male", "female"]] = None
    self_reported_role: Optional[CoachingProfileRole] = None
    batting_hand: Optional[Literal["right", "left"]] = None
    bowling_style: Optional[str] = Field(default=None, max_length=120)
    weekly_practice_hours: Optional[float] = Field(default=None, ge=0, le=60)
    constraints_notes: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("profile_name")
    @classmethod
    def _validate_profile_name(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("profile_name must not be empty.")
        return stripped

    @field_validator("linked_player_id", "preferred_format", "bowling_style", "constraints_notes")
    @classmethod
    def _strip_optional_text(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        stripped = v.strip()
        return stripped or None


class CoachingProfileOut(BaseModel):
    """Serialized coaching profile stored in SQLite."""

    id: int
    profile_name: str
    linked_player_id: Optional[str] = None
    preferred_format: Optional[str] = None
    gender: Optional[str] = None
    self_reported_role: Optional[str] = None
    batting_hand: Optional[str] = None
    bowling_style: Optional[str] = None
    weekly_practice_hours: Optional[float] = None
    constraints_notes: Optional[str] = None
    created_at: str
    updated_at: str
    created: bool = False


class CoachingRoadmapCreateRequest(BaseModel):
    """Request payload to compute and optionally persist a development roadmap."""

    player_id: str = Field(min_length=1, max_length=40)
    profile_id: Optional[int] = Field(default=None, ge=1)
    title: Optional[str] = Field(default=None, max_length=160)
    scope: Optional[str] = None
    canonical_format: Optional[str] = None
    format_group: Optional[str] = None
    gender: Optional[Literal["male", "female"]] = None
    competition: Optional[str] = None
    competition_tier: Optional[str] = None
    team_type: Optional[str] = None
    include_domestic: Optional[bool] = None
    season: Optional[str] = None
    venue_id: Optional[str] = None
    opponent_team_id: Optional[str] = None
    include_cohort_comparison: bool = True
    include_practice_alignment: bool = True
    persist: bool = True
    refresh_existing: bool = False

    @field_validator("player_id")
    @classmethod
    def _validate_player_id(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("player_id must not be empty.")
        return stripped


class CoachingRoadmapUpdatePayload(BaseModel):
    """Partial update payload for an existing saved coaching roadmap."""

    title: Optional[str] = Field(default=None, min_length=1, max_length=160)
    status: Optional[CoachingRoadmapStatus] = None
    milestone_updates: Optional[dict[str, Literal["pending", "in_progress", "completed"]]] = None


class SavedCoachingRoadmapOut(BaseModel):
    """Persisted development roadmap row with full roadmap payload."""

    id: int
    profile_id: Optional[int] = None
    linked_player_id: str
    title: str
    scope: str
    canonical_format: Optional[str] = None
    format_group: str
    gender: Optional[str] = None
    focus_role: str
    status: str
    duplicate_prevented: bool = False
    milestone_statuses: dict[str, str] = Field(default_factory=dict)
    roadmap: DevelopmentRoadmap
    created_at: str
    updated_at: str


class CoachingGoalsCommitRequest(BaseModel):
    """Request payload committing generated coaching goals into SQLite user_goals (Module 8)."""

    player_id: str = Field(min_length=1, max_length=40)
    roadmap_id: Optional[int] = Field(default=None, ge=1)
    goal_ids: Optional[list[str]] = None
    horizon: Optional[Literal["short_term", "long_term"]] = None
    log_starter_practice_entries: bool = False
    scope: Optional[str] = None
    canonical_format: Optional[str] = None
    format_group: Optional[str] = None
    gender: Optional[Literal["male", "female"]] = None
    competition: Optional[str] = None
    competition_tier: Optional[str] = None
    team_type: Optional[str] = None
    include_domestic: Optional[bool] = None
    season: Optional[str] = None
    venue_id: Optional[str] = None
    opponent_team_id: Optional[str] = None

    @field_validator("player_id")
    @classmethod
    def _validate_commit_player_id(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("player_id must not be empty.")
        return stripped


class CoachingGoalsCommitResult(BaseModel):
    """Outcome of committing Coach goals into Module 8 Practice Tracker SQLite tables."""

    player_id: str
    roadmap_id: Optional[int] = None
    committed_goals: list[dict[str, Any]]
    skipped_duplicates: list[dict[str, Any]]
    starter_session: Optional[dict[str, Any]] = None
    committed_count: int
    skipped_duplicate_count: int
    goals_remain_active_notice: str = (
        "Committed goals default to 'active' status; drill recommendations never mark goals completed."
    )


class PracticeReassessmentSummary(BaseModel):
    """Module 8 SQLite feedback bridged back into Coach assessments."""

    has_practice_history: bool
    total_sessions: int
    sessions_in_cohort_format: int
    active_player_goals_count: int
    completed_player_goals_count: int
    recommended_reassessment_due: bool
    progress_summary: PracticeProgressSummary


class PersonalAssessmentResponse(PersonalPlayerAssessment):
    """Extended assessment DTO joining Module 8 practice reassessment and optional SQLite profile."""

    linked_profile: Optional[CoachingProfileOut] = None
    practice_reassessment: PracticeReassessmentSummary


def _validate_universal_player_exists(player_id: str) -> None:
    clean_pid = player_id.strip()
    if not clean_pid:
        raise AppHTTPException(
            status_code=422,
            code="INVALID_PLAYER_ID",
            message="player_id must not be empty.",
        )
    p_df = load_players_lookup(universal=True)
    if p_df[p_df["player_id"].astype(str) == clean_pid].empty:
        raise AppHTTPException(
            status_code=404,
            code="PLAYER_NOT_FOUND",
            message=f"Player '{clean_pid}' was not found in CricIntel player registry.",
        )


def save_coaching_profile_service(
    db_path: Path,
    payload: CoachingProfilePayload,
) -> CoachingProfileOut:
    """Validate optional linked player/format and upsert coaching_profiles row in SQLite."""
    if payload.linked_player_id is not None:
        _validate_universal_player_exists(payload.linked_player_id)
    if payload.preferred_format is not None and payload.preferred_format not in FORMAT_TO_GROUP:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_FORMAT",
            message=f"Unsupported cricket format '{payload.preferred_format}'.",
        )

    row, created = sqlite_store.upsert_coaching_profile(
        db_path,
        profile_name=payload.profile_name,
        linked_player_id=payload.linked_player_id,
        preferred_format=payload.preferred_format,
        gender=payload.gender,
        self_reported_role=payload.self_reported_role,
        batting_hand=payload.batting_hand,
        bowling_style=payload.bowling_style,
        weekly_practice_hours=payload.weekly_practice_hours,
        constraints_notes=payload.constraints_notes,
        profile_id=payload.profile_id,
    )
    if row is None:
        raise AppHTTPException(
            status_code=404,
            code="PROFILE_NOT_FOUND",
            message=f"Coaching profile '{payload.profile_id}' was not found.",
        )
    return CoachingProfileOut(**row, created=created)


def get_assessment_with_practice_bridge(
    player_id: str,
    *,
    db_path: Path,
    profile_id: Optional[int] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str] = None,
    format_group: Optional[str] = None,
    gender: Optional[str] = None,
    competition: Optional[str] = None,
    competition_tier: Optional[str] = None,
    team_type: Optional[str] = None,
    include_domestic: Optional[bool] = None,
    season: Optional[str] = None,
    venue_id: Optional[str] = None,
    opponent_team_id: Optional[str] = None,
    include_cohort_comparison: bool = True,
) -> PersonalAssessmentResponse:
    """Run single-scan assessment and attach SQLite profile & Module 8 practice feedback."""
    clean_pid = player_id.strip()
    if not clean_pid:
        raise AppHTTPException(
            status_code=422,
            code="INVALID_PLAYER_ID",
            message="player_id must not be empty.",
        )

    linked_prof: Optional[CoachingProfileOut] = None
    if profile_id is not None:
        prof_row = sqlite_store.get_coaching_profile(db_path, profile_id)
        if prof_row is None:
            raise AppHTTPException(
                status_code=404,
                code="PROFILE_NOT_FOUND",
                message=f"Coaching profile '{profile_id}' was not found.",
            )
        linked_prof = CoachingProfileOut(**prof_row, created=False)

    assessment = build_personal_player_assessment(
        clean_pid,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=venue_id,
        opponent_team_id=opponent_team_id,
        include_cohort_comparison=include_cohort_comparison,
        use_cache=True,
    )

    progress = build_practice_progress(db_path)
    exported = sqlite_store.export_practice_data(db_path)
    target_fmt = assessment.canonical_format or assessment.format_group
    sessions_in_fmt = progress.sessions_by_format.get(target_fmt, 0)
    player_goals = [
        g for g in exported["user_goals"] if str(g.get("linked_player_id") or "") == clean_pid
    ]
    active_p_goals = sum(1 for g in player_goals if g.get("status") == "active")
    completed_p_goals = sum(1 for g in player_goals if g.get("status") == "completed")

    reassessment = PracticeReassessmentSummary(
        has_practice_history=progress.has_history,
        total_sessions=progress.total_sessions,
        sessions_in_cohort_format=sessions_in_fmt,
        active_player_goals_count=active_p_goals,
        completed_player_goals_count=completed_p_goals,
        recommended_reassessment_due=(progress.total_sessions >= 4 and active_p_goals > 0),
        progress_summary=progress,
    )

    return PersonalAssessmentResponse(
        **assessment.model_dump(),
        linked_profile=linked_prof,
        practice_reassessment=reassessment,
    )


def _roadmap_fingerprint(
    *,
    player_id: str,
    scope: str,
    canonical_format: Optional[str],
    format_group: str,
    gender: Optional[str],
    competition: Optional[str],
    season: Optional[str],
    venue_id: Optional[str],
    opponent_team_id: Optional[str],
    profile_id: Optional[int],
) -> str:
    return "|".join(
        [
            player_id.strip(),
            scope,
            canonical_format or "-",
            format_group,
            gender or "-",
            competition or "-",
            season or "-",
            venue_id or "-",
            opponent_team_id or "-",
            str(profile_id) if profile_id is not None else "-",
        ]
    )


def create_or_persist_roadmap_service(
    db_path: Path,
    req: CoachingRoadmapCreateRequest,
) -> tuple[DevelopmentRoadmap, Optional[SavedCoachingRoadmapOut]]:
    """Build DevelopmentRoadmap and optionally persist into coaching_roadmaps without duplicates."""
    assessment = build_personal_player_assessment(
        req.player_id,
        scope=req.scope,
        canonical_format=req.canonical_format,
        format_group=req.format_group,
        gender=req.gender,
        competition=req.competition,
        competition_tier=req.competition_tier,
        team_type=req.team_type,
        include_domestic=req.include_domestic,
        season=req.season,
        venue_id=req.venue_id,
        opponent_team_id=req.opponent_team_id,
        include_cohort_comparison=req.include_cohort_comparison,
        use_cache=True,
    )
    roadmap = build_development_roadmap(
        assessment,
        practice_db_path=db_path if req.include_practice_alignment else None,
    )
    if not req.persist:
        return roadmap, None

    fp = _roadmap_fingerprint(
        player_id=assessment.player_id,
        scope=assessment.scope,
        canonical_format=assessment.canonical_format,
        format_group=assessment.format_group,
        gender=assessment.gender,
        competition=req.competition,
        season=req.season,
        venue_id=req.venue_id,
        opponent_team_id=req.opponent_team_id,
        profile_id=req.profile_id,
    )
    milestone_statuses = {m.milestone_id: "pending" for m in roadmap.measurable_milestones}
    title = (
        req.title.strip()
        if req.title and req.title.strip()
        else f"{assessment.player_name} — {assessment.canonical_format or assessment.format_group} Coaching Roadmap"
    )
    payload_dict = {
        "roadmap": roadmap.model_dump(mode="json"),
        "milestone_statuses": milestone_statuses,
    }
    try:
        saved_row, created = sqlite_store.create_or_reuse_coaching_roadmap(
            db_path,
            linked_player_id=assessment.player_id,
            title=title,
            scope=assessment.scope,
            canonical_format=assessment.canonical_format,
            format_group=assessment.format_group,
            gender=assessment.gender,
            focus_role=assessment.role_classification.role,
            roadmap_fingerprint=fp,
            roadmap_data=payload_dict,
            profile_id=req.profile_id,
            refresh_existing=req.refresh_existing,
        )
    except ValueError as exc:
        if str(exc).startswith("PROFILE_NOT_FOUND:"):
            raise AppHTTPException(
                status_code=404,
                code="PROFILE_NOT_FOUND",
                message=f"Coaching profile '{req.profile_id}' was not found.",
            ) from exc
        raise

    out = _row_to_saved_roadmap(saved_row, duplicate_prevented=(not created and not req.refresh_existing))
    return roadmap, out


def _row_to_saved_roadmap(
    row: dict[str, Any],
    *,
    duplicate_prevented: bool = False,
) -> SavedCoachingRoadmapOut:
    rdata = row["roadmap_data"]
    return SavedCoachingRoadmapOut(
        id=int(row["id"]),
        profile_id=row.get("profile_id"),
        linked_player_id=str(row["linked_player_id"]),
        title=str(row["title"]),
        scope=str(row["scope"]),
        canonical_format=row.get("canonical_format"),
        format_group=str(row["format_group"]),
        gender=row.get("gender"),
        focus_role=str(row["focus_role"]),
        status=str(row["status"]),
        duplicate_prevented=duplicate_prevented,
        milestone_statuses=dict(rdata.get("milestone_statuses", {})),
        roadmap=DevelopmentRoadmap(**rdata["roadmap"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def list_saved_roadmaps_service(
    db_path: Path,
    *,
    player_id: Optional[str] = None,
    profile_id: Optional[int] = None,
    canonical_format: Optional[str] = None,
    gender: Optional[str] = None,
    status: Optional[str] = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[SavedCoachingRoadmapOut], int]:
    """List persisted coaching roadmaps from SQLite."""
    rows, total = sqlite_store.list_coaching_roadmaps(
        db_path,
        player_id=player_id,
        profile_id=profile_id,
        canonical_format=canonical_format,
        gender=gender,
        status=status,
        page=page,
        page_size=page_size,
    )
    return [_row_to_saved_roadmap(r) for r in rows], total


def update_saved_roadmap_service(
    db_path: Path,
    roadmap_id: int,
    payload: CoachingRoadmapUpdatePayload,
) -> SavedCoachingRoadmapOut:
    """Update title, status, or milestone tracking on a saved coaching roadmap."""
    existing = sqlite_store.get_coaching_roadmap(db_path, roadmap_id)
    if existing is None:
        raise AppHTTPException(
            status_code=404,
            code="ROADMAP_NOT_FOUND",
            message=f"Coaching roadmap '{roadmap_id}' was not found.",
        )

    rdata = dict(existing["roadmap_data"])
    if payload.milestone_updates:
        statuses = dict(rdata.get("milestone_statuses", {}))
        for k, v in payload.milestone_updates.items():
            statuses[k] = v
        rdata["milestone_statuses"] = statuses

    updated = sqlite_store.update_coaching_roadmap(
        db_path,
        roadmap_id,
        title=payload.title,
        status=payload.status,
        roadmap_data=rdata if payload.milestone_updates else None,
    )
    if updated is None:
        raise AppHTTPException(
            status_code=404,
            code="ROADMAP_NOT_FOUND",
            message=f"Coaching roadmap '{roadmap_id}' was not found.",
        )
    return _row_to_saved_roadmap(updated)


def commit_coaching_goals_service(
    db_path: Path,
    req: CoachingGoalsCommitRequest,
) -> CoachingGoalsCommitResult:
    """Validate and commit generated coaching goals atomically into Module 8 user_goals."""
    assessment = build_personal_player_assessment(
        req.player_id,
        scope=req.scope,
        canonical_format=req.canonical_format,
        format_group=req.format_group,
        gender=req.gender,
        competition=req.competition,
        competition_tier=req.competition_tier,
        team_type=req.team_type,
        include_domestic=req.include_domestic,
        season=req.season,
        venue_id=req.venue_id,
        opponent_team_id=req.opponent_team_id,
        include_cohort_comparison=True,
        use_cache=True,
    )
    bundle = generate_coach_goals(assessment)
    if bundle.data_status == "insufficient_data":
        raise AppHTTPException(
            status_code=400,
            code="INSUFFICIENT_COACHING_DATA",
            message=bundle.suppressed_reason or "Insufficient player sample to commit quantitative goals.",
        )

    candidates = list(bundle.short_term_goals) + list(bundle.long_term_goals)
    if req.horizon is not None:
        candidates = [g for g in candidates if g.horizon == req.horizon]
    if req.goal_ids is not None:
        wanted = set(req.goal_ids)
        by_id = {g.goal_id: g for g in candidates}
        unknown = [gid for gid in wanted if gid not in by_id]
        if unknown:
            raise AppHTTPException(
                status_code=400,
                code="INVALID_GOAL_SELECTION",
                message=f"Requested goal_id(s) not generated for this player/cohort: {sorted(unknown)}.",
            )
        candidates = [g for g in candidates if g.goal_id in wanted]

    if not candidates:
        raise AppHTTPException(
            status_code=400,
            code="NO_COMMITTABLE_GOALS",
            message="No measurable goals matched the requested cohort/horizon selection.",
        )

    cohort_key = assessment.canonical_format or assessment.format_group
    gender_key = assessment.gender or "all"
    tx_goals: list[dict[str, Any]] = []
    starter_entries: list[dict[str, Any]] = []
    seen_drills: set[str] = set()

    for g in candidates:
        payload = dict(g.sqlite_goal_payload)
        payload["baseline_value"] = g.baseline_value
        payload["horizon"] = g.horizon
        payload["suggested_drill_id"] = g.suggested_drill_id
        payload["source_goal_key"] = f"{assessment.player_id}:{assessment.scope}:{cohort_key}:{gender_key}:{g.goal_id}"
        tx_goals.append(payload)

        if req.log_starter_practice_entries and g.suggested_drill_id not in seen_drills:
            seen_drills.add(g.suggested_drill_id)
            drill = _drill_by_id(g.suggested_drill_id)
            starter_entries.append(
                {
                    "skill_category": drill.skill_category,
                    "drill_name": drill.title,
                    "drill_id": drill.drill_id,
                    "target": 24,
                    "actual": None,
                    "unit": "balls",
                    "rating": None,
                    "notes": f"Recommended starter drill for coach goal '{g.title}' (planned — execution pending).",
                }
            )

    starter_session = (
        {
            "session_date": date.today().isoformat(),
            "session_type": "coach_plan_starter",
            "duration_minutes": 45,
            "location": None,
            "notes": f"Auto-bridged starter drills from Personal Coach goals for {assessment.player_name}.",
            "match_format": assessment.canonical_format or assessment.format_group,
            "entries": starter_entries,
        }
        if req.log_starter_practice_entries and starter_entries
        else None
    )

    try:
        tx_out = sqlite_store.commit_coach_goals_transaction(
            db_path,
            player_id=assessment.player_id,
            goal_items=tx_goals,
            roadmap_id=req.roadmap_id,
            starter_session=starter_session,
        )
    except ValueError as exc:
        if str(exc).startswith("ROADMAP_NOT_FOUND:"):
            raise AppHTTPException(
                status_code=404,
                code="ROADMAP_NOT_FOUND",
                message=f"Coaching roadmap '{req.roadmap_id}' was not found.",
            ) from exc
        raise

    return CoachingGoalsCommitResult(
        player_id=assessment.player_id,
        roadmap_id=req.roadmap_id,
        committed_goals=tx_out["committed_goals"],
        skipped_duplicates=tx_out["skipped_duplicates"],
        starter_session=tx_out["starter_session"],
        committed_count=len(tx_out["committed_goals"]),
        skipped_duplicate_count=len(tx_out["skipped_duplicates"]),
    )
