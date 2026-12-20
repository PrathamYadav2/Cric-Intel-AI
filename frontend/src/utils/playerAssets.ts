/**
 * Deterministic player portrait & monogram asset registry.
 *
 * Rules:
 * - Never randomly assign player photographs.
 * - Only resolve an actual photograph URL when an explicit verified mapping exists
 *   for the exact canonical `player_id` (or local asset `/assets/players/<player_id>.jpg`
 *   explicitly registered here).
 * - Otherwise render a consistent CricIntel monogram avatar derived deterministically
 *   from the player's name and player_id.
 */

export interface VerifiedPlayerPhoto {
  playerId: string;
  canonicalName: string;
  imageUrl: string;
  attribution?: string;
}

/**
 * Explicit verified player_id -> photograph registry.
 * Local images can be placed in `frontend/public/assets/players/<player_id>.jpg`
 * and registered here with their exact canonical `player_id`.
 */
const VERIFIED_PLAYER_PHOTOS: Record<string, VerifiedPlayerPhoto> = {};

export function getVerifiedPlayerPhoto(playerId?: string | null): VerifiedPlayerPhoto | null {
  if (!playerId) return null;
  const normalized = playerId.split(';')[0].trim();
  return VERIFIED_PLAYER_PHOTOS[normalized] ?? null;
}

export function getPlayerInitials(name?: string | null): string {
  if (!name) return 'CI';
  const cleaned = name
    .replace(/[^a-zA-Z\s]/g, ' ')
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (cleaned.length === 0) return 'CI';
  if (cleaned.length === 1) return cleaned[0].slice(0, 2).toUpperCase();
  return `${cleaned[0][0]}${cleaned[cleaned.length - 1][0]}`.toUpperCase();
}

const AVATAR_GRADIENTS = [
  'from-sky-500/30 via-blue-600/35 to-indigo-900/80 border-sky-400/35 text-sky-100',
  'from-cyan-500/25 via-sky-600/35 to-slate-900/85 border-cyan-400/30 text-cyan-100',
  'from-blue-500/30 via-indigo-600/35 to-navy-950/90 border-blue-400/35 text-blue-100',
  'from-teal-500/25 via-blue-700/35 to-navy-950/90 border-teal-400/30 text-teal-100',
];

export function getDeterministicAvatarTone(playerId?: string | null): string {
  if (!playerId) return AVATAR_GRADIENTS[0];
  let hash = 0;
  for (let i = 0; i < playerId.length; i += 1) {
    hash = (hash * 31 + playerId.charCodeAt(i)) >>> 0;
  }
  return AVATAR_GRADIENTS[hash % AVATAR_GRADIENTS.length];
}
