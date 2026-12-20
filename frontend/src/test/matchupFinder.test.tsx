import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import {
  clearMatchupFinderClientCache,
  fetchMatchupMatrix,
} from '../api/matchupFinderApi';
import { FiltersProvider } from '../context/FiltersContext';
import type {
  AlternativeMatchupsResponse,
  AttackIntelligenceResponse,
  DuelIntelligenceResponse,
  LineupIntelligenceResponse,
  MatrixIntelligenceResponse,
  PlayerSummary,
  TeamRecordItem,
} from '../types/api';

const PROVENANCE = {
  dataset_version: 'universal-sha256:943d58dc+a1cf4dee',
  pipeline_version: '0.3.0-universal',
  generated_at_utc: '2026-12-07T13:54:11.300340+00:00',
};

const SAMPLE_PLAYERS: PlayerSummary[] = [
  {
    player_id: 'ba607b88',
    name: 'V Kohli',
    unique_name: 'V Kohli',
    is_ipl_player: true,
    has_male_matches: true,
    has_female_matches: false,
    has_international_matches: true,
    aliases: ['Virat Kohli'],
  },
  {
    player_id: '14f96089',
    name: 'A Zampa',
    unique_name: 'A Zampa',
    is_ipl_player: true,
    has_male_matches: true,
    has_female_matches: false,
    has_international_matches: true,
    aliases: ['Adam Zampa'],
  },
  {
    player_id: 'b2664905',
    name: 'TT Beaumont',
    unique_name: 'TT Beaumont',
    is_ipl_player: false,
    has_male_matches: false,
    has_female_matches: true,
    has_international_matches: true,
    aliases: ['Tammy Beaumont'],
  },
  {
    player_id: '38b4583c',
    name: 'LK Bell',
    unique_name: 'LK Bell',
    is_ipl_player: false,
    has_male_matches: false,
    has_female_matches: true,
    has_international_matches: true,
    aliases: ['Lauren Bell'],
  },
];

const SAMPLE_TEAMS: TeamRecordItem[] = [
  {
    team_id: 'male_intl_india',
    canonical_team_name: 'India',
    gender: 'male',
    team_type: 'international',
    is_active: true,
    matches_played: 289,
    wins: 190,
    losses: 84,
    ties: 5,
    draws: 0,
    super_over_wins: 4,
    no_results: 10,
    dl_wins: 4,
    toss_wins: 145,
    decided_normal_matches: 274,
    decided_including_super_over: 279,
    normal_win_pct: 69.3,
    toss_win_pct: 50.2,
    is_low_sample: false,
  },
  {
    team_id: 'male_intl_australia',
    canonical_team_name: 'Australia',
    gender: 'male',
    team_type: 'international',
    is_active: true,
    matches_played: 245,
    wins: 138,
    losses: 92,
    ties: 3,
    draws: 0,
    super_over_wins: 2,
    no_results: 12,
    dl_wins: 2,
    toss_wins: 120,
    decided_normal_matches: 233,
    decided_including_super_over: 236,
    normal_win_pct: 59.2,
    toss_win_pct: 49.0,
    is_low_sample: false,
  },
];

const UNSUPPORTED_NOTICES = [
  {
    metric_key: 'pace_vs_spin_splits',
    label: 'Pace vs. Spin & Bowling Variation Splits',
    status: 'unsupported' as const,
    reason: 'Cricsheet datasets do not classify bowlers by pace or spin.',
  },
  {
    metric_key: 'handedness_and_bowling_arm_splits',
    label: 'Batter Handedness (LHB/RHB) & Bowling Arm Splits',
    status: 'unsupported' as const,
    reason: 'Player registry lacks handedness and bowling arm metadata.',
  },
  {
    metric_key: 'delivery_tracking_and_conditions',
    label: 'Release Speed, Pitch Map, Wagon Wheel, Dew & Pitch Soil',
    status: 'unsupported' as const,
    reason: 'Delivery records lack tracking speeds and physical ground telemetry.',
  },
];

const UNSUPPORTED_GAPS = UNSUPPORTED_NOTICES.map((u) => ({
  recommendation_id: `gap_${u.metric_key}`,
  metric_key: u.metric_key,
  title: u.label,
  status: 'unsupported' as const,
  reason: u.reason,
}));

const CONF_BREAKDOWN = {
  sample_sufficiency_component: 100,
  effect_magnitude_component: 66,
  temporal_recency_component: 47.3,
  observed_sample: 74,
  minimum_gate: 12,
  high_confidence_target: 30,
  recency_share: 0.473,
};

function buildDuel(overrides: Partial<DuelIntelligenceResponse> = {}): DuelIntelligenceResponse {
  return {
    batter_id: 'ba607b88',
    batter_name: 'V Kohli',
    bowler_id: '14f96089',
    bowler_name: 'A Zampa',
    scope: 'universal',
    canonical_format: 'T20I',
    format_group: 'T20',
    formats_included: ['T20I'],
    gender: 'male',
    balls_per_over: 6,
    is_multi_innings_format: false,
    phase_framework: 'white_ball_overs',
    data_status: 'available',
    correlation_note: 'Observed historical performance indicates correlation only.',
    summary: {
      innings_faced: 10,
      balls_faced: 74,
      legal_balls: 73,
      overs: '12.1',
      balls_per_over: 6,
      batter_runs: 90,
      bowler_runs_conceded: 91,
      strike_rate: 121.62,
      economy_rate: 7.48,
      batting_average: 30.0,
      bowling_strike_rate: 24.33,
      dismissal_rate_pct: 4.05,
      dot_ball_pct_batting: 27.0,
      dot_ball_pct_bowling: 27.4,
      boundary_pct: 12.16,
      boundary_runs_pct: 48.89,
      fours: 4,
      sixes: 5,
      boundary_runs: 46,
      dot_balls_batting: 20,
      dot_balls_bowling: 20,
      bowler_credited_wickets: 3,
      non_bowler_team_outs: 0,
      non_dismissals: 0,
      wides_conceded: 1,
      noballs_conceded: 0,
      is_low_sample: false,
      sample_warning: null,
      data_status: 'available',
    },
    shrinkage_estimate: {
      is_estimate: true,
      shrinkage_policy_status: 'sr_enabled_dismissal_disabled',
      format_group: 'T20',
      k_balls: 36,
      observed_balls: 74,
      cohort_sr_baseline: 112.67,
      batter_prior_sr: 138.2,
      bowler_prior_sr: 117.26,
      prior_sr: 142.79,
      shrunk_sr: 128.55,
      cohort_dismissal_pct_baseline: 5.08,
      shrunk_dismissal_pct: null,
      validation_note: 'T20 Strike Rate shrinkage enabled (k=36); dismissal probability shrinkage disabled.',
    },
    phase_splits: [
      {
        phase: 'middle',
        innings_faced: 9,
        balls_faced: 62,
        legal_balls: 61,
        overs: '10.1',
        batter_runs: 74,
        bowler_runs_conceded: 75,
        bowler_wickets: 3,
        non_bowler_outs: 0,
        strike_rate: 119.35,
        economy_rate: 7.38,
        dot_ball_pct: 29.0,
        boundary_pct: 11.3,
        fours: 3,
        sixes: 4,
        is_low_sample: false,
        data_status: 'available',
      },
      {
        phase: 'death',
        innings_faced: 3,
        balls_faced: 12,
        legal_balls: 12,
        overs: '2.0',
        batter_runs: 16,
        bowler_runs_conceded: 16,
        bowler_wickets: 0,
        non_bowler_outs: 0,
        strike_rate: 133.33,
        economy_rate: 8.0,
        dot_ball_pct: 16.7,
        boundary_pct: 16.7,
        fours: 1,
        sixes: 1,
        is_low_sample: false,
        data_status: 'available',
      },
    ],
    dismissal_modes: {
      total_dismissals: 3,
      non_dismissal_retired_count: 0,
      data_status: 'available',
      modes: [
        { wicket_kind: 'caught', count: 2, pct_of_dismissals: 66.7 },
        { wicket_kind: 'lbw', count: 1, pct_of_dismissals: 33.3 },
      ],
    },
    non_bowler_out_kinds: {},
    chasing_vs_setting: [
      {
        split_key: 'batting_first',
        label: 'Batting First',
        matches_count: 5,
        innings_faced: 5,
        balls_faced: 34,
        legal_balls: 34,
        overs: '5.4',
        batter_runs: 41,
        bowler_runs_conceded: 41,
        bowler_wickets: 2,
        strike_rate: 120.59,
        economy_rate: 7.24,
        dot_ball_pct: 29.4,
        boundary_pct: 11.8,
        data_status: 'available',
      },
      {
        split_key: 'chasing',
        label: 'Chasing',
        matches_count: 5,
        innings_faced: 5,
        balls_faced: 40,
        legal_balls: 39,
        overs: '6.3',
        batter_runs: 49,
        bowler_runs_conceded: 50,
        bowler_wickets: 1,
        strike_rate: 122.5,
        economy_rate: 7.69,
        dot_ball_pct: 25.0,
        boundary_pct: 12.5,
        data_status: 'available',
      },
    ],
    innings_number_splits: null,
    venue_comparison: null,
    match_history: [
      {
        match_id: 'match_ind_aus_2022',
        match_date: '2022-09-25',
        canonical_format: 'T20I',
        competition: 'Australia tour of India',
        season: '2022',
        venue_id: '3198489d',
        venue_name: 'Rajiv Gandhi International Stadium',
        innings_number: 2,
        batting_team_id: 'male_intl_india',
        bowling_team_id: 'male_intl_australia',
        balls_faced: 14,
        legal_balls: 14,
        overs: '2.2',
        batter_runs: 22,
        bowler_runs_conceded: 22,
        bowler_wickets: 1,
        non_bowler_outs: 0,
        fours: 1,
        sixes: 2,
        strike_rate: 157.14,
        economy_rate: 9.43,
        dismissal_kinds: ['caught'],
        phases_faced: ['middle'],
      },
    ],
    recent_24m_snapshot: {
      window_label: '2020-09-25 to 2022-09-25 (24m)',
      matches_count: 4,
      balls_faced: 35,
      batter_runs: 44,
      bowler_wickets: 1,
      strike_rate: 125.71,
      economy_rate: 7.54,
      data_status: 'available',
    },
    unsupported_metrics: UNSUPPORTED_NOTICES,
    verdict: {
      status: 'supported',
      evidence_strength: 'strong',
      tactical_edge: 'balanced',
      headline: 'Balanced Historical Duel: V Kohli vs A Zampa (SR 121.62)',
      tactical_suggestion:
        'Observed scoring and wicket rates sit near format baselines; prioritize phase and venue context.',
      confidence_score: 79.26,
      confidence_breakdown: CONF_BREAKDOWN,
      observed_sr: 121.62,
      observed_economy: 7.3,
      observed_dismissal_pct: 4.05,
      cohort_sr_baseline: 112.67,
      prior_sr_estimate: 142.79,
      shrunk_sr_estimate: 128.55,
      shrunk_estimate_is_enabled: true,
      is_observed_basis: true,
      sample_size_balls: 74,
      denominator_label: 'balls faced in H2H matchup',
      data_freshness: '2020-09-25 to 2022-09-25 (24m)',
      limitations: ['Correlation only.'],
      correlation_disclaimer:
        'Observed historical performance and cohort deltas indicate correlation only; they do not prove causation or guarantee future outcomes.',
    },
    assessments: [
      {
        assessment_id: 'phase_middle_ba607b88_14f96089',
        category: 'phase_window',
        title: 'Middle: SR 119.35 · Econ 7.38',
        tactical_suggestion: 'A Zampa took 3 wkts in 10.1 ov during middle overs.',
        supporting_metric: 'phase_strike_rate',
        observed_value: 119.35,
        observed_unit: 'SR',
        is_estimate: false,
        baseline_name: 'T20I Cohort SR',
        baseline_value: 112.67,
        sample_size: 62,
        denominator_label: 'balls faced in phase',
        confidence_score: 74.0,
        confidence_breakdown: CONF_BREAKDOWN,
        evidence_strength: 'strong',
        status: 'supported',
        rationale: 'Observed 74 runs and 3 bowler-credited wickets across 10.1 overs.',
        limitations: ['Correlation only.'],
        correlation_disclaimer: 'Correlation only.',
      },
    ],
    suppressed_assessments: [],
    unsupported_gaps: UNSUPPORTED_GAPS,
    ...overrides,
  };
}

const SAMPLE_LINEUP: LineupIntelligenceResponse = {
  bowler_id: '14f96089',
  bowler_name: 'A Zampa',
  batting_team_id: 'male_intl_india',
  batting_team_name: 'India',
  scope: 'universal',
  canonical_format: 'T20I',
  format_group: 'T20',
  gender: 'male',
  balls_per_over: 6,
  data_status: 'available',
  correlation_note: 'Correlation only.',
  batters_evaluated: 2,
  total_balls_faced: 82,
  total_bowler_wickets: 3,
  overall_economy_vs_lineup: 7.56,
  matchups: [
    {
      batter_id: 'ba607b88',
      batter_name: 'V Kohli',
      bowler_id: '14f96089',
      bowler_name: 'A Zampa',
      innings_faced: 10,
      balls_faced: 74,
      legal_balls: 73,
      overs: '12.1',
      batter_runs: 90,
      bowler_runs_conceded: 91,
      bowler_wickets: 3,
      non_bowler_outs: 0,
      strike_rate: 121.62,
      economy_rate: 7.48,
      average: 30,
      dismissal_rate_pct: 4.05,
      dot_ball_pct: 27,
      boundary_pct: 12.16,
      shrunk_sr: 128.55,
      best_phase_for_bowler: 'middle',
      is_low_sample: false,
      data_status: 'available',
    },
    {
      batter_id: 'low_bat_1',
      batter_name: 'Low Sample Batter',
      bowler_id: '14f96089',
      bowler_name: 'A Zampa',
      innings_faced: 1,
      balls_faced: 8,
      legal_balls: 8,
      overs: '1.2',
      batter_runs: 11,
      bowler_runs_conceded: 11,
      bowler_wickets: 0,
      non_bowler_outs: 0,
      strike_rate: 137.5,
      economy_rate: 8.25,
      average: null,
      dismissal_rate_pct: 0,
      dot_ball_pct: 25,
      boundary_pct: 12.5,
      shrunk_sr: 127.0,
      best_phase_for_bowler: 'death',
      is_low_sample: true,
      data_status: 'low_sample',
    },
  ],
  unsupported_metrics: UNSUPPORTED_NOTICES,
  confidence_score: 82.0,
  evidence_strength: 'strong',
  status: 'supported',
  tactical_summary: 'A Zampa bowled 82 balls against 2 lineup batters (3 wickets, Econ 7.56).',
  assessments: [],
  suppressed_assessments: [],
  unsupported_gaps: UNSUPPORTED_GAPS,
};

const SAMPLE_ATTACK: AttackIntelligenceResponse = {
  batter_id: 'ba607b88',
  batter_name: 'V Kohli',
  bowling_team_id: 'male_intl_australia',
  bowling_team_name: 'Australia',
  scope: 'universal',
  canonical_format: 'T20I',
  format_group: 'T20',
  gender: 'male',
  balls_per_over: 6,
  data_status: 'available',
  correlation_note: 'Correlation only.',
  bowlers_evaluated: 1,
  total_balls_faced: 74,
  total_runs_scored: 90,
  overall_sr_vs_attack: 121.62,
  matchups: [SAMPLE_LINEUP.matchups[0]],
  unsupported_metrics: UNSUPPORTED_NOTICES,
  confidence_score: 80.5,
  evidence_strength: 'strong',
  status: 'supported',
  tactical_summary: 'V Kohli scored 90 runs off 74 balls against 1 opposing bowler (SR 121.62).',
  assessments: [],
  suppressed_assessments: [],
  unsupported_gaps: UNSUPPORTED_GAPS,
};

const SAMPLE_MATRIX: MatrixIntelligenceResponse = {
  batting_team_id: 'male_intl_india',
  batting_team_name: 'India',
  bowling_team_id: 'male_intl_australia',
  bowling_team_name: 'Australia',
  scope: 'universal',
  canonical_format: 'T20I',
  format_group: 'T20',
  gender: 'male',
  balls_per_over: 6,
  data_status: 'available',
  correlation_note: 'Correlation only.',
  batters: [
    { player_id: 'ba607b88', name: 'V Kohli' },
    { player_id: 'p_ind_2', name: 'S Dhawan' },
  ],
  bowlers: [
    { player_id: '14f96089', name: 'A Zampa' },
    { player_id: 'p_aus_2', name: 'MA Starc' },
  ],
  cells: [
    {
      batter_id: 'ba607b88',
      batter_name: 'V Kohli',
      bowler_id: '14f96089',
      bowler_name: 'A Zampa',
      balls_faced: 74,
      legal_balls: 73,
      overs: '12.1',
      batter_runs: 90,
      bowler_runs_conceded: 91,
      bowler_wickets: 3,
      strike_rate: 121.62,
      economy_rate: 7.48,
      shrunk_sr: 128.55,
      is_low_sample: false,
      data_status: 'available',
    },
    {
      batter_id: 'ba607b88',
      batter_name: 'V Kohli',
      bowler_id: 'p_aus_2',
      bowler_name: 'MA Starc',
      balls_faced: 0,
      legal_balls: 0,
      overs: '0.0',
      batter_runs: 0,
      bowler_runs_conceded: 0,
      bowler_wickets: 0,
      strike_rate: null,
      economy_rate: null,
      shrunk_sr: 135.0,
      is_low_sample: true,
      data_status: 'insufficient_data',
    },
    {
      batter_id: 'p_ind_2',
      batter_name: 'S Dhawan',
      bowler_id: '14f96089',
      bowler_name: 'A Zampa',
      balls_faced: 6,
      legal_balls: 6,
      overs: '1.0',
      batter_runs: 11,
      bowler_runs_conceded: 11,
      bowler_wickets: 0,
      strike_rate: 183.33,
      economy_rate: 11.0,
      shrunk_sr: 130.0,
      is_low_sample: true,
      data_status: 'low_sample',
    },
    {
      batter_id: 'p_ind_2',
      batter_name: 'S Dhawan',
      bowler_id: 'p_aus_2',
      bowler_name: 'MA Starc',
      balls_faced: 12,
      legal_balls: 12,
      overs: '2.0',
      batter_runs: 11,
      bowler_runs_conceded: 11,
      bowler_wickets: 2,
      strike_rate: 91.67,
      economy_rate: 5.5,
      shrunk_sr: 110.2,
      is_low_sample: false,
      data_status: 'available',
    },
  ],
  unsupported_metrics: UNSUPPORTED_NOTICES,
  cell_confidence_threshold_balls: 12,
  top_bowler_favorable_cells: [],
  top_batter_favorable_cells: [],
  unsupported_gaps: UNSUPPORTED_GAPS,
};

const SAMPLE_ALTERNATIVES: AlternativeMatchupsResponse = {
  target_player_id: 'ba607b88',
  target_player_name: 'V Kohli',
  role: 'find_bowlers_for_batter',
  exclude_player_id: '14f96089',
  candidate_team_id: 'male_intl_australia',
  candidate_team_name: 'Australia',
  scope: 'universal',
  canonical_format: 'T20I',
  format_group: 'T20',
  gender: 'male',
  balls_per_over: 6,
  data_status: 'available',
  shrinkage_policy_status: 'sr_enabled_dismissal_disabled',
  correlation_disclaimer: 'Correlation only.',
  alternatives: [
    {
      player_id: 'jr_hazlewood',
      player_name: 'JR Hazlewood',
      role: 'bowler',
      innings_faced: 5,
      balls_faced: 30,
      legal_balls: 30,
      overs: '5.0',
      batter_runs: 43,
      bowler_runs_conceded: 43,
      bowler_wickets: 1,
      observed_strike_rate: 143.33,
      observed_economy_rate: 8.6,
      observed_dismissal_rate_pct: 3.33,
      prior_sr_estimate: 141.1,
      shrunk_sr_estimate: 142.34,
      shrunk_estimate_is_enabled: true,
      is_estimate_fallback: false,
      confidence_score: 79.98,
      confidence_breakdown: CONF_BREAKDOWN,
      evidence_strength: 'strong',
      status: 'supported',
      rationale: 'Observed 30 balls (1 wkts, SR 143.33, Econ 8.6).',
      correlation_disclaimer: 'Correlation only.',
    },
  ],
  suppressed_alternatives: [
    {
      player_id: 'supp_bowler_1',
      player_name: 'KW Richardson',
      role: 'bowler',
      innings_faced: 1,
      balls_faced: 6,
      legal_balls: 6,
      overs: '1.0',
      batter_runs: 9,
      bowler_runs_conceded: 9,
      bowler_wickets: 0,
      observed_strike_rate: 150.0,
      observed_economy_rate: 9.0,
      observed_dismissal_rate_pct: 0,
      prior_sr_estimate: 138.0,
      shrunk_sr_estimate: 139.7,
      shrunk_estimate_is_enabled: true,
      is_estimate_fallback: false,
      confidence_score: 21.0,
      confidence_breakdown: { ...CONF_BREAKDOWN, observed_sample: 6 },
      evidence_strength: 'insufficient',
      status: 'suppressed',
      rationale: 'Observed 6 balls (below 12-ball format reliability gate).',
      correlation_disclaimer: 'Correlation only.',
    },
  ],
  unsupported_metrics: UNSUPPORTED_NOTICES,
  unsupported_gaps: UNSUPPORTED_GAPS,
};

function okResponse<T>(data: T, meta: Record<string, unknown> = {}) {
  return new Response(
    JSON.stringify({ success: true, data, meta, provenance: PROVENANCE }),
    { status: 200, headers: { 'Content-Type': 'application/json' } },
  );
}

function errorResponse(status: number, code: string, message: string) {
  return new Response(JSON.stringify({ error: { code, message } }), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function installFetchMock(opts?: {
  failDuelMixed?: boolean;
  failServerOnce?: boolean;
  insufficientDuel?: boolean;
  odiDisabled?: boolean;
  hundredFiveBall?: boolean;
  emptyMatrix?: boolean;
}) {
  let serverFailConsumed = false;
  return vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
    const rawUrl = typeof input === 'string' ? input : (input as Request).url;
    const url = new URL(rawUrl, 'http://localhost');
    const path = url.pathname;

    if (path.endsWith('/health')) {
      return okResponse({ status: 'ok', universal_datasets_available: true });
    }
    if (path.endsWith('/formats')) {
      return okResponse(['Test', 'ODI', 'T20I', 'T20', 'Hundred', 'First-Class', 'List-A']);
    }
    if (path.endsWith('/competitions')) {
      return okResponse([
        {
          competition: 'Indian Premier League',
          competition_tier: 'major_franchise',
          team_type: 'club',
          is_international: false,
          is_major_franchise: true,
          is_domestic: false,
          matches_count: 1243,
          seasons_count: 17,
          genders: ['male'],
          formats: ['T20'],
        },
        {
          competition: 'The Hundred Women',
          competition_tier: 'major_franchise',
          team_type: 'club',
          is_international: false,
          is_major_franchise: true,
          is_domestic: false,
          matches_count: 130,
          seasons_count: 4,
          genders: ['female'],
          formats: ['Hundred'],
        },
      ]);
    }
    if (path.endsWith('/seasons')) {
      return okResponse([{ season: '2024', matches_count: 400 }]);
    }
    if (path.endsWith('/teams')) {
      return okResponse(SAMPLE_TEAMS, { page: 1, page_size: 100, total: SAMPLE_TEAMS.length });
    }
    if (path.endsWith('/venues')) {
      return okResponse(
        [
          {
            venue_id: '3198489d',
            canonical_venue_name: 'Rajiv Gandhi International Stadium',
            completed_normal_matches: 60,
          },
        ],
        { page: 1, page_size: 100, total: 1 },
      );
    }
    if (path.endsWith('/players')) {
      const q = (url.searchParams.get('q') || '').toLowerCase();
      const filtered = q
        ? SAMPLE_PLAYERS.filter((p) => p.name.toLowerCase().includes(q))
        : SAMPLE_PLAYERS;
      return okResponse(filtered, { page: 1, page_size: 24, total: filtered.length });
    }
    if (path.endsWith('/matchup-finder/duel')) {
      if (opts?.failServerOnce && !serverFailConsumed) {
        serverFailConsumed = true;
        return errorResponse(500, 'INTERNAL_ERROR', 'Simulated backend error');
      }
      const fmt = url.searchParams.get('canonical_format');
      if (opts?.failDuelMixed && !fmt) {
        return errorResponse(400, 'MIXED_INCOMPATIBLE_FORMATS', 'Select one cricket format cohort.');
      }
      if (opts?.insufficientDuel) {
        return okResponse(
          buildDuel({
            data_status: 'insufficient_data',
            match_history: [],
            phase_splits: [],
            summary: {
              ...buildDuel().summary,
              balls_faced: 0,
              legal_balls: 0,
              overs: '0.0',
              batter_runs: 0,
              bowler_credited_wickets: 0,
              strike_rate: null,
              economy_rate: null,
              data_status: 'insufficient_data',
            },
            verdict: {
              ...buildDuel().verdict,
              status: 'insufficient_data',
              tactical_edge: 'insufficient_sample',
              confidence_score: 0,
              sample_size_balls: 0,
            },
          }),
        );
      }
      if (opts?.odiDisabled || fmt === 'ODI') {
        return okResponse(
          buildDuel({
            canonical_format: 'ODI',
            format_group: 'ODI_LA',
            verdict: {
              ...buildDuel().verdict,
              shrunk_sr_estimate: null,
              shrunk_estimate_is_enabled: false,
            },
            shrinkage_estimate: {
              ...buildDuel().shrinkage_estimate!,
              shrinkage_policy_status: 'disabled_unvalidated',
              format_group: 'ODI_LA',
              k_balls: 60,
              shrunk_sr: null,
            },
          }),
        );
      }
      if (opts?.hundredFiveBall || fmt === 'Hundred') {
        return okResponse(
          buildDuel({
            batter_id: 'b2664905',
            batter_name: 'TT Beaumont',
            bowler_id: '38b4583c',
            bowler_name: 'LK Bell',
            canonical_format: 'Hundred',
            gender: 'female',
            balls_per_over: 5,
            summary: { ...buildDuel().summary, overs: '2.4', balls_per_over: 5 },
          }),
        );
      }
      return okResponse(buildDuel());
    }
    if (path.endsWith('/matchup-finder/bowler-vs-lineup')) {
      return okResponse(SAMPLE_LINEUP);
    }
    if (path.endsWith('/matchup-finder/batter-vs-attack')) {
      return okResponse(SAMPLE_ATTACK);
    }
    if (path.endsWith('/matchup-finder/matrix')) {
      if (opts?.emptyMatrix) {
        return okResponse({
          ...SAMPLE_MATRIX,
          canonical_format: 'First-Class',
          gender: 'female',
          data_status: 'insufficient_data',
          batters: [],
          bowlers: [],
          cells: [],
        });
      }
      return okResponse(SAMPLE_MATRIX);
    }
    if (path.endsWith('/matchup-finder/alternatives')) {
      return okResponse(SAMPLE_ALTERNATIVES);
    }

    return okResponse({});
  });
}

function renderMatchupFinder(initialUrl = '/matchup-finder') {
  return render(
    <MemoryRouter initialEntries={[initialUrl]}>
      <FiltersProvider>
        <AppRoutes />
      </FiltersProvider>
    </MemoryRouter>,
  );
}

describe('Phase F.4: Tactical Matchup Finder UI & Integration', () => {
  beforeEach(() => {
    clearMatchupFinderClientCache();
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('renders Direct Duel, Match History Timeline, Observed vs Shrunk SR labels, and Hundred 5-ball pill', async () => {
    installFetchMock();
    renderMatchupFinder('/matchup-finder?mode=duel&batter=ba607b88&bowler=14f96089&format=T20I&gender=male');

    expect(
      await screen.findByText(/Balanced Historical Duel: V Kohli vs A Zampa/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/Observed Data · Ground Truth/i)).toBeInTheDocument();
    expect(screen.getByText(/Estimate · Model Prior/i)).toBeInTheDocument();
    expect(screen.getByText('128.55')).toBeInTheDocument();

    // Match History Timeline
    const timeline = screen.getByRole('region', { name: /Match History Timeline/i });
    expect(within(timeline).getByText(/Australia tour of India/i)).toBeInTheDocument();
    expect(within(timeline).getByRole('link', { name: /Scorecard/i })).toHaveAttribute(
      'href',
      '/match-centre/match_ind_aus_2022',
    );

    // ODI format cleanly shows disabled shrinkage note
    fireEvent.change(screen.getByLabelText('Format filter'), { target: { value: 'ODI' } });
    expect(await screen.findByText(/Disabled for ODI \/ List-A/i)).toBeInTheDocument();

    // Women's Hundred 5-ball indicator
    fireEvent.change(screen.getByLabelText('Format filter'), { target: { value: 'Hundred' } });
    expect(await screen.findByText(/5-ball Hundred overs/i)).toBeInTheDocument();
  });

  it('renders Bowler vs Lineup and Batter vs Attack with separated Observed vs Shrunk metrics & low-sample distinction', async () => {
    installFetchMock();
    renderMatchupFinder(
      '/matchup-finder?mode=lineup&bowler=14f96089&battingTeam=male_intl_india&format=T20I&gender=male',
    );

    expect(await screen.findByText(/Bowler vs Lineup: A Zampa vs India/i)).toBeInTheDocument();
    expect(screen.getByText(/Evidence-Backed Matchup Targets \(1\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Insufficient \/ Low-Sample Lineup Rows \(1\)/i)).toBeInTheDocument();
    expect(screen.getByText('Low Sample Batter')).toBeInTheDocument();

    // Switch to Batter vs Attack preserving active format & gender filters
    fireEvent.click(screen.getByRole('tab', { name: /Batter vs Attack/i }));
    fireEvent.change(screen.getByLabelText('Selected Batter'), { target: { value: 'Kohli' } });
    fireEvent.click(await screen.findByText(/V Kohli/i));
    fireEvent.change(screen.getByLabelText('Opposing Bowling Team'), {
      target: { value: 'male_intl_australia' },
    });

    expect(
      await screen.findByText(/Batter vs Attack: V Kohli vs Australia/i),
    ).toBeInTheDocument();
    const table = screen.getByRole('table');
    expect(within(table).getByText('Observed SR')).toBeInTheDocument();
    expect(within(table).getByText('Shrunk SR (Est.)')).toBeInTheDocument();
  });

  it('renders interactive Lineup vs Attack Matrix distinguishing 0-ball No Data vs Low Sample and enforces 11-player cap', async () => {
    installFetchMock();
    renderMatchupFinder(
      '/matchup-finder?mode=matrix&battingTeam=male_intl_india&bowlingTeam=male_intl_australia&format=T20I&gender=male',
    );

    expect(await screen.findByText(/Lineup vs Attack Matrix \(2 × 2\)/i)).toBeInTheDocument();

    // Inspect zero-ball cell vs low-sample cell
    const zeroCellBtn = screen.getByRole('button', {
      name: /Matrix cell V Kohli vs MA Starc/i,
    });
    expect(within(zeroCellBtn).getByText('No Data')).toBeInTheDocument();
    fireEvent.click(zeroCellBtn);
    const cellInspector = screen.getByRole('region', { name: /Selected Matrix Cell Details/i });
    expect(
      within(cellInspector).getByText(/Zero balls is distinct from poor performance/i),
    ).toBeInTheDocument();

    // Inspect low-sample cell -> click Open Full Direct Duel
    fireEvent.click(
      screen.getByRole('button', { name: /Matrix cell S Dhawan vs A Zampa/i }),
    );
    expect(
      within(cellInspector).getByText(/Below the 12-ball sample gate/i),
    ).toBeInTheDocument();

    // Verify API helper strictly blocks > 11 batters or bowlers
    expect(() =>
      fetchMatchupMatrix(
        {
          batterIds: Array.from({ length: 12 }, (_, i) => `b_${i}`),
          bowlingTeamId: 'male_intl_australia',
        },
        { scope: 'universal', canonicalFormat: 'T20I', includeDomestic: false, includeSuperOver: false },
      ),
    ).toThrow(/at most 11 players/i);
  });

  it('opens Alternative Matchups Drawer, separates ranked vs suppressed candidates, and drills into Direct Duel', async () => {
    installFetchMock();
    renderMatchupFinder('/matchup-finder?mode=duel&batter=ba607b88&bowler=14f96089&format=T20I&gender=male');

    expect(await screen.findByText(/Balanced Historical Duel/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Alternative Matchups Drawer/i }));

    const drawer = await screen.findByRole('dialog', { name: /Alternative Matchups Drawer/i });
    expect(await within(drawer).findByText('JR Hazlewood')).toBeInTheDocument();
    expect(within(drawer).getByText(/#1/i)).toBeInTheDocument();
    expect(within(drawer).getByText(/Low-Sample \/ Unranked Candidates \(1\)/i)).toBeInTheDocument();

    // Reveal suppressed candidate KW Richardson
    fireEvent.click(within(drawer).getByRole('button', { name: /Show Suppressed/i }));
    expect(within(drawer).getByText('KW Richardson')).toBeInTheDocument();
  });

  it('handles insufficient-data state, MIXED_INCOMPATIBLE_FORMATS recovery, HTTP retry, filter resets, and LRU cache', async () => {
    const fetchSpy = installFetchMock({ failDuelMixed: true });
    renderMatchupFinder('/matchup-finder?mode=duel&batter=ba607b88&bowler=14f96089');

    expect(await screen.findByText(/Select a Single Cricket Format Cohort/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'T20I' }));
    expect(await screen.findByText(/Balanced Historical Duel/i)).toBeInTheDocument();

    // Switch white-ball phase -> switch to Test -> white-ball phase auto-clears cleanly
    fireEvent.change(screen.getByLabelText('Phase filter'), { target: { value: 'powerplay' } });
    fireEvent.change(screen.getByLabelText('Format filter'), { target: { value: 'Test' } });
    expect((screen.getByLabelText('Phase filter') as HTMLSelectElement).value).toBe('');

    // Verify LRU cache hit when switching back to T20I
    const duelCallsBefore = fetchSpy.mock.calls.filter(([u]) =>
      String(u).includes('/matchup-finder/duel'),
    ).length;
    fireEvent.change(screen.getByLabelText('Format filter'), { target: { value: 'T20I' } });
    await screen.findByText(/Balanced Historical Duel/i);
    const duelCallsAfter = fetchSpy.mock.calls.filter(([u]) =>
      String(u).includes('/matchup-finder/duel'),
    ).length;
    expect(duelCallsAfter).toBe(duelCallsBefore);

    // Zero-history insufficient data state
    cleanup();
    clearMatchupFinderClientCache();
    installFetchMock({ insufficientDuel: true });
    renderMatchupFinder('/matchup-finder?mode=duel&batter=ba607b88&bowler=38b4583c&format=T20');
    expect(
      await screen.findByText(/Insufficient Direct Head-to-Head History/i),
    ).toBeInTheDocument();

    // HTTP 500 error recovery with Retry button
    cleanup();
    clearMatchupFinderClientCache();
    installFetchMock({ failServerOnce: true });
    renderMatchupFinder('/matchup-finder?mode=duel&batter=ba607b88&bowler=14f96089&format=T20I');
    expect(await screen.findByText(/API Error \(INTERNAL_ERROR\)/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Retry/i }));
    expect(await screen.findByText(/Balanced Historical Duel/i)).toBeInTheDocument();
  });

  it('supports mobile viewport width cleanly without hiding controls', async () => {
    window.innerWidth = 390;
    window.dispatchEvent(new Event('resize'));
    installFetchMock();
    renderMatchupFinder('/matchup-finder?mode=duel&batter=ba607b88&bowler=14f96089&format=T20I');

    expect(await screen.findByText(/Tactical Matchup Finder/i)).toBeInTheDocument();
    expect(await screen.findByText(/Balanced Historical Duel/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Alternative Matchups Drawer/i })).toBeVisible();
  });
});
