import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/layout/AppShell';
import { NAV_ROUTES } from './config/navigation';
import { FiltersProvider } from './context/FiltersContext';
import { DashboardPage } from './pages/DashboardPage';
import { DecisionExplainerPage } from './pages/DecisionExplainerPage';
import { MatchCentrePage } from './pages/MatchCentrePage';
import { MatchDetailPage } from './pages/MatchDetailPage';
import { ModulePlaceholderPage } from './pages/ModulePlaceholderPage';
import { PersonalCoachPage } from './pages/PersonalCoachPage';
import { PlayerIntelligencePage } from './pages/PlayerIntelligencePage';
import { PracticeTrackerPage } from './pages/PracticeTrackerPage';
import { TacticalLabPage } from './pages/TacticalLabPage';
import { TacticalMatchupFinderPage } from './pages/TacticalMatchupFinderPage';
import { TeamIntelligencePage } from './pages/TeamIntelligencePage';
import { WhatIfSimulatorPage } from './pages/WhatIfSimulatorPage';

export function AppRoutes() {
  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/match-centre" element={<MatchCentrePage />} />
        <Route path="/match-centre/:matchId" element={<MatchDetailPage />} />
        <Route path="/player-intelligence" element={<PlayerIntelligencePage />} />
        <Route path="/player-intelligence/:playerId" element={<PlayerIntelligencePage />} />
        <Route path="/team-intelligence" element={<TeamIntelligencePage />} />
        <Route path="/team-intelligence/:teamId" element={<TeamIntelligencePage />} />
        <Route path="/tactical-lab" element={<TacticalLabPage />} />
        <Route path="/matchup-finder" element={<TacticalMatchupFinderPage />} />
        <Route path="/what-if-simulator" element={<WhatIfSimulatorPage />} />
        <Route path="/ai-predictions" element={<DecisionExplainerPage />} />
        <Route path="/decision-explainer" element={<DecisionExplainerPage />} />
        <Route path="/personal-coach" element={<PersonalCoachPage />} />
        <Route path="/practice-tracker" element={<PracticeTrackerPage />} />
        {NAV_ROUTES.filter(
          (r) =>
            r.path !== '/' &&
            r.path !== '/match-centre' &&
            r.path !== '/player-intelligence' &&
            r.path !== '/team-intelligence' &&
            r.path !== '/tactical-lab' &&
            r.path !== '/matchup-finder' &&
            r.path !== '/what-if-simulator' &&
            r.path !== '/ai-predictions' &&
            r.path !== '/decision-explainer' &&
            r.path !== '/personal-coach' &&
            r.path !== '/practice-tracker',
        ).map((route) => (
          <Route
            key={route.id}
            path={route.path}
            element={<ModulePlaceholderPage route={route} />}
          />
        ))}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppShell>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <FiltersProvider>
        <AppRoutes />
      </FiltersProvider>
    </BrowserRouter>
  );
}
