import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BookOpen, CalendarClock, Pencil, Save, Trash2, Users, X } from 'lucide-react';
import { useAuth } from '@/app/providers/AuthContext';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
  Skeleton,
  useToast,
} from '@/design-system/components';
import { ApiClientError } from '@/services/api';
import { authService } from '@/services/authentication';
import { coreErpService } from '@/services/erp';
import type { TimetableSlotInput, TimetableSlotResponse } from '@/types';

export const AcademicsPage: React.FC = () => {
  const { user, portalContext, permissions, hasPermission } = useAuth();
  const { pushToast } = useToast();
  const queryClient = useQueryClient();
  const isStudent = user?.user_type?.toUpperCase() === 'STUDENT';
  const isDean =
    portalContext.workspaceRole === 'DEAN' ||
    portalContext.availableWorkspaces.includes('DEAN') ||
    permissions.some(
      (p) => p.permission_code === 'academic:attendance:approve' || p.permission_code === 'exam:results:process'
    );
  const canReadCatalog = hasPermission('academic:course:read');
  const canReadTimetable = hasPermission('academic:timetable:read');
  const canManageTimetable = hasPermission('academic:timetable:manage');

  const [borrowStaffId, setBorrowStaffId] = useState('');
  const [borrowUnitId, setBorrowUnitId] = useState('');
  const [borrowSubject, setBorrowSubject] = useState('');
  const [borrowAvailability, setBorrowAvailability] = useState('');
  const [editingSlotId, setEditingSlotId] = useState<string | null>(null);
  const [slotForm, setSlotForm] = useState<TimetableSlotInput>({
    course_offering_id: '',
    day_of_week: 'MON',
    start_time: '',
    end_time: '',
    room_code: '',
    slot_type: 'LECTURE',
  });

  const { data: staffList = [] } = useQuery({
    queryKey: ['staff', 'cross-school-faculty'],
    queryFn: () => authService.listCrossSchoolFaculty(),
    enabled: isDean,
  });

  const { data: universities = [] } = useQuery({
    queryKey: ['organization', 'universities'],
    queryFn: () => authService.listUniversities(),
    enabled: isDean,
  });

  const universityId = universities[0]?.id;

  const { data: orgUnits = [] } = useQuery({
    queryKey: ['organization', 'units', universityId],
    queryFn: () => authService.listOrgUnits(universityId),
    enabled: isDean && Boolean(universityId),
  });

  const crossSchoolMutation = useMutation({
    mutationFn: async () => {
      if (!borrowStaffId) throw new Error('Select a faculty member.');
      if (!borrowUnitId) throw new Error('Select the target school/department.');
      if (!borrowSubject.trim()) throw new Error('Enter the subject/course requirement.');
      return authService.requestCrossSchoolAffiliation(borrowStaffId, {
        department_id: borrowUnitId,
        affiliation_type: 'VISITING',
        remarks: `Timetable cross-school request: ${borrowSubject.trim()}${
          borrowAvailability.trim() ? ` | Slot: ${borrowAvailability.trim()}` : ''
        }`,
      });
    },
    onSuccess: () => {
      setBorrowStaffId('');
      setBorrowSubject('');
      setBorrowAvailability('');
      pushToast({
        title: 'Cross-School Faculty Requested',
        description: 'Faculty visiting affiliation recorded for timetable scheduling.',
        tone: 'success',
      });
    },
    onError: (err) => {
      pushToast({
        title: 'Request Failed',
        description: err instanceof ApiClientError ? err.message : (err as Error).message,
        tone: 'error',
      });
    },
  });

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

  const timetableMutation = useMutation({
    mutationFn: () =>
      editingSlotId
        ? coreErpService.updateTimetableSlot(editingSlotId, slotForm)
        : coreErpService.createTimetableSlot(slotForm),
    onSuccess: async () => {
      setEditingSlotId(null);
      setSlotForm({
        course_offering_id: '',
        day_of_week: 'MON',
        start_time: '',
        end_time: '',
        room_code: '',
        slot_type: 'LECTURE',
      });
      pushToast({ title: 'Timetable Saved', description: 'The slot was saved with conflict checks.', tone: 'success' });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['academics', 'timetable-slots'] }),
        queryClient.invalidateQueries({ queryKey: ['academics', 'offerings'] }),
      ]);
    },
    onError: (err) => {
      pushToast({
        title: 'Timetable Save Failed',
        description: err instanceof ApiClientError ? err.message : (err as Error).message,
        tone: 'error',
      });
    },
  });

  const deleteTimetableMutation = useMutation({
    mutationFn: (slotId: string) => coreErpService.deleteTimetableSlot(slotId),
    onSuccess: async () => {
      pushToast({ title: 'Timetable Slot Deleted', description: 'The slot was removed.', tone: 'success' });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['academics', 'timetable-slots'] }),
        queryClient.invalidateQueries({ queryKey: ['academics', 'offerings'] }),
      ]);
    },
    onError: (err) => {
      pushToast({
        title: 'Delete Failed',
        description: err instanceof ApiClientError ? err.message : (err as Error).message,
        tone: 'error',
      });
    },
  });

  const editSlot = (slot: TimetableSlotResponse) => {
    setEditingSlotId(slot.id);
    setSlotForm({
      course_offering_id: slot.course_offering_id,
      day_of_week: slot.day_of_week,
      start_time: slot.start_time.slice(0, 5),
      end_time: slot.end_time.slice(0, 5),
      room_code: slot.room_code,
      slot_type: slot.slot_type,
    });
  };

  const resetSlotForm = () => {
    setEditingSlotId(null);
    setSlotForm({
      course_offering_id: '',
      day_of_week: 'MON',
      start_time: '',
      end_time: '',
      room_code: '',
      slot_type: 'LECTURE',
    });
  };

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

      {isDean && (
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <div className="flex items-center gap-2">
              <Users className="h-5 w-5 text-brand-emerald dark:text-brand-gold" />
              <div>
                <CardTitle>Cross-School Faculty Request (Timetable)</CardTitle>
                <CardDescription>
                  Request faculty from another school for academic classes based on subject & slot availability
                </CardDescription>
              </div>
            </div>
            <Badge variant="gold">DEAN</Badge>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                crossSchoolMutation.mutate();
              }}
              className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4"
            >
              <div className="space-y-1.5">
                <label className="block text-xs font-medium text-[var(--text-secondary)]">Faculty Member</label>
                <select
                  value={borrowStaffId}
                  onChange={(e) => setBorrowStaffId(e.target.value)}
                  className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                >
                  <option value="">Select faculty...</option>
                  {(Array.isArray(staffList) ? staffList : []).map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.first_name} {s.last_name} ({s.designation || s.staff_type})
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1.5">
                <label className="block text-xs font-medium text-[var(--text-secondary)]">Target School / Department</label>
                <select
                  value={borrowUnitId}
                  onChange={(e) => setBorrowUnitId(e.target.value)}
                  className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                >
                  <option value="">Select school/department...</option>
                  {(Array.isArray(orgUnits) ? orgUnits : []).map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.name} ({u.unit_type})
                    </option>
                  ))}
                </select>
              </div>
              <Input
                label="Subject / Course"
                value={borrowSubject}
                onChange={(e) => setBorrowSubject(e.target.value)}
                placeholder="e.g. Data Structures"
              />
              <Input
                label="Timetable Slot / Availability"
                value={borrowAvailability}
                onChange={(e) => setBorrowAvailability(e.target.value)}
                placeholder="e.g. Mon/Wed 10:00-11:00"
              />
              <div className="sm:col-span-2 lg:col-span-4 flex justify-end">
                <Button type="submit" variant="primary" size="sm" loading={crossSchoolMutation.isPending}>
                  Request Cross-School Faculty
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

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
            {canManageTimetable && (
              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  timetableMutation.mutate();
                }}
                className="mb-5 grid grid-cols-1 gap-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-muted)]/30 p-4 sm:grid-cols-2 lg:grid-cols-3"
              >
                <div className="space-y-1.5">
                  <label htmlFor="timetable-offering" className="block text-xs font-medium text-[var(--text-secondary)]">Course Offering</label>
                  <select
                    id="timetable-offering"
                    required
                    value={slotForm.course_offering_id}
                    onChange={(event) => setSlotForm((current) => ({ ...current, course_offering_id: event.target.value }))}
                    className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                  >
                    <option value="">Select offering...</option>
                    {offerings.map((offering) => (
                      <option key={offering.id} value={offering.id}>{offering.offering_code}</option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1.5">
                  <label htmlFor="timetable-day" className="block text-xs font-medium text-[var(--text-secondary)]">Day</label>
                  <select
                    id="timetable-day"
                    value={slotForm.day_of_week}
                    onChange={(event) => setSlotForm((current) => ({ ...current, day_of_week: event.target.value }))}
                    className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                  >
                    {['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'].map((day) => <option key={day}>{day}</option>)}
                  </select>
                </div>
                <Input
                  label="Room"
                  required
                  minLength={2}
                  value={slotForm.room_code}
                  onChange={(event) => setSlotForm((current) => ({ ...current, room_code: event.target.value }))}
                />
                <Input
                  label="Start Time"
                  type="time"
                  required
                  value={slotForm.start_time}
                  onChange={(event) => setSlotForm((current) => ({ ...current, start_time: event.target.value }))}
                />
                <Input
                  label="End Time"
                  type="time"
                  required
                  value={slotForm.end_time}
                  onChange={(event) => setSlotForm((current) => ({ ...current, end_time: event.target.value }))}
                />
                <div className="space-y-1.5">
                  <label htmlFor="timetable-slot-type" className="block text-xs font-medium text-[var(--text-secondary)]">Slot Type</label>
                  <select
                    id="timetable-slot-type"
                    value={slotForm.slot_type}
                    onChange={(event) => setSlotForm((current) => ({ ...current, slot_type: event.target.value }))}
                    className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                  >
                    <option value="LECTURE">Lecture</option>
                    <option value="LAB">Lab</option>
                    <option value="TUTORIAL">Tutorial</option>
                  </select>
                </div>
                <div className="flex justify-end gap-2 sm:col-span-2 lg:col-span-3">
                  {editingSlotId && (
                    <Button type="button" size="sm" variant="outline" onClick={resetSlotForm}>
                      <X className="mr-1.5 h-4 w-4" /> Cancel Edit
                    </Button>
                  )}
                  <Button
                    type="submit"
                    size="sm"
                    variant="primary"
                    loading={timetableMutation.isPending}
                    disabled={offerings.length === 0}
                  >
                    <Save className="mr-1.5 h-4 w-4" /> {editingSlotId ? 'Save Changes' : 'Add Slot'}
                  </Button>
                </div>
              </form>
            )}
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
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-[var(--text-secondary)]">{slot.room_code}</span>
                        {canManageTimetable && (
                          <>
                            <Button type="button" variant="ghost" size="sm" aria-label="Edit timetable slot" onClick={() => editSlot(slot)}>
                              <Pencil className="h-3.5 w-3.5" />
                            </Button>
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              aria-label="Delete timetable slot"
                              loading={deleteTimetableMutation.isPending}
                              onClick={() => {
                                if (window.confirm('Delete this timetable slot?')) deleteTimetableMutation.mutate(slot.id);
                              }}
                            >
                              <Trash2 className="h-3.5 w-3.5 text-red-600" />
                            </Button>
                          </>
                        )}
                      </div>
                    </div>
                    <p className="mt-2 font-medium text-[var(--text-secondary)]">
                      {offerings.find((offering) => offering.id === slot.course_offering_id)?.offering_code || 'Course offering'}
                    </p>
                    <p className="tabular-nums mt-1 font-semibold text-[var(--text-primary)]">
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
