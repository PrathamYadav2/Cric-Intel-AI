import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import { PlayerAvatar } from '../components/common/PlayerAvatar';
import { TeamBadge } from '../components/common/TeamBadge';
import { NAV_ROUTES } from '../config/navigation';
import { FiltersProvider } from '../context/FiltersContext';
import { buildQueryString } from '../api/client';

function mockApiResponse<T>(data: T, meta: unknown = null) {
  return {
    ok: true,
    status: 200,
    json: async () => ({
      data,
      meta,
      provenance: {
        dataset_version: 'universal-sha256:test',
        pipeline_version: '0.3.0-universal',
        generated_at_utc: '2026-12-07T00:00:00Z',
      },
    }),
  } as Response;
}

function setupDefaultFetchMock() {
  return vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
    const url = typeof input === 'string' ? input : input.toString();

    if (url.includes('/health')) {
      return mockApiResponse({
        status: 'ok',
        api_version: 'v1',
        datasets_available: true,
        available_tables: ['matches', 'teams', 'players'],
        missing_tables: [],
        manifest_available: true,
        universal_datasets_available: true,
        universal_available_tables: ['matches', 'teams', 'players'],
        universal_missing_tables: [],
        universal_manifest_available: true,
        sqlite_driver_version: '3.45.0',
        sqlite_db_initialized: true,
      });
    }
    if (url.includes('/formats')) {
      return mockApiResponse([
        {
          canonical_format: 'T20',
          format_group: 'T20',
          matches_count: 5039,
          genders: ['male', 'female'],
          competition_tiers: ['major_franchise'],
          competitions_count: 14,
          first_match_date: '2008-04-18',
          last_match_date: '2026-11-03',
        },
      ]);
    }
    if (url.includes('/genders')) {
      return mockApiResponse([
        {
          gender: 'male',
          matches_count: 12000,
          formats: ['Test', 'ODI', 'T20I', 'T20'],
          competitions_count: 45,
          first_match_date: '2003-01-01',
          last_match_date: '2026-11-03',
        },
        {
          gender: 'female',
          matches_count: 3500,
          formats: ['ODI', 'T20I', 'T20'],
          competitions_count: 20,
          first_match_date: '2006-01-01',
          last_match_date: '2026-11-03',
        },
      ]);
    }
    if (url.includes('/seasons')) {
      return mockApiResponse([
        {
          season: '2026',
          matches_count: 200,
          formats: ['T20'],
          genders: ['male', 'female'],
          competitions_count: 5,
          first_match_date: '2026-01-01',
          last_match_date: '2026-11-03',
        },
      ]);
    }
    if (url.includes('/competitions')) {
      return mockApiResponse(
        [
          {
            competition: 'Indian Premier League',
            competition_tier: 'major_franchise',
            team_type: 'club',
            is_international: false,
            is_major_franchise: true,
            is_domestic: false,
            matches_count: 1243,
            seasons_count: 19,
            genders: ['male'],
            formats: ['T20'],
            first_match_date: '2008-04-18',
            last_match_date: '2026-05-31',
          },
        ],
        { page: 1, page_size: 6, total: 1 },
      );
    }
    if (url.includes('/models')) {
      return mockApiResponse([
        {
          model_id: 't20_male_score_inn1_v1',
          model_name: 'T20 Score Predictor',
          model_version: '1.0.0',
          task_type: 'score_inn1',
          format_group: 'T20',
          gender: 'male',
          status: 'active',
          is_active: true,
        },
      ]);
    }
    if (url.includes('/matches/m_001/scorecard')) {
      return mockApiResponse({
        match_id: 'm_001',
        season: '2026',
        match_date: '2026-05-24',
        canonical_format: 'T20',
        format_group: 'T20',
        gender: 'male',
        competition: 'Indian Premier League',
        balls_per_over: 6,
        overs_limit: 20,
        innings: [
          {
            innings_number: 1,
            batting_team_id: 'team_mi',
            batting_team_name: 'Mumbai Indians',
            raw_batting_team_name: 'Mumbai Indians',
            bowling_team_id: 'team_csk',
            bowling_team_name: 'Chennai Super Kings',
            raw_bowling_team_name: 'Chennai Super Kings',
            is_super_over: false,
            is_declared: false,
            is_forfeited: false,
            total_runs: 192,
            total_wickets: 5,
            overs: '20.0',
            legal_balls: 120,
            batting: [
              {
                batting_position: 1,
                player_id: 'p_rohit',
                name: 'Rohit Sharma',
                runs: 74,
                balls_faced: 46,
                fours: 8,
                sixes: 4,
                strike_rate: 160.87,
                dismissal_status: 'out',
                dismissal_text: 'c Dhoni b Chahar',
              },
            ],
            bowling: [
              {
                player_id: 'p_bumrah',
                name: 'Jasprit Bumrah',
                overs: '4.0',
                legal_balls: 24,
                maidens: 0,
                runs_conceded: 22,
                wickets: 3,
                economy: 5.5,
                wides: 1,
                noballs: 0,
              },
            ],
          },
          {
            innings_number: 2,
            batting_team_id: 'team_csk',
            batting_team_name: 'Chennai Super Kings',
            raw_batting_team_name: 'Chennai Super Kings',
            bowling_team_id: 'team_mi',
            bowling_team_name: 'Mumbai Indians',
            raw_bowling_team_name: 'Mumbai Indians',
            is_super_over: false,
            is_declared: false,
            is_forfeited: false,
            total_runs: 185,
            total_wickets: 7,
            overs: '20.0',
            legal_balls: 120,
            batting: [
              {
                batting_position: 1,
                player_id: 'p_rohit',
                name: 'Rohit Sharma',
                runs: 74,
                balls_faced: 46,
                fours: 8,
                sixes: 4,
                strike_rate: 160.87,
                dismissal_status: 'out',
                dismissal_text: 'c Dhoni b Chahar',
              },
            ],
            bowling: [
              {
                player_id: 'p_bumrah',
                name: 'Jasprit Bumrah',
                overs: '4.0',
                legal_balls: 24,
                maidens: 0,
                runs_conceded: 22,
                wickets: 3,
                economy: 5.5,
                wides: 1,
                noballs: 0,
              },
            ],
          },
        ],
        provenance_scope: 'universal',
      });
    }
    if (url.includes('/matches/m_001')) {
      return mockApiResponse({
        match_id: 'm_001',
        season: '2026',
        competition: 'Indian Premier League',
        competition_tier: 'major_franchise',
        canonical_format: 'T20',
        format_group: 'T20',
        gender: 'male',
        balls_per_over: 6,
        overs_limit: 20,
        match_date: '2026-05-24',
        end_date: '2026-05-24',
        date_count: 1,
        venue: {
          venue_id: 'v_wankhede',
          canonical_venue_name: 'Wankhede Stadium',
          unique_name: 'Wankhede Stadium, Mumbai',
          raw_venue_name: 'Wankhede Stadium',
          city: 'Mumbai',
          aliases: [],
        },
        teams: [
          {
            team_id: 'team_mi',
            canonical_team_name: 'Mumbai Indians',
            raw_team_name: 'Mumbai Indians',
            team_order: 1,
            is_toss_winner: true,
            is_match_winner: true,
          },
          {
            team_id: 'team_csk',
            canonical_team_name: 'Chennai Super Kings',
            raw_team_name: 'Chennai Super Kings',
            team_order: 2,
            is_toss_winner: false,
            is_match_winner: false,
          },
        ],
        toss: {
          winner_team_id: 'team_mi',
          canonical_winner_name: 'Mumbai Indians',
          raw_toss_winner: 'Mumbai Indians',
          decision: 'bat',
        },
        outcome: {
          winner_team_id: 'team_mi',
          canonical_winner_name: 'Mumbai Indians',
          win_by_runs: 7,
          result: 'win',
        },
        player_of_match: {
          player_id: 'p_rohit',
          canonical_name: 'Rohit Sharma',
          raw_name: 'RG Sharma',
        },
        super_over: {
          has_super_over: false,
          innings_count: 2,
          super_over_innings_count: 0,
        },
      });
    }
    if (url.includes('/matches')) {
      return mockApiResponse(
        [
          {
            match_id: 'm_001',
            season: '2026',
            competition: 'Indian Premier League',
            canonical_format: 'T20',
            format_group: 'T20',
            gender: 'male',
            balls_per_over: 6,
            match_date: '2026-05-24',
            end_date: '2026-05-24',
            venue_id: 'v_wankhede',
            canonical_venue_name: 'Wankhede Stadium',
            raw_venue_name: 'Wankhede Stadium',
            teams: [
              {
                team_id: 'team_mi',
                canonical_team_name: 'Mumbai Indians',
                raw_team_name: 'Mumbai Indians',
                team_order: 1,
              },
              {
                team_id: 'team_csk',
                canonical_team_name: 'Chennai Super Kings',
                raw_team_name: 'Chennai Super Kings',
                team_order: 2,
              },
            ],
            innings_count: 2,
            has_super_over: false,
          },
        ],
        { page: 1, page_size: 8, total: 1 },
      );
    }
    if (url.includes('/teams')) {
      return mockApiResponse(
        [
          {
            team_id: 'team_mi',
            canonical_team_name: 'Mumbai Indians',
            is_active: true,
            matches_played: 260,
            wins: 145,
            losses: 110,
            ties: 4,
            draws: 0,
            super_over_wins: 2,
            no_results: 1,
            dl_wins: 1,
            toss_wins: 135,
            decided_normal_matches: 255,
            decided_including_super_over: 259,
            normal_win_pct: 56.9,
            is_low_sample: false,
          },
        ],
        { page: 1, page_size: 6, total: 1 },
      );
    }
    if (url.includes('/venues/') && url.includes('/phases')) {
      return mockApiResponse([
        {
          venue_id: 'v_wankhede',
          canonical_venue_name: 'Wankhede Stadium',
          phase: 'powerplay',
          matches_count: 110,
          legal_balls: 3900,
          runs: 5400,
          wickets: 180,
          run_rate: 8.31,
          is_low_sample: false,
        },
      ]);
    }
    if (url.includes('/venues')) {
      return mockApiResponse(
        [
          {
            venue_id: 'v_wankhede',
            canonical_venue_name: 'Wankhede Stadium',
            unique_name: 'Wankhede Stadium, Mumbai',
            total_matches: 116,
            completed_normal_matches: 112,
            decided_normal_matches: 110,
            tied_matches: 2,
            drawn_matches: 0,
            bat_first_wins: 52,
            chase_wins: 58,
            avg_1st_innings_score: 174.5,
            chase_win_pct: 52.7,
            is_low_sample: false,
          },
        ],
        { page: 1, page_size: 5, total: 1 },
      );
    }
    if (url.includes('/players')) {
      return mockApiResponse(
        [
          {
            player_id: 'p_rohit',
            name: 'Rohit Sharma',
            unique_name: 'RG Sharma',
            is_ipl_player: true,
            has_male_matches: true,
            has_female_matches: false,
            has_international_matches: true,
            aliases: ['RG Sharma'],
          },
        ],
        { page: 1, page_size: 6, total: 1 },
      );
    }
    if (url.includes('/simulations/what-if')) {
      return mockApiResponse({
        is_estimate: true,
        disclaimer: 'Simulated statistical estimate.',
        canonical_format: 'T20',
        format_group: 'T20',
        gender: 'male',
        innings_number: 1,
        baseline_prediction: {
          projected_score_mean: 188.4,
          projected_score_p25: 171.0,
          projected_score_p75: 205.5,
          batting_team_win_probability: 0.62,
          bowling_team_win_probability: 0.38,
          diagnostics: { venue_par_score: 174.5 },
        },
        scenario_comparison: {
          scenario_description: 'approach=aggressive',
          scenario_prediction: {
            projected_score_mean: 194.2,
            batting_team_win_probability: 0.67,
            bowling_team_win_probability: 0.33,
            diagnostics: {},
          },
          projected_score_delta: 5.8,
          batting_team_win_prob_delta: 0.05,
        },
        models_used: [
          {
            model_id: 't20_male_score_inn1_v1',
            model_version: '1.0.0',
            task_type: 'score_inn1',
          },
        ],
        assumptions: ['Assumes non-D/L match rules.'],
        warnings: [],
        provenance: {
          dataset_version: 'universal-sha256:test',
          pipeline_version: '0.3.0-universal',
        },
      });
    }
    if (url.includes('/explainer/')) {
      return mockApiResponse({
        topic: 'team',
        question_or_decision: 'Team overview',
        summary: 'Mumbai Indians hold a 56.9% normal win rate across 255 decided T20 matches.',
        bullet_points: ['Powerplay run rate averages 8.31 RPO.'],
        statistical_evidence: {},
        limitations: ['Historical correlation only.'],
        is_low_sample: false,
        provenance: {
          dataset_version: 'universal-sha256:test',
          pipeline_version: '0.3.0-universal',
        },
      });
    }
    if (url.includes('/coaching/progress')) {
      return mockApiResponse({
        has_history: false,
        total_sessions: 0,
        total_minutes: 0,
        total_entries: 0,
        active_goals: 0,
        completed_goals: 0,
        recent_sessions: [],
      });
    }
    if (url.includes('/strategy/plans')) {
      return mockApiResponse([], { page: 1, page_size: 3, total: 0 });
    }

    return mockApiResponse([]);
  });
}

describe('CricIntel AI Frontend Foundation & Dashboard', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('builds clean query strings omitting null and empty values', () => {
    expect(
      buildQueryString({
        scope: 'universal',
        canonical_format: 'T20',
        gender: undefined,
        season: '',
        page: 1,
      }),
    ).toBe('?scope=universal&canonical_format=T20&page=1');
  });

  it('renders deterministic PlayerAvatar fallback initials when no verified photo exists', () => {
    render(<PlayerAvatar playerId="unknown_id" name="Smriti Mandhana" />);
    const avatar = screen.getByRole('img', { name: 'Smriti Mandhana avatar' });
    expect(avatar).toHaveTextContent('SM');
  });

  it('renders verified country flags and deterministic club crests in TeamBadge', () => {
    const { rerender } = render(<TeamBadge teamName="India" />);
    expect(screen.getByLabelText('India flag')).toBeInTheDocument();

    rerender(<TeamBadge teamName="Mumbai Indians" />);
    expect(screen.getByLabelText('Mumbai Indians crest')).toHaveTextContent('MI');
  });

  it('renders all 12 sidebar navigation routes and live Main Dashboard sections', async () => {
    setupDefaultFetchMock();

    render(
      <MemoryRouter initialEntries={['/']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    const sidebarNav = screen.getByRole('navigation', { name: /Main navigation/i });

    // Verify all 12 required sidebar navigation links exist
    for (const route of NAV_ROUTES) {
      expect(
        within(sidebarNav).getByRole('link', { name: new RegExp(`^${route.label}`, 'i') }),
      ).toBeInTheDocument();
    }

    // Verify real data renders across Main Dashboard sections
    await waitFor(() => {
      expect(screen.getByText(/Mumbai Indians won by 7 runs/i)).toBeInTheDocument();
    });

    expect(screen.getByRole('heading', { name: /Win Probability Model/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /Score Projection/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /Key Cricket Overview/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /Recent Insights/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /Quick Tools/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /Tournament Explorer/i })).toBeInTheDocument();
    expect(screen.getByRole('list', { name: /Tournament strip/i })).toBeInTheDocument();
    expect(screen.getByText(/Matchups/i)).toBeInTheDocument();
    expect(screen.getByText(/ML Estimate/i)).toBeInTheDocument();
    expect(screen.getByText(/P25–P75 Est\./i)).toBeInTheDocument();
    expect(screen.getByText(/Top Batter/i)).toBeInTheDocument();
    expect(screen.getByText(/Top Bowler/i)).toBeInTheDocument();
    expect(screen.getByText(/Supported Formats/i)).toBeInTheDocument();

    // Verify navigation to a Task 2+ route renders the shell cleanly
    fireEvent.click(within(sidebarNav).getByRole('link', { name: /What-If Simulator/i }));
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /What-If Simulator/i })).toBeInTheDocument();
    });
  });

  it('displays UNSUPPORTED_MODEL_COHORT cleanly without faking predictions', async () => {
    const baseSpy = setupDefaultFetchMock();
    const prevImpl = baseSpy.getMockImplementation()!;
    baseSpy.mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/simulations/what-if')) {
        return {
          ok: false,
          status: 400,
          statusText: 'Bad Request',
          json: async () => ({
            error: {
              code: 'UNSUPPORTED_MODEL_COHORT',
              message: "Insufficient historical data for Test_FC/female (24 matches).",
            },
          }),
        } as Response;
      }
      return prevImpl(input);
    });

    render(
      <MemoryRouter initialEntries={['/']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText(/Model Unavailable for Cohort/i)).toBeInTheDocument();
    });
    expect(
      screen.getAllByText(/Insufficient historical data for Test_FC\/female/i),
    ).toHaveLength(2);
  });
});
