import React, { createContext, useContext, useEffect, useState } from 'react';

export interface CompareCandidate {
  siape: string;
  nome: string;
  lotacao?: string | null;
  score_final?: number | null;
  estrelas?: number | null;
}

interface CompareContextValue {
  items: CompareCandidate[];
  add: (docente: CompareCandidate) => void;
  remove: (siape: string) => void;
  toggle: (docente: CompareCandidate) => void;
  clear: () => void;
  has: (siape: string) => boolean;
  isFull: boolean;
}

const STORAGE_KEY = 'ufrn_ranking_compare_v1';
const MAX_COMPARE = 4;

const CompareContext = createContext<CompareContextValue | null>(null);

export function CompareProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<CompareCandidate[]>(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return [];
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed.slice(0, MAX_COMPARE) : [];
    } catch {
      return [];
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
    } catch {
      // Ignore storage quota errors
    }
  }, [items]);

  const add = (docente: CompareCandidate) => {
    setItems((prev) => {
      if (prev.some((d) => d.siape === docente.siape)) return prev;
      if (prev.length >= MAX_COMPARE) return prev;
      return [...prev, docente];
    });
  };

  const remove = (siape: string) => {
    setItems((prev) => prev.filter((d) => d.siape !== siape));
  };

  const toggle = (docente: CompareCandidate) => {
    setItems((prev) => {
      if (prev.some((d) => d.siape === docente.siape)) {
        return prev.filter((d) => d.siape !== docente.siape);
      }
      if (prev.length >= MAX_COMPARE) return prev;
      return [...prev, docente];
    });
  };

  const clear = () => setItems([]);
  const has = (siape: string) => items.some((d) => d.siape === siape);

  return (
    <CompareContext.Provider
      value={{
        items,
        add,
        remove,
        toggle,
        clear,
        has,
        isFull: items.length >= MAX_COMPARE,
      }}
    >
      {children}
    </CompareContext.Provider>
  );
}

export function useCompare(): CompareContextValue {
  const ctx = useContext(CompareContext);
  if (!ctx) throw new Error('useCompare must be used inside CompareProvider');
  return ctx;
}
