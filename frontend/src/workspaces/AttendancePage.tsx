import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, CheckCircle2, ClipboardCheck } from 'lucide-react';
import { useAuth } from '@/app/providers/AuthContext';
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle, Skeleton } from '@/design-system/components';
import { coreErpService } from '@/services/erp';

export const AttendancePage: React.FC = () => {
  const { user } = useAuth();
  const isStudent = user?.user_type?.toUpperCase() === 'STUDENT';

  const { data: summary, isLoading } = useQuery({
    queryKey: ['attendance', 'me', 'summary'],
    queryFn: () => coreErpService.getMyAttendanceSummary(),
    enabled: Boolean(isStudent),
    retry: false,
  });

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Attendance & Eligibility Compliance</h2>
        <p className="text-xs text-[var(--text-secondary)]">
          Verified instructional attendance standing against the 75% university examination threshold.
        </p>
      </div>

      {!isStudent ? (
        <Card>
          <CardHeader className="flex-row items-center gap-2">
            <ClipboardCheck className="h-5 w-5 text-brand-emerald dark:text-brand-gold" />
            <div>
              <CardTitle className="text-sm">Faculty & Departmental Attendance Register</CardTitle>
              <CardDescription>Course sessions & HOD verification endpoints active on /api/v1/attendance</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="text-xs text-[var(--text-secondary)]">
            Faculty members mark attendance per scheduled class session and HODs lock verified registers to prevent
            retroactive edits. Students below 75% automatically receive shortage notifications.
          </CardContent>
        </Card>
      ) : isLoading ? (
        <Card>
          <CardContent className="py-6">
            <Skeleton lines={3} />
          </CardContent>
        </Card>
      ) : summary ? (
        <Card className={summary.is_eligible_75 ? 'border-l-4 border-l-brand-emerald' : 'border-l-4 border-l-red-600'}>
          <CardHeader className="flex-row items-center justify-between">
            <div>
              <CardTitle className="text-base">Cumulative Attendance Standing</CardTitle>
              <CardDescription>
                Attended {summary.attended_sessions} of {summary.total_sessions} recorded sessions
              </CardDescription>
            </div>
            <Badge variant={summary.is_eligible_75 ? 'emerald' : 'danger'}>
              {summary.is_eligible_75 ? (
                <span className="inline-flex items-center gap-1">
                  <CheckCircle2 className="h-3 w-3" /> Exam Eligible (&ge;75%)
                </span>
              ) : (
                <span className="inline-flex items-center gap-1">
                  <AlertTriangle className="h-3 w-3" /> Shortage (&lt;75%)
                </span>
              )}
            </Badge>
          </CardHeader>
          <CardContent className="space-y-3 pt-4">
            <div className="flex items-baseline justify-between">
              <span className="text-xs font-medium text-[var(--text-secondary)]">Attendance Percentage</span>
              <span className="tabular-nums text-3xl font-bold text-[var(--text-primary)]">
                {summary.attendance_percentage.toFixed(1)}%
              </span>
            </div>
            <div className="h-2.5 w-full overflow-hidden rounded-full bg-[var(--bg-muted)]">
              <div
                className={summary.is_eligible_75 ? 'h-full bg-brand-emerald' : 'h-full bg-red-600'}
                style={{ width: `${Math.min(100, summary.attendance_percentage)}%` }}
              />
            </div>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardContent className="py-10 text-center text-xs text-[var(--text-secondary)]">
            No student attendance register linked to your current session.
          </CardContent>
        </Card>
      )}
    </div>
  );
};
