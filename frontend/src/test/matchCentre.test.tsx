import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import { FiltersProvider } from '../context/FiltersContext';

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
      },
    }),
  } as Response;
}

describe('Universal Multi-Format Match Centre', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('supports match discovery, multi-format filters, and navigating into a Test multi-innings match', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();

      if (url.includes('/health')) {
        return mockApiResponse({
          status: 'ok',
          api_version: 'v1',
          datasets_available: true,
          available_tables: ['matches'],
          missing_tables: [],
          manifest_available: true,
          universal_datasets_available: true,
          universal_available_tables: ['matches'],
          universal_missing_tables: [],
          universal_manifest_available: true,
          sqlite_driver_version: '3.45.0',
          sqlite_db_initialized: true,
        });
      }
      if (url.includes('/formats')) {
        return mockApiResponse([
          {
            canonical_format: 'Test',
            format_group: 'Test_FC',
            matches_count: 899,
            genders: ['male', 'female'],
            competition_tiers: ['international'],
            competitions_count: 12,
            first_match_date: '2003-01-01',
            last_match_date: '2026-11-01',
          },
          {
            canonical_format: 'Hundred',
            format_group: 'T20',
            matches_count: 350,
            genders: ['male', 'female'],
            competition_tiers: ['major_franchise'],
            competitions_count: 2,
            first_match_date: '2021-07-21',
            last_match_date: '2026-08-30',
          },
        ]);
      }
      if (url.includes('/competitions')) {
        return mockApiResponse([], { page: 1, page_size: 200, total: 0 });
      }
      if (url.includes('/seasons')) {
        return mockApiResponse([]);
      }
      if (url.includes('/teams')) {
        return mockApiResponse([], { page: 1, page_size: 100, total: 0 });
      }
      if (url.includes('/venues')) {
        return mockApiResponse([], { page: 1, page_size: 100, total: 0 });
      }
      if (url.includes('/matches/test_001/scorecard')) {
        return mockApiResponse({
          match_id: 'test_001',
          season: '2025/26',
          match_date: '2026-01-04',
          canonical_format: 'Test',
          format_group: 'Test_FC',
          gender: 'male',
          competition: 'ICC World Test Championship',
          balls_per_over: 6,
          innings: [
            {
              innings_number: 1,
              batting_team_id: 'ind',
              batting_team_name: 'India',
              raw_batting_team_name: 'India',
              bowling_team_id: 'aus',
              bowling_team_name: 'Australia',
              raw_bowling_team_name: 'Australia',
              is_super_over: false,
              is_declared: true,
              is_forfeited: false,
              total_runs: 412,
              total_wickets: 8,
              overs: '115.2',
              legal_balls: 692,
              batting: [
                {
                  batting_position: 1,
                  player_id: 'p_jaiswal',
                  name: 'Yashasvi Jaiswal',
                  runs: 145,
                  balls_faced: 210,
                  fours: 18,
                  sixes: 2,
                  strike_rate: 69.05,
                  dismissal_status: 'out',
                  dismissal_text: 'c Carey b Cummins',
                },
              ],
              extras: {
                total: 14,
                wides: 2,
                noballs: 4,
                byes: 4,
                legbyes: 4,
                penalty: 0,
              },
              fall_of_wickets: [
                {
                  wicket_number: 1,
                  score_at_fall: 88,
                  over_ball: '22.4',
                  delivery_seq: 136,
                  player_out_id: 'p_rohit',
                  player_out_name: 'Rohit Sharma',
                  wicket_kind: 'bowled',
                },
              ],
              bowling: [
                {
                  player_id: 'p_cummins',
                  name: 'Pat Cummins',
                  overs: '26.2',
                  legal_balls: 158,
                  maidens: 5,
                  runs_conceded: 84,
                  wickets: 4,
                  economy: 3.19,
                  wides: 1,
                  noballs: 2,
                },
              ],
            },
            {
              innings_number: 2,
              batting_team_id: 'aus',
              batting_team_name: 'Australia',
              raw_batting_team_name: 'Australia',
              bowling_team_id: 'ind',
              bowling_team_name: 'India',
              raw_bowling_team_name: 'India',
              is_super_over: false,
              is_declared: false,
              is_forfeited: false,
              total_runs: 375,
              total_wickets: 10,
              overs: '104.0',
              legal_balls: 624,
              batting: [],
              extras: { total: 10, wides: 0, noballs: 2, byes: 4, legbyes: 4, penalty: 0 },
              fall_of_wickets: [],
              bowling: [],
            },
            {
              innings_number: 3,
              batting_team_id: 'ind',
              batting_team_name: 'India',
              raw_batting_team_name: 'India',
              bowling_team_id: 'aus',
              bowling_team_name: 'Australia',
              raw_bowling_team_name: 'Australia',
              is_super_over: false,
              is_declared: true,
              is_forfeited: false,
              total_runs: 220,
              total_wickets: 4,
              overs: '52.0',
              legal_balls: 312,
              batting: [],
              extras: { total: 6, wides: 0, noballs: 0, byes: 2, legbyes: 4, penalty: 0 },
              fall_of_wickets: [],
              bowling: [],
            },
            {
              innings_number: 4,
              batting_team_id: 'aus',
              batting_team_name: 'Australia',
              raw_batting_team_name: 'Australia',
              bowling_team_id: 'ind',
              bowling_team_name: 'India',
              raw_bowling_team_name: 'India',
              is_super_over: false,
              is_declared: false,
              is_forfeited: false,
              total_runs: 195,
              total_wickets: 6,
              overs: '64.0',
              legal_balls: 384,
              target_runs: 258,
              batting: [],
              extras: { total: 5, wides: 1, noballs: 0, byes: 0, legbyes: 4, penalty: 0 },
              fall_of_wickets: [],
              bowling: [],
            },
          ],
          provenance_scope: 'universal',
        });
      }
      if (url.includes('/matches/test_001')) {
        return mockApiResponse({
          match_id: 'test_001',
          season: '2025/26',
          competition: 'ICC World Test Championship',
          competition_tier: 'international',
          canonical_format: 'Test',
          format_group: 'Test_FC',
          gender: 'male',
          balls_per_over: 6,
          match_date: '2026-01-04',
          end_date: '2026-01-08',
          date_count: 5,
          venue: {
            venue_id: 'v_scg',
            canonical_venue_name: 'Sydney Cricket Ground',
            unique_name: 'Sydney Cricket Ground',
            raw_venue_name: 'Sydney Cricket Ground',
            city: 'Sydney',
            aliases: [],
          },
          teams: [
            {
              team_id: 'ind',
              canonical_team_name: 'India',
              raw_team_name: 'India',
              team_order: 1,
              is_toss_winner: true,
              is_match_winner: false,
            },
            {
              team_id: 'aus',
              canonical_team_name: 'Australia',
              raw_team_name: 'Australia',
              team_order: 2,
              is_toss_winner: false,
              is_match_winner: false,
            },
          ],
          toss: {
            winner_team_id: 'ind',
            canonical_winner_name: 'India',
            raw_toss_winner: 'India',
            decision: 'bat',
          },
          outcome: {
            result: 'draw',
          },
          super_over: {
            has_super_over: false,
            innings_count: 4,
            super_over_innings_count: 0,
          },
        });
      }
      if (url.includes('/matches')) {
        return mockApiResponse(
          [
            {
              match_id: 'test_001',
              season: '2025/26',
              competition: 'ICC World Test Championship',
              competition_tier: 'international',
              canonical_format: 'Test',
              format_group: 'Test_FC',
              gender: 'male',
              balls_per_over: 6,
              match_date: '2026-01-04',
              end_date: '2026-01-08',
              venue_id: 'v_scg',
              canonical_venue_name: 'Sydney Cricket Ground',
              raw_venue_name: 'Sydney Cricket Ground',
              city: 'Sydney',
              teams: [
                {
                  team_id: 'ind',
                  canonical_team_name: 'India',
                  raw_team_name: 'India',
                  team_order: 1,
                },
                {
                  team_id: 'aus',
                  canonical_team_name: 'Australia',
                  raw_team_name: 'Australia',
                  team_order: 2,
                },
              ],
              outcome_result: 'draw',
              innings_count: 4,
              has_super_over: false,
            },
          ],
          { page: 1, page_size: 12, total: 1 },
        );
      }
      if (url.includes('/simulations/what-if')) {
        return mockApiResponse({
          is_estimate: true,
          disclaimer: 'Simulated statistical estimate.',
          canonical_format: 'Test',
          format_group: 'Test_FC',
          gender: 'male',
          innings_number: 1,
          baseline_prediction: {
            projected_score_mean: 420.0,
            batting_team_win_probability: 0.34,
            bowling_team_win_probability: 0.28,
            draw_probability: 0.38,
            diagnostics: {},
          },
          models_used: [{ model_id: 'test_fc_male_outcome_v1', model_version: '1.0.0', task_type: 'test_outcome_3class' }],
          assumptions: [],
          warnings: [],
          provenance: { dataset_version: 'universal-sha256:test', pipeline_version: '0.3.0-universal' },
        });
      }

      return mockApiResponse([]);
    });

    render(
      <MemoryRouter initialEntries={['/match-centre?tab=historical']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText(/ICC World Test Championship/i)).toBeInTheDocument();
    });

    // Click into Test match detail
    fireEvent.click(screen.getByRole('link', { name: /Scorecard/i }));

    await waitFor(() => {
      expect(screen.getByText(/Yashasvi Jaiswal/i)).toBeInTheDocument();
    });

    // Verify Test multi-innings tabs (4 innings) + Draw result + Declared notation
    expect(screen.getByText(/Match drawn/i)).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /Inn 1 · India \(412\/8\)/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /Inn 4 · Australia \(195\/6\)/i })).toBeInTheDocument();

    // Switch to Ball-by-Ball & FOW tab
    fireEvent.click(screen.getByRole('button', { name: /Ball-by-Ball & FOW/i }));
    expect(screen.getByText(/Ordered Wicket Delivery Events/i)).toBeInTheDocument();
    expect(screen.getByText(/Rohit Sharma/i)).toBeInTheDocument();

    // Switch to Match Analytics tab
    fireEvent.click(screen.getByRole('button', { name: /Match Analytics/i }));
    await waitFor(() => {
      expect(screen.getByText(/Innings Scoring & Run-Rate Progression/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Wicket-to-Wicket Scoring Intervals/i)).toBeInTheDocument();
  });

  it('respects The Hundred 5-ball overs and Women’s cricket support', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/health')) {
        return mockApiResponse({
          status: 'ok',
          api_version: 'v1',
          datasets_available: true,
          available_tables: [],
          missing_tables: [],
          manifest_available: true,
          universal_datasets_available: true,
          universal_available_tables: [],
          universal_missing_tables: [],
          universal_manifest_available: true,
          sqlite_driver_version: '3.45.0',
          sqlite_db_initialized: true,
        });
      }
      if (url.includes('/matches/hun_001/scorecard')) {
        return mockApiResponse({
          match_id: 'hun_001',
          season: '2025',
          match_date: '2025-08-18',
          canonical_format: 'Hundred',
          format_group: 'T20',
          gender: 'female',
          competition: "The Hundred Women's Competition",
          balls_per_over: 5,
          overs_limit: 20,
          innings: [
            {
              innings_number: 1,
              batting_team_id: 'ovl',
              batting_team_name: 'Oval Invincibles',
              raw_batting_team_name: 'Oval Invincibles',
              bowling_team_id: 'sou',
              bowling_team_name: 'Southern Brave',
              raw_bowling_team_name: 'Southern Brave',
              is_super_over: false,
              is_declared: false,
              is_forfeited: false,
              total_runs: 142,
              total_wickets: 5,
              overs: '20.0',
              legal_balls: 100,
              batting: [],
              extras: { total: 4, wides: 2, noballs: 0, byes: 0, legbyes: 2, penalty: 0 },
              fall_of_wickets: [],
              bowling: [],
            },
          ],
          provenance_scope: 'universal',
        });
      }
      if (url.includes('/matches/hun_001')) {
        return mockApiResponse({
          match_id: 'hun_001',
          season: '2025',
          competition: "The Hundred Women's Competition",
          competition_tier: 'major_franchise',
          canonical_format: 'Hundred',
          format_group: 'T20',
          gender: 'female',
          balls_per_over: 5,
          overs_limit: 20,
          match_date: '2025-08-18',
          end_date: '2025-08-18',
          date_count: 1,
          venue: {
            venue_id: 'v_lords',
            canonical_venue_name: "Lord's",
            unique_name: "Lord's, London",
            raw_venue_name: "Lord's",
            city: 'London',
            aliases: [],
          },
          teams: [
            {
              team_id: 'ovl',
              canonical_team_name: 'Oval Invincibles',
              raw_team_name: 'Oval Invincibles',
              team_order: 1,
              is_toss_winner: true,
              is_match_winner: true,
            },
            {
              team_id: 'sou',
              canonical_team_name: 'Southern Brave',
              raw_team_name: 'Southern Brave',
              team_order: 2,
              is_toss_winner: false,
              is_match_winner: false,
            },
          ],
          toss: {
            winner_team_id: 'ovl',
            canonical_winner_name: 'Oval Invincibles',
            raw_toss_winner: 'Oval Invincibles',
            decision: 'bat',
          },
          outcome: {
            winner_team_id: 'ovl',
            canonical_winner_name: 'Oval Invincibles',
            win_by_runs: 14,
            result: 'win',
          },
          super_over: {
            has_super_over: false,
            innings_count: 2,
            super_over_innings_count: 0,
          },
        });
      }
      return mockApiResponse([]);
    });

    render(
      <MemoryRouter initialEntries={['/match-centre/hun_001']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText(/The Hundred · 5-ball overs/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/^Women's$/i)).toBeInTheDocument();
    expect(screen.getByText(/5 balls\/over/i)).toBeInTheDocument();
  });
});
