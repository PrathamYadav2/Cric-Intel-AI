import { type FlagKind, getTeamVisualMeta } from '../../utils/teamAssets';

interface TeamBadgeProps {
  teamName: string;
  size?: 'sm' | 'md' | 'lg';
}

const SIZE_MAP = {
  sm: 'h-7 w-7 text-[10px]',
  md: 'h-9 w-9 text-[11px]',
  lg: 'h-11 w-11 text-xs',
};

function CountryFlagSvg({ kind }: { kind: FlagKind }) {
  switch (kind) {
    case 'IN':
      return (
        <svg viewBox="0 0 24 18" className="h-full w-full" aria-hidden="true">
          <rect width="24" height="6" y="0" fill="#FF9933" />
          <rect width="24" height="6" y="6" fill="#FFFFFF" />
          <rect width="24" height="6" y="12" fill="#138808" />
          <circle cx="12" cy="9" r="2.2" fill="none" stroke="#000080" strokeWidth="0.9" />
        </svg>
      );
    case 'AU':
      return (
        <svg viewBox="0 0 24 18" className="h-full w-full" aria-hidden="true">
          <rect width="24" height="18" fill="#012169" />
          <rect width="10" height="8" fill="#012169" />
          <path d="M0 0 L10 8 M10 0 L0 8" stroke="#FFF" strokeWidth="1.2" />
          <path d="M5 0 V8 M0 4 H10" stroke="#C8102E" strokeWidth="1.4" />
          <circle cx="18" cy="5" r="1.1" fill="#FFF" />
          <circle cx="16" cy="11" r="1.1" fill="#FFF" />
          <circle cx="20" cy="10" r="1.1" fill="#FFF" />
          <circle cx="18" cy="14" r="1.2" fill="#FFF" />
        </svg>
      );
    case 'GB':
      return (
        <svg viewBox="0 0 24 18" className="h-full w-full" aria-hidden="true">
          <rect width="24" height="18" fill="#FFF" />
          <path d="M12 0 V18 M0 9 H24" stroke="#CE1124" strokeWidth="4" />
        </svg>
      );
    case 'NZ':
      return (
        <svg viewBox="0 0 24 18" className="h-full w-full" aria-hidden="true">
          <rect width="24" height="18" fill="#00247D" />
          <path d="M0 0 L10 8 M10 0 L0 8" stroke="#FFF" strokeWidth="1.1" />
          <path d="M5 0 V8 M0 4 H10" stroke="#CC142B" strokeWidth="1.3" />
          <circle cx="18" cy="5" r="1.2" fill="#CC142B" stroke="#FFF" strokeWidth="0.4" />
          <circle cx="16" cy="11" r="1.2" fill="#CC142B" stroke="#FFF" strokeWidth="0.4" />
          <circle cx="19" cy="14" r="1.3" fill="#CC142B" stroke="#FFF" strokeWidth="0.4" />
        </svg>
      );
    case 'ZA':
      return (
        <svg viewBox="0 0 24 18" className="h-full w-full" aria-hidden="true">
          <rect width="24" height="9" y="0" fill="#E03C31" />
          <rect width="24" height="9" y="9" fill="#001489" />
          <path d="M0 0 L11 9 L0 18 Z" fill="#007749" />
          <path d="M0 3 L7 9 L0 15 Z" fill="#000000" stroke="#FFB81C" strokeWidth="1.2" />
        </svg>
      );
    case 'PK':
      return (
        <svg viewBox="0 0 24 18" className="h-full w-full" aria-hidden="true">
          <rect width="24" height="18" fill="#01411C" />
          <rect width="6" height="18" fill="#FFFFFF" />
          <circle cx="15.5" cy="9" r="4" fill="#FFFFFF" />
          <circle cx="16.8" cy="8.2" r="3.4" fill="#01411C" />
        </svg>
      );
    case 'LK':
      return (
        <svg viewBox="0 0 24 18" className="h-full w-full" aria-hidden="true">
          <rect width="24" height="18" fill="#FFBE29" />
          <rect width="4" height="18" x="0" fill="#00534E" />
          <rect width="4" height="18" x="4" fill="#EB7400" />
          <rect width="12" height="12" x="10" y="3" fill="#8D153A" />
        </svg>
      );
    case 'BD':
      return (
        <svg viewBox="0 0 24 18" className="h-full w-full" aria-hidden="true">
          <rect width="24" height="18" fill="#006A4E" />
          <circle cx="11" cy="9" r="4.5" fill="#F42A41" />
        </svg>
      );
    case 'WI':
      return (
        <svg viewBox="0 0 24 18" className="h-full w-full" aria-hidden="true">
          <rect width="24" height="18" fill="#7B0041" />
          <circle cx="12" cy="9" r="4.2" fill="#F6B221" opacity="0.9" />
          <path d="M12 5.5 V12.5" stroke="#7B0041" strokeWidth="1.4" />
        </svg>
      );
    case 'AF':
      return (
        <svg viewBox="0 0 24 18" className="h-full w-full" aria-hidden="true">
          <rect width="8" height="18" x="0" fill="#111111" />
          <rect width="8" height="18" x="8" fill="#D32011" />
          <rect width="8" height="18" x="16" fill="#007A36" />
        </svg>
      );
    case 'IE':
      return (
        <svg viewBox="0 0 24 18" className="h-full w-full" aria-hidden="true">
          <rect width="8" height="18" x="0" fill="#169B62" />
          <rect width="8" height="18" x="8" fill="#FFFFFF" />
          <rect width="8" height="18" x="16" fill="#FF883E" />
        </svg>
      );
    case 'NP':
      return (
        <svg viewBox="0 0 24 18" className="h-full w-full" aria-hidden="true">
          <rect width="24" height="18" fill="#003893" />
          <path d="M3 2 L16 9 L6 9 L17 16 L3 16 Z" fill="#DC143C" stroke="#FFFFFF" strokeWidth="1" />
        </svg>
      );
    case 'NL':
      return (
        <svg viewBox="0 0 24 18" className="h-full w-full" aria-hidden="true">
          <rect width="24" height="6" y="0" fill="#AE1C28" />
          <rect width="24" height="6" y="6" fill="#FFFFFF" />
          <rect width="24" height="6" y="12" fill="#21468B" />
        </svg>
      );
    case 'SCT':
      return (
        <svg viewBox="0 0 24 18" className="h-full w-full" aria-hidden="true">
          <rect width="24" height="18" fill="#005EB8" />
          <path d="M0 0 L24 18 M24 0 L0 18" stroke="#FFFFFF" strokeWidth="2.8" />
        </svg>
      );
    case 'ZW':
      return (
        <svg viewBox="0 0 24 18" className="h-full w-full" aria-hidden="true">
          <rect width="24" height="3" y="0" fill="#006400" />
          <rect width="24" height="3" y="3" fill="#FFD200" />
          <rect width="24" height="3" y="6" fill="#D40000" />
          <rect width="24" height="3" y="9" fill="#111111" />
          <rect width="24" height="3" y="12" fill="#D40000" />
          <rect width="24" height="3" y="15" fill="#006400" />
          <path d="M0 0 L9 9 L0 18 Z" fill="#FFFFFF" />
        </svg>
      );
    case 'AE':
      return (
        <svg viewBox="0 0 24 18" className="h-full w-full" aria-hidden="true">
          <rect width="24" height="6" y="0" fill="#00732F" />
          <rect width="24" height="6" y="6" fill="#FFFFFF" />
          <rect width="24" height="6" y="12" fill="#111111" />
          <rect width="6" height="18" x="0" fill="#FF0000" />
        </svg>
      );
    case 'US':
      return (
        <svg viewBox="0 0 24 18" className="h-full w-full" aria-hidden="true">
          <rect width="24" height="18" fill="#B22234" />
          <rect width="24" height="2.6" y="3" fill="#FFF" />
          <rect width="24" height="2.6" y="8" fill="#FFF" />
          <rect width="24" height="2.6" y="13" fill="#FFF" />
          <rect width="11" height="10" fill="#3C3B6E" />
        </svg>
      );
  }
}

export function TeamBadge({ teamName, size = 'md' }: TeamBadgeProps) {
  const meta = getTeamVisualMeta(teamName);
  const sizeCls = SIZE_MAP[size];

  if (meta.flag) {
    return (
      <div
        title={teamName}
        aria-label={`${teamName} flag`}
        className={`${sizeCls} shrink-0 overflow-hidden rounded-xl border ${meta.accentBorder} bg-navy-950 shadow-sm`}
      >
        <CountryFlagSvg kind={meta.flag} />
      </div>
    );
  }

  return (
    <div
      title={teamName}
      aria-label={`${teamName} crest`}
      className={`${sizeCls} shrink-0 inline-flex items-center justify-center rounded-xl border ${meta.accentBorder} bg-gradient-to-br ${meta.accentBg} font-bold tracking-tight ${meta.accentText} select-none`}
    >
      {meta.code}
    </div>
  );
}
