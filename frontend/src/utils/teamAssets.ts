/**
 * Deterministic team emblem & country flag metadata.
 *
 * Uses inline SVG flag geometry for verified national sides and verified accent
 * palettes for well-known franchise sides. Unlisted club/domestic sides fall
 * back to a deterministic navy/electric monogram badge (never random photos).
 */

export type FlagKind =
  | 'IN'
  | 'AU'
  | 'GB'
  | 'NZ'
  | 'ZA'
  | 'PK'
  | 'LK'
  | 'BD'
  | 'WI'
  | 'AF'
  | 'IE'
  | 'ZW'
  | 'NP'
  | 'NL'
  | 'AE'
  | 'US'
  | 'SCT';

export interface TeamVisualMeta {
  code: string;
  flag?: FlagKind;
  accentBg: string;
  accentBorder: string;
  accentText: string;
}

const COUNTRY_TEAM_MAP: Array<{ match: RegExp; flag: FlagKind; code: string }> = [
  { match: /^india(\s|$)/i, flag: 'IN', code: 'IND' },
  { match: /^australia(\s|$)/i, flag: 'AU', code: 'AUS' },
  { match: /^england(\s|$)/i, flag: 'GB', code: 'ENG' },
  { match: /^new zealand(\s|$)/i, flag: 'NZ', code: 'NZ' },
  { match: /^south africa(\s|$)/i, flag: 'ZA', code: 'SA' },
  { match: /^pakistan(\s|$)/i, flag: 'PK', code: 'PAK' },
  { match: /^sri lanka(\s|$)/i, flag: 'LK', code: 'SL' },
  { match: /^bangladesh(\s|$)/i, flag: 'BD', code: 'BAN' },
  { match: /^west indies(\s|$)/i, flag: 'WI', code: 'WI' },
  { match: /^afghanistan(\s|$)/i, flag: 'AF', code: 'AFG' },
  { match: /^ireland(\s|$)/i, flag: 'IE', code: 'IRE' },
  { match: /^zimbabwe(\s|$)/i, flag: 'ZW', code: 'ZIM' },
  { match: /^nepal(\s|$)/i, flag: 'NP', code: 'NEP' },
  { match: /^netherlands(\s|$)/i, flag: 'NL', code: 'NED' },
  { match: /^(united arab emirates|uae)(\s|$)/i, flag: 'AE', code: 'UAE' },
  { match: /^(united states|usa)(\s|$)/i, flag: 'US', code: 'USA' },
  { match: /^scotland(\s|$)/i, flag: 'SCT', code: 'SCO' },
];

const FRANCHISE_ACCENTS: Array<{ match: RegExp; code: string; bg: string; border: string; text: string }> = [
  {
    match: /mumbai indians/i,
    code: 'MI',
    bg: 'from-blue-600/35 to-sky-900/80',
    border: 'border-sky-400/45',
    text: 'text-sky-100',
  },
  {
    match: /chennai super kings/i,
    code: 'CSK',
    bg: 'from-amber-500/30 to-yellow-900/75',
    border: 'border-amber-400/45',
    text: 'text-amber-100',
  },
  {
    match: /royal challengers/i,
    code: 'RCB',
    bg: 'from-rose-600/35 to-slate-900/85',
    border: 'border-rose-400/45',
    text: 'text-rose-100',
  },
  {
    match: /kolkata knight riders/i,
    code: 'KKR',
    bg: 'from-violet-600/35 to-slate-900/85',
    border: 'border-violet-400/45',
    text: 'text-violet-100',
  },
  {
    match: /sunrisers hyderabad/i,
    code: 'SRH',
    bg: 'from-orange-500/35 to-slate-900/85',
    border: 'border-orange-400/45',
    text: 'text-orange-100',
  },
  {
    match: /rajasthan royals/i,
    code: 'RR',
    bg: 'from-pink-600/30 to-blue-950/85',
    border: 'border-pink-400/40',
    text: 'text-pink-100',
  },
  {
    match: /delhi capitals|delhi daredevils/i,
    code: 'DC',
    bg: 'from-blue-600/35 to-rose-950/75',
    border: 'border-blue-400/45',
    text: 'text-blue-100',
  },
  {
    match: /punjab kings|kings xi punjab/i,
    code: 'PBKS',
    bg: 'from-red-600/30 to-slate-900/85',
    border: 'border-red-400/40',
    text: 'text-red-100',
  },
  {
    match: /gujarat titans/i,
    code: 'GT',
    bg: 'from-cyan-600/30 to-slate-950/90',
    border: 'border-cyan-400/40',
    text: 'text-cyan-100',
  },
  {
    match: /lucknow super giants/i,
    code: 'LSG',
    bg: 'from-sky-500/30 to-indigo-950/85',
    border: 'border-sky-400/40',
    text: 'text-sky-100',
  },
];

export function deriveTeamCode(teamName: string): string {
  const words = teamName
    .replace(/[^a-zA-Z0-9\s]/g, ' ')
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (words.length === 0) return 'TM';
  if (words.length === 1) return words[0].slice(0, 3).toUpperCase();
  return words
    .slice(0, 3)
    .map((w) => w[0])
    .join('')
    .toUpperCase();
}

export function getTeamVisualMeta(teamName: string): TeamVisualMeta {
  const trimmed = teamName.trim();
  const country = COUNTRY_TEAM_MAP.find((c) => c.match.test(trimmed));
  if (country) {
    return {
      code: country.code,
      flag: country.flag,
      accentBg: 'from-sky-500/20 to-navy-950/90',
      accentBorder: 'border-sky-400/35',
      accentText: 'text-sky-100',
    };
  }

  const franchise = FRANCHISE_ACCENTS.find((f) => f.match.test(trimmed));
  if (franchise) {
    return {
      code: franchise.code,
      accentBg: franchise.bg,
      accentBorder: franchise.border,
      accentText: franchise.text,
    };
  }

  return {
    code: deriveTeamCode(trimmed),
    accentBg: 'from-electric-600/25 to-navy-950/90',
    accentBorder: 'border-sky-400/25',
    accentText: 'text-sky-200',
  };
}
