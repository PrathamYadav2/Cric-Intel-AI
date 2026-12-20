import type { LucideIcon } from 'lucide-react';
import {
  Activity,
  BookmarkCheck,
  BrainCircuit,
  Dumbbell,
  FlaskConical,
  Globe2,
  GraduationCap,
  Home,
  Settings,
  Shield,
  SlidersHorizontal,
  Swords,
  Trophy,
  UserSquare2,
} from 'lucide-react';

export interface NavRouteItem {
  id: string;
  label: string;
  path: string;
  icon: LucideIcon;
  section: 'overview' | 'intelligence' | 'simulation' | 'workspace';
  summary: string;
  isReady?: boolean;
}

export const NAV_ROUTES: NavRouteItem[] = [
  {
    id: 'home',
    label: 'Home',
    path: '/',
    icon: Home,
    section: 'overview',
    summary: 'CricIntel AI executive overview, featured match, projections & tournaments.',
    isReady: true,
  },
  {
    id: 'match-centre',
    label: 'Match Centre',
    path: '/match-centre',
    icon: Trophy,
    section: 'overview',
    summary: 'Multi-format scorecards, fall of wickets, Super Overs & ball-by-ball context.',
    isReady: true,
  },
  {
    id: 'player-intelligence',
    label: 'Player Intelligence',
    path: '/player-intelligence',
    icon: UserSquare2,
    section: 'intelligence',
    summary: 'Cricket DNA batting/bowling splits, career format breakdown & matchup edges.',
    isReady: true,
  },
  {
    id: 'team-intelligence',
    label: 'Team Intelligence',
    path: '/team-intelligence',
    icon: Shield,
    section: 'intelligence',
    summary: 'Team win/draw records, phase run rates & head-to-head comparisons.',
    isReady: true,
  },
  {
    id: 'tournament-explorer',
    label: 'Tournament Explorer',
    path: '/tournament-explorer',
    icon: Globe2,
    section: 'intelligence',
    summary: 'International, franchise & domestic competitions across men’s and women’s cricket.',
  },
  {
    id: 'ai-predictions',
    label: 'AI Predictions',
    path: '/ai-predictions',
    icon: BrainCircuit,
    section: 'simulation',
    summary: 'AI Decision Explainer: model feature attributions, match-decision proxies & historical review.',
    isReady: true,
  },
  {
    id: 'what-if-simulator',
    label: 'What-If Simulator',
    path: '/what-if-simulator',
    icon: SlidersHorizontal,
    section: 'simulation',
    summary: 'Interactive baseline vs counterfactual score and win-probability scenarios.',
    isReady: true,
  },
  {
    id: 'matchup-finder',
    label: 'Matchup Finder',
    path: '/matchup-finder',
    icon: Swords,
    section: 'simulation',
    summary: 'Batter vs bowler duels, lineup/attack analysis, 11×11 matrix & ranked alternatives.',
    isReady: true,
  },
  {
    id: 'tactical-lab',
    label: 'Tactical Lab',
    path: '/tactical-lab',
    icon: FlaskConical,
    section: 'simulation',
    summary: 'Strategy plans linked to venue priors, H2H matchups & AI decision explainer.',
    isReady: true,
  },
  {
    id: 'personal-coach',
    label: 'Personal Coach',
    path: '/personal-coach',
    icon: GraduationCap,
    section: 'workspace',
    summary: 'Single-scan cricket assessment, 22 non-medical skill drills, goals & Module 8 Practice Tracker sync.',
    isReady: true,
  },
  {
    id: 'practice-tracker',
    label: 'Practice & Progress Tracker',
    path: '/practice-tracker',
    icon: Dumbbell,
    section: 'workspace',
    summary: 'Log training sessions, batting/bowling/fielding/fitness drills, milestones & weekly schedule.',
    isReady: true,
  },
  {
    id: 'saved-analysis',
    label: 'Saved Analysis',
    path: '/saved-analysis',
    icon: BookmarkCheck,
    section: 'workspace',
    summary: 'Saved tactical plans, exported reports & bookmarked intelligence snapshots.',
  },
  {
    id: 'settings',
    label: 'Settings',
    path: '/settings',
    icon: Settings,
    section: 'workspace',
    summary: 'API connection, dataset scope defaults & display preferences.',
  },
];

export const NAV_SECTION_LABELS: Record<NavRouteItem['section'], string> = {
  overview: 'Command',
  intelligence: 'Intelligence',
  simulation: 'Predictive & Lab',
  workspace: 'Coaching & Tools',
};

export const ENGINE_BADGE_ICON = Activity;
