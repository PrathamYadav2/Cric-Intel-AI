import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import { clearExploitationClientCache } from '../api/exploitationApi';
import {
  clearStrategyClientCache,
  getStrategyCacheSize,
  listStrategyPlans,
  type PlanComparisonResponse,
  type StrategyPlanOutExt,
  type TacticalPlanRevisionOut,
} from '../api/strategyApi';
import { FiltersProvider } from '../context/FiltersContext';

const PROVENANCE = {
  dataset_version: 'universal-sha256:test',
  pipeline_version: '0.3.0-universal',
  generated_at_utc: '2026-12-18T00:00:00Z',
};

function okEnvelope<T>(data: T, meta: Record<string, unknown> | null = null) {
  return {
    ok: true,
    status: 200,
    json: async () => ({ data, meta, provenance: PROVENANCE }),
  } as Response;
}

describe('Module 9 Cricket Tactical Intelligence & Strategy Lab', () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    clearStrategyClientCache();
    clearExploitationClientCache();
  });

  afterEach(() => {
    cleanup();
    globalThis.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  it('bounds strategyApi LRU cache at 32 entries', async () => {
    const mockFetch = vi.fn(async () =>
      okEnvelope<StrategyPlanOutExt[]>([], { page: 1, page_size: 25, total: 0, total_pages: 0 }),
    );
    globalThis.fetch = mockFetch as unknown as typeof fetch;

    for (let i = 0; i < 38; i += 1) {
      await listStrategyPlans({ q: `query-${i}` });
    }
    expect(getStrategyCacheSize()).toBe(32);
  });

  it('integrates Modules 3-6, creates/duplicates/revises/restores/compares plans & shows Women Test block + Hundred 5-ball rules', async () => {
    let nextId = 201;
    let nextRevId = 501;

    const plans: StrategyPlanOutExt[] = [
      {
        id: 10,
        title: 'India vs Australia T20I Plan',
        description: 'Attack middle-overs spin',
        plan_type: 'opponent_matchup_brief',
        match_format: 'T20I',
        gender: 'male',
        team_id: 'male_intl_india',
        opponent_team_id: 'male_intl_australia',
        status: 'active',
        revision_number: 2,
        plan_data: { notes: 'Baseline v2 notes' },
        created_at: '2026-12-17T00:00:00Z',
        updated_at: '2026-12-18T00:00:00Z',
      },
    ];

    const revisionsMap: Record<number, TacticalPlanRevisionOut[]> = {
      10: [
        {
          id: 402,
          plan_id: 10,
          revision_number: 2,
          title: 'India vs Australia T20I Plan',
          description: 'Attack middle-overs spin',
          plan_type: 'opponent_matchup_brief',
          match_format: 'T20I',
          status: 'active',
          plan_data: { notes: 'Baseline v2 notes' },
          change_summary: 'Refined death plan',
          created_at: '2026-12-18T00:00:00Z',
        },
        {
          id: 401,
          plan_id: 10,
          revision_number: 1,
          title: 'India vs Australia T20I Plan',
          description: 'Initial draft',
          plan_type: 'opponent_matchup_brief',
          match_format: 'T20I',
          status: 'draft',
          plan_data: { notes: 'Initial draft notes' },
          change_summary: 'Initial plan created',
          created_at: '2026-12-17T00:00:00Z',
        },
      ],
    };

    const mockFetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), 'http://127.0.0.1');
      const method = (init?.method || 'GET').toUpperCase();
      const body = init?.body ? JSON.parse(String(init.body)) : null;

      if (url.pathname.includes('/exploitation/teams')) {
        return okEnvelope([
          {
            team_id: 'male_intl_india',
            canonical_team_name: 'India',
            matches_played: 250,
            gender: 'male',
          },
          {
            team_id: 'male_intl_australia',
            canonical_team_name: 'Australia',
            matches_played: 240,
            gender: 'male',
          },
        ]);
      }
      if (url.pathname.includes('/venues')) return okEnvelope([]);
      if (url.pathname.includes('/competitions')) return okEnvelope([]);
      if (url.pathname.includes('/seasons')) return okEnvelope([]);
      if (url.pathname.includes('/exploitation/matchup-brief')) {
        return okEnvelope({
          opponent_team_id: 'male_intl_australia',
          opponent_team_name: 'Australia',
          our_team_id: 'male_intl_india',
          our_team_name: 'India',
          canonical_format: url.searchParams.get('canonical_format') || 'T20I',
          format_group: 'T20',
          gender: url.searchParams.get('gender') || 'male',
          opponent_profile: {
            record_summary: { normal_win_pct: { value: 60.0, display: '60.0%', sample_size: 200 } },
            batting_profile: {
              run_rate: { value: 8.6, display: '8.60', sample_size: 200 },
              opening_collapse_rate_pct: { value: 18.0, display: '18.0%', sample_size: 200 },
            },
            bowling_profile: { economy_rate: { value: 8.1, display: '8.10', sample_size: 200 } },
          },
          opponent_vulnerabilities: {
            batting_vulnerabilities: [],
            bowling_vulnerabilities: [],
          },
          recommendations: [
            {
              recommendation_id: 'rec-m3-1',
              category: 'bowling',
              title: 'Attack Australia Middle Overs',
              tactical_action: 'Deploy wrist-spin overs 7-14.',
              confidence_score: 78,
              confidence_breakdown: {
                sample_sufficiency_component: 80,
                effect_magnitude_component: 72,
                temporal_recency_component: 84,
              },
              evidence_strength: 'high',
              sample_size: 40,
              denominator_label: 'matches',
              supporting_metric: 'middle_econ',
              observed_value_display: '8.45',
              cohort_baseline_display: '7.90',
              explanation: 'Observed sample exceeds cohort baseline.',
              limitations: [],
              correlation_disclaimer: 'Association does not prove causation.',
            },
          ],
          suppressed_recommendations: [],
          unsupported_gaps: [],
          unsupported_metrics: [],
          correlation_disclaimer: 'Association does not prove causation.',
        });
      }

      if (url.pathname === '/api/v1/matchup-finder/duel') {
        return okEnvelope({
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
          correlation_note: 'Historical duel only.',
          summary: {
            legal_balls: 74,
            overs: '12.2',
            batter_runs: 90,
            bowler_credited_wickets: 3,
            non_bowler_team_outs: 0,
            strike_rate: 121.62,
            economy_rate: 7.3,
          },
          shrinkage_estimate: {
            shrunk_sr: 128.55,
            shrinkage_policy_status: 'sr_enabled_dismissal_disabled',
          },
          verdict: {
            tactical_edge: 'bowler_advantage',
            headline: 'Zampa has 3 dismissals in 74 balls.',
            tactical_suggestion: 'Deploy Zampa vs Kohli in middle overs.',
          },
          phase_splits: [],
          dismissal_modes: { modes: [] },
          non_bowler_out_kinds: {},
          chasing_vs_setting: [],
          match_history: [],
          recent_24m_snapshot: {},
          unsupported_metrics: [],
          assessments: [],
          suppressed_assessments: [],
          unsupported_gaps: [],
        });
      }

      if (url.pathname === '/api/v1/simulations/compare' && method === 'POST') {
        return okEnvelope({
          is_estimate: true,
          disclaimer: 'Calibrated model estimate only.',
          canonical_format: body.baseline.canonical_format,
          format_group: 'T20',
          gender: body.baseline.gender,
          innings_number: body.baseline.innings_number,
          competition_tier: 'international',
          balls_per_over: body.baseline.canonical_format === 'Hundred' ? 5 : 6,
          baseline_prediction: { batting_team_win_probability: 0.54, projected_score_mean: 174.2, diagnostics: {} },
          scenarios: [
            {
              name: body.scenarios[0].name,
              description: 'Aggressive tempo',
              status: 'supported',
              is_estimate: true,
              scenario_prediction: { batting_team_win_probability: 0.61, diagnostics: {} },
              batting_team_win_prob_delta: 0.07,
              projected_score_delta: 11.4,
            },
          ],
          models_used: [],
          feature_fallbacks: [],
          assumptions: [],
          warnings: [],
          provenance: PROVENANCE,
        });
      }

      if (url.pathname === '/api/v1/explainer/prediction' && method === 'POST') {
        return okEnvelope({
          topic: 'prediction',
          question_or_decision: 'Explain drivers',
          is_estimate: true,
          proves_causation: false,
          uses_external_shap_or_lime: false,
          methodology: 'exact_linear_additive',
          summary: 'Current run rate (+0.28 log-odds) leads win probability estimate.',
          bullet_points: ['Current score above par drives positive win shift.'],
          simulation_result: {},
          attribution_result: { model_explanations: [] },
          model_metadata: [],
          limitations: [],
          unsupported_gaps: [],
          provenance: PROVENANCE,
        });
      }

      if (url.pathname === '/api/v1/strategy/plans' && method === 'GET') {
        return okEnvelope([...plans], { page: 1, page_size: 25, total: plans.length, total_pages: 1 });
      }
      if (url.pathname === '/api/v1/strategy/plans' && method === 'POST') {
        const created: StrategyPlanOutExt = {
          id: nextId++,
          title: body.title,
          description: body.description,
          plan_type: body.plan_type,
          match_format: body.match_format,
          gender: body.gender,
          status: body.status,
          revision_number: 1,
          plan_data: body.plan_data,
          created_at: '2026-12-18T01:00:00Z',
          updated_at: '2026-12-18T01:00:00Z',
        };
        plans.unshift(created);
        return okEnvelope(created);
      }
      if (url.pathname.match(/^\/api\/v1\/strategy\/plans\/\d+\/duplicate$/) && method === 'POST') {
        const srcId = Number(url.pathname.split('/')[5]);
        const src = plans.find((p) => p.id === srcId)!;
        const copy: StrategyPlanOutExt = {
          ...src,
          id: nextId++,
          title: `${src.title} (Copy)`,
          status: 'draft',
          revision_number: 1,
          parent_plan_id: srcId,
        };
        plans.unshift(copy);
        return okEnvelope(copy);
      }
      if (url.pathname.match(/^\/api\/v1\/strategy\/plans\/\d+\/revisions$/) && method === 'GET') {
        const pid = Number(url.pathname.split('/')[5]);
        return okEnvelope(revisionsMap[pid] ?? []);
      }
      if (url.pathname.match(/^\/api\/v1\/strategy\/plans\/\d+\/revisions\/\d+\/restore$/) && method === 'POST') {
        const parts = url.pathname.split('/');
        const pid = Number(parts[5]);
        const revId = Number(parts[7]);
        const targetPlan = plans.find((p) => p.id === pid)!;
        const targetRev = (revisionsMap[pid] ?? []).find((r) => r.id === revId)!;
        targetPlan.revision_number = (targetPlan.revision_number ?? 1) + 1;
        targetPlan.status = targetRev.status;
        targetPlan.plan_data = targetRev.plan_data;
        revisionsMap[pid].unshift({
          ...targetRev,
          id: nextRevId++,
          revision_number: targetPlan.revision_number,
          change_summary: `Restored revision v${targetRev.revision_number}`,
        });
        return okEnvelope(targetPlan);
      }
      if (url.pathname === '/api/v1/strategy/plans/compare' && method === 'GET') {
        const leftId = Number(url.searchParams.get('left_id'));
        const rightId = Number(url.searchParams.get('right_id'));
        const res: PlanComparisonResponse = {
          left_plan: plans.find((p) => p.id === leftId)!,
          right_plan: plans.find((p) => p.id === rightId)!,
          metadata_diffs: [],
          section_diffs: [],
          identical_sections: ['notes'],
          changed_sections: ['title', 'status'],
          provenance: PROVENANCE,
        };
        return okEnvelope(res);
      }

      throw new Error(`Unhandled fetch ${method} ${url.pathname}`);
    });

    globalThis.fetch = mockFetch as unknown as typeof fetch;

    render(
      <MemoryRouter initialEntries={['/tactical-lab?team=male_intl_india&opponent=male_intl_australia&format=T20I&gender=male']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    // 1. Module 4 Duel + Pin to Plan
    expect(await screen.findByText(/Matchup Brief Generator & Strategy Planner/i)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Analyze Matchup/i }));
    expect(await screen.findByText(/Observed H2H: V Kohli vs A Zampa/i)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Pin Matchup to Plan/i }));

    // 2. Module 5 Scenario Compare + Pin
    fireEvent.click(screen.getByRole('button', { name: /Run Scenarios/i }));
    expect(await screen.findByText(/Baseline vs Counterfactual Estimates/i)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Pin Scenario to Plan/i }));

    // 3. Module 6 Explain Prediction Drivers + Pin
    fireEvent.click(screen.getByRole('button', { name: /Explain Model Drivers/i }));
    expect(await screen.findByText(/Current run rate \(\+0\.28 log-odds\)/i)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Pin Attribution to Plan/i }));
    expect(screen.getByText(/1 matchups · 1 sims · 1 insights/i)).toBeTruthy();

    // 4. Revision history & restore on Plan #10 + Duplicate + Compare
    fireEvent.click(screen.getByLabelText(/Revisions for plan India vs Australia T20I Plan/i));
    expect(await screen.findByText(/Refined death plan/i)).toBeTruthy();
    fireEvent.click(screen.getAllByRole('button', { name: /Restore/i })[1]);
    expect(await screen.findByText(/Restored plan #10 to rev v3/i)).toBeTruthy();

    fireEvent.click(screen.getByLabelText(/Duplicate plan India vs Australia T20I Plan/i));
    expect(await screen.findByText(/Duplicated plan #10 →/i)).toBeTruthy();

    fireEvent.change(screen.getByLabelText(/Compare left tactical plan/i), { target: { value: '10' } });
    fireEvent.change(screen.getByLabelText(/Compare right tactical plan/i), { target: { value: '201' } });
    fireEvent.click(screen.getByRole('button', { name: /Compare Selected Plans/i }));
    expect(await screen.findByText(/Changed Sections \(2\):/i)).toBeTruthy();

    // 5. Switch to Hundred (5-ball) & then Women's Test (blocked model banner)
    fireEvent.change(screen.getByLabelText(/^Format$/i), { target: { value: 'Hundred' } });
    expect(await screen.findByText(/Hundred · 5-ball overs/i)).toBeTruthy();

    fireEvent.change(screen.getByLabelText(/^Format$/i), { target: { value: 'Test' } });
    fireEvent.change(screen.getByLabelText(/^Gender$/i), { target: { value: 'female' } });
    expect(await screen.findByText(/Predictive Cohort Blocked: UNSUPPORTED_MODEL_COHORT/i)).toBeTruthy();
    expect(screen.getByLabelText(/Declaration and follow-on trigger/i)).toBeTruthy();
  }, 15000);
});
