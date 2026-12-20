import { useState } from 'react';
import {
  getDeterministicAvatarTone,
  getPlayerInitials,
  getVerifiedPlayerPhoto,
} from '../../utils/playerAssets';

interface PlayerAvatarProps {
  playerId?: string | null;
  name: string;
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}

const SIZE_CLASSES: Record<NonNullable<PlayerAvatarProps['size']>, string> = {
  sm: 'h-8 w-8 text-xs',
  md: 'h-10 w-10 text-sm',
  lg: 'h-12 w-12 text-base',
};

export function PlayerAvatar({
  playerId,
  name,
  size = 'md',
  className = '',
}: PlayerAvatarProps) {
  const [imgFailed, setImgFailed] = useState(false);
  const verified = getVerifiedPlayerPhoto(playerId);
  const initials = getPlayerInitials(name);
  const tone = getDeterministicAvatarTone(playerId || name);
  const sizeCls = SIZE_CLASSES[size];

  if (verified && !imgFailed) {
    return (
      <img
        src={verified.imageUrl}
        alt={verified.canonicalName || name}
        onError={() => setImgFailed(true)}
        className={`${sizeCls} shrink-0 rounded-full border border-sky-400/35 object-cover bg-navy-900 ${className}`}
      />
    );
  }

  return (
    <div
      role="img"
      aria-label={`${name} avatar`}
      title={name}
      className={`${sizeCls} ${tone} shrink-0 inline-flex items-center justify-center rounded-full border bg-gradient-to-br font-semibold tracking-tight select-none ${className}`}
    >
      {initials}
    </div>
  );
}
