import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import { clearPlayerDnaClientCache } from '../api/playerDnaApi';
import { FiltersProvider } from '../context/FiltersContext';
import type {
  BattingDNAProfile,
  BowlingDNAProfile,
  CareerEvolutionProfile,
  DNAMetricValue,
  OppositionDNAProfile,
  PlayerArchetypesProfile,
  PlayerDNAProfile,
  PlayerSimilarityProfile,
  PlayerSummary,
  PressureDNAProfile,
  VenueDNAProfile,
} from '../types/api';

const PROVENANCE = {
  scope: 'universal',
  data_cutoff_date: '2026-04-01',
  dataset_version: 'test-universal',
  model_version: null,
  notes: null,
};

function makeMetric(
  value: number | string | null,
  unit: string,
  denominator = 100,
  denominatorLabel = 'balls',
  kind: 'measured' | 'derived' = 'measured',
  status: 'available' | 'low_sample' | 'insufficient_data' | 'not_applicable' = 'available',
): DNAMetricValue {
  return {
    value,
    unit,
    denominator,
    denominator_label: denominatorLabel,
    metric_kind: kind,
    data_status: status,
    definition: `Definition for ${unit}`,
  };
}

const SAMPLE_PLAYERS: PlayerSummary[] = [
  {
    player_id: 'p_vk',
    name: 'Virat Kohli',
    unique_name: 'V Kohli',
    is_ipl_player: true,
    has_male_matches: true,
    has_female_matches: false,
    has_international_matches: true,
    aliases: ['V Kohli'],
  },
  {
    player_id: 'p_sm',
    name: 'Smriti Mandhana',
    unique_name: 'S Mandhana',
    is_ipl_player: false,
    has_male_matches: false,
    has_female_matches: true,
    has_international_matches: true,
    aliases: ['S Mandhana'],
  },
];

const SAMPLE_OVERVIEW: PlayerDNAProfile = {
  player_id: 'p_vk',
  name: 'Virat Kohli',
  unique_name: 'V Kohli',
  is_ipl_player: true,
  has_male_matches: true,
  has_female_matches: false,
  has_international_matches: true,
  aliases: ['V Kohli'],
  scope: 'universal',
  career_batting: {
    innings_batted: 112,
    runs: 4188,
    balls_faced: 3050,
    fours: 375,
    sixes: 124,
    dot_balls: 980,
    boundary_runs: 2244,
    dismissals: 86,
    not_outs: 26,
    highest_score: 122,
    fifties: 38,
    hundreds: 1,
    average: 48.7,
    strike_rate: 137.31,
    boundary_ball_pct: 16.36,
    boundary_runs_pct: 53.58,
    dot_pct: 32.13,
    is_low_sample: false,
    sample_warning: null,
  },
  career_bowling: {
    innings_bowled: 13,
    deliveries_bowled: 158,
    legal_balls: 152,
    overs: '25.2',
    runs_conceded: 204,
    wickets: 4,
    maidens: 0,
    five_wicket_hauls: 0,
    dot_balls: 54,
    wides: 6,
    noballs: 0,
    economy: 8.05,
    bowling_average: 51.0,
    bowling_strike_rate: 38.0,
    dot_pct: 35.5,
    is_low_sample: true,
    sample_warning: 'Fewer than 240 legal balls bowled.',
  },
  phase_batting: [
    {
      phase: 'powerplay',
      innings_batted: 90,
      runs: 1420,
      balls_faced: 1090,
      fours: 160,
      sixes: 32,
      dot_balls: 410,
      boundary_runs: 832,
      dismissals: 25,
      not_outs: 65,
      average: 56.8,
      strike_rate: 130.28,
      is_low_sample: false,
    },
  ],
  phase_bowling: [],
  format_breakdown: [
    {
      canonical_format: 'T20I',
      batting: {
        innings_batted: 112,
        runs: 4188,
        balls_faced: 3050,
        fours: 375,
        sixes: 124,
        dot_balls: 980,
        boundary_runs: 2244,
        dismissals: 86,
        not_outs: 26,
        highest_score: 122,
        fifties: 38,
        hundreds: 1,
        average: 48.7,
        strike_rate: 137.31,
        is_low_sample: false,
      },
      bowling: null,
    },
    {
      canonical_format: 'ODI',
      batting: {
        innings_batted: 280,
        runs: 13906,
        balls_faced: 14865,
        fours: 1294,
        sixes: 151,
        dot_balls: 7100,
        boundary_runs: 6082,
        dismissals: 236,
        not_outs: 44,
        highest_score: 183,
        fifties: 72,
        hundreds: 50,
        average: 58.92,
        strike_rate: 93.55,
        is_low_sample: false,
      },
      bowling: null,
    },
  ],
};

const SAMPLE_BATTING_DNA: BattingDNAProfile = {
  player_id: 'p_vk',
  name: 'Virat Kohli',
  unique_name: 'V Kohli',
  scope: 'universal',
  canonical_format: 'T20I',
  format_group: 'T20',
  formats_included: ['T20I'],
  gender: 'male',
  balls_per_over: 6,
  scheduled_overs_limit: 20,
  is_multi_innings_format: false,
  data_status: 'available',
  scoring_profile: {
    total_runs: makeMetric(4188, 'runs', 112, 'innings'),
    balls_faced: makeMetric(3050, 'balls', 112, 'innings'),
    innings_batted: makeMetric(112, 'innings', 112, 'innings'),
    dismissals: makeMetric(86, 'dismissals', 112, 'innings'),
    not_outs: makeMetric(26, 'innings', 112, 'innings'),
    highest_score: makeMetric(122, 'runs', 112, 'innings'),
    batting_average: makeMetric(48.7, 'runs/dismissal', 86, 'dismissals', 'derived'),
    strike_rate: makeMetric(137.31, 'runs/100b', 3050, 'balls', 'derived'),
    boundary_pct: makeMetric(16.36, 'pct', 3050, 'balls', 'derived'),
    dot_ball_pct: makeMetric(32.13, 'pct', 3050, 'balls', 'derived'),
    boundary_runs: makeMetric(2244, 'runs', 4188, 'runs'),
    boundary_runs_pct: makeMetric(53.58, 'pct', 4188, 'runs', 'derived'),
    running_runs: makeMetric(1944, 'runs', 4188, 'runs'),
    running_runs_pct: makeMetric(46.42, 'pct', 4188, 'runs', 'derived'),
    strike_rotation_pct: makeMetric(48.5, 'pct', 3050, 'balls', 'derived'),
    run_distribution: [
      { outcome: 'dot', count: 980, runs_contributed: 0, pct_of_balls_faced: 32.1, pct_of_runs: 0 },
      { outcome: 'single', count: 1200, runs_contributed: 1200, pct_of_balls_faced: 39.3, pct_of_runs: 28.7 },
      { outcome: 'two', count: 360, runs_contributed: 720, pct_of_balls_faced: 11.8, pct_of_runs: 17.2 },
      { outcome: 'four', count: 375, runs_contributed: 1500, pct_of_balls_faced: 12.3, pct_of_runs: 35.8 },
      { outcome: 'six', count: 124, runs_contributed: 744, pct_of_balls_faced: 4.1, pct_of_runs: 17.8 },
    ],
  },
  scoring_progression: {
    phase_framework: 'white_ball_overs',
    phases: [
      {
        phase: 'powerplay',
        innings_batted: 90,
        runs: 1420,
        balls_faced: 1090,
        dismissals: 25,
        fours: 160,
        sixes: 32,
        dot_balls: 410,
        average: 56.8,
        strike_rate: 130.28,
        boundary_pct: 17.6,
        dot_pct: 37.6,
        run_share_pct: 33.9,
        is_low_sample: false,
        data_status: 'available',
      },
      {
        phase: 'death',
        innings_batted: 45,
        runs: 1080,
        balls_faced: 580,
        dismissals: 28,
        fours: 88,
        sixes: 62,
        dot_balls: 140,
        average: 38.57,
        strike_rate: 186.21,
        boundary_pct: 25.86,
        dot_pct: 24.14,
        run_share_pct: 25.8,
        is_low_sample: false,
        data_status: 'available',
      },
    ],
    innings_entry_progression: [
      {
        bucket_key: 'balls_1_10',
        label: 'Balls 1-10',
        innings_reached: 112,
        balls_faced: 950,
        runs: 1120,
        dismissals: 22,
        strike_rate: 117.89,
        boundary_pct: 14.2,
        dot_pct: 38.0,
        data_status: 'available',
      },
      {
        bucket_key: 'balls_36_plus',
        label: 'Balls 36+',
        innings_reached: 42,
        balls_faced: 620,
        runs: 1140,
        dismissals: 20,
        strike_rate: 183.87,
        boundary_pct: 24.5,
        dot_pct: 20.1,
        data_status: 'available',
      },
    ],
    innings_number_splits: null,
  },
  consistency_profile: {
    innings_denominator: 112,
    active_batted_innings: 112,
    zero_ball_non_striker_innings: 0,
    median_runs_per_innings: makeMetric(32.5, 'runs', 112, 'innings', 'derived'),
    std_dev_runs_per_innings: makeMetric(28.4, 'runs', 112, 'innings', 'derived'),
    iqr_runs_per_innings: makeMetric(44.0, 'runs', 112, 'innings', 'derived'),
    thirty_plus_count: 61,
    thirty_plus_frequency_pct: makeMetric(54.5, 'pct', 112, 'innings', 'derived'),
    fifty_plus_count: 39,
    fifties_50_to_99_count: 38,
    fifty_plus_frequency_pct: makeMetric(34.8, 'pct', 112, 'innings', 'derived'),
    hundred_plus_count: 1,
    hundred_plus_frequency_pct: makeMetric(0.9, 'pct', 112, 'innings', 'derived'),
    duck_count: 7,
    duck_frequency_pct: makeMetric(6.3, 'pct', 112, 'innings', 'derived'),
    not_out_count: 26,
    not_out_frequency_pct: makeMetric(23.2, 'pct', 112, 'innings', 'derived'),
    consecutive_scoring_trends: {
      innings_analyzed: 112,
      max_consecutive_30_plus: 5,
      max_consecutive_50_plus: 3,
      current_30_plus_streak: 2,
      last_5_innings_runs: 215,
      last_5_innings_avg: 53.75,
      last_5_innings_sr: 145.2,
      last_10_innings_runs: 410,
      last_10_innings_avg: 51.25,
      last_10_innings_sr: 141.4,
      recent_form_status: 'above_baseline',
      data_status: 'available',
    },
  },
  unsupported_metrics: [
    {
      metric_key: 'wagon_wheel_zones',
      label: 'Wagon-Wheel & Shot Zones',
      status: 'unsupported',
      reason: 'Spatial shot coordinates are not present in Cricsheet ball-by-ball files.',
    },
  ],
};

const SAMPLE_HUNDRED_BOWLING: BowlingDNAProfile = {
  player_id: 'p_vk',
  name: 'Virat Kohli',
  unique_name: 'V Kohli',
  scope: 'universal',
  canonical_format: 'Hundred',
  format_group: 'Hundred',
  formats_included: ['Hundred'],
  gender: 'male',
  balls_per_over: 5,
  scheduled_overs_limit: 20,
  is_multi_innings_format: false,
  phase_framework: 'white_ball_overs',
  data_status: 'available',
  bowling_profile: {
    overs: makeMetric('14.4', 'overs', 74, '5-ball legal balls'),
    legal_balls: makeMetric(74, 'balls', 74, 'balls'),
    deliveries_bowled: makeMetric(77, 'deliveries', 77, 'deliveries'),
    runs_conceded: makeMetric(92, 'runs', 74, 'legal balls'),
    wickets: makeMetric(6, 'wickets', 74, 'legal balls'),
    bowling_average: makeMetric(15.33, 'runs/wkt', 6, 'wickets', 'derived'),
    economy_rate: makeMetric(6.22, 'runs/5-ball over', 74, 'legal balls', 'derived'),
    bowling_strike_rate: makeMetric(12.3, 'balls/wkt', 6, 'wickets', 'derived'),
    dot_ball_pct: makeMetric(41.9, 'pct', 74, 'legal balls', 'derived'),
    boundary_conceded_pct: makeMetric(12.2, 'pct', 74, 'legal balls', 'derived'),
    boundary_runs_conceded_pct: makeMetric(41.3, 'pct', 92, 'runs', 'derived'),
    wicket_frequency_pct: makeMetric(8.1, 'pct', 74, 'legal balls', 'derived'),
    wickets_per_innings: makeMetric(1.2, 'wkts/inn', 5, 'innings', 'derived'),
    extras_breakdown: {
      wides: 3,
      wide_runs: 3,
      noballs: 0,
      noball_runs: 0,
      byes_in_overs: 0,
      legbyes_in_overs: 2,
      penalty_in_overs: 0,
      fours_conceded: 6,
      sixes_conceded: 2,
    },
  },
  phase_analysis: [
    {
      phase: 'middle',
      innings_bowled: 5,
      legal_balls: 50,
      overs: '10.0',
      runs_conceded: 58,
      wickets: 4,
      dot_balls: 21,
      fours_conceded: 4,
      sixes_conceded: 1,
      economy: 5.8,
      bowling_average: 14.5,
      bowling_strike_rate: 12.5,
      dot_pct: 42.0,
      boundary_conceded_pct: 10.0,
      wicket_share_pct: 66.7,
      ball_share_pct: 67.6,
      is_low_sample: false,
      data_status: 'available',
    },
  ],
  consistency_profile: {
    innings_bowled: 5,
    full_over_spells: 5,
    excluded_partial_spells: 0,
    economy_std_dev: makeMetric(1.15, 'econ', 5, 'spells', 'derived'),
    median_economy: makeMetric(6.0, 'econ', 5, 'spells', 'derived'),
    wicket_taking_innings_count: 4,
    wicket_taking_innings_pct: makeMetric(80.0, 'pct', 5, 'innings', 'derived'),
    wicketless_innings_count: 1,
    maiden_overs_count: 1,
    maiden_overs_pct: makeMetric(7.1, 'pct', 14, 'overs', 'derived'),
    best_bowling_figures: makeMetric('2/14', 'w/r', 5, 'innings'),
    best_bowling_wickets: 2,
    best_bowling_runs: 14,
    two_plus_wickets_count: 2,
    three_plus_wickets_count: 0,
    three_wicket_innings_pct: makeMetric(0.0, 'pct', 5, 'innings', 'derived'),
    four_plus_wickets_count: 0,
    four_wicket_innings_pct: makeMetric(0.0, 'pct', 5, 'innings', 'derived'),
    five_plus_wickets_count: 0,
    five_wicket_innings_pct: makeMetric(0.0, 'pct', 5, 'innings', 'derived'),
    last_5_innings_wickets: 6,
    last_5_innings_economy: 6.22,
  },
  innings_number_splits: null,
  unsupported_metrics: [],
};

const SAMPLE_PRESSURE_DNA: PressureDNAProfile = {
  player_id: 'p_vk',
  name: 'Virat Kohli',
  unique_name: 'V Kohli',
  scope: 'universal',
  canonical_format: 'T20I',
  formats_included: ['T20I'],
  gender: 'male',
  balls_per_over: 6,
  data_status: 'available',
  batting_situations: [
    {
      situation_key: 'chasing_successful',
      label: 'Successful Chases (Won)',
      role: 'batting',
      rule_definition: 'Innings 2 batting when chasing team won the completed match.',
      metric_kind: 'measured',
      is_retrospective_outcome: true,
      outcome_note: 'Uses final match winner; descriptive only.',
      matches_count: 40,
      innings_count: 38,
      balls_or_legal_balls: 1180,
      runs: 1710,
      wickets_or_dismissals: 19,
      average: 90.0,
      strike_rate_or_economy: 144.92,
      is_low_sample: false,
      data_status: 'available',
    },
  ],
  bowling_situations: [],
  pressure_classifications: [
    {
      tag_key: 'chase_anchor_qualifier',
      label: 'High-Average Chaser',
      role: 'batting',
      is_heuristic: true,
      metric_kind: 'derived',
      label_granted: true,
      confidence: 'high',
      rule_summary: 'Chasing batting average >= 40 across >= 10 innings.',
      supporting_metrics: { chasing_innings: 55, chasing_average: 67.1 },
    },
  ],
};

const SAMPLE_OPPOSITION_DNA: OppositionDNAProfile = {
  player_id: 'p_vk',
  name: 'Virat Kohli',
  unique_name: 'V Kohli',
  scope: 'universal',
  canonical_format: 'T20I',
  formats_included: ['T20I'],
  data_status: 'available',
  batting_by_opponent: [
    {
      opponent_team_id: 'aus',
      opponent_team_name: 'Australia',
      canonical_format: 'T20I',
      matches_count: 23,
      innings_batted: 22,
      runs: 794,
      balls_faced: 550,
      dismissals: 16,
      not_outs: 6,
      highest_score: 90,
      fifties: 8,
      hundreds: 0,
      average: 49.63,
      strike_rate: 144.36,
      boundary_pct: 17.5,
      dot_pct: 29.0,
      is_low_sample: false,
      data_status: 'available',
    },
    {
      opponent_team_id: 'ire',
      opponent_team_name: 'Ireland',
      canonical_format: 'T20I',
      matches_count: 2,
      innings_batted: 2,
      runs: 10,
      balls_faced: 12,
      dismissals: 2,
      not_outs: 0,
      highest_score: 9,
      fifties: 0,
      hundreds: 0,
      average: 5.0,
      strike_rate: 83.33,
      is_low_sample: true,
      sample_warning: 'Low innings sample (<5 innings).',
      data_status: 'low_sample',
    },
  ],
  bowling_by_opponent: [],
};

const SAMPLE_VENUE_DNA: VenueDNAProfile = {
  player_id: 'p_vk',
  name: 'Virat Kohli',
  unique_name: 'V Kohli',
  scope: 'universal',
  canonical_format: 'T20I',
  formats_included: ['T20I'],
  data_status: 'available',
  batting_by_venue: [
    {
      venue_id: 'v_mcg',
      canonical_venue_name: 'Melbourne Cricket Ground',
      unique_venue_name: 'Melbourne Cricket Ground',
      canonical_format: 'T20I',
      matches_count: 5,
      innings_batted: 5,
      runs: 238,
      balls_faced: 162,
      dismissals: 3,
      not_outs: 2,
      highest_score: 82,
      average: 79.33,
      strike_rate: 146.91,
      is_low_sample: false,
      data_status: 'available',
    },
  ],
  bowling_by_venue: [],
};

const SAMPLE_EVOLUTION_DNA: CareerEvolutionProfile = {
  player_id: 'p_vk',
  name: 'Virat Kohli',
  unique_name: 'V Kohli',
  scope: 'universal',
  canonical_format: 'T20I',
  formats_included: ['T20I'],
  data_status: 'available',
  yearly_progression: [
    {
      period: '2022',
      period_type: 'year',
      canonical_format: 'T20I',
      matches_count: 20,
      innings_batted: 20,
      runs: 781,
      balls_faced: 565,
      batting_average: 55.79,
      strike_rate: 138.23,
      fifties: 8,
      hundreds: 1,
      innings_bowled: 0,
      legal_balls: 0,
      runs_conceded: 0,
      wickets: 0,
      is_low_sample: false,
      data_status: 'available',
    },
  ],
  season_progression: [
    {
      period: '2022/23',
      period_type: 'season',
      canonical_format: 'T20I',
      matches_count: 14,
      innings_batted: 14,
      runs: 540,
      balls_faced: 380,
      batting_average: 60.0,
      strike_rate: 142.1,
      fifties: 6,
      hundreds: 0,
      innings_bowled: 0,
      legal_balls: 0,
      runs_conceded: 0,
      wickets: 0,
      is_low_sample: false,
      data_status: 'available',
    },
  ],
  recent_vs_career: [
    {
      canonical_format: 'T20I',
      recent_period: 'Last 12 Months',
      recent_innings_batted: 12,
      career_innings_batted: 112,
      recent_batting_avg: 44.5,
      career_batting_avg: 48.7,
      recent_strike_rate: 145.0,
      career_strike_rate: 137.31,
      recent_innings_bowled: 0,
      career_innings_bowled: 13,
      data_status: 'available',
    },
  ],
};

const SAMPLE_ARCHETYPES: PlayerArchetypesProfile = {
  player_id: 'p_vk',
  name: 'Virat Kohli',
  unique_name: 'V Kohli',
  scope: 'universal',
  canonical_format: 'T20I',
  format_group: 'T20',
  formats_included: ['T20I'],
  gender: 'male',
  is_heuristic: true,
  classification_method: 'Rule-based format-aware thresholds',
  data_status: 'available',
  archetypes: [
    {
      archetype_id: 'anchor_accumulator',
      label: 'Anchor Accumulator',
      role: 'batting',
      confidence: 'high',
      is_heuristic: true,
      rules_triggered: ['Batting Average >= 35 across >= 15 innings', 'Dot-ball % <= 36%'],
      supporting_metrics: { average: 48.7, strike_rate: 137.31 },
    },
  ],
};

const SAMPLE_SIMILARITY: PlayerSimilarityProfile = {
  player_id: 'p_vk',
  name: 'Virat Kohli',
  unique_name: 'V Kohli',
  role: 'batting',
  scope: 'universal',
  canonical_format: 'T20I',
  format_group: 'T20',
  formats_included: ['T20I'],
  gender: 'male',
  cohort_size: 84,
  data_status: 'available',
  disclaimer: 'Statistical Z-score proximity within compatible cohort; not biomechanical identity.',
  features_used: ['batting_average', 'strike_rate', 'boundary_pct', 'dot_pct'],
  similar_players: [
    {
      player_id: 'p_babar',
      name: 'Babar Azam',
      unique_name: 'Babar Azam',
      similarity_score: 88.4,
      supporting_stats: { runs: 4145, strike_rate: 129.1 },
      top_matching_metrics: [
        {
          metric: 'batting_average',
          target_value: 48.7,
          peer_value: 41.04,
          z_diff: 0.42,
          alignment: 'very_close',
        },
      ],
      metric_contributions: [],
    },
  ],
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function envelope<T>(data: T, extra?: Record<string, unknown>) {
  return {
    status: 'ok',
    provenance: PROVENANCE,
    data,
    ...(extra || {}),
  };
}

function createFetchRouter(
  overrides?: Partial<Record<string, (url: URL) => Response>>,
) {
  const calledPaths: string[] = [];
  const spy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
    const rawUrl = typeof input === 'string' ? input : input.toString();
    const parsed = new URL(rawUrl, 'http://localhost');
    const path = parsed.pathname.replace('/api/v1', '');
    calledPaths.push(`${path}${parsed.search}`);

    if (overrides) {
      for (const [pattern, handler] of Object.entries(overrides)) {
        if (path === pattern || path.startsWith(pattern)) {
          return handler!(parsed);
        }
      }
    }

    if (path === '/health') {
      return jsonResponse(
        envelope({
          status: 'ok',
          tables_loaded: { universal_matches: 15000 },
          total_deliveries: 11700000,
          models_available: [],
        }),
      );
    }
    if (path === '/competitions') {
      return jsonResponse(envelope([]));
    }
    if (path === '/seasons') {
      return jsonResponse(envelope([]));
    }
    if (path === '/teams') {
      return jsonResponse(
        envelope([], { meta: { page: 1, page_size: 100, total: 0 } }),
      );
    }
    if (path === '/venues') {
      return jsonResponse(
        envelope([], { meta: { page: 1, page_size: 100, total: 0 } }),
      );
    }
    if (path === '/players') {
      const q = (parsed.searchParams.get('q') || '').toLowerCase();
      const gender = parsed.searchParams.get('gender');
      const filtered = SAMPLE_PLAYERS.filter((p) => {
        if (gender === 'female' && !p.has_female_matches) return false;
        if (gender === 'male' && !p.has_male_matches) return false;
        if (q && !p.name.toLowerCase().includes(q)) return false;
        return true;
      });
      return jsonResponse(
        envelope(filtered, {
          meta: { page: 1, page_size: 18, total: filtered.length },
        }),
      );
    }
    if (path === '/players/p_vk' || path === '/players/p_babar') {
      const pid = path.endsWith('p_babar') ? 'p_babar' : 'p_vk';
      const name = pid === 'p_babar' ? 'Babar Azam' : 'Virat Kohli';
      return jsonResponse(envelope({ ...SAMPLE_OVERVIEW, player_id: pid, name }));
    }
    if (path === '/players/p_vk/dna/batting') {
      return jsonResponse(envelope(SAMPLE_BATTING_DNA));
    }
    if (path === '/players/p_vk/dna/bowling') {
      const fmt = parsed.searchParams.get('canonical_format');
      return jsonResponse(
        envelope(
          fmt === 'Hundred'
            ? SAMPLE_HUNDRED_BOWLING
            : { ...SAMPLE_HUNDRED_BOWLING, canonical_format: 'T20I', balls_per_over: 6 },
        ),
      );
    }
    if (path === '/players/p_vk/dna/pressure') {
      return jsonResponse(envelope(SAMPLE_PRESSURE_DNA));
    }
    if (path === '/players/p_vk/dna/opposition') {
      return jsonResponse(envelope(SAMPLE_OPPOSITION_DNA));
    }
    if (path === '/players/p_vk/dna/venues') {
      return jsonResponse(envelope(SAMPLE_VENUE_DNA));
    }
    if (path === '/players/p_vk/dna/evolution') {
      return jsonResponse(envelope(SAMPLE_EVOLUTION_DNA));
    }
    if (path === '/players/p_vk/dna/archetypes') {
      return jsonResponse(envelope(SAMPLE_ARCHETYPES));
    }
    if (path === '/players/p_vk/dna/similarity') {
      return jsonResponse(envelope(SAMPLE_SIMILARITY));
    }

    return jsonResponse(envelope({}));
  });

  return { spy, calledPaths };
}

describe('Cricket DNA Engine — Player Intelligence Frontend', () => {
  beforeEach(() => {
    clearPlayerDnaClientCache();
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('renders Universal Player Directory, filters by Women cricket, and opens a player profile', async () => {
    createFetchRouter();

    render(
      <MemoryRouter initialEntries={['/player-intelligence']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByText('Universal Player Directory')).toBeInTheDocument();
    expect(await screen.findByText('Virat Kohli')).toBeInTheDocument();
    expect(screen.getByText('Smriti Mandhana')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: "Women's" }));
    await waitFor(() => {
      expect(screen.queryByText('Virat Kohli')).not.toBeInTheDocument();
    });
    expect(screen.getByText('Smriti Mandhana')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'All Genders' }));
    const vkCard = await screen.findByText('Virat Kohli');
    fireEvent.click(vkCard);

    expect(await screen.findByText('Career Batting Summary')).toBeInTheDocument();
    expect(screen.getByText('Format Breakdown Matrix')).toBeInTheDocument();
  });

  it('supports direct ?player= navigation, lazy-loads active tabs, and reuses client cache', async () => {
    const { calledPaths } = createFetchRouter();

    render(
      <MemoryRouter initialEntries={['/player-intelligence?player=p_vk']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByText('Career Batting Summary')).toBeInTheDocument();
    expect(calledPaths.some((p) => p.includes('/dna/batting'))).toBe(false);
    expect(calledPaths.some((p) => p.includes('/dna/bowling'))).toBe(false);
    expect(calledPaths.some((p) => p.includes('/dna/pressure'))).toBe(false);
    expect(calledPaths.some((p) => p.includes('/dna/archetypes'))).toBe(false);

    // Click Batting DNA -> triggers /dna/batting
    fireEvent.click(screen.getByRole('tab', { name: /Batting DNA/i }));
    expect(await screen.findByText('Boundary Runs vs Running Between Wickets')).toBeInTheDocument();
    expect(screen.getByText('Wagon-Wheel & Shot Zones')).toBeInTheDocument();
    const batCallsBefore = calledPaths.filter((p) => p.includes('/dna/batting')).length;
    expect(batCallsBefore).toBe(1);

    // Switch away and back -> served from client cache without a second network call
    fireEvent.click(screen.getByRole('tab', { name: /Overview/i }));
    fireEvent.click(screen.getByRole('tab', { name: /Batting DNA/i }));
    await screen.findByText('Boundary Runs vs Running Between Wickets');
    const batCallsAfter = calledPaths.filter((p) => p.includes('/dna/batting')).length;
    expect(batCallsAfter).toBe(1);
  });

  it('displays Five-Ball Overs explicitly for Hundred in Bowling DNA', async () => {
    createFetchRouter();

    render(
      <MemoryRouter initialEntries={['/player-intelligence?player=p_vk']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    await screen.findByText('Format Breakdown Matrix');
    fireEvent.change(screen.getByLabelText('Filter by Format'), { target: { value: 'Hundred' } });
    fireEvent.click(screen.getByRole('tab', { name: /Bowling DNA/i }));

    expect(await screen.findByText('Five-Ball Overs (The Hundred)')).toBeInTheDocument();
    expect(screen.getByText('5-Ball Overs')).toBeInTheDocument();
    expect(screen.getByText('14.4')).toBeInTheDocument();
  });

  it('renders CohortRequiredBanner on MIXED_INCOMPATIBLE_FORMATS and recovers cleanly', async () => {
    let allowMixed = false;
    createFetchRouter({
      '/players/p_vk/dna/batting': (url) => {
        if (!url.searchParams.get('canonical_format') && !allowMixed) {
          return jsonResponse(
            {
              status: 'error',
              error: {
                code: 'MIXED_INCOMPATIBLE_FORMATS',
                message: 'Select a specific format cohort.',
                details: { available_formats: ['ODI', 'T20I'] },
              },
            },
            400,
          );
        }
        return jsonResponse(envelope(SAMPLE_BATTING_DNA));
      },
    });

    render(
      <MemoryRouter initialEntries={['/player-intelligence?player=p_vk']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    await screen.findByText('Format Breakdown Matrix');
    fireEvent.click(screen.getByRole('tab', { name: /Batting DNA/i }));

    expect(
      await screen.findByText('Select a Format Cohort for Accurate Analysis'),
    ).toBeInTheDocument();

    allowMixed = true;
    fireEvent.click(screen.getByRole('button', { name: 'Load T20I Profile' }));
    expect(await screen.findByText('Boundary Runs vs Running Between Wickets')).toBeInTheDocument();
  });

  it('renders Pressure, Opposition/Venues, Evolution, and Archetypes/Similarity tabs and handles peer jump', async () => {
    createFetchRouter();

    render(
      <MemoryRouter initialEntries={['/player-intelligence?player=p_vk']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    await screen.findByText('Career Batting Summary');

    // Pressure tab
    fireEvent.click(screen.getByRole('tab', { name: /Pressure Analysis/i }));
    expect(
      await screen.findByText(/Retrospective Match Context vs Pre-Match Prediction/i),
    ).toBeInTheDocument();
    expect(screen.getByText('Successful Chases (Won)')).toBeInTheDocument();
    expect(screen.getByText('High-Average Chaser')).toBeInTheDocument();

    // Opposition & Venues tab
    fireEvent.click(screen.getByRole('tab', { name: /Opposition & Venues/i }));
    expect(await screen.findByText('Australia')).toBeInTheDocument();
    expect(screen.getByText('Low Sample')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Venue Splits/i }));
    expect(await screen.findByText('Melbourne Cricket Ground')).toBeInTheDocument();

    // Career Evolution tab
    fireEvent.click(screen.getByRole('tab', { name: /Career Evolution/i }));
    expect(await screen.findByText(/Recent \(Last 12 Months\) vs Career/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Season-wise/i }));
    expect(await screen.findByText('2022/23')).toBeInTheDocument();

    // Archetypes & Similar Players tab + Peer jump
    fireEvent.click(screen.getByRole('tab', { name: /Archetypes & Similar Players/i }));
    expect(await screen.findByText('Anchor Accumulator')).toBeInTheDocument();
    expect(screen.getByText('Babar Azam')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Inspect Peer DNA/i }));
    await waitFor(() => {
      expect(screen.getByText('Babar Azam')).toBeInTheDocument();
    });
  });

  it('isolates section API errors and displays insufficient_data empty states gracefully', async () => {
    createFetchRouter({
      '/players/p_vk/dna/pressure': () =>
        jsonResponse(
          {
            status: 'error',
            error: { code: 'ENGINE_BUSY', message: 'Temporary DNA compute timeout' },
          },
          503,
        ),
      '/players/p_vk/dna/batting': () =>
        jsonResponse(
          envelope({
            ...SAMPLE_BATTING_DNA,
            data_status: 'insufficient_data',
            status_reason: 'Player has 0 recorded batting deliveries for this venue.',
            scoring_profile: {
              ...SAMPLE_BATTING_DNA.scoring_profile,
              balls_faced: makeMetric(0, 'balls', 0, 'innings', 'measured', 'insufficient_data'),
            },
          }),
        ),
    });

    render(
      <MemoryRouter initialEntries={['/player-intelligence?player=p_vk']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    await screen.findByText('Career Batting Summary');

    fireEvent.click(screen.getByRole('tab', { name: /Pressure Analysis/i }));
    expect(await screen.findByText('Section Unavailable')).toBeInTheDocument();
    expect(screen.getByText('Temporary DNA compute timeout')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: /Batting DNA/i }));
    expect(await screen.findByText('Insufficient Batting Data')).toBeInTheDocument();
    expect(
      screen.getByText('Player has 0 recorded batting deliveries for this venue.'),
    ).toBeInTheDocument();
  });

  it('resets prior format and gender filters after Switch / Clear Player', async () => {
    createFetchRouter();

    render(
      <MemoryRouter initialEntries={['/player-intelligence?player=p_vk']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    await screen.findByText('Career Batting Summary');
    fireEvent.change(screen.getByLabelText('Filter by Format'), { target: { value: 'First-Class' } });
    fireEvent.change(screen.getByLabelText('Filter by Gender'), { target: { value: 'female' } });

    expect((screen.getByLabelText('Filter by Format') as HTMLSelectElement).value).toBe('First-Class');
    expect((screen.getByLabelText('Filter by Gender') as HTMLSelectElement).value).toBe('female');

    fireEvent.click(screen.getByRole('button', { name: /Switch \/ Clear Player/i }));
    expect(await screen.findByText('Universal Player Directory')).toBeInTheDocument();

    fireEvent.click(await screen.findByText('Virat Kohli'));
    await screen.findByText('Career Batting Summary');

    expect((screen.getByLabelText('Filter by Format') as HTMLSelectElement).value).toBe('');
    expect((screen.getByLabelText('Filter by Gender') as HTMLSelectElement).value).toBe('');
  });
});
