import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import { FiltersProvider } from '../context/FiltersContext';

function okEnvelope<T>(data: T, meta: unknown = null) {
  return {
    ok: true,
    status: 200,
    json: async () => ({
      data,
      meta,
      provenance: {
        dataset_version: 'universal-sha256:test',
        pipeline_version: '0.4.1-universal',
      },
    }),
  } as Response;
}

function buildFreshness(overrides: Record<string, unknown> = {}) {
  return {
    provider: 'bigballs',
    is_mock: false,
    mock_label: null,
    mock_notice: null,
    cache_hit: false,
    is_stale: false,
    fetched_at_utc: '2026-12-09T17:10:00Z',
    warning: null,
    quota_used_today: 4,
    quota_limit_daily: 900,
    quota_remaining_today: 896,
    ...overrides,
  };
}

const LIVE_ITEMS = [
  {
    live_match_id: 'bigballs:ilt20_live_001',
    external_match_id: 'ilt20_live_001',
    match_signature: 'sig_1',
    canonical_historical_match_id: null,
    provider: 'bigballs',
    is_mock: false,
    mock_label: null,
    mock_notice: null,
    status: 'live',
    status_detail: null,
    canonical_format: 'T20',
    raw_format: 'T20',
    format_group: 'T20',
    gender: 'male',
    team_type: 'club',
    competition: 'International League T20',
    competition_tier: 'major_franchise',
    season: null,
    match_date: '2026-12-09',
    scheduled_start_utc: '2026-12-09T14:30:00Z',
    venue_id: null,
    venue_name: 'Sharjah Cricket Stadium, Sharjah',
    city: null,
    balls_per_over: 6,
    overs_limit: null,
    team1: {
      external_team_id: 't1',
      raw_team_name: 'Sharjah Warriorz',
      short_name: 'SW',
      canonical_team_id: null,
      canonical_team_name: 'Sharjah Warriorz',
      mapping_source: 'unmapped',
    },
    team2: {
      external_team_id: 't2',
      raw_team_name: 'Abu Dhabi Knight Riders',
      short_name: 'ADKR',
      canonical_team_id: null,
      canonical_team_name: 'Abu Dhabi Knight Riders',
      mapping_source: 'unmapped',
    },
    winner_team_name: null,
    result_text: null,
    innings_scores: [
      {
        innings_number: 2,
        batting_team_name: 'Abu Dhabi Knight Riders',
        runs: 67,
        wickets: 1,
        overs: '6',
        is_declared: false,
        target_runs: 184,
      },
    ],
    provider_updated_at_utc: '2026-12-09T17:05:00Z',
  },
  {
    live_match_id: 'bigballs:saw_indw_002',
    external_match_id: 'saw_indw_002',
    match_signature: 'sig_2',
    canonical_historical_match_id: null,
    provider: 'bigballs',
    is_mock: false,
    mock_label: null,
    mock_notice: null,
    status: 'live',
    status_detail: null,
    canonical_format: 'Unknown',
    raw_format: 'International',
    format_group: null,
    gender: 'female',
    team_type: 'international',
    competition: 'India Women tour of South Africa',
    competition_tier: 'international',
    season: null,
    match_date: '2026-12-09',
    scheduled_start_utc: '2026-12-09T08:00:00Z',
    venue_id: null,
    venue_name: "St George's Park, Gqeberha",
    city: null,
    balls_per_over: 6,
    overs_limit: null,
    team1: {
      external_team_id: 't_saw',
      raw_team_name: 'South Africa Women',
      short_name: 'SAW',
      canonical_team_id: null,
      canonical_team_name: 'South Africa Women',
      mapping_source: 'unmapped',
    },
    team2: {
      external_team_id: 't_indw',
      raw_team_name: 'India Women',
      short_name: 'INDW',
      canonical_team_id: null,
      canonical_team_name: 'India Women',
      mapping_source: 'unmapped',
    },
    winner_team_name: null,
    result_text: null,
    innings_scores: [
      {
        innings_number: 1,
        batting_team_name: 'South Africa Women',
        runs: 276,
        wickets: null,
        overs: null,
        is_declared: false,
        target_runs: null,
      },
    ],
    provider_updated_at_utc: null,
  },
];

const RECENT_ITEMS = [
  {
    ...LIVE_ITEMS[0],
    live_match_id: 'bigballs:wbbl_done_001',
    external_match_id: 'wbbl_done_001',
    status: 'completed',
    canonical_format: 'T20',
    gender: 'female',
    competition: "Women's Big Bash League",
    competition_tier: 'major_franchise',
    match_date: '2026-12-05',
    venue_name: null,
    team1: {
      ...LIVE_ITEMS[0].team1,
      raw_team_name: 'Perth Scorchers Women',
      short_name: 'PSW',
      canonical_team_name: 'Perth Scorchers Women',
    },
    team2: {
      ...LIVE_ITEMS[0].team2,
      raw_team_name: 'Sydney Sixers Women',
      short_name: 'SSW',
      canonical_team_name: 'Sydney Sixers Women',
    },
    innings_scores: [
      { innings_number: 1, batting_team_name: 'Perth Scorchers Women', runs: 124, wickets: null, overs: null, is_declared: false, target_runs: null },
      { innings_number: 2, batting_team_name: 'Sydney Sixers Women', runs: 123, wickets: null, overs: null, is_declared: false, target_runs: null },
    ],
  },
];

const UPCOMING_ITEMS = [
  {
    ...LIVE_ITEMS[0],
    live_match_id: 'bigballs:odi_sched_001',
    external_match_id: 'odi_sched_001',
    status: 'scheduled',
    canonical_format: 'ODI',
    raw_format: 'ODI',
    format_group: 'ODI_LA',
    gender: 'male',
    competition: 'ODI Cricket',
    competition_tier: 'international',
    match_date: '2026-12-12',
    scheduled_start_utc: '2026-12-12T08:00:00Z',
    venue_name: null,
    team1: {
      ...LIVE_ITEMS[0].team1,
      raw_team_name: 'India',
      short_name: 'IND',
      canonical_team_name: 'India',
    },
    team2: {
      ...LIVE_ITEMS[0].team2,
      raw_team_name: 'Sri Lanka',
      short_name: 'SL',
      canonical_team_name: 'Sri Lanka',
    },
    innings_scores: [],
  },
];

describe('Phase C.1 Live Match Centre Integration', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('supports LIVE, RECENT, UPCOMING tabs, dynamic filters, cache reuse, and live scorecard without fake commentary', async () => {
    let liveFetchCount = 0;

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();

      if (url.includes('/live/status')) {
        return okEnvelope({
          configured: true,
          provider_name: 'bigballs',
          is_mock: false,
          data_mode: 'LIVE',
          mock_notice: null,
          disclaimer: 'LIVE PROVIDER: Big Balls Sports Data Free tier',
          api_key_configured: true,
          cache_counts: { live: 2, upcoming: 1, recent: 1, total_matches: 4, scorecards: 1, entity_mappings: 0 },
          quota_guard: { daily_limit: 900, calls_used_today: 4, calls_remaining_today: 896, quota_exhausted: false, backoff_active: false },
        });
      }
      if (url.includes('/live/matches/bigballs%3Ailt20_live_001/scorecard') || url.includes('/live/matches/bigballs:ilt20_live_001/scorecard')) {
        return okEnvelope({
          live_match_id: 'bigballs:ilt20_live_001',
          provider: 'bigballs',
          external_match_id: 'ilt20_live_001',
          is_mock: false,
          mock_label: null,
          mock_notice: null,
          available: true,
          unavailable_reason: null,
          canonical_format: 'T20',
          balls_per_over: 6,
          over_notation_note: '6-ball overs',
          innings: [
            {
              innings_number: 1,
              batting_team_name: 'Sharjah Warriorz',
              bowling_team_name: 'Abu Dhabi Knight Riders',
              is_super_over: false,
              is_declared: false,
              total_runs: 183,
              total_wickets: 5,
              overs: '20.0',
              batting: [
                {
                  name: 'Johnson Charles',
                  runs: 64,
                  balls_faced: 38,
                  fours: 6,
                  sixes: 3,
                  strike_rate: 168.42,
                  dismissal_status: 'out',
                  dismissal_text: 'caught',
                },
              ],
              bowling: [
                {
                  name: 'Sunil Narine',
                  overs: '4.0',
                  maidens: 0,
                  runs_conceded: 24,
                  wickets: 2,
                  economy: 6.0,
                  wides: 1,
                  noballs: 0,
                },
              ],
            },
          ],
          recent_deliveries: [],
          freshness: buildFreshness(),
        });
      }
      if (url.includes('/live/matches/bigballs%3Ailt20_live_001') || url.includes('/live/matches/bigballs:ilt20_live_001')) {
        return okEnvelope({
          ...LIVE_ITEMS[0],
          crease_state: { current_run_rate: 11.17, required_run_rate: 8.36, runs_needed: 117, recent_balls: [] },
          freshness: buildFreshness(),
        });
      }
      if (url.includes('/live/matches') && url.includes('status=live')) {
        liveFetchCount += 1;
        return okEnvelope(LIVE_ITEMS, { page: 1, page_size: 100, total: LIVE_ITEMS.length, freshness: buildFreshness() });
      }
      if (url.includes('/live/matches') && url.includes('status=recent')) {
        return okEnvelope(RECENT_ITEMS, { page: 1, page_size: 100, total: RECENT_ITEMS.length, freshness: buildFreshness() });
      }
      if (url.includes('/live/matches') && url.includes('status=upcoming')) {
        return okEnvelope(UPCOMING_ITEMS, { page: 1, page_size: 100, total: UPCOMING_ITEMS.length, freshness: buildFreshness() });
      }
      return okEnvelope([]);
    });

    render(
      <MemoryRouter initialEntries={['/match-centre']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    // LIVE tab renders Men's franchise T20 and Women's international match
    await waitFor(() => {
      expect(screen.getByText(/Sharjah Warriorz/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/South Africa Women/i)).toBeInTheDocument();
    expect(screen.getByText(/67\/1 \(6 ov\)/i)).toBeInTheDocument();
    expect(screen.queryByText(/MOCK DATA ACTIVE/i)).not.toBeInTheDocument();
    expect(liveFetchCount).toBe(1);

    // Filter by Women's on LIVE tab
    fireEvent.click(screen.getByRole('button', { name: "Women's" }));
    expect(screen.getByText(/South Africa Women/i)).toBeInTheDocument();
    expect(screen.queryByText(/Sharjah Warriorz/i)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /^All$/i }));

    // Switch to RECENT tab -> loads WBBL completed match
    fireEvent.click(screen.getByRole('tab', { name: /RECENT/i }));
    await waitFor(() => {
      expect(screen.getByText(/Perth Scorchers Women/i)).toBeInTheDocument();
    });

    // Switch to UPCOMING tab -> loads scheduled ODI
    fireEvent.click(screen.getByRole('tab', { name: /UPCOMING/i }));
    await waitFor(() => {
      expect(screen.getByText(/Sri Lanka/i)).toBeInTheDocument();
    });

    // Switching back to LIVE reuses cached tab data without duplicate API request
    fireEvent.click(screen.getByRole('tab', { name: /LIVE/i }));
    await waitFor(() => {
      expect(screen.getByText(/Sharjah Warriorz/i)).toBeInTheDocument();
    });
    expect(liveFetchCount).toBe(1);

    // Open Live match details & verify scorecard + honest no-deliveries message
    fireEvent.click(screen.getByRole('link', { name: /Sharjah Warriorz/i }));
    await waitFor(() => {
      expect(screen.getByText(/Johnson Charles/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Sunil Narine/i)).toBeInTheDocument();
    expect(screen.getByText(/CRR 11.17/i)).toBeInTheDocument();
    expect(screen.getByText(/Ball-by-Ball Delivery Commentary Unavailable/i)).toBeInTheDocument();
    expect(screen.getByText(/Extras breakdown and fall of wickets were not supplied/i)).toBeInTheDocument();
  });

  it('shows unmistakable MOCK DATA badge and stale-cache warning, and never fakes data on provider 503 error', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();

      if (url.includes('/live/status')) {
        return okEnvelope({
          configured: true,
          provider_name: 'mock',
          is_mock: true,
          data_mode: 'MOCK DATA',
          mock_notice: 'SYNTHETIC MOCK FIXTURE',
          disclaimer: 'MOCK DATA',
          api_key_configured: false,
          cache_counts: { live: 1, upcoming: 0, recent: 0, total_matches: 1, scorecards: 0, entity_mappings: 0 },
          quota_guard: { daily_limit: 100, calls_used_today: 1, calls_remaining_today: 99, quota_exhausted: false, backoff_active: false },
        });
      }
      if (url.includes('/live/matches') && url.includes('status=live')) {
        return okEnvelope(
          [{ ...LIVE_ITEMS[0], provider: 'mock', is_mock: true, mock_label: 'MOCK DATA' }],
          {
            page: 1,
            page_size: 100,
            total: 1,
            freshness: buildFreshness({
              provider: 'mock',
              is_mock: true,
              mock_label: 'MOCK DATA',
              is_stale: true,
              warning: 'Upstream rate limit hit; serving stale cache.',
            }),
          },
        );
      }
      if (url.includes('/live/matches') && url.includes('status=recent')) {
        return {
          ok: false,
          status: 503,
          statusText: 'Service Unavailable',
          json: async () => ({
            error: {
              code: 'LIVE_PROVIDER_UNAVAILABLE',
              message: 'Big Balls API failed and no cached fixtures exist.',
            },
          }),
        } as Response;
      }
      return okEnvelope([]);
    });

    render(
      <MemoryRouter initialEntries={['/match-centre']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText(/Stale Cached Data:/i)).toBeInTheDocument();
    });
    expect(screen.getAllByText(/MOCK DATA/i).length).toBeGreaterThan(0);

    // Switching to RECENT when provider returns 503 shows real ErrorStateCard, never mock fallback
    fireEvent.click(screen.getByRole('tab', { name: /RECENT/i }));
    await waitFor(() => {
      expect(screen.getByText(/Live cricket feed unavailable/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Big Balls API failed and no cached fixtures exist/i)).toBeInTheDocument();
  });

  it('pauses live polling when document is hidden', async () => {
    vi.useFakeTimers();
    let liveFetchCount = 0;

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/live/matches') && url.includes('status=live')) {
        liveFetchCount += 1;
        return okEnvelope(LIVE_ITEMS, {
          page: 1,
          page_size: 100,
          total: LIVE_ITEMS.length,
          freshness: buildFreshness(),
        });
      }
      return okEnvelope({
        configured: true,
        provider_name: 'bigballs',
        is_mock: false,
        data_mode: 'LIVE',
        disclaimer: 'LIVE',
        api_key_configured: true,
        cache_counts: { live: 2, upcoming: 0, recent: 0, total_matches: 2, scorecards: 0, entity_mappings: 0 },
        quota_guard: { daily_limit: 900, calls_used_today: 1, calls_remaining_today: 899, quota_exhausted: false, backoff_active: false },
      });
    });

    Object.defineProperty(document, 'visibilityState', {
      configurable: true,
      get: () => 'hidden',
    });

    render(
      <MemoryRouter initialEntries={['/match-centre']}>
        <FiltersProvider>
          <AppRoutes />
        </FiltersProvider>
      </MemoryRouter>,
    );

    await act(async () => {
      await Promise.resolve();
      vi.advanceTimersByTime(600_000);
    });

    expect(liveFetchCount).toBe(1);
    expect(screen.getByText(/paused while tab hidden/i)).toBeInTheDocument();

    Object.defineProperty(document, 'visibilityState', {
      configurable: true,
      get: () => 'visible',
    });
  });
});
