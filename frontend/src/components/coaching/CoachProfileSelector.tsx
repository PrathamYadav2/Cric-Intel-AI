import { CheckCircle2, Plus, Search, UserCheck, Users } from 'lucide-react';
import { useEffect, useState } from 'react';
import type { CoachFilterParams, CoachingProfileOut, CoachingProfilePayload } from '../../api/coachingApi';
import { fetchPlayers } from '../../api/dashboardApi';
import type {
  CanonicalFormat,
  CompetitionCoverageItem,
  FormatCoverageItem,
  GenderParam,
  PlayerSummary,
  ScopeParam,
  SeasonCoverageItem,
} from '../../types/api';
import { PlayerAvatar } from '../common/PlayerAvatar';
import { CoachSectionFrame, EpistemicBadge, InlineConfirmButton } from './CoachShared';

const QUICK_COHORT_PRESETS: Array<{ label: string; player: PlayerSummary; filters: CoachFilterParams }> = [
  {
    label: "V Kohli (Men's T20I)",
    player: {
      player_id: 'ba607b88',
      name: 'V Kohli',
      unique_name: 'V Kohli',
      is_ipl_player: true,
      has_male_matches: true,
      has_female_matches: false,
      has_international_matches: true,
      aliases: ['V Kohli'],
    },
    filters: { scope: 'universal', canonicalFormat: 'T20I', gender: 'male' },
  },
  {
    label: "A Zampa (Men's T20I)",
    player: {
      player_id: '14f96089',
      name: 'A Zampa',
      unique_name: 'A Zampa',
      is_ipl_player: true,
      has_male_matches: true,
      has_female_matches: false,
      has_international_matches: true,
      aliases: ['A Zampa'],
    },
    filters: { scope: 'universal', canonicalFormat: 'T20I', gender: 'male' },
  },
  {
    label: "EA Perry (Women's T20I)",
    player: {
      player_id: 'be150fc8',
      name: 'EA Perry',
      unique_name: 'EA Perry',
      is_ipl_player: false,
      has_male_matches: false,
      has_female_matches: true,
      has_international_matches: true,
      aliases: ['EA Perry'],
    },
    filters: { scope: 'universal', canonicalFormat: 'T20I', gender: 'female' },
  },
  {
    label: "BL Mooney (Women's Hundred 5b)",
    player: {
      player_id: '52d1dbc8',
      name: 'BL Mooney',
      unique_name: 'BL Mooney',
      is_ipl_player: false,
      has_male_matches: false,
      has_female_matches: true,
      has_international_matches: true,
      aliases: ['BL Mooney'],
    },
    filters: { scope: 'universal', canonicalFormat: 'Hundred', gender: 'female' },
  },
  {
    label: "BA Stokes (Men's Test)",
    player: {
      player_id: 'e087956b',
      name: 'BA Stokes',
      unique_name: 'BA Stokes',
      is_ipl_player: true,
      has_male_matches: true,
      has_female_matches: false,
      has_international_matches: true,
      aliases: ['BA Stokes'],
    },
    filters: { scope: 'universal', canonicalFormat: 'Test', gender: 'male' },
  },
];

export function CoachProfileSelector({
  selectedPlayerId,
  selectedPlayerName,
  filters,
  formats,
  competitions,
  seasons,
  profiles,
  activeProfileId,
  profileBusy,
  profileNotice,
  onSelectPlayer,
  onApplyPreset,
  onChangeFilters,
  onSelectProfile,
  onSaveProfile,
  onDeleteProfile,
}: {
  selectedPlayerId: string;
  selectedPlayerName?: string;
  filters: CoachFilterParams;
  formats: FormatCoverageItem[];
  competitions: CompetitionCoverageItem[];
  seasons: SeasonCoverageItem[];
  profiles: CoachingProfileOut[];
  activeProfileId?: number;
  profileBusy: boolean;
  profileNotice?: string | null;
  onSelectPlayer: (player: PlayerSummary) => void;
  onApplyPreset: (player: PlayerSummary, filters: CoachFilterParams) => void;
  onChangeFilters: (next: CoachFilterParams) => void;
  onSelectProfile: (profileId?: number) => void;
  onSaveProfile: (payload: CoachingProfilePayload) => Promise<void>;
  onDeleteProfile: (profileId: number) => Promise<void>;
}) {
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<PlayerSummary[]>([]);
  const [searching, setSearching] = useState(false);

  // Manual profile form state
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<number | undefined>(undefined);
  const [profileName, setProfileName] = useState('');
  const [preferredFormat, setPreferredFormat] = useState<string>(filters.canonicalFormat ?? 'T20I');
  const [gender, setGender] = useState<GenderParam | ''>(filters.gender ?? 'male');
  const [selfRole, setSelfRole] = useState<'batter' | 'bowler' | 'all_rounder' | 'wicketkeeper_batter' | ''>('batter');
  const [battingHand, setBattingHand] = useState<'right' | 'left' | ''>('right');
  const [bowlingStyle, setBowlingStyle] = useState('');
  const [weeklyHours, setWeeklyHours] = useState('6');
  const [constraintsNotes, setConstraintsNotes] = useState('');
  const [formError, setFormError] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);

  useEffect(() => {
    const q = searchQuery.trim();
    if (q.length < 2) {
      setSearchResults([]);
      return;
    }
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      setSearching(true);
      try {
        const res = await fetchPlayers(
          { q, scope: filters.scope ?? 'universal', gender: filters.gender, pageSize: 8 },
          controller.signal,
        );
        setSearchResults(res.data);
      } catch {
        if (!controller.signal.aborted) setSearchResults([]);
      } finally {
        if (!controller.signal.aborted) setSearching(false);
      }
    }, 220);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [searchQuery, filters.scope, filters.gender]);

  const activeProfile = profiles.find((p) => p.id === activeProfileId);

  function openNewProfileForm() {
    setEditingId(undefined);
    setProfileName(selectedPlayerName ? `${selectedPlayerName} Coach Profile` : '');
    setPreferredFormat(filters.canonicalFormat ?? 'T20I');
    setGender(filters.gender ?? 'male');
    setSelfRole('batter');
    setBattingHand('right');
    setBowlingStyle('');
    setWeeklyHours('6');
    setConstraintsNotes('');
    setFormError(null);
    setShowForm(true);
  }

  function openEditProfileForm(p: CoachingProfileOut) {
    setEditingId(p.id);
    setProfileName(p.profile_name);
    setPreferredFormat(p.preferred_format ?? 'T20I');
    setGender((p.gender as GenderParam) ?? '');
    setSelfRole((p.self_reported_role as 'batter') ?? '');
    setBattingHand((p.batting_hand as 'right') ?? '');
    setBowlingStyle(p.bowling_style ?? '');
    setWeeklyHours(p.weekly_practice_hours != null ? String(p.weekly_practice_hours) : '');
    setConstraintsNotes(p.constraints_notes ?? '');
    setFormError(null);
    setShowForm(true);
  }

  async function handleSubmitProfile(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = profileName.trim();
    if (!trimmed) {
      setFormError('Profile name is required.');
      return;
    }
    const parsedHours = weeklyHours.trim() === '' ? undefined : Number(weeklyHours);
    if (parsedHours !== undefined && (Number.isNaN(parsedHours) || parsedHours < 0 || parsedHours > 60)) {
      setFormError('Weekly practice hours must be between 0 and 60.');
      return;
    }
    setFormError(null);
    await onSaveProfile({
      profile_id: editingId,
      profile_name: trimmed,
      linked_player_id: selectedPlayerId || undefined,
      preferred_format: preferredFormat || undefined,
      gender: (gender || undefined) as GenderParam | undefined,
      self_reported_role: (selfRole || undefined) as CoachingProfilePayload['self_reported_role'],
      batting_hand: (battingHand || undefined) as CoachingProfilePayload['batting_hand'],
      bowling_style: bowlingStyle.trim() || undefined,
      weekly_practice_hours: parsedHours,
      constraints_notes: constraintsNotes.trim() || undefined,
    });
    setShowForm(false);
  }

  const formatOptions: string[] =
    formats.length > 0
      ? formats.map((f) => f.canonical_format)
      : ['T20I', 'T20', 'ODI', 'Test', 'Hundred', 'First-Class', 'List-A'];

  return (
    <CoachSectionFrame
      id="coach-profile-section"
      title="Player Selection, Cohort Filters & Manual Coaching Profile"
      subtitle="Select any cricketer across universal Men's and Women's cohorts or store manual self-reported training traits separately from detected match telemetry."
      badge={<EpistemicBadge kind="manual" label="Registry + Manual Profile" />}
      actions={
        <button
          type="button"
          onClick={openNewProfileForm}
          className="inline-flex items-center gap-1.5 rounded-xl border border-electric-400/35 bg-electric-500/15 px-3 py-1.5 text-xs font-semibold text-electric-200 hover:bg-electric-500/25 transition"
        >
          <Plus className="h-3.5 w-3.5" />
          New Manual Profile
        </button>
      }
    >
      {/* Quick Verified Presets */}
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="text-[11px] uppercase tracking-wider text-slate-400 mr-1">Verified Cohorts:</span>
        {QUICK_COHORT_PRESETS.map((preset) => {
          const isActive =
            selectedPlayerId === preset.player.player_id &&
            filters.canonicalFormat === preset.filters.canonicalFormat &&
            filters.gender === preset.filters.gender;
          return (
            <button
              key={preset.label}
              type="button"
              onClick={() => onApplyPreset(preset.player, preset.filters)}
              className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                isActive
                  ? 'border-electric-400 bg-electric-500/20 text-white'
                  : 'border-sky-400/15 bg-navy-950/70 text-slate-300 hover:border-sky-400/35 hover:text-white'
              }`}
            >
              {preset.label}
            </button>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Left: Player Search + Cohort Filters */}
        <div className="lg:col-span-7 space-y-3 cric-panel p-4">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <PlayerAvatar playerId={selectedPlayerId} name={selectedPlayerName || selectedPlayerId} size="md" />
              <div className="min-w-0">
                <div className="text-sm font-semibold text-white truncate">
                  {selectedPlayerName || selectedPlayerId}
                </div>
                <div className="text-[11px] text-slate-400 tabular-nums-mono">
                  ID: {selectedPlayerId} • Cohort: {filters.canonicalFormat || filters.formatGroup || 'IPL T20'} (
                  {filters.gender ?? 'all'})
                  {filters.canonicalFormat === 'Hundred' && ' • 5-ball overs'}
                </div>
              </div>
            </div>
            <EpistemicBadge kind="measured" label="Player Registry" />
          </div>

          <div className="relative">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search any cricketer by name (e.g. Kohli, Perry, Zampa, Mooney, Stokes)..."
              aria-label="Search cricket player for personal coaching"
              className="cric-input w-full pl-9 text-xs"
            />
            {(searchResults.length > 0 || searching) && (
              <div className="mt-1.5 rounded-xl border border-sky-400/20 bg-navy-950 divide-y divide-sky-400/10 max-h-52 overflow-y-auto">
                {searching && <div className="px-3 py-2 text-xs text-slate-400">Searching player registry...</div>}
                {searchResults.map((p) => (
                  <button
                    key={p.player_id}
                    type="button"
                    onClick={() => {
                      onSelectPlayer(p);
                      setSearchQuery('');
                      setSearchResults([]);
                    }}
                    className="w-full px-3 py-2 text-left flex items-center justify-between gap-2 hover:bg-navy-800/80 transition"
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      <PlayerAvatar playerId={p.player_id} name={p.name} size="sm" />
                      <div className="min-w-0">
                        <div className="text-xs font-medium text-white truncate">{p.name}</div>
                        <div className="text-[10px] text-slate-400 truncate">
                          {p.has_female_matches ? "Women's" : ''}
                          {p.has_male_matches && p.has_female_matches ? ' / ' : ''}
                          {p.has_male_matches ? "Men's" : ''} • {p.player_id}
                        </div>
                      </div>
                    </div>
                    <span className="text-[10px] text-sky-300 shrink-0">Select</span>
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Universal Format / Gender / Competition / Season Controls */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 pt-1">
            <label className="space-y-1 text-[11px] text-slate-400">
              <span>Scope</span>
              <select
                aria-label="Dataset Scope"
                value={filters.scope ?? 'universal'}
                onChange={(e) => {
                  const nextScope = e.target.value as ScopeParam;
                  onChangeFilters({
                    ...filters,
                    scope: nextScope,
                    canonicalFormat: nextScope === 'ipl' ? undefined : filters.canonicalFormat ?? 'T20I',
                    gender: nextScope === 'ipl' ? 'male' : filters.gender,
                  });
                }}
                className="cric-select w-full"
              >
                <option value="universal">Universal (All)</option>
                <option value="ipl">IPL Baseline</option>
              </select>
            </label>

            <label className="space-y-1 text-[11px] text-slate-400">
              <span>Format</span>
              <select
                aria-label="Cricket Format"
                value={filters.canonicalFormat ?? 'T20'}
                disabled={filters.scope === 'ipl'}
                onChange={(e) =>
                  onChangeFilters({
                    ...filters,
                    scope: 'universal',
                    canonicalFormat: e.target.value as CanonicalFormat,
                  })
                }
                className="cric-select w-full disabled:opacity-50"
              >
                {formatOptions.map((fmt) => (
                  <option key={fmt} value={fmt}>
                    {fmt === 'Hundred' ? 'Hundred (5-ball)' : fmt}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1 text-[11px] text-slate-400">
              <span>Gender Cohort</span>
              <select
                aria-label="Gender Cohort"
                value={filters.gender ?? ''}
                disabled={filters.scope === 'ipl'}
                onChange={(e) =>
                  onChangeFilters({
                    ...filters,
                    scope: 'universal',
                    gender: (e.target.value || undefined) as GenderParam | undefined,
                  })
                }
                className="cric-select w-full disabled:opacity-50"
              >
                <option value="">Auto / Single Gender</option>
                <option value="male">Men&apos;s</option>
                <option value="female">Women&apos;s</option>
              </select>
            </label>

            <label className="space-y-1 text-[11px] text-slate-400">
              <span>Season</span>
              <select
                aria-label="Season Filter"
                value={filters.season ?? ''}
                onChange={(e) =>
                  onChangeFilters({
                    ...filters,
                    season: e.target.value || undefined,
                  })
                }
                className="cric-select w-full"
              >
                <option value="">All Seasons</option>
                {seasons.slice(0, 24).map((s) => (
                  <option key={s.season} value={s.season}>
                    {s.season} ({s.matches_count})
                  </option>
                ))}
              </select>
            </label>
          </div>

          {competitions.length > 0 && filters.scope !== 'ipl' && (
            <label className="block space-y-1 text-[11px] text-slate-400">
              <span>Competition Filter (Optional)</span>
              <select
                aria-label="Competition Filter"
                value={filters.competition ?? ''}
                onChange={(e) =>
                  onChangeFilters({
                    ...filters,
                    scope: 'universal',
                    competition: e.target.value || undefined,
                  })
                }
                className="cric-select w-full"
              >
                <option value="">All Matching Competitions</option>
                {competitions.slice(0, 40).map((c) => (
                  <option key={c.competition} value={c.competition}>
                    {c.competition} ({c.formats.join('/')}, {c.genders.join('/')})
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>

        {/* Right: Saved SQLite Coaching Profiles (Manual User Inputs) */}
        <div className="lg:col-span-5 space-y-3 cric-panel p-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Users className="h-4 w-4 text-amber-300" />
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
                Personal Coaching Profiles
              </h3>
            </div>
            <EpistemicBadge kind="manual" label="User Authored" />
          </div>

          {profileNotice && (
            <div className="rounded-lg border border-emerald-400/25 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200 flex items-center gap-2">
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
              <span>{profileNotice}</span>
            </div>
          )}

          {profiles.length === 0 && !showForm ? (
            <div className="rounded-xl border border-sky-400/10 bg-navy-900/50 p-3.5 text-xs text-slate-400 space-y-2">
              <p>
                No manual coaching profiles stored yet. Add handedness, bowling arm/style, and weekly practice hours so
                they complement detected match statistics without mixing manual notes into Parquet telemetry.
              </p>
              <button
                type="button"
                onClick={openNewProfileForm}
                className="inline-flex items-center gap-1.5 rounded-lg border border-amber-400/30 bg-amber-500/10 px-2.5 py-1.5 text-xs font-medium text-amber-200 hover:bg-amber-500/20 transition"
              >
                <Plus className="h-3.5 w-3.5" />
                Create Profile for {selectedPlayerName || selectedPlayerId}
              </button>
            </div>
          ) : (
            <div className="space-y-2 max-h-52 overflow-y-auto pr-1">
              {profiles.map((p) => {
                const selected = p.id === activeProfileId;
                return (
                  <div
                    key={p.id}
                    className={`rounded-xl border p-2.5 transition ${
                      selected
                        ? 'border-amber-400/45 bg-amber-500/10'
                        : 'border-sky-400/15 bg-navy-900/60 hover:border-sky-400/30'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => onSelectProfile(selected ? undefined : p.id)}
                        className="text-left min-w-0 flex-1"
                      >
                        <div className="flex items-center gap-1.5">
                          <UserCheck className={`h-3.5 w-3.5 shrink-0 ${selected ? 'text-amber-300' : 'text-slate-400'}`} />
                          <span className="text-xs font-semibold text-white truncate">{p.profile_name}</span>
                        </div>
                        <div className="text-[11px] text-slate-400 mt-0.5">
                          Self-role: {p.self_reported_role?.replace('_', ' ') || 'unspecified'} •{' '}
                          {p.batting_hand ? `${p.batting_hand}-hand bat` : 'hand n/a'}
                          {p.bowling_style ? ` • ${p.bowling_style}` : ''}
                          {p.weekly_practice_hours != null ? ` • ${p.weekly_practice_hours}h/wk` : ''}
                        </div>
                      </button>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <button
                          type="button"
                          onClick={() => openEditProfileForm(p)}
                          className="rounded-lg border border-sky-400/20 bg-navy-800 px-2 py-1 text-[11px] text-sky-200 hover:bg-navy-700 transition"
                        >
                          Edit
                        </button>
                        <InlineConfirmButton
                          label="Delete"
                          confirmLabel="Confirm (Cascades Roadmaps)"
                          confirming={confirmDeleteId === p.id}
                          onToggleConfirm={(next) => setConfirmDeleteId(next ? p.id : null)}
                          disabled={profileBusy}
                          onConfirm={async () => {
                            await onDeleteProfile(p.id);
                            setConfirmDeleteId(null);
                          }}
                        />
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {activeProfile && (
            <div className="rounded-lg border border-amber-400/20 bg-amber-950/20 px-3 py-2 text-[11px] text-amber-100/90">
              Active manual profile: <strong className="text-amber-200">{activeProfile.profile_name}</strong>
              {activeProfile.constraints_notes ? ` — "${activeProfile.constraints_notes}"` : ''}
            </div>
          )}
        </div>
      </div>

      {/* Inline Profile Create / Edit Drawer */}
      {showForm && (
        <form onSubmit={handleSubmitProfile} className="cric-panel p-4 border-amber-400/25 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-white">
                {editingId ? 'Update Coaching Profile' : 'Create Coaching Profile'}
              </span>
              <EpistemicBadge kind="manual" label="Manual Entry Only" />
            </div>
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="text-xs text-slate-400 hover:text-white"
            >
              Close
            </button>
          </div>

          {formError && (
            <div className="rounded-lg border border-rose-400/30 bg-rose-950/30 px-3 py-2 text-xs text-rose-200">
              {formError}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Profile Name *</span>
              <input
                type="text"
                value={profileName}
                onChange={(e) => setProfileName(e.target.value)}
                placeholder="e.g. Pre-Season T20 Prep"
                className="cric-input w-full text-xs"
              />
            </label>
            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Preferred Format</span>
              <select value={preferredFormat} onChange={(e) => setPreferredFormat(e.target.value)} className="cric-select w-full">
                {formatOptions.map((fmt) => (
                  <option key={fmt} value={fmt}>
                    {fmt}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Gender Cohort</span>
              <select value={gender} onChange={(e) => setGender(e.target.value as GenderParam | '')} className="cric-select w-full">
                <option value="">Unspecified</option>
                <option value="male">Men&apos;s</option>
                <option value="female">Women&apos;s</option>
              </select>
            </label>
            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Self-Reported Role</span>
              <select
                value={selfRole}
                onChange={(e) => setSelfRole(e.target.value as typeof selfRole)}
                className="cric-select w-full"
              >
                <option value="">Unspecified</option>
                <option value="batter">Batter</option>
                <option value="bowler">Bowler</option>
                <option value="all_rounder">All-Rounder</option>
                <option value="wicketkeeper_batter">Wicketkeeper-Batter</option>
              </select>
            </label>
            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Batting Hand</span>
              <select
                value={battingHand}
                onChange={(e) => setBattingHand(e.target.value as typeof battingHand)}
                className="cric-select w-full"
              >
                <option value="">Unspecified</option>
                <option value="right">Right-Handed</option>
                <option value="left">Left-Handed</option>
              </select>
            </label>
            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Bowling Style (Manual Note)</span>
              <input
                type="text"
                value={bowlingStyle}
                onChange={(e) => setBowlingStyle(e.target.value)}
                placeholder="e.g. Right-arm leg-spin"
                className="cric-input w-full text-xs"
              />
            </label>
            <label className="space-y-1 text-[11px] text-slate-300">
              <span>Weekly Practice Hours (0–60)</span>
              <input
                type="number"
                min={0}
                max={60}
                step={0.5}
                value={weeklyHours}
                onChange={(e) => setWeeklyHours(e.target.value)}
                className="cric-input w-full text-xs"
              />
            </label>
            <label className="space-y-1 text-[11px] text-slate-300 sm:col-span-2">
              <span>Training Preferences / Notes (Non-Medical)</span>
              <input
                type="text"
                value={constraintsNotes}
                onChange={(e) => setConstraintsNotes(e.target.value)}
                placeholder="e.g. Focus on sweeping left-arm orthodox in middle overs"
                className="cric-input w-full text-xs"
              />
            </label>
          </div>

          <div className="flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="rounded-lg border border-slate-600/50 bg-navy-800 px-3 py-1.5 text-xs text-slate-300 hover:text-white"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={profileBusy}
              className="rounded-lg border border-amber-400/40 bg-amber-500/20 px-3.5 py-1.5 text-xs font-semibold text-amber-100 hover:bg-amber-500/30 disabled:opacity-50 transition"
            >
              {profileBusy ? 'Saving...' : editingId ? 'Update Profile' : 'Save Manual Profile'}
            </button>
          </div>
        </form>
      )}
    </CoachSectionFrame>
  );
}
