import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { ArrowRight, Award, Bell, CheckCircle2, ClipboardCheck, Clock, ReceiptIndianRupee, Shield } from 'lucide-react';
import { useAuth } from '@/app/providers/AuthContext';
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/design-system/components';
import { notificationsService, workflowInboxService } from '@/services/notifications';
import { WidgetRenderer } from '@/student-portal/widgets/WidgetRenderer';

export const WorkspaceOverviewPage: React.FC = () => {
  const { user, footprint, permissions, portalContext } = useAuth();
  const fpAny = footprint as {
    staff_dossier?: { designation?: string | null } | null;
    staff_profile?: { designation?: string | null } | null;
  } | null;
  const executiveDesignation = fpAny?.staff_dossier?.designation || fpAny?.staff_profile?.designation;

  const { data: unread = [], isLoading: loadingNotifs } = useQuery({
    queryKey: ['notifications', 'unread'],
    queryFn: () => notificationsService.listMyNotifications(true),
  });

  const { data: myTasks = [], isLoading: loadingTasks } = useQuery({
    queryKey: ['workflows', 'my-tasks'],
    queryFn: () => workflowInboxService.listMyTasks(),
  });

  return (
    <div className="space-y-6">
      {/* Institutional Welcome Banner */}
      <Card className="overflow-hidden border-l-4 border-l-brand-gold bg-gradient-to-r from-brand-emerald via-brand-emerald to-brand-emerald-dark text-white">
        <CardContent className="flex flex-col justify-between gap-4 p-6 sm:flex-row sm:items-center">
          <div className="space-y-1.5">
            <Badge variant="gold">Active Workspace • {portalContext.workspaceRole.replace('_', ' ')}</Badge>
            <h2 className="text-xl font-semibold tracking-tight sm:text-2xl">
              Welcome, {user?.profile?.display_name || user?.username}
              {portalContext.workspaceRole === 'EXECUTIVE' && executiveDesignation
                ? ` — ${executiveDesignation}`
                : ''}
            </h2>
            <p className="text-xs text-emerald-100/85">
              Resolved Template: <span className="font-semibold text-white">{portalContext.templateId}</span> • Department
              Accent: <span className="font-semibold text-brand-gold">{portalContext.departmentCode}</span>
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link to="/workflows">
              <Button variant="gold" size="sm" leftIcon={<Clock className="h-3.5 w-3.5" />}>
                Pending Approvals ({myTasks.length})
              </Button>
            </Link>
            <Link to="/notifications">
              <Button
                variant="outline"
                size="sm"
                className="border-white/25 bg-white/10 text-white hover:bg-white/20"
                leftIcon={<Bell className="h-3.5 w-3.5" />}
              >
                Unread Inbox ({unread.length})
              </Button>
            </Link>
          </div>
        </CardContent>
      </Card>

      {/* Live Governance & Session KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Card>
          <CardHeader className="flex-row items-center justify-between border-b-0 pb-1">
            <CardDescription>Pending Workflow Tasks</CardDescription>
            <Clock className="h-4 w-4 text-brand-gold-dark" />
          </CardHeader>
          <CardContent className="pt-1">
            <p className="tabular-nums text-2xl font-bold text-[var(--text-primary)]">
              {loadingTasks ? '—' : myTasks.length}
            </p>
            <Link to="/workflows" className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-brand-emerald dark:text-brand-gold">
              Open approval queue <ArrowRight className="h-3 w-3" />
            </Link>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between border-b-0 pb-1">
            <CardDescription>Unread Notifications</CardDescription>
            <Bell className="h-4 w-4 text-brand-emerald dark:text-brand-gold" />
          </CardHeader>
          <CardContent className="pt-1">
            <p className="tabular-nums text-2xl font-bold text-[var(--text-primary)]">
              {loadingNotifs ? '—' : unread.length}
            </p>
            <Link to="/notifications" className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-brand-emerald dark:text-brand-gold">
              View inbox <ArrowRight className="h-3 w-3" />
            </Link>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between border-b-0 pb-1">
            <CardDescription>Effective Scoped Grants</CardDescription>
            <Shield className="h-4 w-4 text-[var(--dept-accent)]" />
          </CardHeader>
          <CardContent className="pt-1">
            <p className="tabular-nums text-2xl font-bold text-[var(--text-primary)]">{permissions.length}</p>
            <Link to="/identity" className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-brand-emerald dark:text-brand-gold">
              Inspect RBAC footprint <ArrowRight className="h-3 w-3" />
            </Link>
          </CardContent>
        </Card>
      </div>

      {portalContext.workspaceRole === 'SYSTEM_ADMIN' && (
        <section className="space-y-3" aria-labelledby="admin-oversight-heading">
          <div>
            <h3 id="admin-oversight-heading" className="text-base font-semibold text-[var(--text-primary)]">
              Institutional Oversight
            </h3>
            <p className="text-xs text-[var(--text-secondary)]">
              Review attendance, published student results, and outstanding fee dues.
            </p>
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <Link to="/attendance" className="group">
              <Card className="h-full transition-colors group-hover:border-brand-emerald/50">
                <CardContent className="flex items-start gap-3 p-4">
                  <ClipboardCheck className="mt-0.5 h-5 w-5 shrink-0 text-brand-emerald dark:text-brand-gold" />
                  <div>
                    <p className="text-sm font-semibold text-[var(--text-primary)]">Student & Staff Attendance</p>
                    <p className="mt-1 text-xs text-[var(--text-secondary)]">
                      Student compliance and recent biometric attendance punches.
                    </p>
                    <span className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-brand-emerald dark:text-brand-gold">
                      Open attendance <ArrowRight className="h-3 w-3" />
                    </span>
                  </div>
                </CardContent>
              </Card>
            </Link>
            <Link to="/examinations" className="group">
              <Card className="h-full transition-colors group-hover:border-brand-emerald/50">
                <CardContent className="flex items-start gap-3 p-4">
                  <Award className="mt-0.5 h-5 w-5 shrink-0 text-brand-emerald dark:text-brand-gold" />
                  <div>
                    <p className="text-sm font-semibold text-[var(--text-primary)]">Student Results</p>
                    <p className="mt-1 text-xs text-[var(--text-secondary)]">
                      Look up published exam results by student.
                    </p>
                    <span className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-brand-emerald dark:text-brand-gold">
                      Open results <ArrowRight className="h-3 w-3" />
                    </span>
                  </div>
                </CardContent>
              </Card>
            </Link>
            <Link to="/finance" className="group">
              <Card className="h-full transition-colors group-hover:border-brand-emerald/50">
                <CardContent className="flex items-start gap-3 p-4">
                  <ReceiptIndianRupee className="mt-0.5 h-5 w-5 shrink-0 text-brand-emerald dark:text-brand-gold" />
                  <div>
                    <p className="text-sm font-semibold text-[var(--text-primary)]">Fee Dues</p>
                    <p className="mt-1 text-xs text-[var(--text-secondary)]">
                      Review outstanding balances and overdue invoices.
                    </p>
                    <span className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-brand-emerald dark:text-brand-gold">
                      Open fee ledger <ArrowRight className="h-3 w-3" />
                    </span>
                  </div>
                </CardContent>
              </Card>
            </Link>
          </div>
        </section>
      )}

      {/* Hierarchical Portal Template Widgets */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-base font-semibold text-[var(--text-primary)]">
              Configured Portal Modules
            </h3>
            <p className="text-xs text-[var(--text-secondary)]">
              Dynamically composed from enrollment/role context and filtered against effective permissions.
            </p>
          </div>
          <Badge variant="emerald">
            <CheckCircle2 className="h-3 w-3" />
            Context Verified
          </Badge>
        </div>

        <WidgetRenderer widgets={portalContext.widgets} />
      </div>
    </div>
  );
};
