import { Link } from 'react-router-dom';
import { ArrowRight, BrainCircuit, Layers, SlidersHorizontal, Sparkles } from 'lucide-react';
import { useGlobalFilters } from '../../context/FiltersContext';
import type { FormatCoverageItem, GenderCoverageItem } from '../../types/api';
import { formatCompactNumber } from '../../utils/formatters';

interface HeroBannerProps {
  formats: FormatCoverageItem[];
  genders: GenderCoverageItem[];
  activeModelsCount: number | null;
  loading: boolean;
}

const COVERAGE_TAGS = [
  "Men's",
  "Women's",
  'International',
  'Franchise',
  'Domestic',
  'All Formats',
];

export function HeroBanner({
  formats,
  genders,
  activeModelsCount,
  loading,
}: HeroBannerProps) {
  const { filters, health } = useGlobalFilters();

  const totalMatches = formats.reduce((sum, f) => sum + f.matches_count, 0);
  const maleMatches = genders.find((g) => g.gender === 'male')?.matches_count ?? null;
  const femaleMatches = genders.find((g) => g.gender === 'female')?.matches_count ?? null;

  return (
    <section
      aria-label="CricIntel AI Overview Hero"
      className="relative overflow-hidden rounded-3xl border border-sky-400/25 bg-[#050A18] shadow-blue-glow"
    >
      {/* Stadium floodlight backdrop with subtle electric-blue color grading */}
      <img
        src="/assets/hero-stadium.jpg"
        alt=""
        aria-hidden="true"
        className="absolute inset-0 h-full w-full object-cover object-right opacity-50 scale-[1.02]"
      />
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-gradient-to-r from-[#040712] via-[#050A18]/92 to-[#071534]/55"
      />
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-[radial-gradient(ellipse_at_75%_25%,rgba(56,189,248,0.20),transparent_55%)]"
      />

      {/* Precision pitch & ball trajectory artwork */}
      <svg
        viewBox="0 0 520 260"
        aria-hidden="true"
        className="pointer-events-none absolute right-0 top-0 h-full w-auto max-w-[50%] opacity-65 hidden lg:block"
      >
        <defs>
          <linearGradient id="seamArc" x1="0%" y1="100%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#2563EB" stopOpacity="0.05" />
            <stop offset="55%" stopColor="#38BDF8" stopOpacity="0.65" />
            <stop offset="100%" stopColor="#BAE6FD" stopOpacity="0.95" />
          </linearGradient>
          <radialGradient id="seamGlow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#BAE6FD" stopOpacity="0.95" />
            <stop offset="55%" stopColor="#0EA5E9" stopOpacity="0.35" />
            <stop offset="100%" stopColor="#0EA5E9" stopOpacity="0" />
          </radialGradient>
        </defs>
        <ellipse
          cx="365"
          cy="235"
          rx="145"
          ry="22"
          fill="none"
          stroke="#38BDF8"
          strokeOpacity="0.16"
          strokeWidth="1.2"
        />
        <ellipse
          cx="365"
          cy="235"
          rx="95"
          ry="13"
          fill="none"
          stroke="#38BDF8"
          strokeOpacity="0.25"
          strokeDasharray="4 5"
          strokeWidth="1"
        />
        <path
          d="M 150 220 Q 280 95 450 58"
          fill="none"
          stroke="url(#seamArc)"
          strokeWidth="2.5"
          strokeLinecap="round"
        />
        <path
          d="M 175 232 Q 305 130 442 96"
          fill="none"
          stroke="#38BDF8"
          strokeOpacity="0.22"
          strokeWidth="1.2"
          strokeDasharray="3 6"
        />
        <circle cx="450" cy="58" r="18" fill="url(#seamGlow)" />
        <circle cx="450" cy="58" r="5" fill="#E0F2FE" stroke="#38BDF8" strokeWidth="1.5" />
      </svg>

      <div className="relative z-10 px-6 py-4 sm:px-7 sm:py-5 flex flex-col gap-4">
        {/* Top Row: Headline & Actions + Balanced Telemetry Cards */}
        <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-5">
          <div className="max-w-xl space-y-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-sky-400/40 bg-sky-500/15 px-3 py-0.5 text-[11px] font-semibold tracking-wide text-sky-200 shadow-[0_0_20px_-6px_rgba(56,189,248,0.5)]">
                <Sparkles className="h-3.5 w-3.5 text-sky-400" />
                CRICINTEL AI · PREDICTIVE INTELLIGENCE
              </span>
              <span className="cric-pill py-0.5 text-[11px]">
                <Layers className="h-3 w-3 text-sky-400" />
                {filters.scope === 'ipl' ? 'IPL Baseline' : 'Universal'}
                {filters.canonicalFormat ? ` · ${filters.canonicalFormat}` : ''}
                {filters.gender ? ` · ${filters.gender === 'male' ? "Men's" : "Women's"}` : ''}
              </span>
            </div>

            <h1 className="text-2xl sm:text-[32px] font-extrabold tracking-tight text-white leading-[1.12]">
              Decision-Grade{' '}
              <span className="bg-gradient-to-r from-sky-300 via-sky-400 to-blue-400 bg-clip-text text-transparent">
                Cricket Intelligence
              </span>
            </h1>

            <p className="text-[13px] sm:text-sm text-slate-300/95 leading-relaxed max-w-lg">
              Calibrated win probabilities, score projections, and ball-by-ball tactical insights
              across global international, franchise, and domestic cricket.
            </p>

            <div className="flex flex-wrap items-center gap-2.5 pt-0.5">
              <Link
                to="/what-if-simulator"
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-electric-600 to-sky-500 px-4 py-2 text-xs sm:text-[13px] font-semibold text-white shadow-blue-glow hover:from-electric-500 hover:to-sky-400 transition"
              >
                <SlidersHorizontal className="h-4 w-4" />
                Launch What-If Simulator
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                to="/match-centre"
                className="inline-flex items-center gap-2 rounded-xl border border-sky-400/35 bg-navy-900/85 px-4 py-2 text-xs sm:text-[13px] font-semibold text-sky-200 hover:border-sky-400/60 hover:bg-navy-800 transition"
              >
                Open Match Centre
              </Link>
            </div>
          </div>

          {/* Integrated Glass Telemetry Strip with generous width for Men's / Women's split */}
          <div className="grid grid-cols-1 sm:grid-cols-[1fr_1.35fr_0.9fr] gap-2.5 xl:min-w-[490px]">
            <div className="rounded-2xl border border-sky-400/25 bg-[#060C1D]/85 backdrop-blur-md px-4 py-3">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Indexed Matches
              </div>
              <div className="mt-1 text-xl font-bold text-white tabular-nums-mono">
                {loading ? '—' : formatCompactNumber(totalMatches)}
              </div>
              <div className="mt-0.5 text-[11px] text-sky-300/85">
                {formats.length} formats
              </div>
            </div>

            <div className="rounded-2xl border border-sky-400/25 bg-[#060C1D]/85 backdrop-blur-md px-4 py-3">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Men’s / Women’s
              </div>
              <div className="mt-1 text-[17px] font-bold text-white tabular-nums-mono whitespace-nowrap">
                {loading
                  ? '—'
                  : `${formatCompactNumber(maleMatches)} / ${formatCompactNumber(femaleMatches)}`}
              </div>
              <div className="mt-0.5 text-[11px] text-sky-300/85">Dual-gender</div>
            </div>

            <div className="rounded-2xl border border-sky-400/25 bg-[#060C1D]/85 backdrop-blur-md px-4 py-3">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1">
                <BrainCircuit className="h-3 w-3 text-sky-400" />
                Models
              </div>
              <div className="mt-1 text-xl font-bold text-white tabular-nums-mono">
                {activeModelsCount === null ? '—' : activeModelsCount}
              </div>
              <div className="mt-0.5 text-[11px] text-emerald-300/90">
                {health?.status === 'ok' ? 'Calibrated' : 'Pending'}
              </div>
            </div>
          </div>
        </div>

        {/* Bottom Coverage Rail */}
        <div
          aria-label="Universal cricket coverage"
          className="flex flex-wrap items-center justify-between gap-2 pt-2.5 border-t border-sky-400/15"
        >
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[10px] font-semibold uppercase tracking-widest text-slate-400 mr-1">
              Coverage
            </span>
            {COVERAGE_TAGS.map((tag) => (
              <span
                key={tag}
                className="rounded-md border border-sky-400/20 bg-navy-950/75 px-2 py-0.5 text-[11px] font-medium text-sky-200/90"
              >
                {tag}
              </span>
            ))}
          </div>
          <span className="text-[11px] text-slate-400">
            Verified Cricsheet Parquet tables & Phase 5 ML registry
          </span>
        </div>
      </div>
    </section>
  );
}
