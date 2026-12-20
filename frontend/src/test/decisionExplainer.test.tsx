import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import {
  clearExplainerClientCache,
  explainHistoricalReview,
  explainMatchDecision,
  explainPredictionDecision,
} from '../api/explainerApi';
import { clearSimulationClientCache } from '../api/simulationApi';
import { FiltersProvider } from '../context/FiltersContext';
import type {
  DecisionExplanation,
  HistoricalReviewResponse,
  MatchDecisionExplainResponse,
  PredictionExplainResponse,
} from '../types/api';

const PROVENANCE = {
  dataset_version: 'universal-sha256:test',
  pipeline_version: '0.3.0-universal',
  generated_at_utc: '2026-12-18T00:00:00Z',
};

function okEnvelope<T>(data: T) {
  return {
    ok: true,
    status: 200,
    json: async () => ({ data, meta: null, provenance: PROVENANCE }),
  } as Response;
}

const SAMPLE_MODELS = [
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
    train_period: '2005-2023',
    val_period: '2024',
    test_period: '2025-2026',
    evaluation_metrics: { test: { roc_auc: 0.927 } },
    baseline_metrics: {},
    status: 'approved',
    is_active: true,
    limitations: 'No pace/spin or dew.',
  },
  {
    model_id: 'test_fc_female_blocked',
    model_name: 'Women Test Blocked',
    model_version: '0.0',
    task_type: 'outcome',
    format_group: 'Test_FC',
    gender: 'female',
    supported_formats: ['Test', 'First-Class'],
    supported_competitions: 'None',
    dataset_provenance: PROVENANCE,
    train_period: 'N/A',
    val_period: 'N/A',
    test_period: 'N/A',
    evaluation_metrics: {},
    baseline_metrics: {},
    status: 'insufficient_data',
    is_active: false,
    limitations: 'Only 24 historical matches exist for Women Test_FC.',
  },
];

const SAMPLE_PREDICTION: PredictionExplainResponse = {
  topic: 'prediction',
  question_or_decision: 'Explain Phase 5 prediction',
  is_estimate: true,
  proves_causation: false,
  uses_external_shap_or_lime: false,
  methodology: 'exact_linear_additive',
  summary: 'T20I (male) win probability estimate 58.2%.',
  bullet_points: ['Score 112/3 after 14.2 ov chasing 168.', 'Counterfactual shifts win prob by +12.4 pp.'],
  simulation_result: {
    is_estimate: true,
    disclaimer: 'Statistical estimate only.',
    canonical_format: 'T20I',
    format_group: 'T20',
    gender: 'male',
    innings_number: 2,
    competition_tier: 'international',
    balls_per_over: 6,
    baseline_prediction: {
      batting_team_win_probability: 0.582,
      bowling_team_win_probability: 0.418,
      diagnostics: { required_run_rate: 9.88 },
    },
    scenario_comparison: {
      scenario_description: '+18 runs, -1 wkts',
      scenario_prediction: {
        batting_team_win_probability: 0.706,
        bowling_team_win_probability: 0.294,
        diagnostics: {},
      },
      batting_team_win_prob_delta: 0.124,
    },
    models_used: [{ model_id: 't20_male_chase_win_v1', model_version: '1.0.0', task_type: 'chase_win' }],
    feature_fallbacks: [],
    assumptions: ['6 balls per over'],
    warnings: [],
    provenance: PROVENANCE,
  },
  attribution_result: {
    is_estimate: true,
    proves_causation: false,
    uses_external_shap_or_lime: false,
    methodology: 'exact_linear_additive',
    association_disclaimer: 'Associations only, not causal proof.',
    canonical_format: 'T20I',
    format_group: 'T20',
    gender: 'male',
    innings_number: 2,
    competition_tier: 'international',
    balls_per_over: 6,
    scenario_description: '+18 runs, -1 wkts',
    model_explanations: [
      {
        model_id: 't20_male_chase_win_v1',
        model_name: 'T20 Chase Win',
        model_version: '1.0.0',
        model_class: 'CalibratedLogisticClassifier',
        task_type: 'chase_win',
        format_group: 'T20',
        gender: 'male',
        methodology: 'exact_linear_additive',
        uses_external_shap_or_lime: false,
        proves_causation: false,
        is_estimate: true,
        association_disclaimer: 'Associations only.',
        contribution_unit: 'log_odds',
        baseline_reference_value: 0.1,
        predicted_raw_value: 0.33,
        reconstructed_raw_value: 0.33,
        reconstruction_abs_error: 1e-14,
        predicted_probability: 0.582,
        reconstructed_probability: 0.582,
        probability_reconstruction_abs_error: 2e-16,
        attributions: [
          {
            feature_name: 'wickets_in_hand',
            label: 'Wickets in Hand',
            category: 'Score & Wickets State',
            input_value: 7,
            effective_value: 7,
            training_mean: 6.2,
            training_std: 2.1,
            standardized_z: 0.38,
            is_imputed: false,
            contribution: 0.41,
            contribution_unit: 'log_odds',
            direction: 'positive',
          },
          {
            feature_name: 'required_run_rate',
            label: 'Required Run Rate',
            category: 'Chase Pressure',
            input_value: 9.88,
            effective_value: 9.88,
            training_mean: 8.7,
            training_std: 2.5,
            standardized_z: 0.47,
            is_imputed: false,
            contribution: -0.18,
            contribution_unit: 'log_odds',
            direction: 'negative',
          },
        ],
        top_positive_drivers: [],
        top_negative_drivers: [],
        grouped_contributions: [
          { category: 'Score & Wickets State', net_contribution: 0.41, contribution_unit: 'log_odds' },
          { category: 'Chase Pressure', net_contribution: -0.18, contribution_unit: 'log_odds' },
        ],
        imputed_features: ['wickets_last_5_overs'],
        model_limitations: 'No pace/spin split.',
        model_provenance: PROVENANCE,
      },
    ],
    counterfactual_explanations: [
      {
        model_id: 't20_male_chase_win_v1',
        model_class: 'CalibratedLogisticClassifier',
        task_type: 'chase_win',
        contribution_unit: 'log_odds',
        methodology: 'exact_linear_additive',
        proves_causation: false,
        is_estimate: true,
        association_disclaimer: 'Associations only.',
        baseline_explanation: {} as never,
        counterfactual_explanation: {} as never,
        raw_delta: 0.55,
        reconstructed_raw_delta: 0.55,
        delta_reconstruction_abs_error: 0,
        probability_delta: 0.124,
        feature_deltas: [
          {
            feature_name: 'runs_remaining',
            label: 'Runs Remaining',
            category: 'Chase Pressure',
            baseline_value: 56,
            counterfactual_value: 38,
            delta_value: -18,
            baseline_contribution: -0.1,
            counterfactual_contribution: 0.45,
            delta_contribution: 0.55,
            contribution_unit: 'log_odds',
            direction: 'positive',
          },
        ],
      },
    ],
    feature_fallbacks: ['venue_chase_win_pct defaulted to cohort mean'],
    warnings: [],
    unsupported_gaps: [
      { metric_key: 'pace_vs_spin_splits', title: 'Pace vs Spin (Unavailable)', status: 'unsupported', reason: 'Absent in Cricsheet.' },
    ],
    provenance: PROVENANCE,
  },
  model_metadata: [
    { model_id: 't20_male_chase_win_v1', model_version: '1.0.0', train_period: '2005-2023', val_period: '2024', test_period: '2025-2026', limitations: 'No dew/pitch data.' },
  ],
  limitations: ['Statistical correlation only; not causal proof.'],
  unsupported_gaps: [
    { metric_key: 'pace_vs_spin_splits', title: 'Pace vs Spin (Unavailable)', status: 'unsupported', reason: 'Absent in Cricsheet.' },
  ],
  provenance: PROVENANCE,
};

const SAMPLE_MATCH_DECISION: MatchDecisionExplainResponse = {
  topic: 'match_decision',
  decision_type: 'bowling_selection',
  question_or_decision: 'Explain bowling selection',
  is_heuristic_proxy: true,
  uses_native_player_ml: false,
  is_estimate: true,
  proves_causation: false,
  canonical_format: 'ODI',
  format_group: 'ODI_LA',
  gender: 'male',
  balls_per_over: 6,
  summary: 'Heuristic proxy translates A Zampa ODI rate (6.1 RPO) into +2.2 pp win shift.',
  bullet_points: ['Heuristic Proxy Notice: Approved models lack player IDs.'],
  evidence_modules_used: ['module_4_matchup_finder', 'module_5_tactical_proxy'],
  statistical_evidence: {
    lineup_matchup: { bowler_id: '14f96089', bowler_name: 'A Zampa', total_balls_faced: 295 },
    alternative_bowlers: [{ player_id: 'abc', player_name: 'PJ Cummins', confidence_score: 78, rationale: 'Observed 140 balls.' }],
  },
  tactical_proxy_result: {
    is_heuristic_proxy: true,
    uses_native_player_ml: false,
    is_estimate: true,
    mode: 'bowling_strategy',
    heuristic_notice: 'Proxy only.',
    disclaimer: 'Estimate.',
    canonical_format: 'ODI',
    format_group: 'ODI_LA',
    gender: 'male',
    balls_per_over: 6,
    proxy_overrides_applied: { additional_runs: -3 },
    supporting_evidence: {
      source_module: 'tactical_matchup_finder',
      subject_label: 'A Zampa vs V Kohli',
      sample_balls: 295,
      observed_rate: 6.1,
      observed_rate_unit: 'RPO',
      data_status: 'available',
      is_low_sample: false,
    },
    proxy_assumptions: ['Heuristic proxy mapping.'],
    baseline_prediction: { batting_team_win_probability: 0.55, diagnostics: {} },
    tactical_prediction: { batting_team_win_probability: 0.52, diagnostics: {} },
    projected_score_delta: -3,
    batting_team_win_prob_delta: -0.03,
    models_used: [],
    unsupported_gaps: [],
    warnings: [],
    provenance: PROVENANCE,
  },
  attribution_result: null,
  confidence: { score: 82, strength: 'strong', status: 'supported' },
  unavailable_signals: ['captaincy_intent_and_dressing_room_plans'],
  limitations: ['Not native player ML.'],
  unsupported_gaps: [],
  provenance: PROVENANCE,
};

const SAMPLE_HIST_REVIEW: HistoricalReviewResponse = {
  topic: 'historical_review',
  match_id: '995469',
  match_date: '2016-09-09',
  competition: 'Australia in Sri Lanka T20I Series',
  canonical_format: 'T20I',
  format_group: 'T20',
  gender: 'male',
  balls_per_over: 6,
  question_or_decision: 'Historical review at 10.0 ov',
  is_estimate: true,
  proves_causation: false,
  summary: 'Pre-outcome checkpoint 995469: Australia 74/2 after 10.0 ov.',
  bullet_points: ['Observed post-hoc winner: Australia won by 4 wickets.'],
  checkpoint_state: {
    innings_number: 2,
    batting_team_name: 'Australia',
    bowling_team_name: 'Sri Lanka',
    venue_name: 'R Premadasa Stadium',
    current_score: 74,
    wickets_lost: 2,
    checkpoint_overs: 10,
    checkpoint_balls: 60,
    total_innings_legal_balls: 112,
    target_runs: 129,
  },
  observed_match_outcome: {
    note: 'Observed post-hoc match outcome — strictly excluded from causal checkpoint inputs.',
    winner_team_name: 'Australia',
    win_by_wickets: 4,
    toss_winner_team_name: 'Sri Lanka',
    toss_decision: 'bat',
  },
  causal_guard: {
    reference_date_cutoff: '2016-09-09',
    excluded_match_id: '995469',
    innings_number: 2,
    checkpoint_overs: 10,
    checkpoint_balls: 60,
    total_innings_legal_balls: 112,
    strict_no_future_leakage: true,
    observed_outcome_excluded_from_model_inputs: true,
    note: 'Strict cutoff before 2016-09-09.',
  },
  simulation_result: SAMPLE_PREDICTION.simulation_result,
  attribution_result: SAMPLE_PREDICTION.attribution_result,
  model_metadata: [],
  counterfactual_disclaimer: 'Never proves an alternative would certainly have changed the result.',
  limitations: ['Statistical associations only.'],
  unsupported_gaps: [],
  provenance: PROVENANCE,
};

const makeDecision = (topic: string, evidence: Record<string, unknown>): DecisionExplanation => ({
  topic,
  question_or_decision: `Explain ${topic}`,
  summary: `${topic} explanation grounded in historical data.`,
  bullet_points: [`${topic} statistical insight.`],
  statistical_evidence: evidence,
  limitations: ['Correlation only, not causation.'],
  is_low_sample: false,
  confidence: { score: 85, strength: 'strong', status: 'supported' },
  unsupported_gaps: [{ metric_key: 'pace_vs_spin_splits', title: 'Pace vs Spin (Unavailable)', status: 'unsupported', reason: 'Not in Cricsheet.' }],
  provenance: PROVENANCE,
});

function setupFetchMock() {
  return vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
    const url = typeof input === 'string' ? input : input.toString();

    if (url.includes('/health')) return okEnvelope({ status: 'ok', universal_datasets_available: true });
    if (url.includes('/models')) return okEnvelope(SAMPLE_MODELS);
    if (url.includes('/competitions')) return okEnvelope([{ competition: 'IPL', matches_count: 1000, formats: ['T20'], genders: ['male'], competition_tier: 'major_franchise', team_type: 'club', is_international: false, is_major_franchise: true, is_domestic: false, seasons_count: 10, first_match_date: '2008-04-18', last_match_date: '2026-05-31' }]);
    if (url.includes('/teams')) return okEnvelope([{ team_id: 'male_intl_india', canonical_team_name: 'India', gender: 'male' }, { team_id: 'male_intl_australia', canonical_team_name: 'Australia', gender: 'male' }]);
    if (url.includes('/venues')) return okEnvelope([{ venue_id: '146a8a08', canonical_venue_name: 'R Premadasa Stadium, Colombo' }, { venue_id: 'c6e9ea3f', canonical_venue_name: "Lord's" }]);
    if (url.includes('/seasons')) return okEnvelope([{ season: '2026' }, { season: '2024' }]);
    if (url.includes('/matches')) return okEnvelope([{ match_id: '995469', match_date: '2016-09-09', canonical_format: 'T20I', gender: 'male', teams: [{ team_name: 'Sri Lanka' }, { team_name: 'Australia' }] }]);
    if (url.includes('/strategy/plans')) return okEnvelope([{ id: 7, title: 'AUS vs SL Plan', plan_type: 'match_strategy', match_format: 'T20I', status: 'active', plan_data: {}, created_at: '2026-12-01', updated_at: '2026-12-01' }]);

    if (url.endsWith('/explainer/prediction')) return okEnvelope(SAMPLE_PREDICTION);
    if (url.endsWith('/explainer/match-decision')) return okEnvelope(SAMPLE_MATCH_DECISION);
    if (url.endsWith('/explainer/historical-review')) return okEnvelope(SAMPLE_HIST_REVIEW);
    if (url.endsWith('/explainer/player')) {
      return okEnvelope(makeDecision('player', { player_name: 'V Kohli', batting: { runs: 13906, balls_faced: 14800, strike_rate: 93.9, average: 58.1, boundary_runs_pct: 52.3, balls_per_over: 6 } }));
    }
    if (url.endsWith('/explainer/matchup')) {
      return okEnvelope(makeDecision('matchup', { batter_name: 'V Kohli', bowler_name: 'A Zampa', canonical_format: 'ODI', runs_scored: 302, balls_faced: 295, dismissals: 5, strike_rate: 102.37, shrunk_sr_estimate: null, shrinkage_policy_status: 'disabled_unvalidated', phase_splits: [{ phase: 'middle', sr: 101.2 }], dismissal_modes: [{ mode: 'caught', count: 4, pct: 80 }] }));
    }
    if (url.endsWith('/explainer/team')) {
      return okEnvelope(makeDecision('team', { team_name: 'India', matches_played: 1000, normal_win_pct: 58.2, chasing_vs_setting: { chasing_win_pct: 61.0, setting_win_pct: 55.1 }, top_recommendations: [{ title: 'Middle Overs Spin Throttle', category: 'bowling', sample_size: 40, confidence_score: 78 }], phases: [{ phase: 'death', run_rate: 9.4 }] }));
    }
    if (url.endsWith('/explainer/venue')) {
      return okEnvelope(makeDecision('venue', { venue_name: 'M Chinnaswamy Stadium', completed_normal_matches: 95, avg_1st_innings_score: 171.2, avg_2nd_innings_score: 158.9, bat_first_win_pct: 45.3, chase_win_pct: 54.7, toss_field_pct: 78.9, phases: [{ phase: 'powerplay', run_rate: 8.6 }] }));
    }
    if (url.endsWith('/explainer/strategy')) {
      return okEnvelope(makeDecision('strategy', { title: 'AUS vs SL Plan', scope: 'universal', head_to_head: { team_a_name: 'Australia', team_b_name: 'Sri Lanka', team_a_wins: 16, team_b_wins: 10, matches_played: 26 }, venue_context: { canonical_venue_name: 'R Premadasa Stadium, Colombo', avg_1st_innings_score: 154.2, chase_win_pct: 52.1 }, tactical_recommendations: [{ title: 'Target powerplay swing', confidence_score: 75, evidence_strength: 'strong' }] }));
    }
    return okEnvelope([]);
  });
}

describe('Phase H.4 AI Decision Explainer Frontend', () => {
  beforeEach(() => {
    clearExplainerClientCache();
    clearSimulationClientCache();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    cleanup();
  });

  it('caches repeated explainer client requests in bounded LRU', async () => {
    const fetchSpy = setupFetchMock();
    await explainPredictionDecision({ simulation: { canonical_format: 'T20I', gender: 'male', innings_number: 2, current_score: 112, overs_completed: 14.2, wickets_lost: 3, target_runs: 168 } });
    await explainPredictionDecision({ simulation: { canonical_format: 'T20I', gender: 'male', innings_number: 2, current_score: 112, overs_completed: 14.2, wickets_lost: 3, target_runs: 168 } });
    await explainMatchDecision({ decision_type: 'bowling_selection', bowler_id: '14f96089', batter_ids: ['ba607b88'], simulation: { canonical_format: 'ODI', gender: 'male', innings_number: 2, current_score: 150, overs_completed: 26, wickets_lost: 2, target_runs: 285 } });
    await explainHistoricalReview({ match_id: '995469', overs_checkpoint: 10 });

    const predCalls = fetchSpy.mock.calls.filter((c) => String(c[0]).endsWith('/explainer/prediction'));
    expect(predCalls).toHaveLength(1);
  });

  it('renders Decision Explainer across all 8 tabs and surfaces blocked Women Test cohort cleanly', async () => {
    setupFetchMock();
    render(
      <MemoryRouter initialEntries={['/ai-predictions']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    expect(screen.getByRole('heading', { name: /AI Decision Explainer/i })).toBeInTheDocument();

    // 1. Prediction tab (default)
    await waitFor(() => {
      expect(screen.getByText(/T20I \(male\) win probability estimate 58\.2%/i)).toBeInTheDocument();
    });
    expect(screen.getByTestId('contribution-bar-chart')).toBeInTheDocument();
    expect(screen.getByText(/Counterfactual Shift Breakdown/i)).toBeInTheDocument();

    // Switch to Women's Test -> blocked cohort banner shown
    fireEvent.change(screen.getByLabelText('Prediction Format'), { target: { value: 'Test' } });
    fireEvent.change(screen.getByLabelText('Prediction Gender'), { target: { value: 'female' } });
    await waitFor(() => {
      expect(screen.getByTestId('unsupported-cohort-banner')).toBeInTheDocument();
    });

    // 2. Match Decision tab
    fireEvent.click(screen.getByRole('tab', { name: /Match Decision/i }));
    await waitFor(() => {
      expect(screen.getByText(/Ranked Alternative Bowlers/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/captaincy_intent_and_dressing_room_plans/i)).toBeInTheDocument();

    // 3. Historical Review tab
    fireEvent.click(screen.getByRole('tab', { name: /Historical Review/i }));
    await waitFor(() => {
      expect(screen.getByText(/Observed Post-Hoc Outcome \(Excluded From Inputs\)/i)).toBeInTheDocument();
    });
    expect(screen.getAllByText(/Australia won by 4 wickets/i).length).toBeGreaterThanOrEqual(1);

    // 4. Player tab
    fireEvent.click(screen.getByRole('tab', { name: /^Player$/i }));
    await waitFor(() => {
      expect(screen.getByText(/Player Evidence · V Kohli/i)).toBeInTheDocument();
    });

    // 5. Matchup tab
    fireEvent.click(screen.getByRole('tab', { name: /^Matchup$/i }));
    await waitFor(() => {
      expect(screen.getByText(/Observed H2H vs Estimated SR/i)).toBeInTheDocument();
    });

    // 6. Team tab
    fireEvent.click(screen.getByRole('tab', { name: /^Team$/i }));
    await waitFor(() => {
      expect(screen.getByText(/Team Intelligence · India/i)).toBeInTheDocument();
    });

    // 7. Venue tab
    fireEvent.click(screen.getByRole('tab', { name: /^Venue$/i }));
    await waitFor(() => {
      expect(screen.getByText(/Venue Profile · M Chinnaswamy Stadium/i)).toBeInTheDocument();
    });

    // 8. Strategy tab
    fireEvent.click(screen.getByRole('tab', { name: /^Strategy$/i }));
    await waitFor(() => {
      expect(screen.getByText(/Strategy Brief · AUS vs SL Plan/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Scope: universal/i)).toBeInTheDocument();
  }, 15000);

  it('displays explicit error and retry action when an explainer request fails', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.endsWith('/explainer/prediction')) {
        return {
          ok: false,
          status: 500,
          statusText: 'Internal Server Error',
          json: async () => ({ error: { code: 'EXPL_FAIL', message: 'Synthetic backend failure' } }),
        } as Response;
      }
      if (url.includes('/models')) return okEnvelope(SAMPLE_MODELS);
      return okEnvelope([]);
    });

    render(
      <MemoryRouter initialEntries={['/decision-explainer']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText(/EXPL_FAIL: Synthetic backend failure/i)).toBeInTheDocument();
    });
    expect(screen.getByRole('button', { name: /Retry/i })).toBeInTheDocument();
  });
});
