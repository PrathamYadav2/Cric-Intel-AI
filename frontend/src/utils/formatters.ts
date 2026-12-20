export function formatPct(val: number | null | undefined, digits = 1): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  return `${val.toFixed(digits)}%`;
}

export function formatProbPct(prob: number | null | undefined, digits = 1): string {
  if (prob === null || prob === undefined || Number.isNaN(prob)) return '—';
  return `${(prob * 100).toFixed(digits)}%`;
}

export function formatScore(val: number | null | undefined, digits = 1): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  return val.toFixed(digits);
}

export function formatCompactNumber(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  return new Intl.NumberFormat('en-US').format(val);
}

export function formatMatchDate(isoDate?: string | null): string {
  if (!isoDate) return '—';
  const parsed = new Date(`${isoDate}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return isoDate;
  return new Intl.DateTimeFormat('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(parsed);
}

export function formatGenderLabel(gender?: string | null): string {
  if (gender === 'male') return "Men's";
  if (gender === 'female') return "Women's";
  return 'All Genders';
}

export function formatTierLabel(tier?: string | null): string {
  if (tier === 'international') return 'International';
  if (tier === 'major_franchise') return 'Franchise';
  if (tier === 'domestic') return 'Domestic';
  return tier || 'Unknown';
}

export function oversStringToFloat(oversStr: string, ballsPerOver = 6): number {
  const parts = oversStr.split('.');
  const whole = Number.parseInt(parts[0] || '0', 10) || 0;
  const rem = Number.parseInt(parts[1] || '0', 10) || 0;
  const clampedRem = Math.min(Math.max(rem, 0), ballsPerOver - 1);
  return Number(`${whole}.${clampedRem}`);
}

export function formatUtcTimestamp(isoTimestamp?: string | null): string {
  if (!isoTimestamp) return '—';
  const parsed = new Date(isoTimestamp);
  if (Number.isNaN(parsed.getTime())) return isoTimestamp;
  return new Intl.DateTimeFormat('en-GB', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  }).format(parsed);
}

export function formatLiveInningsCompact(inn: {
  runs: number;
  wickets?: number | null;
  overs?: string | null;
  is_declared?: boolean;
}): string {
  const wktPart = inn.wickets !== null && inn.wickets !== undefined ? `/${inn.wickets}` : '';
  const decPart = inn.is_declared ? 'd' : '';
  const ovPart = inn.overs ? ` (${inn.overs} ov)` : '';
  return `${inn.runs}${wktPart}${decPart}${ovPart}`;
}
