import React, { useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'motion/react';
import {
  Award,
  BarChart3,
  Bell,
  BookOpen,
  Briefcase,
  Building2,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  FlaskConical,
  GitPullRequest,
  LayoutDashboard,
  LogOut,
  Moon,
  ReceiptIndianRupee,
  ShieldCheck,
  Sun,
  UserCheck,
} from 'lucide-react';
import { useAuth } from '@/app/providers/AuthContext';
import { InstitutionalMark } from '@/design-system/brand/InstitutionalMark';
import { Badge, Button } from '@/design-system/components';
import { useTheme } from '@/design-system/themes/ThemeContext';
import { MOTION_TIMINGS } from '@/design-system/tokens/institutional';
import { notificationsService, workflowInboxService } from '@/services/notifications';
import { ProfileModal } from '@/workspaces/ProfileModal';
import type { WorkspaceRoleKey } from '@/types';
import { cn } from '@/utilities';

interface NavItem {
  to: string;
  label: string;
  icon: React.FC<{ className?: string }>;
  badgeCount?: number;
  roles?: WorkspaceRoleKey[];
  permissions?: string[];
}

export const AppShell: React.FC = () => {
  const { user, portalContext, switchWorkspace, logout, hasPermission } = useAuth();
  const { mode, toggleMode, departmentTheme } = useTheme();
  const location = useLocation();
  const [railCollapsed, setRailCollapsed] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);

  const { data: unreadNotifications = [] } = useQuery({
    queryKey: ['notifications', 'unread'],
    queryFn: () => notificationsService.listMyNotifications(true),
    enabled: Boolean(user),
  });

  const { data: myTasks = [] } = useQuery({
    queryKey: ['workflows', 'my-tasks'],
    queryFn: () => workflowInboxService.listMyTasks(),
    enabled: Boolean(user),
  });

  const allNavItems: NavItem[] = [
    { to: '/', label: 'Workspace', icon: LayoutDashboard },
    {
      to: '/academics',
      label: 'Academics',
      icon: BookOpen,
      roles: ['EXECUTIVE', 'DEAN', 'HOD', 'FACULTY', 'COE', 'STUDENT'],
    },
    {
      to: '/attendance',
      label: 'Attendance',
      icon: ClipboardCheck,
      roles: ['SYSTEM_ADMIN', 'EXECUTIVE', 'DEAN', 'HOD', 'FACULTY', 'STUDENT'],
    },
    {
      to: '/examinations',
      label: 'Exams',
      icon: Award,
      roles: ['SYSTEM_ADMIN', 'EXECUTIVE', 'DEAN', 'HOD', 'FACULTY', 'COE', 'STUDENT'],
    },
    {
      to: '/finance',
      label: 'Finance',
      icon: ReceiptIndianRupee,
      roles: ['SYSTEM_ADMIN', 'EXECUTIVE', 'FINANCE', 'STUDENT'],
    },
    {
      to: '/placements',
      label: 'Placements',
      icon: Briefcase,
      roles: ['EXECUTIVE', 'DEAN', 'PLACEMENT', 'STUDENT'],
    },
    {
      to: '/research',
      label: 'Research & IQAC',
      icon: FlaskConical,
      roles: ['EXECUTIVE', 'DEAN', 'HOD', 'FACULTY'],
    },
    {
      to: '/campus-ops',
      label: 'Campus Ops',
      icon: Building2,
      roles: ['EXECUTIVE', 'STUDENT'],
    },
    {
      to: '/analytics',
      label: 'Intelligence',
      icon: BarChart3,
      roles: ['EXECUTIVE', 'DEAN', 'COE', 'FINANCE', 'PLACEMENT'],
    },
    {
      to: '/workflows',
      label: 'Approvals',
      icon: GitPullRequest,
      badgeCount: myTasks.length,
      roles: ['EXECUTIVE', 'DEAN', 'HOD', 'FACULTY', 'COE', 'FINANCE', 'PLACEMENT'],
    },
    { to: '/notifications', label: 'Inbox', icon: Bell, badgeCount: unreadNotifications.length },
    { to: '/identity', label: 'Identity & RBAC', icon: ShieldCheck },
    { to: '/schools', label: 'Schools', icon: Building2, roles: ['SYSTEM_ADMIN', 'EXECUTIVE'] },
    { to: '/directory', label: 'Staff & Students', icon: UserCheck, roles: ['SYSTEM_ADMIN', 'EXECUTIVE', 'DEAN', 'HOD'] },
    {
      to: '/leave',
      label: 'Leave & On Duty',
      icon: CalendarDays,
      permissions: ['staff:leave:request', 'staff:leave:read'],
    },
    {
      to: '/student-on-duty',
      label: hasPermission('student:od:decide') ? 'Class Students' : 'Student On Duty',
      icon: ClipboardCheck,
      permissions: ['student:od:request', 'student:od:read', 'academic:coordinator:manage', 'academic:od-reason:manage'],
    },
    {
      to: '/administration',
      label: 'Administration',
      icon: Building2,
      permissions: ['academic:coordinator:manage'],
    },
  ];

  const navItems = allNavItems.filter(
    (item) =>
      (!item.roles || item.roles.includes(portalContext.workspaceRole)) &&
      (!item.permissions || item.permissions.some(hasPermission)) &&
      !(item.to === '/leave' && hasPermission('staff:leave:read')) &&
      !(
        item.to === '/student-on-duty' &&
        (
          hasPermission('academic:coordinator:manage') ||
          hasPermission('academic:od-reason:manage')
        )
      )
  );
  const approvalsNavItem = navItems.find((item) => item.to === '/workflows');
  const administrationNavItem = navItems.find((item) => item.to === '/administration');
  const leaveNavItem = navItems.find((item) => item.to === '/leave');
  const studentOdNavItem = navItems.find((item) => item.to === '/student-on-duty');
  const priorityNavItems = [approvalsNavItem, administrationNavItem, leaveNavItem, studentOdNavItem].filter(
    (item): item is NavItem => Boolean(item)
  );
  const mobileNavItems = priorityNavItems.length
    ? [
        ...navItems.filter((item) => !priorityNavItems.includes(item)).slice(0, 5 - priorityNavItems.length),
        ...priorityNavItems,
      ]
    : navItems.slice(0, 5);

  const displayName =
    user?.profile?.display_name ||
    [user?.profile?.first_name, user?.profile?.last_name].filter(Boolean).join(' ') ||
    user?.username ||
    'University Member';

  return (
    <div className="flex min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Desktop Institutional Navigation Rail */}
      <motion.aside
        animate={{ width: railCollapsed ? 78 : 264 }}
        transition={{ duration: MOTION_TIMINGS.sidebarTransitionSec }}
        className="sticky top-0 hidden h-screen shrink-0 flex-col border-r border-[var(--border-subtle)] bg-brand-emerald text-white md:flex"
      >
        <div className="flex h-16 items-center justify-between border-b border-white/10 px-4">
          <div className="flex items-center gap-3 overflow-hidden">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white/10 font-bold text-brand-gold ring-1 ring-brand-gold/40">
              JU
            </div>
            {!railCollapsed && (
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-white">Jeppiaar ERP</p>
                <p className="truncate text-[11px] text-brand-gold">
                  {portalContext.departmentCode} • {portalContext.workspaceRole}
                </p>
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={() => setRailCollapsed((c) => !c)}
            className="rounded-lg p-1.5 text-emerald-100 hover:bg-white/10"
            aria-label={railCollapsed ? 'Expand navigation rail' : 'Collapse navigation rail'}
          >
            {railCollapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        <nav className="min-h-0 flex-1 space-y-1.5 overflow-y-auto px-3 py-4" aria-label="Main navigation">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === '/'}
                className={({ isActive }) =>
                  cn(
                    'group relative flex min-h-[42px] items-center justify-between rounded-xl px-3 text-sm font-medium transition-colors',
                    isActive
                      ? 'bg-brand-emerald-dark text-brand-gold ring-1 ring-brand-gold/30'
                      : 'text-emerald-100/85 hover:bg-white/10 hover:text-white'
                  )
                }
              >
                {({ isActive }) => (
                  <>
                    {isActive && (
                      <motion.span
                        layoutId="rail-active-indicator"
                        className="absolute left-0 top-2 bottom-2 w-1 rounded-r bg-brand-gold"
                      />
                    )}
                    <span className="flex items-center gap-3 truncate">
                      <Icon className="h-4 w-4 shrink-0" />
                      {!railCollapsed && <span className="truncate">{item.label}</span>}
                    </span>
                    {!railCollapsed && item.badgeCount !== undefined && item.badgeCount > 0 && (
                      <span className="tabular-nums rounded-full bg-brand-gold px-2 py-0.5 text-[11px] font-bold text-brand-charcoal">
                        {item.badgeCount}
                      </span>
                    )}
                  </>
                )}
              </NavLink>
            );
          })}
        </nav>

        <div className="shrink-0 border-t border-white/10 p-3">
          <button
            type="button"
            onClick={() => setProfileOpen(true)}
            aria-label="Open profile"
            className="flex w-full items-center gap-2.5 rounded-xl bg-white/5 p-2.5 text-left hover:bg-white/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand-gold"
          >
            <UserCheck className="h-4 w-4 shrink-0 text-brand-gold" />
            {!railCollapsed && (
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-semibold text-white">{displayName}</p>
                <p className="truncate text-[10px] text-emerald-50/90">{user?.email}</p>
              </div>
            )}
          </button>
          <button
            type="button"
            onClick={() => void logout()}
            className="mt-2 flex w-full items-center justify-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-emerald-100 hover:bg-white/10 hover:text-white"
          >
            <LogOut className="h-3.5 w-3.5" />
            {!railCollapsed && <span>Sign Out</span>}
          </button>
        </div>
      </motion.aside>

      {/* Main Content Shell */}
      <div className="flex min-w-0 flex-1 flex-col pb-20 md:pb-0">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]/95 px-4 backdrop-blur-sm sm:px-6">
          <div className="flex items-center gap-3 min-w-0">
            <div className="md:hidden">
              <InstitutionalMark compact />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h1 className="truncate text-sm font-semibold text-[var(--text-primary)] sm:text-base">
                  {portalContext.templateTitle}
                </h1>
                <Badge variant="accent" className="hidden sm:inline-flex">
                  {departmentTheme.label}
                </Badge>
              </div>
              <p className="hidden text-[11px] text-[var(--text-secondary)] sm:block">
                School: {portalContext.schoolCode} • Programme: {portalContext.programmeCode} • Specialization:{' '}
                {portalContext.specializationCode}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {portalContext.availableWorkspaces.length > 1 && (
              <label className="flex items-center gap-1.5 text-xs">
                <span className="hidden text-[var(--text-secondary)] lg:inline">Workspace:</span>
                <select
                  aria-label="Switch active workspace"
                  value={portalContext.workspaceRole}
                  onChange={(e) => switchWorkspace(e.target.value as WorkspaceRoleKey)}
                  className="h-9 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 text-xs font-medium text-[var(--text-primary)] focus:border-brand-emerald focus:outline-none"
                >
                  {portalContext.availableWorkspaces.map((ws) => (
                    <option key={ws} value={ws}>
                      {ws.replace('_', ' ')}
                    </option>
                  ))}
                </select>
              </label>
            )}

            <Button variant="ghost" size="sm" onClick={toggleMode} aria-label="Toggle color theme">
              {mode === 'dark' ? <Sun className="h-4 w-4 text-brand-gold" /> : <Moon className="h-4 w-4" />}
            </Button>

            <Button
              variant="outline"
              size="sm"
              className="md:hidden"
              onClick={() => void logout()}
              aria-label="Sign out"
            >
              <LogOut className="h-4 w-4" />
            </Button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
          <AnimatePresence mode="wait">
            <motion.div
              key={location.pathname}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: MOTION_TIMINGS.pageTransitionSec }}
            >
              <Outlet />
            </motion.div>
          </AnimatePresence>
        </main>
      </div>

      <ProfileModal open={profileOpen} onClose={() => setProfileOpen(false)} />

      {/* Mobile Capacitor Safe-Area Bottom Navigation Bar */}
      <nav
        aria-label="Mobile navigation"
        className="fixed bottom-0 left-0 right-0 z-40 flex items-center justify-around overflow-x-auto border-t border-[var(--border-subtle)] bg-[var(--bg-surface)]/95 px-2 pb-[calc(env(safe-area-inset-bottom,0px)+0.35rem)] pt-2 backdrop-blur-md md:hidden"
      >
        {mobileNavItems.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              className={({ isActive }) =>
                cn(
                  'relative flex min-h-[44px] min-w-[64px] flex-col items-center justify-center rounded-xl px-2 text-[11px] font-medium transition-colors',
                  isActive
                    ? 'text-brand-emerald dark:text-brand-gold'
                    : 'text-[var(--text-secondary)]'
                )
              }
            >
              <Icon className="h-4 w-4" />
              <span className="mt-0.5">{item.label}</span>
              {item.badgeCount !== undefined && item.badgeCount > 0 && (
                <span className="tabular-nums absolute right-2 top-0.5 rounded-full bg-brand-gold px-1.5 text-[10px] font-bold text-brand-charcoal">
                  {item.badgeCount}
                </span>
              )}
            </NavLink>
          );
        })}
      </nav>
    </div>
  );
};
