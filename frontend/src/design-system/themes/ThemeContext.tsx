import React, { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { DEPARTMENT_ACCENTS, type DepartmentThemeMeta } from '../tokens/institutional';

export type ThemeMode = 'light' | 'dark';

interface ThemeContextValue {
  mode: ThemeMode;
  setMode: (mode: ThemeMode) => void;
  toggleMode: () => void;
  departmentCode: string;
  departmentTheme: DepartmentThemeMeta;
  setDepartmentCode: (code: string) => void;
}

const ThemeContext = createContext<ThemeContextValue | undefined>(undefined);

const THEME_STORAGE_KEY = 'ju_erp_theme_mode';

function resolveDepartmentTheme(code?: string): DepartmentThemeMeta {
  if (!code) return DEPARTMENT_ACCENTS.DEFAULT;
  const normalized = code.toUpperCase().replace(/[^A-Z0-9]/g, '');
  if (DEPARTMENT_ACCENTS[normalized]) return DEPARTMENT_ACCENTS[normalized];
  if (normalized.includes('CSE')) return DEPARTMENT_ACCENTS.CSE;
  if (normalized.includes('AIML')) return DEPARTMENT_ACCENTS.AIML;
  if (normalized.includes('MBA')) return DEPARTMENT_ACCENTS.MBA;
  if (normalized.includes('BSC')) return DEPARTMENT_ACCENTS.BSC;
  if (normalized.includes('ECE')) return DEPARTMENT_ACCENTS.ECE;
  return DEPARTMENT_ACCENTS.DEFAULT;
}

export const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [mode, setModeState] = useState<ThemeMode>(() => {
    try {
      const saved = localStorage.getItem(THEME_STORAGE_KEY);
      return saved === 'dark' ? 'dark' : 'light';
    } catch {
      return 'light';
    }
  });

  const [departmentCode, setDepartmentCode] = useState<string>('DEFAULT');
  const departmentTheme = useMemo(() => resolveDepartmentTheme(departmentCode), [departmentCode]);

  useEffect(() => {
    const root = document.documentElement;
    if (mode === 'dark') {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
    try {
      localStorage.setItem(THEME_STORAGE_KEY, mode);
    } catch {
      // Ignore storage quota errors in restricted sandboxes
    }
  }, [mode]);

  useEffect(() => {
    const root = document.documentElement;
    root.style.setProperty('--dept-accent', departmentTheme.accentHex);
    root.style.setProperty('--dept-accent-soft', departmentTheme.softRgba);
  }, [departmentTheme]);

  const value = useMemo<ThemeContextValue>(
    () => ({
      mode,
      setMode: setModeState,
      toggleMode: () => setModeState((prev) => (prev === 'light' ? 'dark' : 'light')),
      departmentCode,
      departmentTheme,
      setDepartmentCode,
    }),
    [mode, departmentCode, departmentTheme]
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
};

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error('useTheme must be used within a ThemeProvider');
  }
  return ctx;
}
