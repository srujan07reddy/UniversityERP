import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { BookOpen, CalendarClock } from 'lucide-react';
import { useAuth } from '@/app/providers/AuthContext';
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle, Skeleton } from '@/design-system/components';
import { coreErpService } from '@/services/erp';

export const AcademicsPage: React.FC = () => {
  const { user, hasPermission } = useAuth();
  const isStudent = user?.user_type?.toUpperCase() === 'STUDENT';
  const canReadCatalog = hasPermission('academic:course:read');
  const canReadTimetable = hasPermission('academic:timetable:read');

  const { data: enrollments = [], isLoading: loadingEnrollments } = useQuery({
    queryKey: ['academics', 'enrollments', 'my'],
    queryFn: () => coreErpService.listMyEnrollments(),
    enabled: Boolean(user),
  });

  const { data: offerings = [], isLoading: loadingOfferings } = useQuery({
    queryKey: ['academics', 'offerings'],
    queryFn: () => coreErpService.listOfferings(),
    enabled: canReadCatalog,
  });

  const { data: slots = [], isLoading: loadingSlots } = useQuery({
    queryKey: ['academics', 'timetable-slots'],
    queryFn: () => coreErpService.listTimetableSlots(),
    enabled: canReadTimetable,
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Academics & Timetable</h2>
          <p className="text-xs text-[var(--text-secondary)]">
            Semester course offerings, registered credits, and room-verified weekly teaching schedules.
          </p>
        </div>
        <Badge variant="emerald">{isStudent ? `${enrollments.length} Enrolled` : `${offerings.length} Offerings`}</Badge>
      </div>

      {isStudent && (
        <Card>
          <CardHeader className="flex-row items-center gap-2">
            <BookOpen className="h-4 w-4 text-brand-emerald dark:text-brand-gold" />
            <div>
              <CardTitle className="text-sm">Registered Courses</CardTitle>
              <CardDescription>Verified course registrations bound to your active academic batch</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {loadingEnrollments ? (
              <Skeleton lines={3} />
            ) : enrollments.length === 0 ? (
              <p className="text-xs text-[var(--text-secondary)]">No active course enrollments recorded this semester.</p>
            ) : (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {enrollments.map((enr) => (
                  <div key={enr.id} className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-muted)]/40 p-3.5 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-[var(--text-primary)]">Offering {enr.course_offering_id.slice(0, 8)}</span>
                      <Badge variant="gold">{enr.credits} Cr</Badge>
                    </div>
                    <p className="mt-1 text-[var(--text-secondary)]">Status: {enr.enrollment_status}</p>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {canReadCatalog && (
        <Card>
          <CardHeader className="flex-row items-center gap-2">
            <BookOpen className="h-4 w-4 text-[var(--dept-accent)]" />
            <div>
              <CardTitle className="text-sm">Department Course Offerings</CardTitle>
              <CardDescription>Scoped semester catalog managed by Academic Authorities</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {loadingOfferings ? (
              <Skeleton lines={3} />
            ) : offerings.length === 0 ? (
              <p className="text-xs text-[var(--text-secondary)]">No offerings provisioned inside your current department scope.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
                      <th className="py-2 pr-4 font-semibold">Offering Code</th>
                      <th className="py-2 pr-4 font-semibold">Status</th>
                      <th className="py-2 pr-4 font-semibold">Capacity</th>
                      <th className="py-2 font-semibold">Weekly Slots</th>
                    </tr>
                  </thead>
                  <tbody>
                    {offerings.map((off) => (
                      <tr key={off.id} className="border-b border-[var(--border-subtle)]/60">
                        <td className="py-2.5 pr-4 font-medium text-[var(--text-primary)]">{off.offering_code}</td>
                        <td className="py-2.5 pr-4"><Badge variant="emerald">{off.status}</Badge></td>
                        <td className="tabular-nums py-2.5 pr-4">{off.max_capacity}</td>
                        <td className="tabular-nums py-2.5">{off.timetable_slots.length}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {canReadTimetable && (
        <Card>
          <CardHeader className="flex-row items-center gap-2">
            <CalendarClock className="h-4 w-4 text-brand-gold-dark dark:text-brand-gold" />
            <div>
              <CardTitle className="text-sm">Timetable Schedule</CardTitle>
              <CardDescription>Conflict-free classroom & lab allocations</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {loadingSlots ? (
              <Skeleton lines={3} />
            ) : slots.length === 0 ? (
              <p className="text-xs text-[var(--text-secondary)]">No timetable slots published yet.</p>
            ) : (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {slots.map((slot) => (
                  <div key={slot.id} className="rounded-xl border border-[var(--border-subtle)] p-3.5 text-xs">
                    <div className="flex items-center justify-between">
                      <Badge variant="accent">{slot.day_of_week}</Badge>
                      <span className="font-medium text-[var(--text-secondary)]">{slot.room_code}</span>
                    </div>
                    <p className="tabular-nums mt-2 font-semibold text-[var(--text-primary)]">
                      {slot.start_time.slice(0, 5)} – {slot.end_time.slice(0, 5)}
                    </p>
                    <p className="mt-0.5 text-[var(--text-secondary)]">{slot.slot_type}</p>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
};
