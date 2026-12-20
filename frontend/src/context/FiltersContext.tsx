import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { fetchHealth } from '../api/dashboardApi';
import type {
  CanonicalFormat,
  GenderParam,
  GlobalCricketFilters,
  HealthPayload,
  ProvenanceInfo,
} from '../types/api';

interface FiltersContextValue {
  filters: GlobalCricketFilters;
  setScope: (scope: GlobalCricketFilters['scope']) => void;
  setCanonicalFormat: (format?: CanonicalFormat) => void;
  setGender: (gender?: GenderParam) => void;
  setCompetition: (competition?: string) => void;
  setSeason: (season?: string) => void;
  setIncludeDomestic: (include: boolean) => void;
  resetFilters: () => void;
  health: HealthPayload | null;
  healthError: string | null;
  provenance: ProvenanceInfo | null;
  refreshHealth: () => void;
}

const DEFAULT_FILTERS: GlobalCricketFilters = {
  scope: 'universal',
  canonicalFormat: 'T20',
  gender: undefined,
  competition: undefined,
  season: undefined,
  includeDomestic: false,
};

const FiltersContext = createContext<FiltersContextValue | undefined>(undefined);

export function FiltersProvider({ children }: { children: React.ReactNode }) {
  const [filters, setFilters] = useState<GlobalCricketFilters>(DEFAULT_FILTERS);
  const [health, setHealth] = useState<HealthPayload | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [provenance, setProvenance] = useState<ProvenanceInfo | null>(null);

  const loadHealth = useCallback(() => {
    const controller = new AbortController();
    setHealthError(null);
    fetchHealth(controller.signal)
      .then((res) => {
        setHealth(res.data);
        setProvenance(res.provenance);
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        const msg = err instanceof Error ? err.message : 'Unable to reach CricIntel API';
        setHealthError(msg);
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const cleanup = loadHealth();
    return cleanup;
  }, [loadHealth]);

  const setScope = useCallback((scope: GlobalCricketFilters['scope']) => {
    setFilters((prev) => ({
      ...prev,
      scope,
      canonicalFormat: scope === 'ipl' ? 'T20' : prev.canonicalFormat,
      gender: scope === 'ipl' ? 'male' : prev.gender,
      competition: scope === 'ipl' ? 'Indian Premier League' : undefined,
      season: undefined,
    }));
  }, []);

  const setCanonicalFormat = useCallback((canonicalFormat?: CanonicalFormat) => {
    setFilters((prev) => ({
      ...prev,
      scope: canonicalFormat && canonicalFormat !== 'T20' ? 'universal' : prev.scope,
      canonicalFormat,
      competition: undefined,
      season: undefined,
    }));
  }, []);

  const setGender = useCallback((gender?: GenderParam) => {
    setFilters((prev) => ({
      ...prev,
      scope: gender === 'female' ? 'universal' : prev.scope,
      gender,
      season: undefined,
    }));
  }, []);

  const setCompetition = useCallback((competition?: string) => {
    setFilters((prev) => ({
      ...prev,
      scope: competition && competition !== 'Indian Premier League' ? 'universal' : prev.scope,
      competition,
      season: undefined,
    }));
  }, []);

  const setSeason = useCallback((season?: string) => {
    setFilters((prev) => ({ ...prev, season }));
  }, []);

  const setIncludeDomestic = useCallback((includeDomestic: boolean) => {
    setFilters((prev) => ({
      ...prev,
      scope: 'universal',
      includeDomestic,
      competition: undefined,
      season: undefined,
    }));
  }, []);

  const resetFilters = useCallback(() => {
    setFilters(DEFAULT_FILTERS);
  }, []);

  const value = useMemo<FiltersContextValue>(
    () => ({
      filters,
      setScope,
      setCanonicalFormat,
      setGender,
      setCompetition,
      setSeason,
      setIncludeDomestic,
      resetFilters,
      health,
      healthError,
      provenance,
      refreshHealth: loadHealth,
    }),
    [
      filters,
      setScope,
      setCanonicalFormat,
      setGender,
      setCompetition,
      setSeason,
      setIncludeDomestic,
      resetFilters,
      health,
      healthError,
      provenance,
      loadHealth,
    ],
  );

  return <FiltersContext.Provider value={value}>{children}</FiltersContext.Provider>;
}

export function useGlobalFilters(): FiltersContextValue {
  const ctx = useContext(FiltersContext);
  if (!ctx) {
    throw new Error('useGlobalFilters must be used inside FiltersProvider');
  }
  return ctx;
}
