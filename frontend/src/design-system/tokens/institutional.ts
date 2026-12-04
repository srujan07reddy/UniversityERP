export const BRAND_TOKENS = {
  deepEmerald: '#064E3B',
  darkEmerald: '#043D2F',
  royalGold: '#C5A04B',
  goldDark: '#80621F',
  ivoryCanvas: '#F7F8F5',
  pureWhite: '#FFFFFF',
  forestCharcoal: '#17251F',
  sageMist: '#E8EDE7',
} as const;

export interface DepartmentThemeMeta {
  code: string;
  label: string;
  accentName: string;
  accentHex: string;
  softRgba: string;
}

export const DEPARTMENT_ACCENTS: Record<string, DepartmentThemeMeta> = {
  CSE: {
    code: 'CSE',
    label: 'Computer Science & Engineering',
    accentName: 'Technology Blue',
    accentHex: '#2563EB',
    softRgba: 'rgba(37, 99, 235, 0.12)',
  },
  AIML: {
    code: 'AIML',
    label: 'Artificial Intelligence & Machine Learning',
    accentName: 'Intelligence Violet',
    accentHex: '#7C3AED',
    softRgba: 'rgba(124, 58, 237, 0.12)',
  },
  QUANTUM: {
    code: 'QUANTUM',
    label: 'Quantum Computing',
    accentName: 'Quantum Cyan',
    accentHex: '#0891B2',
    softRgba: 'rgba(8, 145, 178, 0.12)',
  },
  AIDS: {
    code: 'AIDS',
    label: 'AI & Data Science',
    accentName: 'Data Amber',
    accentHex: '#D97706',
    softRgba: 'rgba(217, 119, 6, 0.12)',
  },
  ECE: {
    code: 'ECE',
    label: 'Electronics & Communication Engineering',
    accentName: 'Circuit Teal',
    accentHex: '#0F766E',
    softRgba: 'rgba(15, 118, 110, 0.12)',
  },
  MBA: {
    code: 'MBA',
    label: 'Master of Business Administration',
    accentName: 'Executive Gold',
    accentHex: '#80621F',
    softRgba: 'rgba(128, 98, 31, 0.12)',
  },
  BSC: {
    code: 'BSC',
    label: 'Sciences & Allied Health',
    accentName: 'Science Blue',
    accentHex: '#2563A6',
    softRgba: 'rgba(37, 99, 166, 0.12)',
  },
  BIOTECH: {
    code: 'BIOTECH',
    label: 'Biotechnology',
    accentName: 'Bio Green',
    accentHex: '#16804A',
    softRgba: 'rgba(22, 128, 74, 0.12)',
  },
  AVIATION: {
    code: 'AVIATION',
    label: 'School of Aviation',
    accentName: 'Aviation Navy',
    accentHex: '#1E3A5F',
    softRgba: 'rgba(30, 58, 95, 0.12)',
  },
  SPORTS: {
    code: 'SPORTS',
    label: 'Physical Education & Sports Science',
    accentName: 'Athletic Green',
    accentHex: '#16803C',
    softRgba: 'rgba(22, 128, 60, 0.12)',
  },
  DEFAULT: {
    code: 'INSTITUTIONAL',
    label: 'University Central',
    accentName: 'Deep Emerald',
    accentHex: BRAND_TOKENS.deepEmerald,
    softRgba: 'rgba(6, 78, 59, 0.10)',
  },
};

export const MOTION_TIMINGS = {
  pageTransitionSec: 0.24,
  modalTransitionSec: 0.2,
  sidebarTransitionSec: 0.25,
  cardInteractionSec: 0.16,
  dashboardEntranceSec: 0.35,
} as const;
