import { GraduationCap } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  buildCoachQueryParams,
  commitCoachingGoals,
  createOrPreviewRoadmap,
  deleteCoachingProfile,
  deleteCoachingRoadmap,
  fetchCoachingAssessment,
  fetchCoachingDrills,
  fetchCoachingPracticeProgress,
  fetchCoachingProfiles,
  fetchPracticeGoals,
  fetchPracticeSessions,
  fetchSavedRoadmaps,
  logPracticeSession,
  saveCoachingProfile,
  updateCoachingRoadmap,
  updatePracticeGoal,
  type CoachFilterParams,
  type CoachingGoalsCommitResult,
  type CoachingPracticeProgressSummary,
  type CoachingProfileOut,
  type CoachingProfilePayload,
  type CuratedDrill,
  type DevelopmentRoadmap,
  type PersonalAssessmentResponse,
  type PracticeGoalOut,
  type PracticeSessionSummary,
  type RoadmapStatus,
  type SavedCoachingRoadmapOut,
} from '../api/coachingApi';
import { fetchCompetitions, fetchFormats, fetchSeasons } from '../api/dashboardApi';
import { CoachingDrillsLibrary } from '../components/coaching/CoachingDrillsLibrary';
import { CoachingGoalsPanel } from '../components/coaching/CoachingGoalsPanel';
import { CoachProfileSelector } from '../components/coaching/CoachProfileSelector';
import { EpistemicBadge } from '../components/coaching/CoachShared';
import { DevelopmentRoadmapPanel } from '../components/coaching/DevelopmentRoadmapPanel';
import { PlayerAssessmentPanel } from '../components/coaching/PlayerAssessmentPanel';
import { PracticeIntegrationPanel } from '../components/coaching/PracticeIntegrationPanel';
import { SkillDevelopmentPanel } from '../components/coaching/SkillDevelopmentPanel';
import { CardSkeleton, EmptyStateCard, ErrorStateCard } from '../components/common/StateCards';
import type {
  CompetitionCoverageItem,
  FormatCoverageItem,
  PlayerSummary,
  SeasonCoverageItem,
} from '../types/api';

export function PersonalCoachPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialPlayer = searchParams.get('player')?.trim() || 'ba607b88';

  const [playerId, setPlayerId] = useState(initialPlayer);
  const [playerName, setPlayerName] = useState(initialPlayer === 'ba607b88' ? 'V Kohli' : initialPlayer);
  const [filters, setFilters] = useState<CoachFilterParams>({
    scope: 'universal',
    canonicalFormat: 'T20I',
    gender: 'male',
    includeCohortComparison: true,
  });

  // Reference catalogs
  const [formats, setFormats] = useState<FormatCoverageItem[]>([]);
  const [competitions, setCompetitions] = useState<CompetitionCoverageItem[]>([]);
  const [seasons, setSeasons] = useState<SeasonCoverageItem[]>([]);

  // Core data state
  const [assessment, setAssessment] = useState<PersonalAssessmentResponse | null>(null);
  const [roadmap, setRoadmap] = useState<DevelopmentRoadmap | null>(null);
  const [drills, setDrills] = useState<CuratedDrill[]>([]);
  const [profiles, setProfiles] = useState<CoachingProfileOut[]>([]);
  const [savedRoadmaps, setSavedRoadmaps] = useState<SavedCoachingRoadmapOut[]>([]);
  const [progress, setProgress] = useState<CoachingPracticeProgressSummary | null>(null);
  const [trackerGoals, setTrackerGoals] = useState<PracticeGoalOut[]>([]);
  const [trackerSessions, setTrackerSessions] = useState<PracticeSessionSummary[]>([]);

  // Async flags & mutation feedback
  const [loadingMain, setLoadingMain] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [mutationError, setMutationError] = useState<string | null>(null);
  const [profileBusy, setProfileBusy] = useState(false);
  const [profileNotice, setProfileNotice] = useState<string | null>(null);
  const [roadmapBusy, setRoadmapBusy] = useState(false);
  const [roadmapNotice, setRoadmapNotice] = useState<string | null>(null);
  const [commitBusy, setCommitBusy] = useState(false);
  const [lastCommitResult, setLastCommitResult] = useState<CoachingGoalsCommitResult | null>(null);
  const [reloadTick, setReloadTick] = useState(0);

  // Sync URL query param
  useEffect(() => {
    const cur = searchParams.get('player');
    if (cur !== playerId) {
      const next = new URLSearchParams(searchParams);
      next.set('player', playerId);
      setSearchParams(next, { replace: true });
    }
  }, [playerId, searchParams, setSearchParams]);

  // Load universal filter catalogs & 22 drills
  useEffect(() => {
    const controller = new AbortController();
    Promise.allSettled([
      fetchFormats(true, filters.gender, controller.signal),
      fetchCompetitions({ canonicalFormat: filters.canonicalFormat, gender: filters.gender, pageSize: 40 }, controller.signal),
      fetchSeasons(
        {
          scope: filters.scope ?? 'universal',
          canonicalFormat: filters.canonicalFormat,
          gender: filters.gender,
          includeDomestic: filters.includeDomestic ?? true,
        },
        controller.signal,
      ),
      fetchCoachingDrills({}, controller.signal),
    ]).then(([fRes, cRes, sRes, dRes]) => {
      if (controller.signal.aborted) return;
      if (fRes.status === 'fulfilled') setFormats(fRes.value.data);
      if (cRes.status === 'fulfilled') setCompetitions(cRes.value.data);
      if (sRes.status === 'fulfilled') setSeasons(sRes.value.data);
      if (dRes.status === 'fulfilled') setDrills(dRes.value.data);
    });
    return () => controller.abort();
  }, [filters.canonicalFormat, filters.gender]);

  // Load assessment + roadmap preview + SQLite workspace state
  useEffect(() => {
    const controller = new AbortController();
    setLoadingMain(true);
    setErrorMsg(null);
    setMutationError(null);

    const queryParams = buildCoachQueryParams(filters);

    Promise.all([
      fetchCoachingAssessment(playerId, filters, controller.signal),
      createOrPreviewRoadmap(
        {
          player_id: playerId,
          profile_id: filters.profileId,
          persist: false,
          include_cohort_comparison: filters.includeCohortComparison ?? true,
          include_practice_alignment: true,
          ...queryParams,
        },
        controller.signal,
      ),
      fetchCoachingProfiles(undefined, controller.signal),
      fetchSavedRoadmaps({}, controller.signal),
      fetchCoachingPracticeProgress(controller.signal),
      fetchPracticeGoals({}, controller.signal),
      fetchPracticeSessions({}, controller.signal),
    ])
      .then(([aRes, rRes, profRes, rmRes, progRes, gRes, sRes]) => {
        if (controller.signal.aborted) return;
        setAssessment(aRes.data);
        setPlayerName(aRes.data.player_name);
        setRoadmap(rRes.data.roadmap);
        setProfiles(profRes.data);
        setSavedRoadmaps(rmRes.data);
        setProgress(progRes.data);
        setTrackerGoals(gRes.data);
        setTrackerSessions(sRes.data);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        const msg = err instanceof Error ? err.message : 'Unable to load Personal Cricket Coach assessment.';
        setErrorMsg(msg);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingMain(false);
      });

    return () => controller.abort();
  }, [playerId, filters, reloadTick]);

  const drillsById = useMemo(() => {
    const map: Record<string, CuratedDrill> = {};
    for (const d of drills) map[d.drill_id] = d;
    if (roadmap) {
      for (const d of roadmap.recommended_drills) map[d.drill_id] = d;
    }
    return map;
  }, [drills, roadmap]);

  const evidenceDrillIds = useMemo(() => {
    const set = new Set<string>();
    if (!roadmap) return set;
    for (const ps of roadmap.priority_skills) {
      if (ps.advice_type === 'evidence_backed') {
        for (const id of ps.recommended_drill_ids) set.add(id);
      }
    }
    return set;
  }, [roadmap]);

  async function refreshTrackerAndWorkspace() {
    const [profRes, rmRes, progRes, gRes, sRes] = await Promise.all([
      fetchCoachingProfiles(),
      fetchSavedRoadmaps(),
      fetchCoachingPracticeProgress(),
      fetchPracticeGoals(),
      fetchPracticeSessions(),
    ]);
    setProfiles(profRes.data);
    setSavedRoadmaps(rmRes.data);
    setProgress(progRes.data);
    setTrackerGoals(gRes.data);
    setTrackerSessions(sRes.data);
  }

  function handleSelectPlayer(p: PlayerSummary) {
    setLastCommitResult(null);
    setProfileNotice(null);
    setRoadmapNotice(null);
    setPlayerName(p.name);
    if (p.has_female_matches && !p.has_male_matches) {
      setFilters((prev) => ({ ...prev, scope: 'universal', gender: 'female' }));
    } else if (p.has_male_matches && !p.has_female_matches) {
      setFilters((prev) => ({ ...prev, scope: 'universal', gender: 'male' }));
    }
    setPlayerId(p.player_id);
  }

  function handleApplyPreset(p: PlayerSummary, nextFilters: CoachFilterParams) {
    setLastCommitResult(null);
    setProfileNotice(null);
    setRoadmapNotice(null);
    setPlayerName(p.name);
    setFilters((prev) => ({ ...nextFilters, profileId: prev.profileId, includeCohortComparison: true }));
    setPlayerId(p.player_id);
  }

  async function handleSaveProfile(payload: CoachingProfilePayload) {
    setProfileBusy(true);
    setMutationError(null);
    try {
      const res = await saveCoachingProfile(payload);
      await refreshTrackerAndWorkspace();
      setFilters((prev) => ({ ...prev, profileId: res.data.id }));
      setProfileNotice(
        res.data.created
          ? `Saved manual profile '${res.data.profile_name}'.`
          : `Updated manual profile '${res.data.profile_name}'.`,
      );
    } catch (err) {
      setMutationError(err instanceof Error ? err.message : 'Failed to save coaching profile.');
    } finally {
      setProfileBusy(false);
    }
  }

  async function handleDeleteProfile(profileId: number) {
    setProfileBusy(true);
    setMutationError(null);
    try {
      await deleteCoachingProfile(profileId);
      if (filters.profileId === profileId) {
        setFilters((prev) => ({ ...prev, profileId: undefined }));
      }
      await refreshTrackerAndWorkspace();
      setProfileNotice('Deleted profile and any profile-owned coaching roadmaps.');
    } catch (err) {
      setMutationError(err instanceof Error ? err.message : 'Failed to delete coaching profile.');
    } finally {
      setProfileBusy(false);
    }
  }

  async function handleSaveRoadmap(refreshExisting: boolean) {
    setRoadmapBusy(true);
    setMutationError(null);
    try {
      const res = await createOrPreviewRoadmap({
        player_id: playerId,
        profile_id: filters.profileId,
        persist: true,
        refresh_existing: refreshExisting,
        include_cohort_comparison: filters.includeCohortComparison ?? true,
        include_practice_alignment: true,
        ...buildCoachQueryParams(filters),
      });
      setRoadmap(res.data.roadmap);
      await refreshTrackerAndWorkspace();
      setRoadmapNotice(
        res.data.duplicate_prevented
          ? 'Active roadmap already exists for this player and cohort (duplicate prevented).'
          : refreshExisting
            ? 'Refreshed active development roadmap in SQLite.'
            : 'Saved new development roadmap to SQLite.',
      );
    } catch (err) {
      setMutationError(err instanceof Error ? err.message : 'Failed to persist coaching roadmap.');
    } finally {
      setRoadmapBusy(false);
    }
  }

  async function handleUpdateRoadmapStatus(roadmapId: number, status: RoadmapStatus) {
    setRoadmapBusy(true);
    setMutationError(null);
    try {
      await updateCoachingRoadmap(roadmapId, { status });
      await refreshTrackerAndWorkspace();
      setRoadmapNotice(`Updated roadmap #${roadmapId} status to ${status}.`);
    } catch (err) {
      setMutationError(err instanceof Error ? err.message : 'Failed to update roadmap status.');
    } finally {
      setRoadmapBusy(false);
    }
  }

  async function handleUpdateMilestoneStatus(
    roadmapId: number,
    milestoneId: string,
    nextStatus: 'pending' | 'in_progress' | 'completed',
  ) {
    setRoadmapBusy(true);
    setMutationError(null);
    try {
      await updateCoachingRoadmap(roadmapId, { milestone_updates: { [milestoneId]: nextStatus } });
      await refreshTrackerAndWorkspace();
      setRoadmapNotice(`Updated milestone '${milestoneId}' to ${nextStatus}.`);
    } catch (err) {
      setMutationError(err instanceof Error ? err.message : 'Failed to update milestone status.');
    } finally {
      setRoadmapBusy(false);
    }
  }

  async function handleDeleteRoadmap(roadmapId: number) {
    setRoadmapBusy(true);
    setMutationError(null);
    try {
      await deleteCoachingRoadmap(roadmapId);
      await refreshTrackerAndWorkspace();
      setRoadmapNotice(`Deleted roadmap #${roadmapId}.`);
    } catch (err) {
      setMutationError(err instanceof Error ? err.message : 'Failed to delete coaching roadmap.');
    } finally {
      setRoadmapBusy(false);
    }
  }

  async function handleCommitGoals(goalIds: string[], includeStarterEntries: boolean) {
    setCommitBusy(true);
    setMutationError(null);
    try {
      const activeRoadmap = savedRoadmaps.find(
        (r) => r.linked_player_id === playerId && r.status === 'active',
      );
      const res = await commitCoachingGoals({
        player_id: playerId,
        roadmap_id: activeRoadmap?.id,
        goal_ids: goalIds,
        log_starter_practice_entries: includeStarterEntries,
        ...buildCoachQueryParams(filters),
      });
      setLastCommitResult(res.data);
      const freshAssessment = await fetchCoachingAssessment(playerId, filters);
      setAssessment(freshAssessment.data);
      await refreshTrackerAndWorkspace();
    } catch (err) {
      setMutationError(err instanceof Error ? err.message : 'Failed to commit goals to Practice Tracker.');
    } finally {
      setCommitBusy(false);
    }
  }

  async function handleLogDrillSession(
    drill: CuratedDrill,
    targetReps: number,
    actualReps: number,
    rating: number,
  ) {
    setMutationError(null);
    try {
      await logPracticeSession({
        session_date: new Date().toISOString().slice(0, 10),
        session_type: `${drill.skill_category}_nets`,
        duration_minutes: 30,
        match_format: filters.canonicalFormat ?? 'T20',
        notes: `Logged from Personal Coach Drill Library (${drill.drill_id})`,
        entries: [
          {
            skill_category: drill.skill_category,
            drill_name: drill.title,
            target: targetReps,
            actual: actualReps,
            unit: 'balls',
            rating,
          },
        ],
      });
      await refreshTrackerAndWorkspace();
      const freshAssessment = await fetchCoachingAssessment(playerId, filters);
      setAssessment(freshAssessment.data);
    } catch (err) {
      setMutationError(err instanceof Error ? err.message : 'Failed to log practice session.');
    }
  }

  async function handleUpdateGoalProgress(
    goal: PracticeGoalOut,
    currentValue: number,
    status: 'active' | 'completed' | 'paused' | 'archived',
  ) {
    setMutationError(null);
    try {
      await updatePracticeGoal(goal.id, {
        title: goal.title,
        description: goal.description,
        goal_category: goal.goal_category,
        target_value: goal.target_value,
        current_value: currentValue,
        unit: goal.unit,
        start_date: goal.start_date,
        target_date: goal.target_date,
        status,
      });
      await refreshTrackerAndWorkspace();
      const freshAssessment = await fetchCoachingAssessment(playerId, filters);
      setAssessment(freshAssessment.data);
    } catch (err) {
      setMutationError(err instanceof Error ? err.message : 'Failed to update Practice Tracker goal.');
    }
  }

  return (
    <div className="space-y-5 pb-10">
      {/* Header Banner */}
      <header className="cric-card p-5 sm:p-6 bg-gradient-to-br from-navy-900 via-navy-900 to-navy-950 border-sky-400/20">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-electric-500/20 border border-electric-400/30 text-electric-300">
                <GraduationCap className="h-4 w-4" />
              </span>
              <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight">
                Personal Cricket Coach
              </h1>
              <EpistemicBadge kind="recommendation" label="Non-Medical • No Video Guesswork" />
            </div>
            <p className="text-xs sm:text-sm text-slate-300 max-w-3xl leading-relaxed">
              Universal format- and gender-isolated coaching intelligence across Test, ODI, T20I, T20, 5-ball Hundred,
              First-Class, and List-A, paired with SQLite coaching profiles, roadmaps, and Module 8 Practice Tracker goals.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <EpistemicBadge kind="measured" />
            <EpistemicBadge kind="inference" />
            <EpistemicBadge kind="manual" />
          </div>
        </div>
      </header>

      {/* Section A: Player Selection, Cohort Filters & Manual Profile */}
      <CoachProfileSelector
        selectedPlayerId={playerId}
        selectedPlayerName={playerName}
        filters={filters}
        formats={formats}
        competitions={competitions}
        seasons={seasons}
        profiles={profiles}
        activeProfileId={filters.profileId}
        profileBusy={profileBusy}
        profileNotice={profileNotice}
        onSelectPlayer={handleSelectPlayer}
        onApplyPreset={handleApplyPreset}
        onChangeFilters={(next) => {
          setLastCommitResult(null);
          setFilters(next);
        }}
        onSelectProfile={(pid) => setFilters((prev) => ({ ...prev, profileId: pid }))}
        onSaveProfile={handleSaveProfile}
        onDeleteProfile={handleDeleteProfile}
      />

      {mutationError && (
        <ErrorStateCard
          title="Coaching Action Failed"
          message={mutationError}
          onRetry={() => setMutationError(null)}
        />
      )}

      {loadingMain ? (
        <div className="space-y-4">
          <CardSkeleton rows={5} heightClass="h-56" />
          <CardSkeleton rows={4} heightClass="h-44" />
        </div>
      ) : errorMsg ? (
        <ErrorStateCard
          title="Unable to Load Player Coaching Dossier"
          message={errorMsg}
          onRetry={() => setReloadTick((t) => t + 1)}
        />
      ) : !assessment || !roadmap ? (
        <EmptyStateCard
          title="Select a Player & Format Cohort"
          message="Choose a player and supported cricket format above to inspect measured batting/bowling/fielding stats, priority skills, and goals."
        />
      ) : (
        <div className="space-y-5">
          {/* Section B: Assessment */}
          <PlayerAssessmentPanel assessment={assessment} />

          {/* Section C (part 1): Priority Skills */}
          <SkillDevelopmentPanel
            prioritySkills={roadmap.priority_skills}
            drillsById={drillsById}
            onSelectDrillToLog={(d) => handleLogDrillSession(d, 24, 20, 4)}
          />

          {/* Section D: Short-Term & Long-Term Goals */}
          <CoachingGoalsPanel
            milestones={roadmap.measurable_milestones}
            suppressedReason={roadmap.suppressed_reason}
            dataStatus={roadmap.data_status}
            committedGoals={trackerGoals}
            commitBusy={commitBusy}
            lastCommitResult={lastCommitResult}
            onCommitGoals={handleCommitGoals}
          />

          {/* Section E: Development Roadmap & Saved Roadmaps */}
          <DevelopmentRoadmapPanel
            roadmap={roadmap}
            savedRoadmaps={savedRoadmaps}
            roadmapBusy={roadmapBusy}
            roadmapNotice={roadmapNotice}
            onSaveRoadmap={handleSaveRoadmap}
            onUpdateRoadmapStatus={handleUpdateRoadmapStatus}
            onUpdateMilestoneStatus={handleUpdateMilestoneStatus}
            onDeleteRoadmap={handleDeleteRoadmap}
          />

          {/* Section C (part 2): Full 22-Drill Interactive Catalog */}
          <CoachingDrillsLibrary
            drills={drills}
            evidenceDrillIds={evidenceDrillIds}
            detectedRole={assessment.role_classification.role}
            onLogDrillSession={handleLogDrillSession}
          />

          {/* Section F: Module 8 Practice Tracker Integration */}
          <PracticeIntegrationPanel
            progress={progress}
            reassessment={assessment.practice_reassessment}
            goals={trackerGoals}
            sessions={trackerSessions}
            onUpdateGoalProgress={handleUpdateGoalProgress}
          />
        </div>
      )}
    </div>
  );
}
