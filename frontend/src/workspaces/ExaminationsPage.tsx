import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Award, CalendarDays } from 'lucide-react';
import { useAuth } from '@/app/providers/AuthContext';
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle, Skeleton } from '@/design-system/components';
import { coreErpService } from '@/services/erp';

export const ExaminationsPage: React.FC = () => {
  const { user, hasPermission } = useAuth();
  const isStudent = user?.user_type?.toUpperCase() === 'STUDENT';
  const canReadSchedules = hasPermission('exam:schedule:read');

  const { data: schedules = [], isLoading: loadingSchedules } = useQuery({
    queryKey: ['examinations', 'schedules'],
    queryFn: () => coreErpService.listExamSchedules(),
    enabled: canReadSchedules,
  });

  const { data: results = [], isLoading: loadingResults } = useQuery({
    queryKey: ['examinations', 'me', 'results'],
    queryFn: () => coreErpService.listMyExamResults(),
    enabled: isStudent,
    retry: false,
  });

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Examinations & Published Grades</h2>
        <p className="text-xs text-[var(--text-secondary)]">
          COE-governed examination schedules, eligibility-gated hall tickets, and verified academic transcripts.
        </p>
      </div>

      {isStudent && (
        <Card>
          <CardHeader className="flex-row items-center gap-2">
            <Award className="h-4 w-4 text-brand-gold-dark dark:text-brand-gold" />
            <div>
              <CardTitle className="text-sm">Published Grade Transcript</CardTitle>
              <CardDescription>Verified results sealed and released by Controller of Examinations</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {loadingResults ? (
              <Skeleton lines={3} />
            ) : results.length === 0 ? (
              <p className="text-xs text-[var(--text-secondary)]">No published examination results available yet.</p>
            ) : (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {results.map((res) => (
                  <div key={res.id} className="rounded-xl border border-[var(--border-subtle)] p-4 text-xs">
                    <div className="flex items-center justify-between">
                      <Badge variant="gold">Grade {res.grade_letter || '—'}</Badge>
                      <span className="tabular-nums font-semibold text-[var(--text-primary)]">
                        {res.marks_obtained} Marks
                      </span>
                    </div>
                    <p className="tabular-nums mt-2 text-[var(--text-secondary)]">
                      Grade Points: {res.grade_points ?? '—'} • Status: {res.status}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {canReadSchedules && (
        <Card>
          <CardHeader className="flex-row items-center gap-2">
            <CalendarDays className="h-4 w-4 text-brand-emerald dark:text-brand-gold" />
            <div>
              <CardTitle className="text-sm">Examination Schedules</CardTitle>
              <CardDescription>Scoped schedule table for your authorized academic unit</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {loadingSchedules ? (
              <Skeleton lines={3} />
            ) : schedules.length === 0 ? (
              <p className="text-xs text-[var(--text-secondary)]">No examination schedules published in scope.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
                      <th className="py-2 pr-4 font-semibold">Exam Code</th>
                      <th className="py-2 pr-4 font-semibold">Type</th>
                      <th className="py-2 pr-4 font-semibold">Date & Hall</th>
                      <th className="py-2 font-semibold">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {schedules.map((s) => (
                      <tr key={s.id} className="border-b border-[var(--border-subtle)]/60">
                        <td className="py-2.5 pr-4 font-medium text-[var(--text-primary)]">{s.exam_code}</td>
                        <td className="py-2.5 pr-4">{s.exam_type}</td>
                        <td className="tabular-nums py-2.5 pr-4">
                          {s.exam_date} • {s.hall_code}
                        </td>
                        <td className="py-2.5"><Badge variant="emerald">{s.status}</Badge></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
};
