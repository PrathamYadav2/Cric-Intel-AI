export type ScopeParam = 'ipl' | 'universal';
export type CanonicalFormat =
  | 'Test'
  | 'First-Class'
  | 'ODI'
  | 'List-A'
  | 'T20I'
  | 'T20'
  | 'Hundred';
export type FormatGroup = 'T20' | 'ODI_LA' | 'Test_FC';
export type GenderParam = 'male' | 'female';
export type CompetitionTier = 'international' | 'major_franchise' | 'domestic';

export interface ProvenanceInfo {
  dataset_version: string;
  pipeline_version: string;
  generated_at_utc?: string | null;
}

export interface PaginationMeta {
  page: number;
  page_size: number;
  total: number;
}

export interface ApiResponse<T, M = Record<string, unknown> | PaginationMeta | null> {
  data: T;
  meta: M;
  provenance: ProvenanceInfo;
}

export interface ApiErrorDetail {
  code: string;
  message: string;
  details?: unknown;
}

export interface HealthPayload {
  status: string;
  api_version: string;
  datasets_available: boolean;
  available_tables: string[];
  missing_tables: string[];
  manifest_available: boolean;
  universal_datasets_available: boolean;
  universal_available_tables: string[];
  universal_missing_tables: string[];
  universal_manifest_available: boolean;
  sqlite_driver_version: string;
  sqlite_db_initialized: boolean;
}

export interface FormatCoverageItem {
  canonical_format: CanonicalFormat;
  format_group: FormatGroup;
  matches_count: number;
  genders: string[];
  competition_tiers: string[];
  competitions_count: number;
  first_match_date: string;
  last_match_date: string;
}

export interface GenderCoverageItem {
  gender: GenderParam;
  matches_count: number;
  formats: string[];
  competitions_count: number;
  first_match_date: string;
  last_match_date: string;
}

export interface CompetitionCoverageItem {
  competition: string;
  competition_tier: string;
  team_type: string;
  is_international: boolean;
  is_major_franchise: boolean;
  is_domestic: boolean;
  matches_count: number;
  seasons_count: number;
  genders: string[];
  formats: string[];
  first_match_date: string;
  last_match_date: string;
}

export interface SeasonCoverageItem {
  season: string;
  matches_count: number;
  formats: string[];
  genders: string[];
  competitions_count: number;
  first_match_date: string;
  last_match_date: string;
}

export interface MatchTeamSummary {
  team_id: string;
  canonical_team_name: string;
  raw_team_name: string;
  team_order: number;
}

export interface MatchSummary {
  match_id: string;
  season: string;
  competition?: string | null;
  competition_tier?: string | null;
  canonical_format?: string | null;
  format_group?: string | null;
  gender?: string | null;
  balls_per_over: number;
  overs_limit?: number | null;
  match_date: string;
  end_date: string;
  venue_id: string;
  canonical_venue_name: string;
  raw_venue_name: string;
  city?: string | null;
  teams: MatchTeamSummary[];
  winner_team_id?: string | null;
  raw_winner?: string | null;
  outcome_result?: string | null;
  outcome_method?: string | null;
  eliminator_team_id?: string | null;
  innings_count: number;
  has_super_over: boolean;
}

export interface MatchDetail {
  match_id: string;
  season: string;
  competition: string;
  competition_tier?: string | null;
  team_type?: string | null;
  canonical_format?: string | null;
  format_group?: string | null;
  gender?: string | null;
  balls_per_over: number;
  overs_limit?: number | null;
  match_number?: number | null;
  stage?: string | null;
  match_date: string;
  end_date: string;
  date_count: number;
  venue: {
    venue_id: string;
    canonical_venue_name: string;
    unique_name: string;
    raw_venue_name: string;
    city?: string | null;
    aliases: string[];
  };
  teams: Array<{
    team_id: string;
    canonical_team_name: string;
    raw_team_name: string;
    team_order: number;
    is_toss_winner: boolean;
    is_match_winner: boolean;
  }>;
  toss: {
    winner_team_id: string;
    canonical_winner_name: string;
    raw_toss_winner: string;
    decision: string;
  };
  outcome: {
    winner_team_id?: string | null;
    canonical_winner_name?: string | null;
    raw_winner?: string | null;
    win_by_runs?: number | null;
    win_by_wickets?: number | null;
    win_by_innings?: number | null;
    result?: string | null;
    method?: string | null;
  };
  player_of_match?: {
    player_id: string;
    canonical_name?: string | null;
    raw_name: string;
  } | null;
  super_over: {
    has_super_over: boolean;
    innings_count: number;
    super_over_innings_count: number;
    eliminator_team_id?: string | null;
    canonical_eliminator_name?: string | null;
    raw_eliminator?: string | null;
  };
}

export interface BattingScorecardRow {
  batting_position: number;
  player_id: string;
  name: string;
  runs: number;
  balls_faced: number;
  fours: number;
  sixes: number;
  strike_rate?: number | null;
  dismissal_status: string;
  dismissal_text: string;
}

export interface BowlingScorecardRow {
  player_id: string;
  name: string;
  overs: string;
  legal_balls: number;
  maidens: number;
  runs_conceded: number;
  wickets: number;
  economy?: number | null;
  wides: number;
  noballs: number;
}

export interface ExtrasSummary {
  total: number;
  wides: number;
  noballs: number;
  byes: number;
  legbyes: number;
  penalty: number;
}

export interface FallOfWicketEntry {
  wicket_number: number;
  score_at_fall: number;
  over_ball: string;
  delivery_seq: number;
  player_out_id: string;
  player_out_name: string;
  wicket_kind: string;
}

export interface InningsScorecard {
  innings_number: number;
  batting_team_id: string;
  batting_team_name: string;
  raw_batting_team_name: string;
  bowling_team_id: string;
  bowling_team_name: string;
  raw_bowling_team_name: string;
  is_super_over: boolean;
  is_declared: boolean;
  is_forfeited: boolean;
  penalty_runs_pre?: number;
  penalty_runs_post?: number;
  delivery_runs?: number;
  total_runs: number;
  total_wickets: number;
  retired_hurt_count?: number;
  overs: string;
  legal_balls: number;
  target_runs?: number | null;
  target_overs?: number | null;
  batting: BattingScorecardRow[];
  extras?: ExtrasSummary;
  fall_of_wickets?: FallOfWicketEntry[];
  bowling: BowlingScorecardRow[];
}

export interface MatchScorecard {
  match_id: string;
  season: string;
  match_date: string;
  canonical_format?: string | null;
  format_group?: string | null;
  gender?: string | null;
  competition?: string | null;
  balls_per_over: number;
  overs_limit?: number | null;
  outcome_result?: string | null;
  outcome_method?: string | null;
  innings: InningsScorecard[];
  provenance_scope: string;
}

export interface PlayerSummary {
  player_id: string;
  name: string;
  unique_name: string;
  is_ipl_player: boolean;
  has_male_matches?: boolean | null;
  has_female_matches?: boolean | null;
  has_international_matches?: boolean | null;
  aliases: string[];
}

export interface TeamRecordItem {
  team_id: string;
  canonical_team_name: string;
  gender?: string | null;
  team_type?: string | null;
  is_active: boolean;
  season?: string | null;
  matches_played: number;
  wins: number;
  losses: number;
  ties: number;
  draws: number;
  super_over_wins: number;
  no_results: number;
  dl_wins: number;
  toss_wins: number;
  decided_normal_matches: number;
  decided_including_super_over: number;
  normal_win_pct?: number | null;
  effective_win_pct?: number | null;
  draw_pct?: number | null;
  toss_win_pct?: number | null;
  is_low_sample: boolean;
  sample_warning?: string | null;
}

export interface VenueStatsItem {
  venue_id: string;
  canonical_venue_name: string;
  unique_name: string;
  total_matches: number;
  completed_normal_matches: number;
  decided_normal_matches: number;
  tied_matches: number;
  drawn_matches: number;
  bat_first_wins: number;
  chase_wins: number;
  avg_1st_innings_score?: number | null;
  avg_2nd_innings_score?: number | null;
  bat_first_win_pct?: number | null;
  chase_win_pct?: number | null;
  is_low_sample: boolean;
  sample_warning?: string | null;
}

export interface VenuePhaseItem {
  venue_id: string;
  canonical_venue_name: string;
  phase: string;
  matches_count: number;
  legal_balls: number;
  runs: number;
  wickets: number;
  run_rate?: number | null;
  balls_per_wicket?: number | null;
  is_low_sample: boolean;
  sample_warning?: string | null;
}

export interface ModelRunItem {
  model_id: string;
  model_name: string;
  model_version: string;
  task_type: string;
  format_group: string;
  gender: string;
  supported_formats?: string[];
  supported_competitions?: string;
  training_date_utc?: string;
  dataset_provenance?: ProvenanceInfo;
  feature_list?: string[];
  status: string;
  is_active?: boolean;
  limitations?: string;
  train_period?: string;
  val_period?: string;
  test_period?: string;
  evaluation_metrics?: Record<string, unknown>;
  baseline_metrics?: Record<string, unknown>;
}

export interface WhatIfScenarioOverrides {
  wickets_lost_delta?: number;
  additional_runs?: number;
  overs_delta?: number;
  balls_delta?: number | null;
  target_runs_override?: number | null;
  scoring_approach?: 'aggressive' | 'balanced' | 'defensive' | null;
}

export interface WhatIfSimulationRequest {
  canonical_format: CanonicalFormat;
  gender: GenderParam;
  innings_number: number;
  current_score: number;
  overs_completed: number;
  wickets_lost: number;
  target_runs?: number | null;
  scheduled_overs?: number | null;
  balls_completed_override?: number | null;
  wickets_last_5_overs?: number | null;
  is_team1_batting?: boolean;
  prior_team1_runs?: number;
  prior_team2_runs?: number;
  prior_match_overs?: number;
  recent_3ov_runs?: number | null;
  recent_5ov_runs?: number | null;
  batting_team_id?: string | null;
  bowling_team_id?: string | null;
  venue_id?: string | null;
  competition?: string | null;
  competition_tier?: CompetitionTier | null;
  toss_decision?: 'bat' | 'field';
  reference_date?: string | null;
  exclude_match_id?: string | null;
  scenario?: WhatIfScenarioOverrides | null;
}

export interface SingleStatePrediction {
  projected_score_mean?: number | null;
  projected_score_p25?: number | null;
  projected_score_p75?: number | null;
  batting_team_win_probability?: number | null;
  bowling_team_win_probability?: number | null;
  team1_win_probability?: number | null;
  team2_win_probability?: number | null;
  draw_probability?: number | null;
  diagnostics: Record<string, unknown>;
}

export interface WhatIfSimulationResponse {
  is_estimate: boolean;
  disclaimer: string;
  canonical_format: string;
  format_group: string;
  gender: string;
  innings_number: number;
  competition_tier?: string;
  balls_per_over?: number;
  baseline_prediction: SingleStatePrediction;
  scenario_comparison?: {
    scenario_description: string;
    scenario_prediction: SingleStatePrediction;
    projected_score_delta?: number | null;
    batting_team_win_prob_delta?: number | null;
    draw_prob_delta?: number | null;
  } | null;
  models_used: Array<{
    model_id: string;
    model_version: string;
    task_type: string;
  }>;
  feature_fallbacks?: string[];
  assumptions: string[];
  warnings: string[];
  provenance: ProvenanceInfo;
}

export interface DecisionExplanation {
  topic: string;
  question_or_decision: string;
  summary: string;
  bullet_points: string[];
  statistical_evidence: Record<string, unknown>;
  limitations: string[];
  is_low_sample: boolean;
  confidence?: {
    score?: number;
    strength?: string;
    status?: string;
  } | null;
  unsupported_gaps?: Array<{
    metric_key: string;
    title: string;
    status: string;
    reason: string;
  }>;
  provenance: ProvenanceInfo;
}

export interface PracticeProgressSummary {
  has_history: boolean;
  total_sessions: number;
  total_minutes: number;
  total_entries: number;
  active_goals: number;
  completed_goals: number;
  sessions_by_format?: Record<string, number>;
  recent_sessions: Array<{
    id: number;
    session_date: string;
    session_type: string;
    duration_minutes: number;
    match_format?: string | null;
  }>;
}

export interface TacticalPlanOut {
  id: number;
  title: string;
  description?: string | null;
  plan_type: string;
  match_format: string;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface GlobalCricketFilters {
  scope: ScopeParam;
  canonicalFormat?: CanonicalFormat;
  gender?: GenderParam;
  competition?: string;
  season?: string;
  includeDomestic: boolean;
}

export type LiveMatchStatus =
  | 'live'
  | 'innings_break'
  | 'completed'
  | 'scheduled'
  | 'abandoned'
  | 'no_result';

export type MatchCentreTab = 'live' | 'recent' | 'upcoming' | 'historical';

export interface LiveTeamInfo {
  external_team_id?: string | null;
  raw_team_name: string;
  short_name?: string | null;
  canonical_team_id?: string | null;
  canonical_team_name: string;
  mapping_source: 'entity_map' | 'ipl_map' | 'known_catalog' | 'unmapped';
}

export interface LiveInningsScoreSummary {
  innings_number: number;
  batting_team_name: string;
  runs: number;
  wickets?: number | null;
  overs?: string | null;
  is_declared: boolean;
  target_runs?: number | null;
}

export interface LiveCreaseState {
  striker_name?: string | null;
  striker_runs?: number | null;
  striker_balls?: number | null;
  non_striker_name?: string | null;
  non_striker_runs?: number | null;
  non_striker_balls?: number | null;
  bowler_name?: string | null;
  bowler_overs?: string | null;
  bowler_runs_conceded?: number | null;
  bowler_wickets?: number | null;
  current_run_rate?: number | null;
  required_run_rate?: number | null;
  runs_needed?: number | null;
  balls_remaining?: number | null;
  recent_balls: string[];
}

export interface LiveFreshnessInfo {
  provider: string;
  is_mock: boolean;
  mock_label?: string | null;
  mock_notice?: string | null;
  cache_hit: boolean;
  is_stale: boolean;
  fetched_at_utc?: string | null;
  warning?: string | null;
  quota_used_today: number;
  quota_limit_daily: number;
  quota_remaining_today: number;
}

export interface LiveMatchSummary {
  live_match_id: string;
  external_match_id: string;
  match_signature: string;
  canonical_historical_match_id?: string | null;
  provider: string;
  is_mock: boolean;
  mock_label?: string | null;
  mock_notice?: string | null;
  status: LiveMatchStatus;
  status_detail?: string | null;
  canonical_format: string;
  raw_format: string;
  format_group?: string | null;
  gender: string;
  team_type?: string | null;
  competition: string;
  competition_tier?: string | null;
  season?: string | null;
  match_date: string;
  scheduled_start_utc?: string | null;
  venue_id?: string | null;
  venue_name?: string | null;
  city?: string | null;
  balls_per_over: number;
  overs_limit?: number | null;
  team1: LiveTeamInfo;
  team2: LiveTeamInfo;
  winner_team_name?: string | null;
  result_text?: string | null;
  innings_scores: LiveInningsScoreSummary[];
  provider_updated_at_utc?: string | null;
}

export interface LiveMatchDetail extends LiveMatchSummary {
  toss_winner_name?: string | null;
  toss_decision?: string | null;
  crease_state?: LiveCreaseState | null;
  freshness: LiveFreshnessInfo;
}

export interface LiveScorecardBattingRow {
  external_player_id?: string | null;
  name: string;
  runs: number;
  balls_faced: number;
  fours: number;
  sixes: number;
  strike_rate?: number | null;
  dismissal_status: string;
  dismissal_text: string;
}

export interface LiveScorecardBowlingRow {
  external_player_id?: string | null;
  name: string;
  overs: string;
  maidens: number;
  runs_conceded: number;
  wickets: number;
  economy?: number | null;
  wides: number;
  noballs: number;
}

export interface LiveScorecardFowEntry {
  wicket_number: number;
  score_at_fall: number;
  over_ball: string;
  player_out_name: string;
  wicket_kind?: string | null;
}

export interface LiveScorecardInnings {
  innings_number: number;
  batting_team_name: string;
  bowling_team_name: string;
  is_super_over: boolean;
  is_declared: boolean;
  total_runs: number;
  total_wickets: number;
  overs: string;
  target_runs?: number | null;
  batting: LiveScorecardBattingRow[];
  bowling: LiveScorecardBowlingRow[];
  extras?: ExtrasSummary | null;
  fall_of_wickets?: LiveScorecardFowEntry[];
}

export interface LiveScorecardData {
  live_match_id: string;
  provider: string;
  external_match_id: string;
  is_mock: boolean;
  mock_label?: string | null;
  mock_notice?: string | null;
  available: boolean;
  unavailable_reason?: string | null;
  canonical_format: string;
  balls_per_over: number;
  over_notation_note: string;
  innings: LiveScorecardInnings[];
  recent_deliveries: Array<Record<string, unknown>>;
  provider_updated_at_utc?: string | null;
  freshness: LiveFreshnessInfo;
}

export interface LiveStatusData {
  configured: boolean;
  provider_name: string;
  is_mock: boolean;
  data_mode: 'MOCK DATA' | 'LIVE' | 'UNCONFIGURED';
  mock_notice?: string | null;
  disclaimer: string;
  api_key_configured: boolean;
  cache_counts: {
    live: number;
    upcoming: number;
    recent: number;
    total_matches: number;
    scorecards: number;
    entity_mappings: number;
  };
  quota_guard: {
    daily_limit: number;
    calls_used_today: number;
    calls_remaining_today: number;
    quota_exhausted: boolean;
    backoff_active: boolean;
    backoff_until_utc?: string | null;
  };
  last_fetch_utc?: string | null;
  last_success_utc?: string | null;
  last_error?: string | null;
}

export interface LiveListMeta {
  page: number;
  page_size: number;
  total: number;
  freshness: LiveFreshnessInfo;
}

// ---------------------------------------------------------------------------
// Cricket DNA Engine (Phases D.1, D.2, D.3)
// ---------------------------------------------------------------------------

export type DnaMetricKind = 'measured' | 'derived';
export type DnaDataStatus = 'available' | 'low_sample' | 'insufficient_data' | 'not_applicable';

export interface BattingMetrics {
  innings_batted: number;
  runs: number;
  balls_faced: number;
  fours: number;
  sixes: number;
  dot_balls: number;
  boundary_runs: number;
  dismissals: number;
  not_outs: number;
  highest_score?: number | null;
  fifties?: number | null;
  hundreds?: number | null;
  average?: number | null;
  strike_rate?: number | null;
  boundary_ball_pct?: number | null;
  boundary_runs_pct?: number | null;
  dot_pct?: number | null;
  is_low_sample: boolean;
  sample_warning?: string | null;
}

export interface BattingPhaseMetrics extends BattingMetrics {
  phase: string;
}

export interface BowlingMetrics {
  innings_bowled: number;
  deliveries_bowled: number;
  legal_balls: number;
  overs: string;
  runs_conceded: number;
  wickets: number;
  maidens?: number | null;
  five_wicket_hauls?: number | null;
  dot_balls: number;
  wides: number;
  noballs: number;
  economy?: number | null;
  bowling_average?: number | null;
  bowling_strike_rate?: number | null;
  dot_pct?: number | null;
  is_low_sample: boolean;
  sample_warning?: string | null;
}

export interface BowlingPhaseMetrics extends BowlingMetrics {
  phase: string;
}

export interface FormatCareerSummary {
  canonical_format: CanonicalFormat | string;
  batting?: BattingMetrics | null;
  bowling?: BowlingMetrics | null;
}

export interface PlayerDNAProfile {
  player_id: string;
  name: string;
  unique_name: string;
  is_ipl_player: boolean;
  has_male_matches?: boolean | null;
  has_female_matches?: boolean | null;
  has_international_matches?: boolean | null;
  aliases: string[];
  scope: string;
  career_batting?: BattingMetrics | null;
  career_bowling?: BowlingMetrics | null;
  phase_batting: BattingPhaseMetrics[];
  phase_bowling: BowlingPhaseMetrics[];
  format_breakdown?: FormatCareerSummary[] | null;
}

export interface DNAMetricValue {
  value?: number | string | null;
  unit: string;
  denominator?: number | null;
  denominator_label: string;
  metric_kind: DnaMetricKind;
  data_status: DnaDataStatus;
  definition: string;
}

export interface UnsupportedMetricNotice {
  metric_key: string;
  label: string;
  status: 'unsupported';
  reason: string;
}

export interface ScoringOutcomeBucket {
  outcome: string;
  count: number;
  runs_contributed: number;
  pct_of_balls_faced?: number | null;
  pct_of_runs?: number | null;
}

export interface BattingScoringProfile {
  total_runs: DNAMetricValue;
  balls_faced: DNAMetricValue;
  innings_batted: DNAMetricValue;
  dismissals: DNAMetricValue;
  not_outs: DNAMetricValue;
  highest_score: DNAMetricValue;
  batting_average: DNAMetricValue;
  strike_rate: DNAMetricValue;
  boundary_pct: DNAMetricValue;
  dot_ball_pct: DNAMetricValue;
  boundary_runs: DNAMetricValue;
  boundary_runs_pct: DNAMetricValue;
  running_runs: DNAMetricValue;
  running_runs_pct: DNAMetricValue;
  strike_rotation_pct: DNAMetricValue;
  run_distribution: ScoringOutcomeBucket[];
}

export interface BattingPhaseDNAItem {
  phase: string;
  innings_batted: number;
  runs: number;
  balls_faced: number;
  dismissals: number;
  fours: number;
  sixes: number;
  dot_balls: number;
  average?: number | null;
  strike_rate?: number | null;
  boundary_pct?: number | null;
  dot_pct?: number | null;
  run_share_pct?: number | null;
  is_low_sample: boolean;
  sample_warning?: string | null;
  data_status: DnaDataStatus;
}

export interface InningsProgressionBucket {
  bucket_key: string;
  label: string;
  innings_reached: number;
  balls_faced: number;
  runs: number;
  dismissals: number;
  strike_rate?: number | null;
  boundary_pct?: number | null;
  dot_pct?: number | null;
  data_status: DnaDataStatus;
}

export interface MultiInningsSplitItem {
  innings_number: number;
  label: string;
  innings_count: number;
  runs: number;
  balls_or_legal_balls: number;
  wickets_or_dismissals: number;
  average?: number | null;
  strike_rate_or_economy?: number | null;
  overs?: string | null;
}

export interface BattingProgressionProfile {
  phase_framework: 'white_ball_overs' | 'red_ball_overs';
  phases: BattingPhaseDNAItem[];
  innings_entry_progression: InningsProgressionBucket[];
  innings_number_splits?: MultiInningsSplitItem[] | null;
}

export interface ConsecutiveScoringTrends {
  innings_analyzed: number;
  max_consecutive_30_plus: number;
  max_consecutive_50_plus: number;
  current_30_plus_streak: number;
  last_5_innings_runs?: number | null;
  last_5_innings_avg?: number | null;
  last_5_innings_sr?: number | null;
  last_10_innings_runs?: number | null;
  last_10_innings_avg?: number | null;
  last_10_innings_sr?: number | null;
  recent_form_status: 'above_baseline' | 'near_baseline' | 'below_baseline' | 'insufficient_data';
  data_status: DnaDataStatus;
}

export interface BattingConsistencyProfile {
  innings_denominator: number;
  active_batted_innings: number;
  zero_ball_non_striker_innings: number;
  median_runs_per_innings: DNAMetricValue;
  std_dev_runs_per_innings: DNAMetricValue;
  iqr_runs_per_innings: DNAMetricValue;
  thirty_plus_count: number;
  thirty_plus_frequency_pct: DNAMetricValue;
  fifty_plus_count: number;
  fifties_50_to_99_count: number;
  fifty_plus_frequency_pct: DNAMetricValue;
  hundred_plus_count: number;
  hundred_plus_frequency_pct: DNAMetricValue;
  duck_count: number;
  duck_frequency_pct: DNAMetricValue;
  not_out_count: number;
  not_out_frequency_pct: DNAMetricValue;
  consecutive_scoring_trends: ConsecutiveScoringTrends;
}

export interface BattingDNAProfile {
  player_id: string;
  name: string;
  unique_name: string;
  scope: string;
  canonical_format?: string | null;
  format_group?: string | null;
  formats_included: string[];
  gender?: string | null;
  balls_per_over?: number | null;
  scheduled_overs_limit?: number | null;
  is_multi_innings_format: boolean;
  data_status: DnaDataStatus;
  status_reason?: string | null;
  sample_warning?: string | null;
  scoring_profile: BattingScoringProfile;
  scoring_progression: BattingProgressionProfile;
  consistency_profile: BattingConsistencyProfile;
  unsupported_metrics: UnsupportedMetricNotice[];
}

export interface BowlingExtrasBreakdown {
  wides: number;
  wide_runs: number;
  noballs: number;
  noball_runs: number;
  byes_in_overs: number;
  legbyes_in_overs: number;
  penalty_in_overs: number;
  fours_conceded: number;
  sixes_conceded: number;
}

export interface BowlingCoreProfile {
  overs: DNAMetricValue;
  legal_balls: DNAMetricValue;
  deliveries_bowled: DNAMetricValue;
  runs_conceded: DNAMetricValue;
  wickets: DNAMetricValue;
  bowling_average: DNAMetricValue;
  economy_rate: DNAMetricValue;
  bowling_strike_rate: DNAMetricValue;
  dot_ball_pct: DNAMetricValue;
  boundary_conceded_pct: DNAMetricValue;
  boundary_runs_conceded_pct: DNAMetricValue;
  wicket_frequency_pct: DNAMetricValue;
  wickets_per_innings: DNAMetricValue;
  extras_breakdown: BowlingExtrasBreakdown;
}

export interface BowlingPhaseDNAItem {
  phase: string;
  innings_bowled: number;
  legal_balls: number;
  overs: string;
  runs_conceded: number;
  wickets: number;
  dot_balls: number;
  fours_conceded: number;
  sixes_conceded: number;
  economy?: number | null;
  bowling_average?: number | null;
  bowling_strike_rate?: number | null;
  dot_pct?: number | null;
  boundary_conceded_pct?: number | null;
  wicket_share_pct?: number | null;
  ball_share_pct?: number | null;
  is_low_sample: boolean;
  sample_warning?: string | null;
  data_status: DnaDataStatus;
}

export interface BowlingConsistencyProfile {
  innings_bowled: number;
  full_over_spells: number;
  excluded_partial_spells: number;
  economy_std_dev: DNAMetricValue;
  median_economy: DNAMetricValue;
  wicket_taking_innings_count: number;
  wicket_taking_innings_pct: DNAMetricValue;
  wicketless_innings_count: number;
  maiden_overs_count: number;
  maiden_overs_pct: DNAMetricValue;
  best_bowling_figures: DNAMetricValue;
  best_bowling_wickets?: number | null;
  best_bowling_runs?: number | null;
  two_plus_wickets_count: number;
  three_plus_wickets_count: number;
  three_wicket_innings_pct: DNAMetricValue;
  four_plus_wickets_count: number;
  four_wicket_innings_pct: DNAMetricValue;
  five_plus_wickets_count: number;
  five_wicket_innings_pct: DNAMetricValue;
  last_5_innings_wickets?: number | null;
  last_5_innings_economy?: number | null;
  last_10_innings_wickets?: number | null;
  last_10_innings_economy?: number | null;
}

export interface BowlingDNAProfile {
  player_id: string;
  name: string;
  unique_name: string;
  scope: string;
  canonical_format?: string | null;
  format_group?: string | null;
  formats_included: string[];
  gender?: string | null;
  balls_per_over?: number | null;
  scheduled_overs_limit?: number | null;
  is_multi_innings_format: boolean;
  phase_framework: 'white_ball_overs' | 'red_ball_overs';
  data_status: DnaDataStatus;
  status_reason?: string | null;
  sample_warning?: string | null;
  bowling_profile: BowlingCoreProfile;
  phase_analysis: BowlingPhaseDNAItem[];
  consistency_profile: BowlingConsistencyProfile;
  innings_number_splits?: MultiInningsSplitItem[] | null;
  unsupported_metrics: UnsupportedMetricNotice[];
}

export interface PressureSituationSplit {
  situation_key: string;
  label: string;
  role: 'batting' | 'bowling';
  rule_definition: string;
  metric_kind: 'measured';
  is_retrospective_outcome: boolean;
  outcome_note?: string | null;
  matches_count: number;
  innings_count: number;
  balls_or_legal_balls: number;
  runs: number;
  wickets_or_dismissals: number;
  average?: number | null;
  strike_rate_or_economy?: number | null;
  overs?: string | null;
  boundary_pct?: number | null;
  dot_pct?: number | null;
  is_low_sample: boolean;
  sample_warning?: string | null;
  data_status: DnaDataStatus;
}

export interface PressureClassificationTag {
  tag_key: string;
  label: string;
  role: 'batting' | 'bowling';
  is_heuristic: boolean;
  metric_kind: 'derived';
  label_granted: boolean;
  confidence: 'high' | 'moderate' | 'insufficient_data';
  rule_summary: string;
  supporting_metrics: Record<string, unknown>;
}

export interface PressureDNAProfile {
  player_id: string;
  name: string;
  unique_name: string;
  scope: string;
  canonical_format?: string | null;
  format_group?: string | null;
  formats_included: string[];
  gender?: string | null;
  balls_per_over?: number | null;
  data_status: DnaDataStatus;
  batting_situations: PressureSituationSplit[];
  bowling_situations: PressureSituationSplit[];
  pressure_classifications: PressureClassificationTag[];
}

export interface OppositionBattingItem {
  opponent_team_id: string;
  opponent_team_name: string;
  opponent_team_type?: string | null;
  canonical_format: string;
  gender?: string | null;
  matches_count: number;
  innings_batted: number;
  runs: number;
  balls_faced: number;
  dismissals: number;
  not_outs: number;
  highest_score: number;
  fifties: number;
  hundreds: number;
  average?: number | null;
  strike_rate?: number | null;
  boundary_pct?: number | null;
  dot_pct?: number | null;
  consistency_median_runs?: number | null;
  consistency_std_dev_runs?: number | null;
  is_low_sample: boolean;
  sample_warning?: string | null;
  data_status: DnaDataStatus;
}

export interface OppositionBowlingItem {
  opponent_team_id: string;
  opponent_team_name: string;
  opponent_team_type?: string | null;
  canonical_format: string;
  gender?: string | null;
  matches_count: number;
  innings_bowled: number;
  legal_balls: number;
  overs: string;
  runs_conceded: number;
  wickets: number;
  maidens: number;
  five_wicket_hauls: number;
  economy?: number | null;
  bowling_average?: number | null;
  bowling_strike_rate?: number | null;
  dot_pct?: number | null;
  boundary_conceded_pct?: number | null;
  is_low_sample: boolean;
  sample_warning?: string | null;
  data_status: DnaDataStatus;
}

export interface OppositionDNAProfile {
  player_id: string;
  name: string;
  unique_name: string;
  scope: string;
  canonical_format?: string | null;
  gender?: string | null;
  formats_included: string[];
  data_status: DnaDataStatus;
  batting_by_opponent: OppositionBattingItem[];
  bowling_by_opponent: OppositionBowlingItem[];
}

export interface VenueBattingItem {
  venue_id: string;
  canonical_venue_name: string;
  unique_venue_name: string;
  is_ipl_venue?: boolean | null;
  canonical_format: string;
  gender?: string | null;
  matches_count: number;
  innings_batted: number;
  runs: number;
  balls_faced: number;
  dismissals: number;
  not_outs: number;
  highest_score: number;
  average?: number | null;
  strike_rate?: number | null;
  boundary_pct?: number | null;
  dot_pct?: number | null;
  consistency_median_runs?: number | null;
  consistency_std_dev_runs?: number | null;
  is_low_sample: boolean;
  sample_warning?: string | null;
  data_status: DnaDataStatus;
}

export interface VenueBowlingItem {
  venue_id: string;
  canonical_venue_name: string;
  unique_venue_name: string;
  is_ipl_venue?: boolean | null;
  canonical_format: string;
  gender?: string | null;
  matches_count: number;
  innings_bowled: number;
  legal_balls: number;
  overs: string;
  runs_conceded: number;
  wickets: number;
  maidens: number;
  economy?: number | null;
  bowling_average?: number | null;
  bowling_strike_rate?: number | null;
  dot_pct?: number | null;
  boundary_conceded_pct?: number | null;
  is_low_sample: boolean;
  sample_warning?: string | null;
  data_status: DnaDataStatus;
}

export interface VenueDNAProfile {
  player_id: string;
  name: string;
  unique_name: string;
  scope: string;
  canonical_format?: string | null;
  gender?: string | null;
  formats_included: string[];
  data_status: DnaDataStatus;
  batting_by_venue: VenueBattingItem[];
  bowling_by_venue: VenueBowlingItem[];
}

export interface EvolutionPointItem {
  period: string;
  period_type: 'year' | 'season';
  canonical_format: string;
  matches_count: number;
  innings_batted: number;
  runs: number;
  balls_faced: number;
  batting_average?: number | null;
  strike_rate?: number | null;
  boundary_pct?: number | null;
  dot_pct?: number | null;
  consistency_median_runs?: number | null;
  consistency_std_dev_runs?: number | null;
  fifties: number;
  hundreds: number;
  innings_bowled: number;
  legal_balls: number;
  overs?: string | null;
  runs_conceded: number;
  wickets: number;
  bowling_economy?: number | null;
  bowling_average?: number | null;
  bowling_strike_rate?: number | null;
  bowling_dot_pct?: number | null;
  is_low_sample: boolean;
  data_status: DnaDataStatus;
}

export interface RecentVsCareerDelta {
  canonical_format: string;
  recent_period: string;
  recent_innings_batted: number;
  career_innings_batted: number;
  recent_batting_avg?: number | null;
  career_batting_avg?: number | null;
  recent_strike_rate?: number | null;
  career_strike_rate?: number | null;
  recent_innings_bowled: number;
  career_innings_bowled: number;
  recent_bowling_economy?: number | null;
  career_bowling_economy?: number | null;
  recent_bowling_sr?: number | null;
  career_bowling_sr?: number | null;
  data_status: DnaDataStatus;
}

export interface CareerEvolutionProfile {
  player_id: string;
  name: string;
  unique_name: string;
  scope: string;
  canonical_format?: string | null;
  gender?: string | null;
  formats_included: string[];
  data_status: DnaDataStatus;
  yearly_progression: EvolutionPointItem[];
  season_progression: EvolutionPointItem[];
  recent_vs_career: RecentVsCareerDelta[];
}

export interface PlayerArchetypeItem {
  archetype_id: string;
  label: string;
  role: 'batting' | 'bowling';
  confidence: 'high' | 'moderate' | 'provisional';
  is_heuristic: boolean;
  rules_triggered: string[];
  supporting_metrics: Record<string, unknown>;
}

export interface PlayerArchetypesProfile {
  player_id: string;
  name: string;
  unique_name: string;
  scope: string;
  canonical_format?: string | null;
  format_group?: string | null;
  formats_included: string[];
  gender?: string | null;
  is_heuristic: boolean;
  classification_method: string;
  data_status: DnaDataStatus;
  status_reason?: string | null;
  archetypes: PlayerArchetypeItem[];
}

export interface SimilarityFeatureContribution {
  metric: string;
  target_value?: number | null;
  peer_value?: number | null;
  z_diff: number;
  alignment: 'very_close' | 'close' | 'moderate' | 'divergent';
}

export interface SimilarPlayerItem {
  player_id: string;
  name: string;
  unique_name: string;
  similarity_score: number;
  supporting_stats: Record<string, unknown>;
  top_matching_metrics: SimilarityFeatureContribution[];
  metric_contributions: SimilarityFeatureContribution[];
}

export interface PlayerSimilarityProfile {
  player_id: string;
  name: string;
  unique_name: string;
  role: 'batting' | 'bowling';
  scope: string;
  canonical_format?: string | null;
  format_group: string;
  formats_included: string[];
  gender?: string | null;
  cohort_size: number;
  data_status: DnaDataStatus;
  status_reason?: string | null;
  disclaimer: string;
  features_used: string[];
  similar_players: SimilarPlayerItem[];
}

// ---------- Phase E.3 Opponent Exploitation & Strategy Lab Types ----------

export type RecommendationStatus = 'supported' | 'insufficient_data' | 'unsupported' | 'suppressed';
export type EvidenceStrength = 'strong' | 'moderate' | 'weak' | 'insufficient';
export type TargetSide =
  | 'attack_batting'
  | 'attack_bowling'
  | 'toss_and_innings'
  | 'matchup_pairing'
  | 'venue_strategy';

export interface CohortComparisonDelta {
  metric_name: string;
  team_value?: number | null;
  cohort_mean?: number | null;
  cohort_std?: number | null;
  delta?: number | null;
  z_score?: number | null;
  qualified_team_count: number;
  data_status: DnaDataStatus;
}

export interface DismissalModeBucket {
  wicket_kind: string;
  count: number;
  pct_of_dismissals?: number | null;
}

export interface DismissalModeProfile {
  total_dismissals: number;
  non_dismissal_retired_count: number;
  data_status: DnaDataStatus;
  modes: DismissalModeBucket[];
}

export interface TeamRecordMetrics {
  matches_played: DNAMetricValue;
  wins: DNAMetricValue;
  losses: DNAMetricValue;
  ties: DNAMetricValue;
  draws: DNAMetricValue;
  no_results: DNAMetricValue;
  normal_win_pct: DNAMetricValue;
  draw_pct: DNAMetricValue;
  toss_win_pct: DNAMetricValue;
  super_over_wins: number;
  super_over_matches_involved: number;
}

export interface TeamBattingVulnerabilitySummary {
  innings_count: DNAMetricValue;
  runs: DNAMetricValue;
  balls_faced: DNAMetricValue;
  overs: DNAMetricValue;
  wickets_lost: DNAMetricValue;
  run_rate: DNAMetricValue;
  batting_average: DNAMetricValue;
  boundary_pct: DNAMetricValue;
  dot_ball_pct: DNAMetricValue;
  balls_per_wicket_lost: DNAMetricValue;
  opening_collapse_rate_pct: DNAMetricValue;
  cohort_comparisons: CohortComparisonDelta[];
}

export interface TeamBowlingVulnerabilitySummary {
  innings_count: DNAMetricValue;
  runs_conceded: DNAMetricValue;
  legal_balls: DNAMetricValue;
  overs: DNAMetricValue;
  wickets_taken: DNAMetricValue;
  economy_rate: DNAMetricValue;
  bowling_average: DNAMetricValue;
  bowling_strike_rate: DNAMetricValue;
  dot_ball_pct: DNAMetricValue;
  boundary_conceded_pct: DNAMetricValue;
  extras_conceded_pct: DNAMetricValue;
  wides_per_100_balls: DNAMetricValue;
  noballs_per_100_balls: DNAMetricValue;
  cohort_comparisons: CohortComparisonDelta[];
}

export interface TeamPhaseWeaknessItem {
  phase: string;
  bat_matches: number;
  bat_runs: number;
  bat_balls_faced: number;
  bat_overs: string;
  bat_wickets_lost: number;
  batting_run_rate?: number | null;
  batting_dot_pct?: number | null;
  batting_boundary_pct?: number | null;
  batting_balls_per_wicket?: number | null;
  bat_rr_vs_cohort_delta?: number | null;
  bat_rr_z_score?: number | null;
  bat_data_status: DnaDataStatus;
  bowl_matches: number;
  bowl_runs_conceded: number;
  bowl_legal_balls: number;
  bowl_overs: string;
  bowl_wickets_taken: number;
  bowling_economy?: number | null;
  bowling_strike_rate?: number | null;
  bowling_dot_pct?: number | null;
  bowling_boundary_conceded_pct?: number | null;
  bowl_econ_vs_cohort_delta?: number | null;
  bowl_econ_z_score?: number | null;
  bowl_data_status: DnaDataStatus;
}

export interface ChasingSettingSplitItem {
  split_key: 'batting_first' | 'chasing';
  label: string;
  matches_count: number;
  wins: number;
  losses: number;
  win_pct?: number | null;
  innings_count: number;
  runs: number;
  overs: string;
  wickets_lost: number;
  run_rate?: number | null;
  dot_pct?: number | null;
  boundary_pct?: number | null;
  data_status: DnaDataStatus;
}

export interface ChasingVsSettingProfile {
  splits: ChasingSettingSplitItem[];
  chase_minus_set_win_pct?: number | null;
  chase_minus_set_run_rate?: number | null;
  innings_number_splits?: MultiInningsSplitItem[] | null;
}

export interface TeamRecencySnapshot {
  window_label: string;
  matches_count: number;
  normal_win_pct?: number | null;
  batting_run_rate?: number | null;
  bowling_economy?: number | null;
  data_status: DnaDataStatus;
}

export interface TeamExploitationProfile {
  team_id: string;
  team_name: string;
  scope: string;
  canonical_format?: string | null;
  format_group: string;
  formats_included: string[];
  gender?: string | null;
  balls_per_over?: number | null;
  is_multi_innings_format: boolean;
  phase_framework: 'white_ball_overs' | 'red_ball_overs';
  data_status: DnaDataStatus;
  correlation_note: string;
  record_summary: TeamRecordMetrics;
  batting_profile: TeamBattingVulnerabilitySummary;
  bowling_profile: TeamBowlingVulnerabilitySummary;
  dismissal_mode_profile: DismissalModeProfile;
  chasing_vs_setting: ChasingVsSettingProfile;
  phase_weaknesses: TeamPhaseWeaknessItem[];
  recent_24m_snapshot: TeamRecencySnapshot;
  unsupported_metrics: UnsupportedMetricNotice[];
}

export interface PlayerBattingVulnerabilityItem {
  player_id: string;
  name: string;
  innings_batted: number;
  runs: number;
  balls_faced: number;
  dismissals: number;
  average?: number | null;
  strike_rate?: number | null;
  dot_pct?: number | null;
  boundary_pct?: number | null;
  early_entry_innings: number;
  early_entry_dismissals: number;
  early_entry_dismissal_pct?: number | null;
  weakest_phase?: string | null;
  weakest_phase_sr?: number | null;
  dismissal_modes: DismissalModeProfile;
  data_status: DnaDataStatus;
}

export interface PlayerBowlingVulnerabilityItem {
  player_id: string;
  name: string;
  innings_bowled: number;
  overs: string;
  legal_balls: number;
  runs_conceded: number;
  wickets: number;
  economy?: number | null;
  bowling_average?: number | null;
  bowling_strike_rate?: number | null;
  dot_pct?: number | null;
  boundary_conceded_pct?: number | null;
  extras_pct?: number | null;
  weakest_phase?: string | null;
  weakest_phase_economy?: number | null;
  data_status: DnaDataStatus;
}

export interface TeamVulnerabilitiesProfile {
  team_id: string;
  team_name: string;
  scope: string;
  canonical_format?: string | null;
  format_group: string;
  gender?: string | null;
  balls_per_over?: number | null;
  data_status: DnaDataStatus;
  correlation_note: string;
  batting_vulnerabilities: PlayerBattingVulnerabilityItem[];
  bowling_vulnerabilities: PlayerBowlingVulnerabilityItem[];
  unsupported_metrics: UnsupportedMetricNotice[];
}

export interface BatterVsBowlerExploitationItem {
  batter_id: string;
  batter_name: string;
  bowler_id: string;
  bowler_name: string;
  innings_faced: number;
  balls_faced: number;
  legal_balls: number;
  runs_scored: number;
  dismissals: number;
  fours: number;
  sixes: number;
  dot_balls: number;
  strike_rate?: number | null;
  average?: number | null;
  dismissal_rate_pct?: number | null;
  boundary_ball_pct?: number | null;
  dot_pct?: number | null;
  is_low_sample: boolean;
  sample_warning?: string | null;
  data_status: DnaDataStatus;
}

export interface VenuePhaseExploitationItem {
  phase: string;
  venue_matches: number;
  venue_run_rate?: number | null;
  venue_balls_per_wicket?: number | null;
  team_bat_run_rate?: number | null;
  team_bat_vs_venue_delta?: number | null;
  team_bowl_economy?: number | null;
  team_bowl_vs_venue_delta?: number | null;
  data_status: DnaDataStatus;
}

export interface TeamVenueExploitationProfile {
  team_id?: string | null;
  team_name?: string | null;
  venue_id: string;
  venue_name: string;
  scope: string;
  canonical_format?: string | null;
  format_group: string;
  gender?: string | null;
  correlation_note: string;
  venue_total_matches: number;
  venue_completed_normal_matches: number;
  venue_avg_1st_innings_score?: number | null;
  venue_avg_2nd_innings_score?: number | null;
  venue_bat_first_win_pct?: number | null;
  venue_chase_win_pct?: number | null;
  venue_toss_field_pct?: number | null;
  venue_data_status: DnaDataStatus;
  team_matches_at_venue: number;
  team_wins_at_venue: number;
  team_losses_at_venue: number;
  team_draws_at_venue: number;
  team_win_pct_at_venue?: number | null;
  team_bat_rr_at_venue?: number | null;
  team_bowl_econ_at_venue?: number | null;
  team_data_status: DnaDataStatus;
  phase_comparisons: VenuePhaseExploitationItem[];
  unsupported_metrics: UnsupportedMetricNotice[];
}

export interface HeadToHeadPhaseComparisonItem {
  phase: string;
  team_a_bat_balls: number;
  team_a_bat_runs: number;
  team_a_bat_wkts_lost: number;
  team_a_bat_rr?: number | null;
  team_a_bowl_balls: number;
  team_a_bowl_runs_conceded: number;
  team_a_bowl_wkts_taken: number;
  team_a_bowl_econ?: number | null;
  data_status: DnaDataStatus;
}

export interface TeamHeadToHeadExploitationProfile {
  team_a: string;
  team_a_name: string;
  team_b: string;
  team_b_name: string;
  scope: string;
  canonical_format?: string | null;
  format_group: string;
  gender?: string | null;
  correlation_note: string;
  matches_played: number;
  decided_normal_matches: number;
  team_a_wins: number;
  team_b_wins: number;
  ties: number;
  draws: number;
  team_a_super_over_wins: number;
  team_b_super_over_wins: number;
  no_results: number;
  team_a_normal_win_pct?: number | null;
  team_b_normal_win_pct?: number | null;
  team_a_chasing_wins: number;
  team_a_chasing_matches: number;
  team_a_setting_wins: number;
  team_a_setting_matches: number;
  recent_5_team_a_wins: number;
  recent_5_team_b_wins: number;
  recent_5_ties_draws_nr: number;
  phase_comparisons: HeadToHeadPhaseComparisonItem[];
  top_player_matchups: BatterVsBowlerExploitationItem[];
  data_status: DnaDataStatus;
  unsupported_metrics: UnsupportedMetricNotice[];
}

export interface ConfidenceBreakdown {
  sample_sufficiency_component: number;
  effect_magnitude_component: number;
  temporal_recency_component: number;
  observed_sample: number;
  minimum_gate: number;
  high_confidence_target: number;
  recency_share: number;
}

export interface TacticalRecommendation {
  recommendation_id: string;
  category: string;
  title: string;
  tactical_action: string;
  target_side: TargetSide;
  target_team_id?: string | null;
  target_team_name?: string | null;
  target_player_id?: string | null;
  target_player_name?: string | null;
  relevant_format: string;
  competition?: string | null;
  supporting_metric: string;
  observed_value?: number | null;
  observed_unit: string;
  baseline_name: string;
  baseline_value?: number | null;
  cohort_z_score?: number | null;
  sample_size: number;
  denominator_label: string;
  confidence_score: number;
  confidence_breakdown: ConfidenceBreakdown;
  evidence_strength: EvidenceStrength;
  status: RecommendationStatus;
  data_freshness: string;
  rationale: string;
  limitations: string[];
  correlation_disclaimer: string;
}

export interface UnsupportedGapEntry {
  recommendation_id: string;
  metric_key: string;
  title: string;
  status: 'unsupported';
  reason: string;
}

export interface TeamRecommendationsResponse {
  team_id: string;
  team_name: string;
  scope: string;
  canonical_format?: string | null;
  format_group: string;
  gender?: string | null;
  competition?: string | null;
  data_status: DnaDataStatus;
  correlation_disclaimer: string;
  confidence_weights: Record<string, number>;
  recommendations: TacticalRecommendation[];
  suppressed_recommendations: TacticalRecommendation[];
  unsupported_gaps: UnsupportedGapEntry[];
  unsupported_metrics: UnsupportedMetricNotice[];
}

export interface TacticalMatchupBriefResponse {
  opponent_team_id: string;
  opponent_team_name: string;
  our_team_id?: string | null;
  our_team_name?: string | null;
  venue_id?: string | null;
  venue_name?: string | null;
  scope: string;
  canonical_format?: string | null;
  format_group: string;
  gender?: string | null;
  competition?: string | null;
  data_status: DnaDataStatus;
  correlation_disclaimer: string;
  opponent_profile: TeamExploitationProfile;
  opponent_vulnerabilities: TeamVulnerabilitiesProfile;
  head_to_head?: TeamHeadToHeadExploitationProfile | null;
  venue_exploitation?: TeamVenueExploitationProfile | null;
  recommendations: TacticalRecommendation[];
  suppressed_recommendations: TacticalRecommendation[];
  unsupported_gaps: UnsupportedGapEntry[];
  unsupported_metrics: UnsupportedMetricNotice[];
}

export interface PlayerExploitationProfile {
  player_id: string;
  name: string;
  scope: string;
  canonical_format?: string | null;
  format_group: string;
  formats_included: string[];
  gender?: string | null;
  balls_per_over?: number | null;
  data_status: DnaDataStatus;
  correlation_note: string;
  batting_runs: DNAMetricValue;
  batting_average: DNAMetricValue;
  batting_strike_rate: DNAMetricValue;
  batting_dot_pct: DNAMetricValue;
  batting_boundary_pct: DNAMetricValue;
  early_entry_dismissal_pct: DNAMetricValue;
  weakest_batting_phase?: string | null;
  dismissal_modes: DismissalModeProfile;
  bowling_wickets: DNAMetricValue;
  bowling_economy: DNAMetricValue;
  bowling_strike_rate: DNAMetricValue;
  bowling_boundary_conceded_pct: DNAMetricValue;
  weakest_bowling_phase?: string | null;
  chasing_batting_sr?: number | null;
  setting_batting_sr?: number | null;
  top_nemesis_bowlers: BatterVsBowlerExploitationItem[];
  top_target_batters: BatterVsBowlerExploitationItem[];
  unsupported_metrics: UnsupportedMetricNotice[];
}

export interface PlayerExploitationBundleResponse extends PlayerExploitationProfile {
  recommendations: TacticalRecommendation[];
  suppressed_recommendations: TacticalRecommendation[];
  unsupported_gaps: UnsupportedGapEntry[];
}

export type PlanStatus = 'draft' | 'active' | 'completed' | 'archived';

export interface TacticalPlanPayload {
  title: string;
  description?: string | null;
  plan_type: string;
  match_format: string;
  team_id?: string | null;
  opponent_team_id?: string | null;
  venue_id?: string | null;
  season?: string | null;
  plan_data: Record<string, unknown>;
  status: PlanStatus;
}

export interface TacticalPlanOut {
  id: number;
  title: string;
  description?: string | null;
  plan_type: string;
  match_format: string;
  team_id?: string | null;
  opponent_team_id?: string | null;
  venue_id?: string | null;
  season?: string | null;
  plan_data: Record<string, unknown>;
  status: PlanStatus | string;
  created_at: string;
  updated_at: string;
}

// ============================================================
// Phase F.3: Tactical Matchup Finder & Confidence Engine
// ============================================================

export type MatchupTacticalEdge =
  | 'batter_advantage'
  | 'bowler_advantage'
  | 'balanced'
  | 'insufficient_sample';

export type PhaseType =
  | 'powerplay'
  | 'middle'
  | 'death'
  | 'shortened_post_powerplay'
  | 'super_over'
  | 'new_ball'
  | 'middle_overs'
  | 'late_innings';

export type AlternativeRole = 'find_bowlers_for_batter' | 'find_batters_vs_bowler';

export interface MatchupMetricSummary {
  innings_faced: number;
  balls_faced: number;
  legal_balls: number;
  overs: string;
  balls_per_over?: number | null;
  batter_runs: number;
  bowler_runs_conceded: number;
  strike_rate?: number | null;
  economy_rate?: number | null;
  batting_average?: number | null;
  bowling_strike_rate?: number | null;
  dismissal_rate_pct?: number | null;
  dot_ball_pct_batting?: number | null;
  dot_ball_pct_bowling?: number | null;
  boundary_pct?: number | null;
  boundary_runs_pct?: number | null;
  fours: number;
  sixes: number;
  boundary_runs: number;
  dot_balls_batting: number;
  dot_balls_bowling: number;
  bowler_credited_wickets: number;
  non_bowler_team_outs: number;
  non_dismissals: number;
  wides_conceded: number;
  noballs_conceded: number;
  is_low_sample: boolean;
  sample_warning?: string | null;
  data_status: DnaDataStatus;
}

export interface EmpiricalBayesMatchupEstimate {
  is_estimate: boolean;
  shrinkage_policy_status: 'sr_enabled_dismissal_disabled' | 'disabled_unvalidated';
  format_group: string;
  k_balls: number;
  observed_balls: number;
  cohort_sr_baseline: number;
  batter_prior_sr: number;
  bowler_prior_sr: number;
  prior_sr: number;
  shrunk_sr?: number | null;
  cohort_dismissal_pct_baseline: number;
  shrunk_dismissal_pct?: number | null;
  validation_note: string;
}

export interface MatchupPhaseSplitItem {
  phase: string;
  innings_faced: number;
  balls_faced: number;
  legal_balls: number;
  overs: string;
  batter_runs: number;
  bowler_runs_conceded: number;
  bowler_wickets: number;
  non_bowler_outs: number;
  strike_rate?: number | null;
  economy_rate?: number | null;
  dot_ball_pct?: number | null;
  boundary_pct?: number | null;
  fours: number;
  sixes: number;
  is_low_sample: boolean;
  data_status: DnaDataStatus;
}

export interface MatchupChasingSettingItem {
  split_key: 'batting_first' | 'chasing';
  label: string;
  matches_count: number;
  innings_faced: number;
  balls_faced: number;
  legal_balls: number;
  overs: string;
  batter_runs: number;
  bowler_runs_conceded: number;
  bowler_wickets: number;
  strike_rate?: number | null;
  economy_rate?: number | null;
  dot_ball_pct?: number | null;
  boundary_pct?: number | null;
  data_status: DnaDataStatus;
}

export interface MatchupVenueSplitSummary {
  venue_id: string;
  venue_name: string;
  duel_matches: number;
  duel_balls_faced: number;
  duel_legal_balls: number;
  duel_overs: string;
  duel_batter_runs: number;
  duel_bowler_runs_conceded: number;
  duel_wickets: number;
  duel_sr?: number | null;
  duel_economy?: number | null;
  overall_duel_sr?: number | null;
  overall_duel_economy?: number | null;
  venue_completed_normal_matches: number;
  venue_avg_1st_innings_score?: number | null;
  venue_chase_win_pct?: number | null;
  data_status: DnaDataStatus;
}

export interface MatchupHistoryRow {
  match_id: string;
  match_date: string;
  canonical_format?: string | null;
  competition?: string | null;
  season?: string | null;
  venue_id?: string | null;
  venue_name?: string | null;
  innings_number: number;
  batting_team_id?: string | null;
  bowling_team_id?: string | null;
  balls_faced: number;
  legal_balls: number;
  overs: string;
  batter_runs: number;
  bowler_runs_conceded: number;
  bowler_wickets: number;
  non_bowler_outs: number;
  fours: number;
  sixes: number;
  strike_rate?: number | null;
  economy_rate?: number | null;
  dismissal_kinds: string[];
  phases_faced: string[];
}

export interface MatchupRecencySnapshot {
  window_label: string;
  matches_count: number;
  balls_faced: number;
  batter_runs: number;
  bowler_wickets: number;
  strike_rate?: number | null;
  economy_rate?: number | null;
  data_status: DnaDataStatus;
}

export interface MatchupVerdictSummary {
  status: RecommendationStatus;
  evidence_strength: EvidenceStrength;
  tactical_edge: MatchupTacticalEdge;
  headline: string;
  tactical_suggestion: string;
  confidence_score: number;
  confidence_breakdown: ConfidenceBreakdown;
  observed_sr?: number | null;
  observed_economy?: number | null;
  observed_dismissal_pct?: number | null;
  cohort_sr_baseline: number;
  prior_sr_estimate?: number | null;
  shrunk_sr_estimate?: number | null;
  shrunk_estimate_is_enabled: boolean;
  is_observed_basis: boolean;
  sample_size_balls: number;
  denominator_label: string;
  data_freshness: string;
  limitations: string[];
  correlation_disclaimer: string;
}

export interface MatchupRuleAssessment {
  assessment_id: string;
  category: string;
  title: string;
  tactical_suggestion: string;
  supporting_metric: string;
  observed_value?: number | null;
  observed_unit: string;
  is_estimate: boolean;
  baseline_name: string;
  baseline_value?: number | null;
  sample_size: number;
  denominator_label: string;
  confidence_score: number;
  confidence_breakdown: ConfidenceBreakdown;
  evidence_strength: EvidenceStrength;
  status: RecommendationStatus;
  rationale: string;
  limitations: string[];
  correlation_disclaimer: string;
}

export interface DuelIntelligenceResponse {
  batter_id: string;
  batter_name: string;
  bowler_id: string;
  bowler_name: string;
  scope: string;
  canonical_format?: string | null;
  format_group: string;
  formats_included: string[];
  gender?: string | null;
  balls_per_over?: number | null;
  is_multi_innings_format: boolean;
  phase_framework: 'white_ball_overs' | 'red_ball_overs';
  data_status: DnaDataStatus;
  correlation_note: string;
  summary: MatchupMetricSummary;
  shrinkage_estimate?: EmpiricalBayesMatchupEstimate | null;
  phase_splits: MatchupPhaseSplitItem[];
  dismissal_modes: DismissalModeProfile;
  non_bowler_out_kinds: Record<string, number>;
  chasing_vs_setting: MatchupChasingSettingItem[];
  innings_number_splits?: MultiInningsSplitItem[] | null;
  venue_comparison?: MatchupVenueSplitSummary | null;
  match_history: MatchupHistoryRow[];
  recent_24m_snapshot: MatchupRecencySnapshot;
  unsupported_metrics: UnsupportedMetricNotice[];
  verdict: MatchupVerdictSummary;
  assessments: MatchupRuleAssessment[];
  suppressed_assessments: MatchupRuleAssessment[];
  unsupported_gaps: UnsupportedGapEntry[];
}

export interface MatchupCandidateItem {
  batter_id: string;
  batter_name: string;
  bowler_id: string;
  bowler_name: string;
  innings_faced: number;
  balls_faced: number;
  legal_balls: number;
  overs: string;
  batter_runs: number;
  bowler_runs_conceded: number;
  bowler_wickets: number;
  non_bowler_outs: number;
  strike_rate?: number | null;
  economy_rate?: number | null;
  average?: number | null;
  dismissal_rate_pct?: number | null;
  dot_ball_pct?: number | null;
  boundary_pct?: number | null;
  shrunk_sr?: number | null;
  best_phase_for_bowler?: string | null;
  is_low_sample: boolean;
  data_status: DnaDataStatus;
}

export interface LineupIntelligenceResponse {
  bowler_id: string;
  bowler_name: string;
  batting_team_id?: string | null;
  batting_team_name?: string | null;
  scope: string;
  canonical_format?: string | null;
  format_group: string;
  gender?: string | null;
  balls_per_over?: number | null;
  data_status: DnaDataStatus;
  correlation_note: string;
  batters_evaluated: number;
  total_balls_faced: number;
  total_bowler_wickets: number;
  overall_economy_vs_lineup?: number | null;
  matchups: MatchupCandidateItem[];
  unsupported_metrics: UnsupportedMetricNotice[];
  confidence_score: number;
  evidence_strength: EvidenceStrength;
  status: RecommendationStatus;
  tactical_summary: string;
  assessments: MatchupRuleAssessment[];
  suppressed_assessments: MatchupRuleAssessment[];
  unsupported_gaps: UnsupportedGapEntry[];
}

export interface AttackIntelligenceResponse {
  batter_id: string;
  batter_name: string;
  bowling_team_id?: string | null;
  bowling_team_name?: string | null;
  scope: string;
  canonical_format?: string | null;
  format_group: string;
  gender?: string | null;
  balls_per_over?: number | null;
  data_status: DnaDataStatus;
  correlation_note: string;
  bowlers_evaluated: number;
  total_balls_faced: number;
  total_runs_scored: number;
  overall_sr_vs_attack?: number | null;
  matchups: MatchupCandidateItem[];
  unsupported_metrics: UnsupportedMetricNotice[];
  confidence_score: number;
  evidence_strength: EvidenceStrength;
  status: RecommendationStatus;
  tactical_summary: string;
  assessments: MatchupRuleAssessment[];
  suppressed_assessments: MatchupRuleAssessment[];
  unsupported_gaps: UnsupportedGapEntry[];
}

export interface AlternativeMatchupCandidate {
  player_id: string;
  player_name: string;
  role: 'bowler' | 'batter';
  innings_faced: number;
  balls_faced: number;
  legal_balls: number;
  overs: string;
  batter_runs: number;
  bowler_runs_conceded: number;
  bowler_wickets: number;
  observed_strike_rate?: number | null;
  observed_economy_rate?: number | null;
  observed_dismissal_rate_pct?: number | null;
  prior_sr_estimate?: number | null;
  shrunk_sr_estimate?: number | null;
  shrunk_estimate_is_enabled: boolean;
  is_estimate_fallback: boolean;
  confidence_score: number;
  confidence_breakdown: ConfidenceBreakdown;
  evidence_strength: EvidenceStrength;
  status: RecommendationStatus;
  rationale: string;
  correlation_disclaimer: string;
}

export interface AlternativeMatchupsResponse {
  target_player_id: string;
  target_player_name: string;
  role: AlternativeRole;
  exclude_player_id?: string | null;
  candidate_team_id?: string | null;
  candidate_team_name?: string | null;
  scope: string;
  canonical_format?: string | null;
  format_group: string;
  gender?: string | null;
  balls_per_over?: number | null;
  data_status: DnaDataStatus;
  shrinkage_policy_status: string;
  correlation_disclaimer: string;
  alternatives: AlternativeMatchupCandidate[];
  suppressed_alternatives: AlternativeMatchupCandidate[];
  unsupported_metrics: UnsupportedMetricNotice[];
  unsupported_gaps: UnsupportedGapEntry[];
}

export interface MatchupMatrixCell {
  batter_id: string;
  batter_name: string;
  bowler_id: string;
  bowler_name: string;
  balls_faced: number;
  legal_balls: number;
  overs: string;
  batter_runs: number;
  bowler_runs_conceded: number;
  bowler_wickets: number;
  strike_rate?: number | null;
  economy_rate?: number | null;
  shrunk_sr?: number | null;
  is_low_sample: boolean;
  data_status: DnaDataStatus;
}

export interface MatrixPlayerHeader {
  player_id: string;
  name: string;
}

export interface MatrixIntelligenceResponse {
  batting_team_id?: string | null;
  batting_team_name?: string | null;
  bowling_team_id?: string | null;
  bowling_team_name?: string | null;
  scope: string;
  canonical_format?: string | null;
  format_group: string;
  gender?: string | null;
  balls_per_over?: number | null;
  data_status: DnaDataStatus;
  correlation_note: string;
  batters: MatrixPlayerHeader[];
  bowlers: MatrixPlayerHeader[];
  cells: MatchupMatrixCell[];
  unsupported_metrics: UnsupportedMetricNotice[];
  cell_confidence_threshold_balls: number;
  top_bowler_favorable_cells: MatchupMatrixCell[];
  top_batter_favorable_cells: MatchupMatrixCell[];
  unsupported_gaps: UnsupportedGapEntry[];
}

export interface NamedScenarioInput {
  name: string;
  description?: string | null;
  overrides: WhatIfScenarioOverrides;
}

export interface CompareScenariosRequest {
  baseline: WhatIfSimulationRequest;
  scenarios: NamedScenarioInput[];
}

export interface ComparedScenarioResult {
  name: string;
  description: string;
  status: 'supported' | 'unsupported';
  error_code?: string | null;
  error_message?: string | null;
  is_estimate: boolean;
  scenario_prediction?: SingleStatePrediction | null;
  projected_score_delta?: number | null;
  batting_team_win_prob_delta?: number | null;
  bowling_team_win_prob_delta?: number | null;
  draw_prob_delta?: number | null;
}

export interface CompareScenariosResponse {
  is_estimate: boolean;
  disclaimer: string;
  canonical_format: string;
  format_group: string;
  gender: string;
  innings_number: number;
  competition_tier: string;
  balls_per_over: number;
  baseline_prediction: SingleStatePrediction;
  scenarios: ComparedScenarioResult[];
  models_used: Array<{
    model_id: string;
    model_version: string;
    task_type: string;
  }>;
  feature_fallbacks: string[];
  assumptions: string[];
  warnings: string[];
  provenance: ProvenanceInfo;
}

export interface ChaseGridRequest {
  baseline: WhatIfSimulationRequest;
  target_values?: number[] | null;
  remaining_balls_values?: number[] | null;
  wickets_lost_override?: number | null;
}

export interface ChaseGridCell {
  target_runs: number;
  remaining_balls: number;
  overs_completed: number;
  overs_remaining_display: string;
  runs_remaining: number;
  required_run_rate: number;
  batting_team_win_probability: number;
  bowling_team_win_probability: number;
  is_estimate: boolean;
}

export interface ChaseGridResponse {
  is_estimate: boolean;
  disclaimer: string;
  canonical_format: string;
  format_group: string;
  gender: string;
  balls_per_over: number;
  scheduled_max_balls: number;
  current_score: number;
  wickets_lost: number;
  target_axis: number[];
  remaining_balls_axis: number[];
  cells: ChaseGridCell[];
  models_used: Array<{
    model_id: string;
    model_version: string;
    task_type: string;
  }>;
  feature_fallbacks: string[];
  warnings: string[];
  provenance: ProvenanceInfo;
}

export interface TacticalImpactRequest {
  baseline: WhatIfSimulationRequest;
  mode: 'bowling_strategy' | 'batting_order';
  bowler_id?: string | null;
  batter_ids?: string[] | null;
  batting_team_id?: string | null;
  allocated_overs?: number;
  phase?: string | null;
  promoted_batter_id?: string | null;
  replaced_batter_id?: string | null;
  horizon_overs?: number;
}

export interface TacticalEvidenceItem {
  source_module: 'tactical_matchup_finder' | 'cricket_dna';
  subject_label: string;
  sample_balls: number;
  observed_rate?: number | null;
  observed_rate_unit: string;
  baseline_rate?: number | null;
  observed_wickets?: number | null;
  shrunk_estimate_rate?: number | null;
  data_status: string;
  is_low_sample: boolean;
}

export interface TacticalImpactResponse {
  is_heuristic_proxy: true;
  uses_native_player_ml: false;
  is_estimate: true;
  mode: 'bowling_strategy' | 'batting_order';
  heuristic_notice: string;
  disclaimer: string;
  canonical_format: string;
  format_group: string;
  gender: string;
  balls_per_over: number;
  proxy_overrides_applied: WhatIfScenarioOverrides;
  supporting_evidence: TacticalEvidenceItem;
  proxy_assumptions: string[];
  baseline_prediction: SingleStatePrediction;
  tactical_prediction: SingleStatePrediction;
  projected_score_delta?: number | null;
  batting_team_win_prob_delta?: number | null;
  draw_prob_delta?: number | null;
  models_used: Array<{
    model_id: string;
    model_version: string;
    task_type: string;
  }>;
  unsupported_gaps: UnsupportedGapEntry[];
  warnings: string[];
  provenance: ProvenanceInfo;
}

export interface MatchSimulationPresetResponse {
  match_id: string;
  match_date: string;
  competition?: string | null;
  canonical_format: string;
  format_group: string;
  gender: string;
  balls_per_over: number;
  checkpoint_overs: number;
  checkpoint_balls: number;
  total_innings_legal_balls: number;
  batting_team_name?: string | null;
  bowling_team_name?: string | null;
  venue_name?: string | null;
  simulation_request: WhatIfSimulationRequest;
  causal_guard_note: string;
  provenance: ProvenanceInfo;
}

// ============================================================
// Module 6 (Phase H.2–H.4): AI Cricket Decision Explainer
// ============================================================

export interface ExplainerUniversalFilterPayload {
  scope?: ScopeParam | null;
  canonical_format?: CanonicalFormat | null;
  format_group?: FormatGroup | null;
  gender?: GenderParam | null;
  competition?: string | null;
  competition_tier?: 'international' | 'major_franchise' | 'domestic' | null;
  team_type?: 'international' | 'club' | null;
  include_domestic?: boolean | null;
}

export interface PlayerExplainRequest extends ExplainerUniversalFilterPayload {
  player_id: string;
  role?: 'auto' | 'batting' | 'bowling';
  season?: string | null;
  venue_id?: string | null;
  phase?: string | null;
  include_super_over?: boolean;
  question?: string | null;
}

export interface MatchupExplainRequest extends ExplainerUniversalFilterPayload {
  batter_id: string;
  bowler_id: string;
  season?: string | null;
  venue_id?: string | null;
  phase?: string | null;
  include_super_over?: boolean;
  question?: string | null;
}

export interface TeamExplainRequest extends ExplainerUniversalFilterPayload {
  team_id: string;
  season?: string | null;
  question?: string | null;
}

export interface VenueExplainRequest extends ExplainerUniversalFilterPayload {
  venue_id: string;
  season?: string | null;
  question?: string | null;
}

export interface StrategyExplainRequest {
  plan_id: number;
  question?: string | null;
}

export type ContributionUnit = 'runs' | 'log_odds' | 'scaled_logit';

export interface FeatureAttributionItem {
  feature_name: string;
  label: string;
  category: string;
  input_value?: number | null;
  effective_value: number;
  training_mean: number;
  training_std: number;
  standardized_z: number;
  is_imputed: boolean;
  contribution: number;
  contribution_unit: ContributionUnit;
  direction: 'positive' | 'negative' | 'neutral';
  probability_effect_approx?: number | null;
}

export interface CategoryAttributionSummary {
  category: string;
  net_contribution: number;
  contribution_unit: ContributionUnit;
}

export interface ModelExplanationResult {
  model_id: string;
  model_name: string;
  model_version: string;
  model_class: string;
  task_type: string;
  format_group: string;
  gender: string;
  target_class?: string | null;
  methodology: 'exact_linear_additive';
  uses_external_shap_or_lime: false;
  proves_causation: false;
  is_estimate: true;
  association_disclaimer: string;
  contribution_unit: ContributionUnit;
  baseline_reference_value: number;
  baseline_reference_probability?: number | null;
  predicted_raw_value: number;
  reconstructed_raw_value: number;
  reconstruction_abs_error: number;
  predicted_probability?: number | null;
  reconstructed_probability?: number | null;
  probability_reconstruction_abs_error?: number | null;
  predicted_class_probabilities?: Record<string, number> | null;
  attributions: FeatureAttributionItem[];
  top_positive_drivers: FeatureAttributionItem[];
  top_negative_drivers: FeatureAttributionItem[];
  grouped_contributions: CategoryAttributionSummary[];
  imputed_features: string[];
  model_limitations?: string | null;
  model_provenance: ProvenanceInfo;
}

export interface CounterfactualFeatureDiffItem {
  feature_name: string;
  label: string;
  category: string;
  baseline_value?: number | null;
  counterfactual_value?: number | null;
  delta_value?: number | null;
  baseline_contribution: number;
  counterfactual_contribution: number;
  delta_contribution: number;
  contribution_unit: ContributionUnit;
  probability_delta_share?: number | null;
  direction: 'positive' | 'negative' | 'neutral';
}

export interface CounterfactualExplanationResult {
  model_id: string;
  model_class: string;
  task_type: string;
  contribution_unit: ContributionUnit;
  target_class?: string | null;
  methodology: 'exact_linear_additive';
  proves_causation: false;
  is_estimate: true;
  association_disclaimer: string;
  baseline_explanation: ModelExplanationResult;
  counterfactual_explanation: ModelExplanationResult;
  raw_delta: number;
  reconstructed_raw_delta: number;
  delta_reconstruction_abs_error: number;
  probability_delta?: number | null;
  feature_deltas: CounterfactualFeatureDiffItem[];
}

export interface ExplainerUnsupportedGap {
  recommendation_id?: string;
  metric_key: string;
  title: string;
  status: string;
  reason: string;
}

export interface MatchPredictionExplanationResponse {
  is_estimate: true;
  proves_causation: false;
  uses_external_shap_or_lime: false;
  methodology: 'exact_linear_additive';
  association_disclaimer: string;
  canonical_format: string;
  format_group: string;
  gender: string;
  innings_number: number;
  competition_tier: string;
  balls_per_over: number;
  scenario_description?: string | null;
  model_explanations: ModelExplanationResult[];
  counterfactual_explanations: CounterfactualExplanationResult[];
  feature_fallbacks: string[];
  warnings: string[];
  unsupported_gaps: ExplainerUnsupportedGap[];
  provenance: ProvenanceInfo;
}

export interface PredictionExplainRequest {
  simulation: WhatIfSimulationRequest;
  target_class?: string | null;
  question?: string | null;
}

export interface PredictionExplainResponse {
  topic: 'prediction';
  question_or_decision: string;
  is_estimate: true;
  proves_causation: false;
  uses_external_shap_or_lime: false;
  methodology: 'exact_linear_additive';
  summary: string;
  bullet_points: string[];
  simulation_result: WhatIfSimulationResponse;
  attribution_result: MatchPredictionExplanationResponse;
  model_metadata: Array<Record<string, unknown>>;
  limitations: string[];
  unsupported_gaps: ExplainerUnsupportedGap[];
  provenance: ProvenanceInfo;
}

export type MatchDecisionType = 'toss_venue_choice' | 'bowling_selection' | 'batting_order_shift';

export interface MatchDecisionExplainRequest {
  decision_type: MatchDecisionType;
  simulation: WhatIfSimulationRequest;
  question?: string | null;
  season?: string | null;
  bowler_id?: string | null;
  batter_ids?: string[] | null;
  allocated_overs?: number;
  phase?: string | null;
  promoted_batter_id?: string | null;
  replaced_batter_id?: string | null;
  horizon_overs?: number;
  include_alternatives?: boolean;
}

export interface MatchDecisionExplainResponse {
  topic: 'match_decision';
  decision_type: MatchDecisionType;
  question_or_decision: string;
  is_heuristic_proxy: boolean;
  uses_native_player_ml: false;
  is_estimate: true;
  proves_causation: false;
  canonical_format: string;
  format_group: string;
  gender: string;
  balls_per_over: number;
  summary: string;
  bullet_points: string[];
  evidence_modules_used: string[];
  statistical_evidence: Record<string, unknown>;
  tactical_proxy_result?: TacticalImpactResponse | null;
  attribution_result?: MatchPredictionExplanationResponse | null;
  confidence?: {
    score?: number;
    strength?: string;
    status?: string;
  } | null;
  unavailable_signals: string[];
  limitations: string[];
  unsupported_gaps: ExplainerUnsupportedGap[];
  provenance: ProvenanceInfo;
}

export interface HistoricalReviewRequest {
  match_id: string;
  innings_number?: number | null;
  overs_checkpoint?: number | null;
  alternative_scenario?: WhatIfScenarioOverrides | null;
  target_class?: string | null;
  question?: string | null;
}

export interface HistoricalReviewResponse {
  topic: 'historical_review';
  match_id: string;
  match_date: string;
  competition?: string | null;
  canonical_format: string;
  format_group: string;
  gender: string;
  balls_per_over: number;
  question_or_decision: string;
  is_estimate: true;
  proves_causation: false;
  summary: string;
  bullet_points: string[];
  checkpoint_state: {
    innings_number: number;
    batting_team_id?: string | null;
    batting_team_name?: string | null;
    bowling_team_id?: string | null;
    bowling_team_name?: string | null;
    venue_id?: string | null;
    venue_name?: string | null;
    current_score: number;
    wickets_lost: number;
    checkpoint_overs: number;
    checkpoint_balls: number;
    total_innings_legal_balls: number;
    target_runs?: number | null;
  };
  observed_match_outcome: {
    note: string;
    outcome_result?: string | null;
    winner_team_id?: string | null;
    winner_team_name?: string | null;
    win_by_runs?: number | null;
    win_by_wickets?: number | null;
    win_by_innings?: boolean | null;
    toss_winner_team_name?: string | null;
    toss_decision?: string | null;
  };
  causal_guard: {
    reference_date_cutoff: string;
    excluded_match_id: string;
    innings_number: number;
    checkpoint_overs: number;
    checkpoint_balls: number;
    total_innings_legal_balls: number;
    strict_no_future_leakage: boolean;
    observed_outcome_excluded_from_model_inputs: boolean;
    note: string;
  };
  simulation_result: WhatIfSimulationResponse;
  attribution_result: MatchPredictionExplanationResponse;
  model_metadata: Array<Record<string, unknown>>;
  counterfactual_disclaimer: string;
  limitations: string[];
  unsupported_gaps: ExplainerUnsupportedGap[];
  provenance: ProvenanceInfo;
}
