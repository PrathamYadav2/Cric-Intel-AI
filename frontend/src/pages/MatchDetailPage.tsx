import { useCallback, useEffect, useState } from 'react';
import { BarChart3, ClipboardList, ListOrdered } from 'lucide-react';
import { useParams, useSearchParams } from 'react-router-dom';
import { fetchMatchDetail, fetchMatchScorecard } from '../api/dashboardApi';
import {
  fetchLiveMatchDetail,
  fetchLiveMatchScorecard,
  isLiveProviderMatchId,
} from '../api/liveApi';
import { CardSkeleton, EmptyStateCard, ErrorStateCard } from '../components/common/StateCards';
import { BallByBallCentre } from '../components/matchCentre/BallByBallCentre';
import { InningsScorecardView } from '../components/matchCentre/InningsScorecardView';
import { LiveMatchDetailView } from '../components/matchCentre/LiveMatchDetailView';
import { MatchAnalyticsPanel } from '../components/matchCentre/MatchAnalyticsPanel';
import { MatchHeaderBanner } from '../components/matchCentre/MatchHeaderBanner';
import { DEFAULT_LIVE_POLL_INTERVAL_MS, useLivePolling } from '../hooks/useLivePolling';
import type {
  LiveMatchDetail,
  LiveScorecardData,
  MatchCentreTab,
  MatchDetail,
  MatchScorecard,
} from '../types/api';

function parseReturnTab(raw: string | null, defaultTab: MatchCentreTab): MatchCentreTab {
  if (raw === 'live' || raw === 'recent' || raw === 'upcoming' || raw === 'historical') {
    return raw;
  }
  return defaultTab;
}

export function MatchDetailPage() {
  const { matchId } = useParams<{ matchId: string }>();
  const [searchParams] = useSearchParams();
  const scope = searchParams.get('scope') ?? undefined;
  const isLiveMatch = isLiveProviderMatchId(matchId);
  const returnTab = parseReturnTab(
    searchParams.get('tab'),
    isLiveMatch ? 'live' : 'historical',
  );

  // Historical Cricsheet detail state
  const [detail, setDetail] = useState<MatchDetail | null>(null);
  const [scorecard, setScorecard] = useState<MatchScorecard | null>(null);
  const [selectedInningsNum, setSelectedInningsNum] = useState<number>(1);
  const [activeTab, setActiveTab] = useState<'scorecard' | 'ball-by-ball' | 'analytics'>('scorecard');

  // Live / Recent / Upcoming detail state
  const [liveDetail, setLiveDetail] = useState<LiveMatchDetail | null>(null);
  const [liveScorecard, setLiveScorecard] = useState<LiveScorecardData | null>(null);
  const [liveRefreshing, setLiveRefreshing] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadNonce, setReloadNonce] = useState(0);

  const loadLiveDetail = useCallback(
    async (
      id: string,
      { forceRefresh = false, silent = false }: { forceRefresh?: boolean; silent?: boolean } = {},
      signal?: AbortSignal,
    ) => {
      if (!silent) {
        setLoading(true);
      } else {
        setLiveRefreshing(true);
      }
      setError(null);
      try {
        const [dRes, sRes] = await Promise.all([
          fetchLiveMatchDetail(id, forceRefresh, signal),
          fetchLiveMatchScorecard(id, forceRefresh, signal),
        ]);
        setLiveDetail(dRes.data);
        setLiveScorecard(sRes.data);
      } catch (err: unknown) {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setError(err instanceof Error ? err.message : 'Unable to load live match details');
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
          setLiveRefreshing(false);
        }
      }
    },
    [],
  );

  useEffect(() => {
    if (!matchId) return undefined;
    const controller = new AbortController();

    if (isLiveMatch) {
      setDetail(null);
      setScorecard(null);
      void loadLiveDetail(matchId, { forceRefresh: false }, controller.signal);
      return () => controller.abort();
    }

    setLiveDetail(null);
    setLiveScorecard(null);
    setLoading(true);
    setError(null);

    Promise.all([
      fetchMatchDetail(matchId, scope, controller.signal),
      fetchMatchScorecard(matchId, scope, controller.signal),
    ])
      .then(([dRes, sRes]) => {
        setDetail(dRes.data);
        setScorecard(sRes.data);
        setSelectedInningsNum(sRes.data.innings[0]?.innings_number ?? 1);
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setError(err instanceof Error ? err.message : 'Unable to load match details');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [matchId, isLiveMatch, scope, reloadNonce, loadLiveDetail]);

  const shouldPollDetail = Boolean(
    isLiveMatch &&
      liveDetail &&
      (liveDetail.status === 'live' || liveDetail.status === 'innings_break'),
  );

  useLivePolling(
    () => {
      if (matchId && shouldPollDetail) {
        void loadLiveDetail(matchId, { forceRefresh: false, silent: true });
      }
    },
    {
      enabled: shouldPollDetail,
      intervalMs: DEFAULT_LIVE_POLL_INTERVAL_MS,
    },
  );

  if (loading) {
    return (
      <div className="space-y-4">
        <CardSkeleton rows={5} heightClass="h-64" />
        <CardSkeleton rows={6} heightClass="h-96" />
      </div>
    );
  }

  if (isLiveMatch) {
    if (error || !liveDetail) {
      return (
        <ErrorStateCard
          title="Live match details unavailable"
          message={error || `Match '${matchId}' could not be loaded.`}
          onRetry={() => setReloadNonce((n) => n + 1)}
        />
      );
    }

    return (
      <LiveMatchDetailView
        detail={liveDetail}
        scorecard={liveScorecard}
        returnTab={returnTab}
        refreshing={liveRefreshing}
        onRefresh={() => {
          if (matchId) {
            void loadLiveDetail(matchId, { forceRefresh: true, silent: true });
          }
        }}
      />
    );
  }

  if (error || !detail) {
    return (
      <ErrorStateCard
        title="Match details unavailable"
        message={error || `Match '${matchId}' could not be loaded.`}
        onRetry={() => setReloadNonce((n) => n + 1)}
      />
    );
  }

  const inningsList = scorecard?.innings ?? [];
  const activeInnings =
    inningsList.find((inn) => inn.innings_number === selectedInningsNum) ?? inningsList[0] ?? null;

  return (
    <div className="space-y-5">
      {/* Match Header */}
      <MatchHeaderBanner detail={detail} scorecard={scorecard} />

      {/* Innings Switcher + Section Tabs */}
      {inningsList.length > 0 && (
        <div className="cric-card p-3 sm:px-5 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          {/* Innings Navigation */}
          <div className="flex flex-wrap items-center gap-1.5" role="tablist" aria-label="Innings navigation">
            {inningsList.map((inn) => {
              const active = activeInnings?.innings_number === inn.innings_number;
              return (
                <button
                  key={inn.innings_number}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setSelectedInningsNum(inn.innings_number)}
                  className={`rounded-xl px-3 py-1.5 text-xs font-semibold border transition ${
                    active
                      ? 'border-sky-400/50 bg-electric-600/30 text-sky-100'
                      : 'border-sky-400/15 bg-navy-950 text-slate-400 hover:text-white'
                  }`}
                >
                  {inn.is_super_over ? 'Super Over' : `Inn ${inn.innings_number}`} ·{' '}
                  {inn.batting_team_name} ({inn.total_runs}/{inn.total_wickets})
                </button>
              );
            })}
          </div>

          {/* View Tabs */}
          <div className="inline-flex rounded-xl border border-sky-400/20 bg-navy-950 p-1 self-start lg:self-auto">
            {(
              [
                { id: 'scorecard', label: 'Scorecard', icon: ClipboardList },
                { id: 'ball-by-ball', label: 'Ball-by-Ball & FOW', icon: ListOrdered },
                { id: 'analytics', label: 'Match Analytics', icon: BarChart3 },
              ] as const
            ).map((tab) => {
              const Icon = tab.icon;
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                    active
                      ? 'bg-electric-600/35 text-sky-200 border border-sky-400/35'
                      : 'text-slate-400 hover:text-slate-200 border border-transparent'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {tab.label}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Active Innings View */}
      {!activeInnings ? (
        <EmptyStateCard
          title="No innings scorecard recorded"
          message="This fixture has no recorded innings data (e.g., abandoned without a ball bowled)."
        />
      ) : activeTab === 'scorecard' ? (
        <InningsScorecardView innings={activeInnings} ballsPerOver={detail.balls_per_over} />
      ) : activeTab === 'ball-by-ball' ? (
        <BallByBallCentre
          innings={activeInnings}
          ballsPerOver={detail.balls_per_over}
          canonicalFormat={detail.canonical_format}
        />
      ) : (
        <MatchAnalyticsPanel detail={detail} innings={activeInnings} allInnings={inningsList} />
      )}
    </div>
  );
}
