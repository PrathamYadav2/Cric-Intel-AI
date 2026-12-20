import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import {
  clearSimulationClientCache,
  compareWhatIfScenarios,
  fetchChaseSensitivityGrid,
  legalBallsToOversNumber,
  oversToLegalBalls,
  validateSimulationRequestClient,
} from '../api/simulationApi';
import { FiltersProvider } from '../context/FiltersContext';
import type {
  ChaseGridResponse,
  CompareScenariosResponse,
  MatchSimulationPresetResponse,
  ModelRunItem,
  TacticalImpactResponse,
  WhatIfSimulationResponse,
} from '../types/api';

const PROVENANCE = {
  dataset_version: 'universal-sha256:943d58dc+a1cf4dee',
  pipeline_version: '0.3.0-universal',
  generated_at_utc: '2026-12-07T13:54:11.300340+00:00',
};

const SAMPLE_MODELS: ModelRunItem[] = [
  {
    model_id: 't20_male_chase_win_v1',
    model_name: 'T20 (male) Chase Win Probability Classifier',
    model_version: '1.0.0',
    task_type: 'chase_win',
    format_group: 'T20',
    gender: 'male',
    supported_formats: ['T20I', 'T20', 'Hundred'],
    supported_competitions: "Men's T20I, IPL, BBL, The Hundred Men's",
    dataset_provenance: PROVENANCE,
    train_period: '2005-02-17 to 2023-12-27 (5999 matches)',
    val_period: '2024-01-01 to 2024-12-31 (1050 matches)',
    test_period: '2025-01-01 to 2026-11-03 (1980 matches)',
    evaluation_metrics: {
      test: { n_samples: 35025, brier_score: 0.1104, log_loss: 0.3429, roc_auc: 0.927, ece: 0.0226 },
    },
    status: 'approved',
    is_active: true,
    limitations: 'Assumes standard non-D/L structure unless scheduled_overs is set.',
  },
  {
    model_id: 'test_fc_male_outcome_3class_v1',
    model_name: 'Test / First-Class (male) 3-Class Outcome Classifier',
    model_version: '1.0.0',
    task_type: 'test_outcome_3class',
    format_group: 'Test_FC',
    gender: 'male',
    supported_formats: ['Test', 'First-Class'],
    supported_competitions: "Men's Test, Men's First-Class",
    dataset_provenance: PROVENANCE,
    train_period: '2001-12-19 to 2023-12-26 (2373 matches)',
    val_period: '2024-01-01 to 2024-12-31 (96 matches)',
    test_period: '2025-01-01 to 2026-11-03 (108 matches)',
    evaluation_metrics: {
      test: { n_samples: 15963, brier_score: 0.5523, log_loss: 0.9223, accuracy: 0.5627, draw_auc: 0.7512 },
    },
    status: 'approved',
    is_active: true,
    limitations: 'Time lost to rain and pitch deterioration are unobserved.',
  },
  {
    model_id: 'test_fc_female_insufficient_v1',
    model_name: 'Test / First-Class (female) Outcome Blocker',
    model_version: '1.0.0',
    task_type: 'test_outcome_3class',
    format_group: 'Test_FC',
    gender: 'female',
    supported_formats: ['Test', 'First-Class'],
    status: 'insufficient_data',
    is_active: false,
    limitations: "Women's Test / First-Class contains only 24 matches; predictive simulation is blocked.",
  },
];

function makeWhatIfResponse(fmt: string, gender: string, isTest = false): WhatIfSimulationResponse {
  return {
    is_estimate: true,
    disclaimer: 'Simulated statistical estimate.',
    canonical_format: fmt,
    format_group: isTest ? 'Test_FC' : 'T20',
    gender,
    innings_number: isTest ? 3 : 2,
    competition_tier: fmt === 'Hundred' ? 'major_franchise' : 'international',
    balls_per_over: fmt === 'Hundred' ? 5 : 6,
    baseline_prediction: isTest
      ? {
          projected_score_mean: null,
          projected_score_p25: null,
          projected_score_p75: null,
          batting_team_win_probability: 0.48,
          bowling_team_win_probability: 0.27,
          team1_win_probability: 0.48,
          team2_win_probability: 0.27,
          draw_probability: 0.25,
          diagnostics: { match_balls_elapsed: 1338, team1_lead: 195, venue_par_score: 332.0, current_run_rate: 3.44 },
        }
      : {
          projected_score_mean: null,
          projected_score_p25: null,
          projected_score_p75: null,
          batting_team_win_probability: 0.562,
          bowling_team_win_probability: 0.438,
          diagnostics: {
            target_runs: 175,
            runs_remaining: 80,
            balls_completed: fmt === 'Hundred' ? 52 : 69,
            balls_remaining: fmt === 'Hundred' ? 48 : 51,
            balls_per_over: fmt === 'Hundred' ? 5 : 6,
            current_run_rate: fmt === 'Hundred' ? 6.54 : 8.26,
            required_run_rate: fmt === 'Hundred' ? 7.5 : 9.41,
            venue_par_score: 164.2,
          },
        },
    models_used: [
      {
        model_id: isTest ? 'test_fc_male_outcome_3class_v1' : 't20_male_chase_win_v1',
        model_version: '1.0.0',
        task_type: isTest ? 'test_outcome_3class' : 'chase_win',
      },
    ],
    feature_fallbacks: ['wickets_last_5_overs omitted; imputed via model training-cohort median.'],
    assumptions: [`Format cohort: ${fmt}`],
    warnings: [],
    provenance: PROVENANCE,
  };
}

function makeCompareResponse(): CompareScenariosResponse {
  return {
    is_estimate: true,
    disclaimer: 'Simulated statistical estimate.',
    canonical_format: 'T20I',
    format_group: 'T20',
    gender: 'male',
    innings_number: 2,
    competition_tier: 'international',
    balls_per_over: 6,
    baseline_prediction: makeWhatIfResponse('T20I', 'male').baseline_prediction,
    scenarios: [
      {
        name: 'Accelerate Scoring',
        description: 'runs +18, overs +2.0',
        status: 'supported',
        is_estimate: true,
        scenario_prediction: {
          batting_team_win_probability: 0.715,
          bowling_team_win_probability: 0.285,
          diagnostics: {},
        },
        batting_team_win_prob_delta: 0.153,
      },
      {
        name: 'All Out Invalid',
        description: 'wickets +7',
        status: 'unsupported',
        error_code: 'INVALID_SCENARIO_WICKETS',
        error_message: 'Scenario wickets_lost (10) must remain between 0 and 9.',
        is_estimate: true,
      },
    ],
    models_used: [{ model_id: 't20_male_chase_win_v1', model_version: '1.0.0', task_type: 'chase_win' }],
    feature_fallbacks: [],
    assumptions: [],
    warnings: [],
    provenance: PROVENANCE,
  };
}

function makeChaseGridResponse(): ChaseGridResponse {
  return {
    is_estimate: true,
    disclaimer: 'Simulated statistical estimate.',
    canonical_format: 'T20I',
    format_group: 'T20',
    gender: 'male',
    balls_per_over: 6,
    scheduled_max_balls: 120,
    current_score: 95,
    wickets_lost: 3,
    target_axis: [165, 175],
    remaining_balls_axis: [60, 48],
    cells: [
      {
        target_runs: 165,
        remaining_balls: 60,
        overs_completed: 10.0,
        overs_remaining_display: '10.0',
        runs_remaining: 70,
        required_run_rate: 7.0,
        batting_team_win_probability: 0.78,
        bowling_team_win_probability: 0.22,
        is_estimate: true,
      },
      {
        target_runs: 165,
        remaining_balls: 48,
        overs_completed: 12.0,
        overs_remaining_display: '8.0',
        runs_remaining: 70,
        required_run_rate: 8.75,
        batting_team_win_probability: 0.62,
        bowling_team_win_probability: 0.38,
        is_estimate: true,
      },
      {
        target_runs: 175,
        remaining_balls: 60,
        overs_completed: 10.0,
        overs_remaining_display: '10.0',
        runs_remaining: 80,
        required_run_rate: 8.0,
        batting_team_win_probability: 0.66,
        bowling_team_win_probability: 0.34,
        is_estimate: true,
      },
      {
        target_runs: 175,
        remaining_balls: 48,
        overs_completed: 12.0,
        overs_remaining_display: '8.0',
        runs_remaining: 80,
        required_run_rate: 10.0,
        batting_team_win_probability: 0.44,
        bowling_team_win_probability: 0.56,
        is_estimate: true,
      },
    ],
    models_used: [{ model_id: 't20_male_chase_win_v1', model_version: '1.0.0', task_type: 'chase_win' }],
    feature_fallbacks: [],
    warnings: [],
    provenance: PROVENANCE,
  };
}

function makeTacticalResponse(): TacticalImpactResponse {
  return {
    is_heuristic_proxy: true,
    uses_native_player_ml: false,
    is_estimate: true,
    mode: 'bowling_strategy',
    heuristic_notice:
      'HEURISTIC PROXY NOTICE: Approved Phase 5 predictive models operate on scoreboard state only.',
    disclaimer: 'Simulated statistical estimate.',
    canonical_format: 'T20I',
    format_group: 'T20',
    gender: 'male',
    balls_per_over: 6,
    proxy_overrides_applied: { additional_runs: -3, wickets_lost_delta: 0, balls_delta: 12 },
    supporting_evidence: {
      source_module: 'tactical_matchup_finder',
      subject_label: 'A Zampa vs India',
      sample_balls: 162,
      observed_rate: 7.41,
      observed_rate_unit: 'RPO',
      baseline_rate: 8.12,
      observed_wickets: 9,
      shrunk_estimate_rate: 7.5,
      data_status: 'available',
      is_low_sample: false,
    },
    proxy_assumptions: ['Evaluated A Zampa over 12 legal balls using Module 4 historical economy.'],
    baseline_prediction: makeWhatIfResponse('T20I', 'male').baseline_prediction,
    tactical_prediction: {
      ...makeWhatIfResponse('T20I', 'male').baseline_prediction,
      batting_team_win_probability: 0.61,
    },
    projected_score_delta: null,
    batting_team_win_prob_delta: 0.048,
    draw_prob_delta: null,
    models_used: [{ model_id: 't20_male_chase_win_v1', model_version: '1.0.0', task_type: 'chase_win' }],
    unsupported_gaps: [
      {
        recommendation_id: 'sim_gap_pace_spin',
        metric_key: 'pace_vs_spin_splits',
        title: 'Pace vs Spin Bowling Type',
        status: 'unsupported',
        reason: 'Source Cricsheet feeds do not tag pace vs spin.',
      },
    ],
    warnings: [],
    provenance: PROVENANCE,
  };
}

function makePresetResponse(): MatchSimulationPresetResponse {
  return {
    match_id: '995469',
    match_date: '2016-09-09',
    competition: 'Australia in Sri Lanka T20I Series',
    canonical_format: 'T20I',
    format_group: 'T20',
    gender: 'male',
    balls_per_over: 6,
    checkpoint_overs: 10.0,
    checkpoint_balls: 60,
    total_innings_legal_balls: 107,
    batting_team_name: 'Australia',
    bowling_team_name: 'Sri Lanka',
    venue_name: 'R Premadasa Stadium, Colombo',
    simulation_request: {
      canonical_format: 'T20I',
      gender: 'male',
      innings_number: 2,
      current_score: 120,
      overs_completed: 10.0,
      wickets_lost: 2,
      target_runs: 129,
      reference_date: '2016-09-09',
      exclude_match_id: '995469',
    },
    causal_guard_note: 'Extracted strictly before match_date.',
    provenance: PROVENANCE,
  };
}

function mockJsonResponse(data: unknown, meta: unknown = { total: 1 }) {
  return Promise.resolve({
    ok: true,
    status: 200,
    json: async () => ({ data, meta, provenance: PROVENANCE }),
  } as Response);
}

describe('Phase G.4 What-If Match Simulator Frontend', () => {
  beforeEach(() => {
    clearSimulationClientCache();
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('enforces client ball arithmetic, Hundred 5-ball bounds, duplicate scenario and 36-cell limits', async () => {
    expect(oversToLegalBalls(10.3, 6)).toBe(63);
    expect(oversToLegalBalls(10.4, 5)).toBe(54);
    expect(legalBallsToOversNumber(55, 5)).toBe(11.0);
    expect(() => oversToLegalBalls(10.5, 5)).toThrow(/INVALID_OVERS|ball digit/i);

    expect(
      validateSimulationRequestClient({
        canonical_format: 'Hundred',
        gender: 'male',
        innings_number: 1,
        current_score: 120,
        overs_completed: 19.4,
        balls_completed_override: 100,
        wickets_lost: 4,
      }),
    ).toMatch(/0 and 99/i);

    await expect(
      compareWhatIfScenarios({
        baseline: {
          canonical_format: 'T20I',
          gender: 'male',
          innings_number: 1,
          current_score: 70,
          overs_completed: 8.0,
          wickets_lost: 2,
        },
        scenarios: [
          { name: 'Dup', overrides: { additional_runs: 10 } },
          { name: ' dup ', overrides: { additional_runs: 15 } },
        ],
      }),
    ).rejects.toThrow(/Duplicate scenario name/i);

    await expect(
      compareWhatIfScenarios({
        baseline: {
          canonical_format: 'T20I',
          gender: 'male',
          innings_number: 1,
          current_score: 70,
          overs_completed: 8.0,
          wickets_lost: 2,
        },
        scenarios: Array.from({ length: 6 }, (_, i) => ({
          name: `S${i}`,
          overrides: { additional_runs: i },
        })),
      }),
    ).rejects.toThrow(/At most 5/i);

    await expect(
      fetchChaseSensitivityGrid({
        baseline: {
          canonical_format: 'T20I',
          gender: 'male',
          innings_number: 2,
          current_score: 80,
          overs_completed: 10.0,
          wickets_lost: 3,
          target_runs: 165,
        },
        target_values: [140, 150, 160, 170, 180, 190, 200],
        remaining_balls_values: [12, 24, 36, 48, 60, 72],
      }),
    ).rejects.toThrow(/36-cell limit/i);
  });

  it('renders all 7 simulator workflows, blocks unsupported Test female cohort, and integrates API contracts', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/simulations/presets/995469')) {
        return mockJsonResponse(makePresetResponse());
      }
      if (url.includes('/simulations/compare')) {
        return mockJsonResponse(makeCompareResponse());
      }
      if (url.includes('/simulations/chase-grid')) {
        return mockJsonResponse(makeChaseGridResponse());
      }
      if (url.includes('/simulations/tactical-impact')) {
        return mockJsonResponse(makeTacticalResponse());
      }
      if (url.includes('/simulations/what-if')) {
        const body = JSON.parse(String(init?.body ?? '{}'));
        const isTest = body.canonical_format === 'Test' || body.canonical_format === 'First-Class';
        return mockJsonResponse(makeWhatIfResponse(body.canonical_format, body.gender, isTest));
      }
      if (url.includes('/models/')) {
        return mockJsonResponse(SAMPLE_MODELS[0]);
      }
      if (url.includes('/models')) {
        return mockJsonResponse(SAMPLE_MODELS, { total: SAMPLE_MODELS.length });
      }
      if (url.includes('/teams')) {
        return mockJsonResponse([
          { team_id: 'male_intl_india', canonical_team_name: 'India', matches_played: 250 },
        ]);
      }
      if (url.includes('/players')) {
        return mockJsonResponse([
          { player_id: '14f96089', name: 'A Zampa', unique_name: 'A Zampa', is_ipl_player: true, has_male_matches: true, has_female_matches: false, has_international_matches: true, aliases: [] },
        ]);
      }
      if (url.includes('/matches')) {
        return mockJsonResponse([
          {
            match_id: '995469',
            season: '2016',
            match_date: '2016-09-09',
            canonical_format: 'T20I',
            gender: 'male',
            competition: 'Australia in Sri Lanka',
            canonical_venue_name: 'R Premadasa Stadium',
            raw_venue_name: 'R Premadasa Stadium',
            teams: [
              { team_id: 'male_intl_sri_lanka', canonical_team_name: 'Sri Lanka', raw_team_name: 'Sri Lanka', team_order: 1 },
              { team_id: 'male_intl_australia', canonical_team_name: 'Australia', raw_team_name: 'Australia', team_order: 2 },
            ],
            is_super_over: false,
            is_dl_applied: false,
            is_shortened_non_dl: false,
            is_abandoned_or_no_result: false,
          },
        ]);
      }
      return mockJsonResponse([]);
    });

    render(
      <MemoryRouter initialEntries={['/what-if-simulator']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    // 1. Page renders (no placeholder) with initial simulation & fallback notice
    await waitFor(() => {
      expect(screen.getByText('56.2%')).toBeInTheDocument();
    });
    expect(screen.getByText(/wickets_last_5_overs omitted/i)).toBeInTheDocument();

    // 2. Historical Match Preset integration (Section A)
    fireEvent.click(screen.getByRole('button', { name: /Load Historical Preset/i }));
    await waitFor(() => {
      expect(screen.getByText('Sri Lanka vs Australia')).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText('Sri Lanka vs Australia'));
    await waitFor(() => {
      expect(screen.getByText(/Zero-leakage cutoff < 2016-09-09/i)).toBeInTheDocument();
    });

    // 3. Multi-Scenario Comparison (Section B) including max 5 enforcement & unsupported row
    fireEvent.click(screen.getByRole('button', { name: /Add Scenario/i }));
    fireEvent.click(screen.getByRole('button', { name: /Compare Scenarios/i }));
    await waitFor(() => {
      expect(screen.getByText('71.5%')).toBeInTheDocument();
    });
    expect(screen.getByText(/INVALID_SCENARIO_WICKETS/i)).toBeInTheDocument();

    // 4. Chase Sensitivity Grid (Section C)
    fireEvent.click(screen.getByRole('button', { name: /Chase Sensitivity Grid/i }));
    fireEvent.click(screen.getByRole('button', { name: /Compute Grid/i }));
    await waitFor(() => {
      expect(screen.getAllByText('78.0%').length).toBeGreaterThanOrEqual(1);
    });
    expect(screen.getByText(/Selected Cell Details/i)).toBeInTheDocument();

    // 5. Tactical Impact Heuristic Proxy (Section F)
    fireEvent.click(screen.getByRole('button', { name: /Tactical Impact \(Proxy\)/i }));
    const searchInput = screen.getByLabelText(/Search male Bowler/i);
    fireEvent.change(searchInput, { target: { value: 'Zampa' } });
    await waitFor(() => {
      expect(screen.getByText('14f96089')).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText('A Zampa'));
    fireEvent.change(screen.getByLabelText(/Opposing Batting Team/i), {
      target: { value: 'male_intl_india' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Evaluate Heuristic Proxy/i }));
    await waitFor(() => {
      expect(screen.getByText(/Uses Native Player ML: false/i)).toBeInTheDocument();
    });
    expect(screen.getByText('A Zampa vs India')).toBeInTheDocument();
    expect(screen.getByText(/Pace vs Spin Bowling Type/i)).toBeInTheDocument();

    // 6. Model Evidence Panel (Section G)
    fireEvent.click(screen.getByRole('button', { name: /Model Evidence & Registry/i }));
    await waitFor(() => {
      expect(screen.getByText(/T20 \(male\) Chase Win Probability Classifier/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Universal Model Registry \(3 Tracked Cohorts\)/i)).toBeInTheDocument();

    // 7. Hundred 5-Ball Panel (Section E)
    fireEvent.click(screen.getByRole('button', { name: 'Hundred' }));
    await waitFor(() => {
      expect(screen.getByTestId('hundred-simulator-panel')).toBeInTheDocument();
    });

    // 8. Test Match Multi-Innings Panel (Section D)
    fireEvent.click(screen.getByRole('button', { name: 'Test' }));
    await waitFor(() => {
      expect(screen.getByTestId('test-match-simulator-panel')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText('48.0%')).toBeInTheDocument();
    });

    // 9. Unsupported Women's Test Cohort Blocker
    const callsBeforeBlock = fetchSpy.mock.calls.filter(([u]) =>
      String(u).includes('/simulations/what-if'),
    ).length;
    fireEvent.click(screen.getByRole('button', { name: "Women's" }));
    await waitFor(() => {
      expect(screen.getByTestId('unsupported-cohort-banner')).toBeInTheDocument();
    });
    expect(screen.getByRole('button', { name: /Run Simulation/i })).toBeDisabled();
    const callsAfterBlock = fetchSpy.mock.calls.filter(([u]) =>
      String(u).includes('/simulations/what-if'),
    ).length;
    expect(callsAfterBlock).toBe(callsBeforeBlock);
  }, 15000);
});
