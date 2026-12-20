import { useEffect, useRef, useState } from 'react';

export const DEFAULT_LIVE_POLL_INTERVAL_MS = 120_000;

interface UseLivePollingOptions {
  enabled: boolean;
  intervalMs?: number;
}

/**
 * Visibility-aware polling hook aligned with backend 300s SQLite cache TTL.
 * Pauses automatically when the browser tab is hidden (`visibilitychange`) or when disabled.
 */
export function useLivePolling(
  callback: () => void,
  { enabled, intervalMs = DEFAULT_LIVE_POLL_INTERVAL_MS }: UseLivePollingOptions,
) {
  const cbRef = useRef(callback);
  cbRef.current = callback;

  const [isTabVisible, setIsTabVisible] = useState<boolean>(() =>
    typeof document === 'undefined' ? true : document.visibilityState !== 'hidden',
  );

  useEffect(() => {
    if (typeof document === 'undefined') return undefined;
    const onVisibility = () => {
      setIsTabVisible(document.visibilityState !== 'hidden');
    };
    document.addEventListener('visibilitychange', onVisibility);
    return () => document.removeEventListener('visibilitychange', onVisibility);
  }, []);

  useEffect(() => {
    if (!enabled || !isTabVisible || intervalMs <= 0) return undefined;
    const id = window.setInterval(() => {
      if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
      cbRef.current();
    }, intervalMs);
    return () => window.clearInterval(id);
  }, [enabled, isTabVisible, intervalMs]);

  return { isPollingActive: enabled && isTabVisible, isTabVisible };
}
