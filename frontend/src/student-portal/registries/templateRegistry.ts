import type { PortalWidgetDefinition } from '@/types';

export interface PortalTemplateConfig {
  templateId: string;
  templateTitle: string;
  schoolCode: string;
  departmentCode: string;
  programmeCode: string;
  specializationCode: string;
  layoutVariant: 'institutional' | 'technical' | 'management' | 'scientific';
  widgets: PortalWidgetDefinition[];
}

export const UNIVERSITY_SHARED_WIDGETS: PortalWidgetDefinition[] = [
  {
    id: 'academic-attendance',
    title: 'Attendance Compliance',
    description: 'Course-wise attendance standing verified against institutional minimum.',
    category: 'ACADEMIC',
    requiredPermission: 'academic:attendance:read',
    badge: 'Live Ledger',
    metricLabel: 'Academic Requirement',
    metricValue: '75% Min',
  },
  {
    id: 'academic-timetable',
    title: 'Academic Timetable & Schedule',
    description: 'Personal weekly lecture and laboratory schedule across enrolled sections.',
    category: 'ACADEMIC',
    requiredPermission: 'academic:timetable:read',
    badge: 'Semester Sync',
    metricLabel: 'Term Track',
    metricValue: 'Active',
  },
  {
    id: 'exam-schedules',
    title: 'Examinations & Assessment Desk',
    description: 'Published exam timetables, hall tickets, and evaluation schedules.',
    category: 'ACADEMIC',
    requiredPermission: 'exam:schedule:read',
    badge: 'COE Controlled',
    metricLabel: 'Governance',
    metricValue: 'Verified',
  },
  {
    id: 'finance-ledger',
    title: 'Fee Ledger & Receipts',
    description: 'Tuition invoices, scholarships, and institutional receipt history.',
    category: 'ACADEMIC',
    requiredPermission: 'finance:fee:read',
    badge: 'Finance Desk',
    metricLabel: 'Account Status',
    metricValue: 'Clear',
  },
];

export const SPECIALIZED_PORTAL_TEMPLATES: Record<string, PortalTemplateConfig> = {
  'cse-cyber-security': {
    templateId: 'cse-cyber-security',
    templateTitle: 'B.Tech CSE — Cyber Security Studio',
    schoolCode: 'SET',
    departmentCode: 'CSE',
    programmeCode: 'BTECH',
    specializationCode: 'CYBER_SECURITY',
    layoutVariant: 'technical',
    widgets: [
      {
        id: 'cse-coding-labs',
        title: 'Security & Programming Labs',
        description: 'Sandboxed coding environments, CTF security challenges, and network lab slots.',
        category: 'TECHNICAL',
        badge: 'SET • CSE',
        metricLabel: 'Lab Track',
        metricValue: 'Cyber Ops',
      },
      {
        id: 'cse-capstone-teams',
        title: 'Software Project Teams',
        description: 'Repository milestones, code review rubrics, and faculty mentor checkpoints.',
        category: 'TECHNICAL',
        badge: 'Project Hub',
        metricLabel: 'Deliverables',
        metricValue: 'Tracked',
      },
      ...UNIVERSITY_SHARED_WIDGETS,
    ],
  },
  'mba-finance': {
    templateId: 'mba-finance',
    templateTitle: 'MBA Finance — Executive Workspace',
    schoolCode: 'SAHM',
    departmentCode: 'MBA',
    programmeCode: 'MBA',
    specializationCode: 'FINANCE',
    layoutVariant: 'management',
    widgets: [
      {
        id: 'mba-case-simulations',
        title: 'Financial Case Simulations',
        description: 'Corporate valuation models, portfolio risk exercises, and industry case decks.',
        category: 'MANAGEMENT',
        badge: 'SAHM • MBA',
        metricLabel: 'Track',
        metricValue: 'Corp Finance',
      },
      {
        id: 'mba-placement-prep',
        title: 'Executive Placement Readiness',
        description: 'Mock interviews, corporate recruiter schedules, and internship dossiers.',
        category: 'MANAGEMENT',
        badge: 'Placement Cell',
        metricLabel: 'Readiness',
        metricValue: 'Active',
      },
      ...UNIVERSITY_SHARED_WIDGETS,
    ],
  },
  'bsc-physics': {
    templateId: 'bsc-physics',
    templateTitle: 'B.Sc Physics — Scientific Research Workbench',
    schoolCode: 'SSAHS',
    departmentCode: 'BSC',
    programmeCode: 'BSC',
    specializationCode: 'PHYSICS',
    layoutVariant: 'scientific',
    widgets: [
      {
        id: 'bsc-lab-booking',
        title: 'Spectroscopy & Optics Lab Booking',
        description: 'Instrument reservation windows, calibration safety logs, and observation sheets.',
        category: 'SCIENTIFIC',
        badge: 'SSAHS • B.Sc',
        metricLabel: 'Instrumentation',
        metricValue: 'Reserved',
      },
      {
        id: 'bsc-research-records',
        title: 'Undergraduate Research Dossier',
        description: 'Faculty-supervised experimental logs and symposium abstract submissions.',
        category: 'SCIENTIFIC',
        badge: 'Research',
        metricLabel: 'Supervision',
        metricValue: 'Assigned',
      },
      ...UNIVERSITY_SHARED_WIDGETS,
    ],
  },
};
