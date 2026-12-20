import { Link } from 'react-router-dom';
import {
  ArrowUpRight,
  BrainCircuit,
  GraduationCap,
  SlidersHorizontal,
  Swords,
  Trophy,
  UserSquare2,
} from 'lucide-react';

interface QuickToolsCardProps {
  activeModelsCount: number | null;
  totalCompetitions: number | null;
}

export function QuickToolsCard({
  activeModelsCount,
  totalCompetitions,
}: QuickToolsCardProps) {
  const primaryTools = [
    {
      title: 'AI Predictions',
      description: 'Inspect active model registry, MAE/Brier calibration & cohort support.',
      to: '/ai-predictions',
      icon: BrainCircuit,
      badge: activeModelsCount !== null ? `${activeModelsCount} Active` : 'Registry',
      accent: 'from-sky-500/20 to-blue-700/20 border-sky-400/30',
    },
    {
      title: 'What-If Simulator',
      description: 'Run baseline vs counterfactual score & win-probability scenarios.',
      to: '/what-if-simulator',
      icon: SlidersHorizontal,
      badge: 'ML Simulator',
      accent: 'from-electric-600/25 to-indigo-800/20 border-blue-400/30',
    },
    {
      title: 'Matchups',
      description: 'Analyze batter-vs-bowler H2H, venue edges & tactical strategy plans.',
      to: '/tactical-lab',
      icon: Swords,
      badge: 'Tactical Lab',
      accent: 'from-cyan-500/20 to-navy-800/40 border-cyan-400/25',
    },
    {
      title: 'Personal Coach',
      description: 'Format-aware batting/bowling skill diagnostics & curated drills.',
      to: '/personal-coach',
      icon: GraduationCap,
      badge: totalCompetitions !== null ? `${totalCompetitions} Comps` : 'Skill Drills',
      accent: 'from-indigo-500/20 to-navy-900/40 border-indigo-400/25',
    },
  ];

  return (
    <section
      aria-label="Quick Tools"
      className="cric-card p-5 space-y-4 h-full flex flex-col justify-between"
    >
      <div>
        <h2 className="text-base font-semibold text-white">Quick Tools</h2>
        <p className="text-xs text-slate-400 mt-0.5">
          Direct shortcuts to CricIntel AI intelligence & simulation workflows
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 flex-1">
        {primaryTools.map((tool) => {
          const Icon = tool.icon;
          return (
            <Link
              key={tool.title}
              to={tool.to}
              className="group cric-panel p-4 hover:border-sky-400/50 hover:bg-navy-850/90 hover:shadow-blue-glow transition-all duration-200 flex flex-col justify-between gap-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div
                  className={`h-9 w-9 rounded-xl border bg-gradient-to-br ${tool.accent} flex items-center justify-center text-sky-300 group-hover:scale-105 transition`}
                >
                  <Icon className="h-4.5 w-4.5" />
                </div>
                <span className="rounded-full border border-sky-400/20 bg-navy-900 px-2 py-0.5 text-[10px] font-medium text-sky-300">
                  {tool.badge}
                </span>
              </div>

              <div>
                <div className="flex items-center justify-between gap-1 text-sm font-semibold text-slate-100 group-hover:text-sky-200">
                  <span>{tool.title}</span>
                  <ArrowUpRight className="h-3.5 w-3.5 text-slate-500 group-hover:text-sky-300 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 transition" />
                </div>
                <p className="mt-1 text-[11px] text-slate-400 leading-relaxed">
                  {tool.description}
                </p>
              </div>
            </Link>
          );
        })}
      </div>

      {/* Compact Secondary Module Bar */}
      <div className="grid grid-cols-2 gap-2.5 pt-1 border-t border-sky-400/10">
        <Link
          to="/match-centre"
          className="flex items-center justify-between rounded-xl border border-sky-400/15 bg-navy-950/75 px-3 py-2 text-xs font-medium text-slate-300 hover:border-sky-400/40 hover:text-sky-200 transition"
        >
          <span className="inline-flex items-center gap-1.5">
            <Trophy className="h-3.5 w-3.5 text-sky-400" />
            Match Centre
          </span>
          <ArrowUpRight className="h-3.5 w-3.5 text-slate-500" />
        </Link>
        <Link
          to="/player-intelligence"
          className="flex items-center justify-between rounded-xl border border-sky-400/15 bg-navy-950/75 px-3 py-2 text-xs font-medium text-slate-300 hover:border-sky-400/40 hover:text-sky-200 transition"
        >
          <span className="inline-flex items-center gap-1.5">
            <UserSquare2 className="h-3.5 w-3.5 text-sky-400" />
            Player DNA
          </span>
          <ArrowUpRight className="h-3.5 w-3.5 text-slate-500" />
        </Link>
      </div>
    </section>
  );
}
