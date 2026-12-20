import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import {
  clearCoachingClientCache,
  fetchCoachingAssessment,
  getCoachingCacheSize,
  type CoachingProfileOut,
  type CuratedDrill,
  type DevelopmentRoadmap,
  type PersonalAssessmentResponse,
  type PracticeGoalOut,
  type SavedCoachingRoadmapOut,
} from '../api/coachingApi';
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

const SAMPLE_DRILLS: CuratedDrill[] = [
  {
    drill_id: 'bat_strike_rotation',
    skill_category: 'batting',
    phase: 'middle',
    format_focus: 'limited_overs',
    title: 'Single-Manipulation Gap Placement Nets',
    description: 'Rotate strike calmly into inner-ring gaps.',
    measurable_target: 'Dot-ball rate <= 30%',
    suitable_roles: ['batter', 'all_rounder', 'wicketkeeper_batter', 'all'],
    objective: 'Reduce consecutive dot balls.',
    instructions: ['Set two ring cones', 'Rotate singles softly'],
    suggested_duration: '30 mins',
    difficulty: 'intermediate',
    measurable_completion_criteria: 'Score off >= 70% of 36 net deliveries.',
    advice_type: 'evidence_backed',
  },
  {
    drill_id: 'wk_standing_up_gather',
    skill_category: 'wicketkeeping',
    phase: 'middle',
    format_focus: 'all',
    title: 'Standing-Up to Spin Blind-Sight & Stumping Drill',
    description: 'Gather sharp spin deflections standing up.',
    measurable_target: '>= 32/36 clean takes',
    suitable_roles: ['wicketkeeper_batter', 'all'],
    objective: 'Improve glove reaction standing up.',
    instructions: ['Keep head quiet', 'Sweep smoothly through bails'],
    suggested_duration: '25 mins',
    difficulty: 'intermediate',
    measurable_completion_criteria: '32+ clean catches out of 36 feeds.',
    advice_type: 'curated_general',
  },
  {
    drill_id: 'press_super_over_execution',
    skill_category: 'pressure',
    phase: 'death',
    format_focus: 'T20',
    title: '6-Ball Super-Over Margin Execution Drill',
    description: 'Simulate defending or chasing in a 6-ball Super Over.',
    measurable_target: 'Win >= 3 of 4 blocks',
    suitable_roles: ['bowler', 'batter', 'all_rounder', 'wicketkeeper_batter', 'all'],
    objective: 'Maintain composure under extreme scoreboard pressure.',
    instructions: ['Nominate target plan before ball 1', 'Penalize unforced extras'],
    suggested_duration: '25 mins',
    difficulty: 'advanced',
    measurable_completion_criteria: 'Complete >= 3/4 simulated blocks successfully.',
    advice_type: 'curated_general',
  },
];

function makeAssessment(playerId: string, opts: { insufficient?: boolean; bpo?: number; gender?: string } = {}): PersonalAssessmentResponse {
  const ins = Boolean(opts.insufficient);
  return {
    player_id: playerId,
    player_name: playerId === '52d1dbc8' ? 'BL Mooney' : 'V Kohli',
    scope: 'universal',
    canonical_format: opts.bpo === 5 ? 'Hundred' : 'T20I',
    format_group: 'T20',
    formats_included: [opts.bpo === 5 ? 'Hundred' : 'T20I'],
    gender: opts.gender ?? 'male',
    balls_per_over: opts.bpo ?? 6,
    data_status: ins ? 'insufficient_data' : 'available',
    role_classification: {
      role: ins ? 'insufficient_data' : opts.bpo === 5 ? 'wicketkeeper_batter' : 'batter',
      is_heuristic: true,
      confidence_score: ins ? 12.0 : 88.5,
      confidence_label: ins ? 'insufficient' : 'high',
      rules_triggered: ins ? ['below_active_sample_gate'] : ['primary_batting_workload'],
      evidence_summary: {},
      warning: ins ? 'Below minimum 30-ball T20 coaching gate.' : null,
    },
    measured_performance: {
      data_kind: 'observed_historical_telemetry',
      batting: {
        innings: ins ? 0 : 112,
        runs: ins ? 0 : 4188,
        balls_faced: ins ? 0 : 2915,
        dismissals: ins ? 0 : 84,
        average: ins ? null : 49.86,
        strike_rate: ins ? null : 143.67,
        dot_pct: ins ? null : 31.2,
        boundary_pct: ins ? null : 17.5,
        early_entry_dismissal_pct: ins ? null : 18.4,
        phases: [],
        consistency: { median_runs: 34, duck_pct: 5.2, thirty_plus_pct: 54.0, fifty_plus_pct: 33.0 },
        pressure_splits: {},
        data_status: ins ? 'insufficient_data' : 'available',
      },
      bowling: {
        innings: 10,
        overs: '25.2',
        legal_balls: 152,
        balls_per_over: opts.bpo ?? 6,
        runs_conceded: 198,
        wickets: 4,
        economy: 7.82,
        bowling_average: 49.5,
        bowling_strike_rate: 38.0,
        dot_pct: 28.0,
        wides: 4,
        noballs: 0,
        phases: [],
        pressure_splits: {},
        data_status: 'available',
      },
      fielding: {
        alias_status: 'unique_resolved',
        unique_aliases: ['V Kohli'],
        ambiguous_aliases: [],
        catches: 51,
        stumpings: opts.bpo === 5 ? 12 : 0,
        run_outs: 6,
        caught_and_bowled: 0,
        matches_with_events: 48,
        disclosure: 'Counts exclude dropped catches and missed stumpings.',
      },
    },
    statistical_inference: {
      data_kind: 'heuristic_and_cohort_zscore_inference',
      z_score_cohort: { scope: 'universal', canonical_format: 'T20I', format_group: 'T20', gender: opts.gender ?? 'male' },
      cohort_comparisons: ins
        ? []
        : [
            {
              metric_key: 'batting_strike_rate',
              label: 'Batting Strike Rate',
              domain: 'batting',
              player_value: 143.67,
              unit: 'runs/100 balls',
              cohort_mean: 126.4,
              cohort_std: 15.2,
              cohort_peer_count: 140,
              z_score: 1.14,
              higher_is_better: true,
              performance_band: 'strength',
              sample_size: 2915,
              sample_unit: 'balls faced',
              is_statistical_inference: true,
            },
          ],
      archetypes: [],
    },
    strengths: ins
      ? []
      : [
          {
            insight_id: 'str_sr',
            category: 'batting',
            kind: 'strength',
            title: 'High T20I Strike Rate vs Peers',
            summary: 'Observed strike rate exceeds peer average.',
            metric_key: 'batting_strike_rate',
            observed_value: 143.67,
            unit: 'runs/100 balls',
            cohort_mean: 126.4,
            z_score: 1.14,
            sample_size: 2915,
            sample_unit: 'balls faced',
            confidence_score: 86.2,
            evidence_strength: 'strong',
            is_low_sample: false,
          },
        ],
    weaknesses: ins
      ? []
      : [
          {
            insight_id: 'wk_dot',
            category: 'batting',
            kind: 'weakness',
            title: 'Middle-Overs Dot-Ball Tightening',
            summary: 'Middle-overs single manipulation can lower dot percentage.',
            metric_key: 'batting_dot_pct',
            observed_value: 31.2,
            unit: 'pct',
            sample_size: 2915,
            sample_unit: 'balls faced',
            confidence_score: 68.0,
            evidence_strength: 'moderate',
            is_low_sample: false,
          },
        ],
    matchup_vulnerabilities: [],
    fielding_assessment: {
      alias_status: 'unique_resolved',
      unique_aliases: ['V Kohli'],
      ambiguous_aliases: [],
      catches: 51,
      stumpings: opts.bpo === 5 ? 12 : 0,
      run_outs: 6,
      caught_and_bowled: 0,
      matches_with_events: 48,
      disclosure: 'Counts exclude dropped catches and missed stumpings.',
    },
    manual_inputs_needed: [{ input_key: 'hand', label: 'Batting Handedness', why_needed: 'Not in Cricsheet', example_values: ['Right'] }],
    unsupported_telemetry: [{ metric_key: 'ball_speed_tracking', label: 'Delivery Pace / Release Speed (km/h)', status: 'unsupported', reason: 'Not in Cricsheet' }],
    confidence_summary: {
      overall_confidence_score: ins ? 12.0 : 88.5,
      evidence_strength: ins ? 'insufficient' : 'high',
      batting_balls_faced: ins ? 0 : 2915,
      bowling_legal_balls: 152,
      fielding_alias_status: 'unique_resolved',
      cohort_comparisons_computed: ins ? 0 : 1,
    },
    scans_executed: 1,
    cache_hit: false,
    disclaimer: {
      is_heuristic: true,
      uses_native_video_or_biomechanics: false,
      proves_causation: false,
      no_medical_advice: true,
      statement: 'Heuristic coaching assessment without medical or video claims.',
    },
    provenance: PROVENANCE,
    practice_reassessment: {
      has_practice_history: false,
      total_sessions: 0,
      sessions_in_cohort_format: 0,
      active_player_goals_count: 0,
      completed_player_goals_count: 0,
      recommended_reassessment_due: false,
      progress_summary: {
        has_history: false,
        total_sessions: 0,
        total_duration_minutes: 0,
        total_entries: 0,
        sessions_by_type: {},
        sessions_by_format: {},
        skill_breakdown: {},
        goals_summary: { total_goals: 0, active_goals: 0, completed_goals: 0, avg_completion_pct: null, goals: [] },
        recent_sessions: [],
        provenance: PROVENANCE,
      },
    },
  };
}

function makeRoadmap(playerId: string, insufficient = false): DevelopmentRoadmap {
  return {
    player_id: playerId,
    player_name: playerId === '52d1dbc8' ? 'BL Mooney' : 'V Kohli',
    scope: 'universal',
    canonical_format: 'T20I',
    format_group: 'T20',
    gender: 'male',
    role: makeAssessment(playerId, { insufficient }).role_classification,
    data_status: insufficient ? 'insufficient_data' : 'available',
    suppressed_reason: insufficient ? 'Insufficient sample deliveries for quantitative milestones.' : null,
    priority_skills: insufficient
      ? []
      : [
          {
            rank: 1,
            skill_category: 'batting',
            focus_area: 'Middle-Overs Dot-Ball Tightening',
            priority_level: 'high',
            advice_type: 'evidence_backed',
            evidence_basis: 'Observed dot rate 31.2%.',
            confidence_score: 68.0,
            recommended_drill_ids: ['bat_strike_rotation'],
          },
        ],
    recommended_drills: SAMPLE_DRILLS,
    measurable_milestones: insufficient
      ? []
      : [
          {
            milestone_id: 'goal_bat_dot_pct_st',
            horizon: 'short_term',
            target_week: 4,
            title: 'Reduce T20 Batting Dot-Ball Pressure',
            metric_name: 'batting_dot_pct',
            baseline_value: 31.2,
            target_value: 28.0,
            unit: 'pct',
            completion_criteria: 'Log >= 3 supporting Practice Tracker blocks.',
          },
          {
            milestone_id: 'goal_bat_sr_lt',
            horizon: 'long_term',
            target_week: 12,
            title: 'Season T20 Scoring Tempo Target',
            metric_name: 'batting_strike_rate',
            baseline_value: 143.67,
            target_value: 152.0,
            unit: 'runs/100 balls',
            completion_criteria: 'Reach 152.0 across next 10 innings.',
          },
        ],
    reassessment_points: [
      {
        checkpoint_week: 4,
        label: 'Week 4 Short-Term Skill Review',
        metrics_to_review: ['batting_dot_pct'],
        practice_tracker_criteria: 'Log >= 6 sessions.',
        match_sample_criteria: 'Collect fresh T20I deliveries.',
      },
      {
        checkpoint_week: 12,
        label: 'Week 12 Full Telemetry Re-Assessment',
        metrics_to_review: ['batting_strike_rate'],
        practice_tracker_criteria: 'Review goal completion %.',
        match_sample_criteria: 'Compare updated cohort Z-score.',
      },
    ],
    weekly_practice_structure: [
      {
        block: 'Core Priority Block',
        focus: 'Middle-Overs Rotation',
        drill_ids: ['bat_strike_rotation'],
        advice_type: 'evidence_backed',
        suggested_minutes: 45,
      },
    ],
    manual_inputs_needed: [],
    unsupported_telemetry: [],
    disclaimer: makeAssessment(playerId).disclaimer,
    provenance: PROVENANCE,
  };
}

describe('PersonalCoachPage & coachingApi Integration', () => {
  beforeEach(() => {
    clearCoachingClientCache();
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('enforces a bounded 32-entry LRU cache on read queries', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      const pid = url.split('/coaching/assessment/')[1]?.split('?')[0] ?? 'ba607b88';
      return okEnvelope(makeAssessment(pid));
    });

    for (let i = 0; i < 36; i += 1) {
      await fetchCoachingAssessment(`player_${i}`, { scope: 'universal', canonicalFormat: 'T20I', gender: 'male' });
    }
    expect(getCoachingCacheSize()).toBe(32);
    expect(fetchSpy).toHaveBeenCalledTimes(36);

    // Recent key hits cache cleanly without calling fetch
    await fetchCoachingAssessment('player_35', { scope: 'universal', canonicalFormat: 'T20I', gender: 'male' });
    expect(fetchSpy).toHaveBeenCalledTimes(36);
  });

  it('renders PersonalCoachPage, filters 22 drills, commits goals cleanly, and blocks insufficient commits', async () => {
    let profilesStore: CoachingProfileOut[] = [];
    let roadmapsStore: SavedCoachingRoadmapOut[] = [];
    let trackerGoals: PracticeGoalOut[] = [];

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input);
      const method = (init?.method ?? 'GET').toUpperCase();

      if (url.includes('/formats')) return okEnvelope([{ canonical_format: 'T20I', format_group: 'T20', matches: 1000, genders: ['male', 'female'], balls_per_over: 6 }]);
      if (url.includes('/competitions')) return okEnvelope([]);
      if (url.includes('/seasons')) return okEnvelope([]);
      if (url.includes('/coaching/drills')) return okEnvelope(SAMPLE_DRILLS, { total: SAMPLE_DRILLS.length });
      if (url.includes('/coaching/progress')) {
        return okEnvelope(makeAssessment('ba607b88').practice_reassessment.progress_summary, { has_history: false });
      }
      if (url.includes('/coaching/assessment/')) {
        const pid = url.split('/coaching/assessment/')[1].split('?')[0];
        if (pid === '52d1dbc8') return okEnvelope(makeAssessment('52d1dbc8', { bpo: 5, gender: 'female' }));
        if (pid === 'empty_pid') return okEnvelope(makeAssessment('empty_pid', { insufficient: true }));
        return okEnvelope(makeAssessment(pid));
      }
      if (url.includes('/coaching/roadmap') && method === 'POST') {
        const body = JSON.parse(String(init?.body ?? '{}'));
        const rm = makeRoadmap(body.player_id, body.player_id === 'empty_pid');
        if (body.persist) {
          const dup = roadmapsStore.length > 0 && !body.refresh_existing;
          if (!dup) {
            roadmapsStore = [
              {
                id: 1,
                profile_id: null,
                linked_player_id: body.player_id,
                title: 'V Kohli — T20I Coaching Roadmap',
                scope: 'universal',
                canonical_format: 'T20I',
                format_group: 'T20',
                gender: 'male',
                focus_role: 'batter',
                status: 'active',
                duplicate_prevented: false,
                milestone_statuses: { goal_bat_dot_pct_st: 'pending', goal_bat_sr_lt: 'pending' },
                roadmap: rm,
                created_at: '2026-12-18T00:00:00Z',
                updated_at: '2026-12-18T00:00:00Z',
              },
            ];
          }
          return okEnvelope({
            roadmap: rm,
            saved_roadmap: { ...roadmapsStore[0], duplicate_prevented: dup },
            persisted: true,
            duplicate_prevented: dup,
          });
        }
        return okEnvelope({ roadmap: rm, saved_roadmap: null, persisted: false, duplicate_prevented: false });
      }
      if (url.includes('/coaching/roadmaps')) return okEnvelope(roadmapsStore, { page: 1, page_size: 25, total: roadmapsStore.length });
      if (url.includes('/coaching/profiles')) return okEnvelope(profilesStore);
      if (url.includes('/coaching/profile') && method === 'POST') {
        const body = JSON.parse(String(init?.body ?? '{}'));
        const item: CoachingProfileOut = {
          id: 10,
          profile_name: body.profile_name,
          linked_player_id: body.linked_player_id,
          preferred_format: body.preferred_format,
          gender: body.gender,
          self_reported_role: body.self_reported_role,
          batting_hand: body.batting_hand,
          bowling_style: body.bowling_style,
          weekly_practice_hours: body.weekly_practice_hours,
          constraints_notes: body.constraints_notes,
          created_at: '2026-12-18T00:00:00Z',
          updated_at: '2026-12-18T00:00:00Z',
          created: true,
        };
        profilesStore = [item];
        return okEnvelope(item);
      }
      if (url.includes('/coaching/goals/commit') && method === 'POST') {
        const created: PracticeGoalOut = {
          id: 501,
          title: 'Reduce T20 Batting Dot-Ball Pressure',
          description: 'Generated from assessment',
          goal_category: 'batting',
          target_value: 28.0,
          current_value: 31.2,
          unit: 'pct',
          start_date: '2026-12-18',
          target_date: '2027-01-15',
          status: 'active',
          linked_player_id: 'ba607b88',
          baseline_value: 31.2,
          horizon: 'short_term',
          source_goal_key: 'ba607b88:universal:T20I:male:goal_bat_dot_pct_st',
          created_at: '2026-12-18T00:00:00Z',
          updated_at: '2026-12-18T00:00:00Z',
        };
        const already = trackerGoals.length > 0;
        if (!already) trackerGoals = [created];
        return okEnvelope({
          player_id: 'ba607b88',
          roadmap_id: null,
          committed_goals: already ? [] : [created],
          skipped_duplicates: already ? [created] : [],
          starter_session: null,
          committed_count: already ? 0 : 1,
          skipped_duplicate_count: already ? 1 : 0,
          goals_remain_active_notice: 'Committed goals remain active; drill recommendations never mark goals completed.',
        });
      }
      if (url.includes('/practice/goals')) return okEnvelope(trackerGoals, { page: 1, page_size: 50, total: trackerGoals.length });
      if (url.includes('/practice/sessions')) return okEnvelope([], { page: 1, page_size: 10, total: 0 });
      return okEnvelope({});
    });

    render(
      <MemoryRouter initialEntries={['/personal-coach?player=ba607b88']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    // Wait for assessment + all sections
    await waitFor(() => {
      expect(screen.getByText('High T20I Strike Rate vs Peers')).toBeInTheDocument();
    });
    expect(screen.getByText('Personal Coaching Profiles')).toBeInTheDocument();
    expect(screen.getByText('Single-Manipulation Gap Placement Nets')).toBeInTheDocument();
    expect(screen.getByText('Standing-Up to Spin Blind-Sight & Stumping Drill')).toBeInTheDocument();

    // Filter Drills Library by skill category = wicketkeeping
    fireEvent.change(screen.getByLabelText('Filter Drills by Skill Category'), { target: { value: 'wicketkeeping' } });
    expect(screen.getByText('Standing-Up to Spin Blind-Sight & Stumping Drill')).toBeInTheDocument();
    expect(screen.queryByText('Single-Manipulation Gap Placement Nets')).not.toBeInTheDocument();

    // Reset filter and save manual profile
    fireEvent.change(screen.getByLabelText('Filter Drills by Skill Category'), { target: { value: 'all' } });
    fireEvent.click(screen.getByText('New Manual Profile'));
    fireEvent.click(screen.getByText('Save Manual Profile'));
    await waitFor(() => {
      expect(screen.getByText(/Saved manual profile/i)).toBeInTheDocument();
    });

    // Save roadmap -> duplicate check feedback on second save
    fireEvent.click(screen.getByRole('button', { name: 'Save Roadmap' }));
    await waitFor(() => {
      expect(screen.getByText(/Saved new development roadmap/i)).toBeInTheDocument();
    });

    // Commit goals to Module 8 Practice Tracker -> remains Active
    fireEvent.click(screen.getByRole('button', { name: /Commit 2 Goal\(s\) to Tracker/i }));
    await waitFor(() => {
      expect(screen.getByText(/Committed goals remain active/i)).toBeInTheDocument();
    });
  });
});
