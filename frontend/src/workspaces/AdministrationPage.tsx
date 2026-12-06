import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowUpRight, BookOpen, Building2, CalendarClock, Pencil, Plus, Save, Trash2, Users } from 'lucide-react';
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
import type {
  ClassCoordinatorSection,
  ClassSectionInput,
  CourseOfferingInput,
  TimetableSlotInput,
  TimetableSlotResponse,
} from '@/types';

type AdministrationTab = 'departments' | 'classes' | 'subjects';
type OrganizationUnit = Awaited<ReturnType<typeof authService.listOrgUnits>>[number];

const initialClassForm: ClassSectionInput = {
  batch_id: '',
  section_name: '',
  capacity: 60,
};

const ordinal = (value: number) => {
  const remainder = value % 100;
  const suffix = remainder >= 11 && remainder <= 13
    ? 'th'
    : ({ 1: 'st', 2: 'nd', 3: 'rd' } as Record<number, string>)[value % 10] || 'th';
  return `${value}${suffix}`;
};

const getSemesterLabel = (semester: number, totalSemesters: number) => {
  const year = Math.ceil(semester / 2);
  const finalYear = Math.ceil(totalSemesters / 2);
  return `${year === finalYear ? 'Final Year' : `${ordinal(year)} Year`} • Semester ${semester}`;
};

const getOfferingCode = (
  courseCode: string,
  batchName: string,
  sectionName: string,
  semesterNumber: number
) =>
  `${courseCode}-${batchName}-${sectionName}-S${semesterNumber}`
    .toUpperCase()
    .replace(/[^A-Z0-9_-]/g, '-')
    .slice(0, 80);

export const AdministrationPage: React.FC = () => {
  const { hasPermission, permissions, portalContext } = useAuth();
  const { pushToast } = useToast();
  const queryClient = useQueryClient();
  const canManageClasses = hasPermission('academic:coordinator:manage');
  const canManageCourses = hasPermission('academic:course:manage');
  const canReadCourses = hasPermission('academic:course:read');
  const canManageReasons = hasPermission('academic:od-reason:manage');
  const canManageTimetable = hasPermission('academic:timetable:manage');
  const canReadTimetable = hasPermission('academic:timetable:read');

  const [activeTab, setActiveTab] = useState<AdministrationTab>('classes');
  const [classForm, setClassForm] = useState(initialClassForm);
  const [selectedFaculty, setSelectedFaculty] = useState<Record<string, string>>({});
  const [editingSection, setEditingSection] = useState<ClassCoordinatorSection | null>(null);
  const [editName, setEditName] = useState('');
  const [editCapacity, setEditCapacity] = useState('60');
  const [offeringSectionId, setOfferingSectionId] = useState('');
  const [offeringCourseId, setOfferingCourseId] = useState('');
  const [offeringFacultyId, setOfferingFacultyId] = useState('');
  const [offeringSemesterId, setOfferingSemesterId] = useState('');
  const [offeringCode, setOfferingCode] = useState('');
  const [offeringCapacity, setOfferingCapacity] = useState('');
  const [slotForm, setSlotForm] = useState<TimetableSlotInput>({
    course_offering_id: '',
    day_of_week: 'MON',
    start_time: '',
    end_time: '',
    room_code: '',
    slot_type: 'LECTURE',
  });
  const [editingSlotId, setEditingSlotId] = useState<string | null>(null);
  const [newReasonLabel, setNewReasonLabel] = useState('');

  const managedReasonsQuery = useQuery({
    queryKey: ['on-duty-reasons', 'managed'],
    queryFn: () => coreErpService.getManagedOnDutyReasons(),
    enabled: canManageReasons,
  });
  const directoryQuery = useQuery({
    queryKey: ['class-coordinator-directory'],
    queryFn: () => coreErpService.getClassCoordinatorDirectory(),
    enabled: canManageClasses,
  });
  const departmentsQuery = useQuery({
    queryKey: ['administration', 'departments'],
    queryFn: async () => {
      const universities = await authService.listUniversities();
      const universityId = universities[0]?.id;
      if (!universityId) throw new Error('No university record found.');
      return authService.listOrgUnits(universityId);
    },
    enabled: canManageClasses && activeTab === 'departments',
  });
  const sections = directoryQuery.data?.sections || [];
  const batches = directoryQuery.data?.batches || [];
  const faculty = directoryQuery.data?.faculty || [];
  const isDeanWorkspace = portalContext.workspaceRole === 'DEAN';
  const deanSchoolIds = useMemo(() => {
    const scopes = permissions.flatMap((permission) => [
      ...(permission.role_code
        ? [{
            role_code: permission.role_code,
            scope_type: permission.scope_type,
            scope_unit_id: permission.scope_unit_id,
          }]
        : []),
      ...(permission.scopes || []),
    ]);
    return new Set(
      scopes.flatMap((scope) =>
        scope.role_code?.replace(/\s*\(DELEGATED\)$/i, '').toUpperCase() === 'DEAN' &&
        scope.scope_type === 'SCHOOL' &&
        scope.scope_unit_id
          ? [scope.scope_unit_id]
          : []
      )
    );
  }, [permissions]);
  const departmentCards = useMemo(() => {
    const units = departmentsQuery.data || [];
    const unitsById = new Map(units.map((unit) => [unit.id, unit]));
    const getSchool = (department: OrganizationUnit) => {
      let parentId = department.parent_unit_id;
      const visited = new Set<string>();
      while (parentId && !visited.has(parentId)) {
        visited.add(parentId);
        const parent = unitsById.get(parentId);
        if (!parent) return undefined;
        if (parent.unit_type === 'SCHOOL') return parent;
        parentId = parent.parent_unit_id;
      }
      return undefined;
    };

    return units.flatMap((department) => {
      if (department.unit_type !== 'DEPARTMENT') return [];
      const school = getSchool(department);
      if (!school || (isDeanWorkspace && !deanSchoolIds.has(school.id))) return [];
      return [{ department, school }];
    });
  }, [departmentsQuery.data, deanSchoolIds, isDeanWorkspace]);
  const selectedOfferingSectionId = offeringSectionId || sections[0]?.section_id || '';
  const selectedSection = sections.find((section) => section.section_id === selectedOfferingSectionId);
  const selectedBatch = batches.find((batch) => batch.batch_id === selectedSection?.batch_id);

  const coursesQuery = useQuery({
    queryKey: ['administration', 'courses', selectedSection?.department_id],
    queryFn: () => coreErpService.listCoursesForDepartment(selectedSection!.department_id),
    enabled: canReadCourses && Boolean(selectedSection?.department_id),
  });
  const semestersQuery = useQuery({
    queryKey: ['administration', 'semesters', selectedBatch?.academic_year_id],
    queryFn: () => coreErpService.listSemestersForAcademicYear(selectedBatch!.academic_year_id!),
    enabled: canManageCourses && Boolean(selectedBatch?.academic_year_id),
  });
  const offeringsQuery = useQuery({
    queryKey: ['academics', 'offerings'],
    queryFn: () => coreErpService.listOfferings(),
    enabled: canReadCourses,
  });
  const timetableQuery = useQuery({
    queryKey: ['academics', 'timetable-slots'],
    queryFn: () => coreErpService.listTimetableSlots(),
    enabled: canReadTimetable,
  });

  const activeOfferings = useMemo(
    () => (offeringsQuery.data || []).filter((offering) => offering.section_id === selectedOfferingSectionId),
    [offeringsQuery.data, selectedOfferingSectionId]
  );
  const currentOfferingIds = new Set(activeOfferings.map((offering) => offering.id));
  const currentTimetableSlots = (timetableQuery.data || []).filter(
    (slot) => currentOfferingIds.has(slot.course_offering_id)
  );
  const currentSemester = selectedBatch?.current_semester_number;
  const targetSemester = (semestersQuery.data || []).find(
    (semester) => semester.semester_number === currentSemester
  );
  const selectedCourse = (coursesQuery.data || []).find((course) => course.id === offeringCourseId);

  const refreshDirectory = async () => {
    await queryClient.invalidateQueries({ queryKey: ['class-coordinator-directory'] });
  };

  const assignMutation = useMutation({
    mutationFn: ({ sectionId, staffId }: { sectionId: string; staffId: string }) =>
      coreErpService.assignClassCoordinator(sectionId, staffId),
    onSuccess: async () => {
      pushToast({ title: 'Coordinator Assigned', description: 'The class coordinator assignment was saved.', tone: 'success' });
      await refreshDirectory();
    },
    onError: (error) => {
      pushToast({
        title: 'Assignment Failed',
        description: error instanceof ApiClientError ? error.message : (error as Error).message,
        tone: 'error',
      });
    },
  });

  const createClassMutation = useMutation({
    mutationFn: (input: ClassSectionInput) => coreErpService.createClassSection(input),
    onSuccess: async () => {
      setClassForm(initialClassForm);
      pushToast({ title: 'Class Created', description: 'The class is ready for coordinator and subject assignments.', tone: 'success' });
      await refreshDirectory();
    },
    onError: (error) => {
      pushToast({
        title: 'Class Creation Failed',
        description: error instanceof ApiClientError ? error.message : (error as Error).message,
        tone: 'error',
      });
    },
  });

  const updateClassMutation = useMutation({
    mutationFn: ({ sectionId, section_name, capacity }: { sectionId: string; section_name: string; capacity: number }) =>
      coreErpService.updateClassSection(sectionId, { section_name, capacity }),
    onSuccess: async () => {
      setEditingSection(null);
      pushToast({ title: 'Class Updated', description: 'Class details were saved.', tone: 'success' });
      await refreshDirectory();
    },
    onError: (error) => {
      pushToast({
        title: 'Class Update Failed',
        description: error instanceof ApiClientError ? error.message : (error as Error).message,
        tone: 'error',
      });
    },
  });

  const deleteClassMutation = useMutation({
    mutationFn: (sectionId: string) => coreErpService.deleteClassSection(sectionId),
    onSuccess: async () => {
      pushToast({ title: 'Class Archived', description: 'Historical records were retained and the coordinator was released.', tone: 'success' });
      await refreshDirectory();
    },
    onError: (error) => {
      pushToast({
        title: 'Class Archive Failed',
        description: error instanceof ApiClientError ? error.message : (error as Error).message,
        tone: 'error',
      });
    },
  });

  const promoteMutation = useMutation({
    mutationFn: (batchId: string) => coreErpService.promoteBatchSemester(batchId),
    onSuccess: async (_directory, batchId) => {
      const batch = batches.find((item) => item.batch_id === batchId);
      const nextSemester = (batch?.current_semester_number || 0) + 1;
      pushToast({
        title: 'Batch Promoted',
        description: `The batch advanced to semester ${nextSemester}. Assign its new semester subjects and faculty below.`,
        tone: 'success',
      });
      await refreshDirectory();
    },
    onError: (error) => {
      pushToast({
        title: 'Promotion Failed',
        description: error instanceof ApiClientError ? error.message : (error as Error).message,
        tone: 'error',
      });
    },
  });

  const offeringMutation = useMutation({
    mutationFn: (input: CourseOfferingInput) => coreErpService.createCourseOffering(input),
    onSuccess: async () => {
      setOfferingCourseId('');
      setOfferingFacultyId('');
      setOfferingCode('');
      setOfferingCapacity('');
      pushToast({ title: 'Subject Assigned', description: 'The course and faculty assignment was created for this class.', tone: 'success' });
      await queryClient.invalidateQueries({ queryKey: ['academics', 'offerings'] });
    },
    onError: (error) => {
      pushToast({
        title: 'Subject Assignment Failed',
        description: error instanceof ApiClientError ? error.message : (error as Error).message,
        tone: 'error',
      });
    },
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
      pushToast({ title: 'Class Timetable Saved', description: 'The teaching slot was saved with conflict checks.', tone: 'success' });
      await queryClient.invalidateQueries({ queryKey: ['academics', 'timetable-slots'] });
    },
    onError: (error) => {
      pushToast({
        title: 'Timetable Save Failed',
        description: error instanceof ApiClientError ? error.message : (error as Error).message,
        tone: 'error',
      });
    },
  });

  const deleteTimetableMutation = useMutation({
    mutationFn: (slotId: string) => coreErpService.deleteTimetableSlot(slotId),
    onSuccess: async () => {
      pushToast({ title: 'Timetable Slot Deleted', description: 'The class teaching slot was removed.', tone: 'success' });
      await queryClient.invalidateQueries({ queryKey: ['academics', 'timetable-slots'] });
    },
    onError: (error) => {
      pushToast({
        title: 'Timetable Delete Failed',
        description: error instanceof ApiClientError ? error.message : (error as Error).message,
        tone: 'error',
      });
    },
  });

  const createReasonMutation = useMutation({
    mutationFn: ({ schoolId, label }: { schoolId: string; label: string }) =>
      coreErpService.createOnDutyReason(schoolId, label),
    onSuccess: async () => {
      setNewReasonLabel('');
      pushToast({ title: 'Purpose Added', description: 'Students and staff can now select this On Duty purpose.', tone: 'success' });
      await queryClient.invalidateQueries({ queryKey: ['on-duty-reasons'] });
    },
    onError: (error) => {
      pushToast({
        title: 'Purpose Not Added',
        description: error instanceof ApiClientError ? error.message : (error as Error).message,
        tone: 'error',
      });
    },
  });

  const deactivateReasonMutation = useMutation({
    mutationFn: (reasonId: string) => coreErpService.deactivateOnDutyReason(reasonId),
    onSuccess: async () => {
      pushToast({ title: 'Purpose Deactivated', description: 'It is no longer available for new requests.', tone: 'success' });
      await queryClient.invalidateQueries({ queryKey: ['on-duty-reasons'] });
    },
    onError: (error) => {
      pushToast({
        title: 'Purpose Not Deactivated',
        description: error instanceof ApiClientError ? error.message : (error as Error).message,
        tone: 'error',
      });
    },
  });

  const selectedBatchId = classForm.batch_id || batches[0]?.batch_id || '';
  const selectedClassBatch = batches.find((batch) => batch.batch_id === selectedBatchId);

  if (!canManageClasses) {
    return (
      <Card>
        <CardContent className="py-8 text-center text-sm text-[var(--text-secondary)]">
          You do not have permission to manage classes.
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Administration</h2>
        <p className="text-xs text-[var(--text-secondary)]">
          Browse your school departments and manage classes, coordinators, semester progression, and course faculty assignments.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-3" role="tablist" aria-label="Administration categories">
        <Button
          role="tab"
          aria-selected={activeTab === 'departments'}
          variant={activeTab === 'departments' ? 'primary' : 'outline'}
          size="sm"
          className="w-full justify-center"
          onClick={() => setActiveTab('departments')}
        >
          Departments
        </Button>
        <Button
          role="tab"
          aria-selected={activeTab === 'classes'}
          variant={activeTab === 'classes' ? 'primary' : 'outline'}
          size="sm"
          className="w-full justify-center"
          onClick={() => setActiveTab('classes')}
        >
          Classes & Coordinators
        </Button>
        <Button
          role="tab"
          aria-selected={activeTab === 'subjects'}
          variant={activeTab === 'subjects' ? 'primary' : 'outline'}
          size="sm"
          className="w-full justify-center"
          onClick={() => setActiveTab('subjects')}
        >
          Subjects & Faculty
        </Button>
      </div>

      {canManageReasons && (
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">School On Duty Purposes</CardTitle>
            <CardDescription>Manage the purposes students and staff can select when applying for On Duty.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {managedReasonsQuery.isLoading ? <Skeleton lines={2} /> : managedReasonsQuery.isError ? (
              <p className="text-sm text-red-600">
                {managedReasonsQuery.error instanceof Error ? managedReasonsQuery.error.message : 'Unable to load On Duty purposes.'}
              </p>
            ) : (
              <>
                <p className="text-xs text-[var(--text-secondary)]">
                  School: {managedReasonsQuery.data?.schools[0]?.school_name || 'Not assigned'}
                </p>
                <form
                  className="flex flex-col gap-2 sm:flex-row"
                  onSubmit={(event) => {
                    event.preventDefault();
                    const schoolId = managedReasonsQuery.data?.schools[0]?.school_id;
                    if (!schoolId || !newReasonLabel.trim()) {
                      pushToast({ title: 'Purpose Required', description: 'Enter a purpose and verify your school is assigned.', tone: 'error' });
                      return;
                    }
                    createReasonMutation.mutate({ schoolId, label: newReasonLabel.trim() });
                  }}
                >
                  <Input
                    label="New Purpose"
                    value={newReasonLabel}
                    onChange={(event) => setNewReasonLabel(event.target.value)}
                    maxLength={120}
                    required
                    placeholder="e.g. Academic conference"
                  />
                  <Button type="submit" variant="primary" loading={createReasonMutation.isPending} className="self-end">
                    <Plus className="mr-1.5 h-4 w-4" /> Add Purpose
                  </Button>
                </form>
                <div className="space-y-2">
                  {(managedReasonsQuery.data?.reasons || []).map((reason) => (
                    <div key={reason.id} className="flex items-center justify-between gap-3 rounded-lg border border-[var(--border-subtle)] p-3">
                      <div>
                        <p className="text-sm font-medium text-[var(--text-primary)]">{reason.label}</p>
                        {!reason.is_active && <p className="text-xs text-[var(--text-secondary)]">Inactive</p>}
                      </div>
                      {reason.is_active && (
                        <Button
                          size="sm"
                          variant="outline"
                          loading={deactivateReasonMutation.isPending}
                          onClick={() => deactivateReasonMutation.mutate(reason.id)}
                        >
                          <Trash2 className="mr-1.5 h-4 w-4" /> Deactivate
                        </Button>
                      )}
                    </div>
                  ))}
                </div>
              </>
            )}
          </CardContent>
        </Card>
      )}

      {activeTab === 'departments' ? (
        <section className="space-y-3">
          <div>
            <h3 className="text-sm font-semibold text-[var(--text-primary)]">
              {isDeanWorkspace ? 'Departments in Your School' : 'Departments'}
            </h3>
            <p className="text-xs text-[var(--text-secondary)]">
              {isDeanWorkspace
                ? 'Department cards are limited to the school assigned to your Dean role.'
                : 'Browse departments and their school affiliations.'}
            </p>
          </div>
          {departmentsQuery.isLoading ? <Skeleton lines={4} /> : departmentsQuery.isError ? (
            <Card>
              <CardContent className="py-6 text-sm text-red-600">
                {departmentsQuery.error instanceof Error
                  ? departmentsQuery.error.message
                  : 'Unable to load departments.'}
              </CardContent>
            </Card>
          ) : isDeanWorkspace && deanSchoolIds.size === 0 ? (
            <Card>
              <CardContent className="py-6 text-sm text-[var(--text-secondary)]">
                No school scope is assigned to your Dean role.
              </CardContent>
            </Card>
          ) : departmentCards.length ? (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
              {departmentCards.map(({ department, school }) => {
                const classCount = sections.filter((section) => section.department_id === department.id).length;
                return (
                  <Card key={department.id}>
                    <CardContent className="flex h-full flex-col gap-3 p-4">
                      <div className="flex items-start justify-between gap-3">
                        <div className="flex min-w-0 items-start gap-3">
                          <Building2 className="mt-0.5 h-5 w-5 shrink-0 text-brand-emerald dark:text-brand-gold" />
                          <div className="min-w-0">
                            <h4 className="truncate text-sm font-semibold text-[var(--text-primary)]">
                              {department.name}
                            </h4>
                            <p className="mt-1 text-xs text-[var(--text-secondary)]">{school.name}</p>
                          </div>
                        </div>
                        <Badge variant="accent">{department.code}</Badge>
                      </div>
                      <div className="mt-auto flex items-center justify-between border-t border-[var(--border-subtle)] pt-3 text-xs">
                        <span className="text-[var(--text-secondary)]">Classes</span>
                        <span className="font-semibold text-[var(--text-primary)]">{classCount}</span>
                      </div>
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          ) : (
            <Card>
              <CardContent className="py-6 text-sm text-[var(--text-secondary)]">
                {isDeanWorkspace
                  ? 'No departments are registered under your school.'
                  : 'No departments are registered yet.'}
              </CardContent>
            </Card>
          )}
        </section>
      ) : directoryQuery.isLoading ? <Skeleton lines={5} /> : directoryQuery.isError ? (
        <Card><CardContent className="py-6 text-sm text-red-600">
          {directoryQuery.error instanceof Error ? directoryQuery.error.message : 'Unable to load administration data.'}
        </CardContent></Card>
      ) : activeTab === 'classes' ? (
        <div className="space-y-4">
          {batches.length > 0 && (
            <section className="space-y-3">
              <h3 className="text-sm font-semibold text-[var(--text-primary)]">Semester Progression</h3>
              <div className="grid gap-3 md:grid-cols-2">
                {batches.map((batch) => {
                  const atFinalSemester = batch.current_semester_number >= batch.total_semesters;
                  return (
                    <Card key={batch.batch_id}>
                      <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4">
                        <div>
                          <p className="text-sm font-semibold text-[var(--text-primary)]">
                            {batch.program_name} • {batch.batch_name}
                          </p>
                          <p className="text-xs text-[var(--text-secondary)]">{batch.department_name}</p>
                          <Badge variant="accent" className="mt-2">
                            {getSemesterLabel(batch.current_semester_number, batch.total_semesters)} / {batch.total_semesters}
                          </Badge>
                        </div>
                        <Button
                          size="sm"
                          variant="primary"
                          loading={promoteMutation.isPending}
                          disabled={atFinalSemester || !batch.academic_year_id}
                          onClick={() => {
                            const nextSemester = batch.current_semester_number + 1;
                            if (window.confirm(
                              `Promote all active and admitted students in ${batch.batch_name} from semester ${batch.current_semester_number} to ${nextSemester}? This action is audited.`
                            )) {
                              promoteMutation.mutate(batch.batch_id);
                            }
                          }}
                        >
                          <ArrowUpRight className="mr-1.5 h-4 w-4" />
                          {atFinalSemester ? 'Final Semester' : !batch.academic_year_id ? 'Academic Year Required' : `Promote to Sem ${batch.current_semester_number + 1}`}
                        </Button>
                      </CardContent>
                    </Card>
                  );
                })}
              </div>
              <p className="text-xs text-[var(--text-secondary)]">
                Each promotion advances one semester. Engineering batches move through two semesters per year; after promotion, assign the new semester subjects and faculty in the next tab.
              </p>
            </section>
          )}

          <Card>
            <CardHeader>
              <CardTitle className="text-sm">Create a Class</CardTitle>
              <CardDescription>Create a class section under an active program batch, for example “1st Year A”.</CardDescription>
            </CardHeader>
            <CardContent>
              <form
                className="grid grid-cols-1 gap-4 sm:grid-cols-2"
                onSubmit={(event) => {
                  event.preventDefault();
                  if (!selectedBatchId) {
                    pushToast({ title: 'Batch Required', description: 'There are no active batches in your school scope.', tone: 'error' });
                    return;
                  }
                  createClassMutation.mutate({ ...classForm, batch_id: selectedBatchId });
                }}
              >
                <div className="space-y-1.5">
                  <label htmlFor="admin-class-batch" className="block text-xs font-medium text-[var(--text-secondary)]">
                    Program Batch
                  </label>
                  <select
                    id="admin-class-batch"
                    required
                    value={selectedBatchId}
                    onChange={(event) => setClassForm((current) => ({ ...current, batch_id: event.target.value }))}
                    className="h-11 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                  >
                    {!batches.length && <option value="">No active batches</option>}
                    {batches.map((batch) => (
                      <option key={batch.batch_id} value={batch.batch_id}>
                        {batch.program_name} • {batch.batch_name}
                      </option>
                    ))}
                  </select>
                </div>
                <Input
                  label="Class / Section Name"
                  required
                  maxLength={50}
                  value={classForm.section_name}
                  onChange={(event) => setClassForm((current) => ({ ...current, section_name: event.target.value }))}
                  placeholder={selectedClassBatch
                    ? `${getSemesterLabel(selectedClassBatch.current_semester_number, selectedClassBatch.total_semesters)} A`
                    : '1st Year A'}
                />
                <Input
                  label="Capacity"
                  type="number"
                  min={1}
                  max={200}
                  step={1}
                  required
                  value={classForm.capacity}
                  onChange={(event) => setClassForm((current) => ({ ...current, capacity: Number(event.target.value) }))}
                />
                <div className="flex justify-end sm:col-span-2">
                  <Button type="submit" variant="primary" loading={createClassMutation.isPending} disabled={!batches.length}>
                    <Plus className="mr-1.5 h-4 w-4" /> Create Class
                  </Button>
                </div>
              </form>
              <p className="mt-3 text-xs text-[var(--text-secondary)]">
                Archiving retains historical records. Classes with currently enrolled students or pending OD requests cannot be archived.
              </p>
            </CardContent>
          </Card>

          <section className="space-y-3">
            <h3 className="text-sm font-semibold text-[var(--text-primary)]">Class Coordinator Assignments</h3>
            {sections.length ? (
              <div className="grid gap-3 md:grid-cols-2">
                {sections.map((section) => {
                  const availableFaculty = faculty.filter(
                    (candidate) =>
                      !candidate.assigned_section_id || candidate.assigned_section_id === section.section_id
                  );
                  const savedSelection = selectedFaculty[section.section_id];
                  const selected = availableFaculty.some((item) => item.staff_id === savedSelection)
                    ? savedSelection
                    : section.coordinator_staff_id && availableFaculty.some(
                          (item) => item.staff_id === section.coordinator_staff_id
                        )
                      ? section.coordinator_staff_id
                      : availableFaculty[0]?.staff_id || '';
                  const editing = editingSection?.section_id === section.section_id;
                  const batch = batches.find((item) => item.batch_id === section.batch_id);
                  return (
                    <Card key={section.section_id}>
                      <CardContent className="space-y-3 p-4">
                        <div>
                          {batch && (
                            <Badge variant="accent" className="mb-2">
                              {getSemesterLabel(batch.current_semester_number, batch.total_semesters)}
                            </Badge>
                          )}
                          <p className="text-sm font-semibold text-[var(--text-primary)]">
                            {section.program_name} • {section.batch_name} • {section.section_name}
                          </p>
                          <p className="text-xs text-[var(--text-secondary)]">{section.department_name}</p>
                          <p className="mt-1 text-xs text-[var(--text-secondary)]">
                            Current coordinator: {section.coordinator_name || 'Not assigned'}
                          </p>
                        </div>
                        {editing ? (
                          <div className="space-y-3">
                            <Input label="Class / Section Name" required maxLength={50} value={editName} onChange={(event) => setEditName(event.target.value)} />
                            <Input label="Capacity" type="number" min={1} max={200} step={1} required value={editCapacity} onChange={(event) => setEditCapacity(event.target.value)} />
                            <div className="flex justify-end gap-2">
                              <Button size="sm" variant="outline" onClick={() => setEditingSection(null)}>Cancel</Button>
                              <Button
                                size="sm"
                                variant="primary"
                                loading={updateClassMutation.isPending}
                                disabled={!editName.trim() || Number(editCapacity) < 1}
                                onClick={() => updateClassMutation.mutate({
                                  sectionId: section.section_id,
                                  section_name: editName.trim(),
                                  capacity: Number(editCapacity),
                                })}
                              >
                                <Save className="mr-1.5 h-4 w-4" /> Save Class
                              </Button>
                            </div>
                          </div>
                        ) : (
                          <>
                            <select
                              aria-label={`Coordinator for ${section.program_name} ${section.batch_name} ${section.section_name}`}
                              value={selected}
                              onChange={(event) => setSelectedFaculty((current) => ({
                                ...current,
                                [section.section_id]: event.target.value,
                              }))}
                              className="h-11 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                            >
                              {!availableFaculty.length && <option value="">No eligible unassigned HOD or faculty</option>}
                              {availableFaculty.map((candidate) => (
                                <option key={candidate.staff_id} value={candidate.staff_id}>
                                  {candidate.name} • {candidate.staff_code} • {candidate.designation}
                                </option>
                              ))}
                            </select>
                            <div className="flex flex-wrap justify-end gap-2">
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => {
                                  setEditingSection(section);
                                  setEditName(section.section_name);
                                  setEditCapacity(String(section.capacity));
                                }}
                              >
                                <Pencil className="mr-1.5 h-4 w-4" /> Edit Class
                              </Button>
                              <Button
                                size="sm"
                                variant="outline"
                                loading={deleteClassMutation.isPending}
                                onClick={() => {
                                  if (window.confirm(`Archive class ${section.section_name}? Historical records will be retained.`)) {
                                    deleteClassMutation.mutate(section.section_id);
                                  }
                                }}
                              >
                                <Trash2 className="mr-1.5 h-4 w-4" /> Archive
                              </Button>
                              <Button
                                size="sm"
                                variant="primary"
                                disabled={!selected || selected === section.coordinator_staff_id}
                                loading={assignMutation.isPending}
                                onClick={() => assignMutation.mutate({ sectionId: section.section_id, staffId: selected })}
                              >
                                <Users className="mr-1.5 h-4 w-4" /> Save Coordinator
                              </Button>
                            </div>
                          </>
                        )}
                      </CardContent>
                    </Card>
                  );
                })}
              </div>
            ) : (
              <Card><CardContent className="py-6 text-center text-sm text-[var(--text-secondary)]">
                No active classes are available in your school scope.
              </CardContent></Card>
            )}
          </section>
        </div>
      ) : (
        <div className="space-y-4">
          {!canManageCourses || !canReadCourses ? (
            <Card><CardContent className="py-6 text-sm text-[var(--text-secondary)]">
              You need course read and manage permissions to assign semester subjects and faculty.
            </CardContent></Card>
          ) : !sections.length ? (
            <Card><CardContent className="py-6 text-sm text-[var(--text-secondary)]">
              Create a class before assigning subjects and faculty.
            </CardContent></Card>
          ) : (
            <>
              <Card>
                <CardHeader>
                  <CardTitle className="text-sm">Assign Subjects & Faculty</CardTitle>
                  <CardDescription>Each course offering belongs to a class and semester and is assigned to a faculty member or HOD.</CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="space-y-1.5">
                      <label htmlFor="offering-section" className="block text-xs font-medium text-[var(--text-secondary)]">Class</label>
                      <select id="offering-section" value={selectedOfferingSectionId} onChange={(event) => {
                        setOfferingSectionId(event.target.value);
                        setOfferingCourseId('');
                        setOfferingSemesterId('');
                        setOfferingCode('');
                        setOfferingCapacity('');
                        setSlotForm((current) => ({ ...current, course_offering_id: '' }));
                      }} className="h-11 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]">
                        {sections.map((section) => <option key={section.section_id} value={section.section_id}>{section.program_name} • {section.batch_name} • {section.section_name}</option>)}
                      </select>
                    </div>
                    <div className="space-y-1.5">
                      <label htmlFor="offering-semester" className="block text-xs font-medium text-[var(--text-secondary)]">Semester</label>
                      <select id="offering-semester" value={offeringSemesterId || targetSemester?.id || ''} onChange={(event) => setOfferingSemesterId(event.target.value)} className="h-11 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]">
                        <option value="">Select current batch semester</option>
                        {(semestersQuery.data || []).map((semester) => <option key={semester.id} value={semester.id}>{semester.semester_name} • Semester {semester.semester_number}</option>)}
                      </select>
                    </div>
                    <div className="space-y-1.5">
                      <label htmlFor="offering-course" className="block text-xs font-medium text-[var(--text-secondary)]">Subject / Course</label>
                      <select id="offering-course" value={offeringCourseId} onChange={(event) => {
                        setOfferingCourseId(event.target.value);
                        setOfferingCode('');
                      }} className="h-11 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]">
                        <option value="">Select a subject</option>
                        {(coursesQuery.data || []).filter((course) => course.status.toLowerCase() === 'active').map((course) => <option key={course.id} value={course.id}>{course.course_code} • {course.course_name}</option>)}
                      </select>
                    </div>
                    <div className="space-y-1.5">
                      <label htmlFor="offering-faculty" className="block text-xs font-medium text-[var(--text-secondary)]">Faculty / HOD</label>
                      <select id="offering-faculty" value={offeringFacultyId} onChange={(event) => setOfferingFacultyId(event.target.value)} className="h-11 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]">
                        <option value="">Select faculty</option>
                        {faculty.map((candidate) => <option key={candidate.staff_id} value={candidate.staff_id}>{candidate.name} • {candidate.staff_code} • {candidate.designation}</option>)}
                      </select>
                    </div>
                    <Input label="Offering Code" value={offeringCode || (selectedCourse && selectedBatch && selectedSection && targetSemester ? getOfferingCode(selectedCourse.course_code, selectedBatch.batch_name, selectedSection.section_name, targetSemester.semester_number) : '')} onChange={(event) => setOfferingCode(event.target.value.toUpperCase())} maxLength={80} required />
                    <Input label="Class Capacity" type="number" min={1} max={500} step={1} value={offeringCapacity || String(selectedSection?.capacity || 60)} onChange={(event) => setOfferingCapacity(event.target.value)} required />
                  </div>
                  {selectedBatch && !selectedBatch.academic_year_id && (
                    <p className="text-xs text-red-600">This batch has no academic year configured. Set its academic year before assigning semester courses.</p>
                  )}
                  {coursesQuery.isError && <p className="text-xs text-red-600">{coursesQuery.error instanceof Error ? coursesQuery.error.message : 'Unable to load courses.'}</p>}
                  {semestersQuery.isError && <p className="text-xs text-red-600">{semestersQuery.error instanceof Error ? semestersQuery.error.message : 'Unable to load semesters.'}</p>}
                  <div className="flex justify-end">
                    <Button
                      variant="primary"
                      loading={offeringMutation.isPending}
                      disabled={!selectedSection || !selectedBatch?.academic_year_id || !offeringCourseId || !offeringFacultyId || !(offeringSemesterId || targetSemester?.id) || Number(offeringCapacity || selectedSection?.capacity || 60) < 1}
                      onClick={() => {
                        if (!selectedSection || !selectedBatch?.academic_year_id || !selectedCourse || !offeringFacultyId) return;
                        const semester = (semestersQuery.data || []).find((item) => item.id === (offeringSemesterId || targetSemester?.id));
                        if (!semester) {
                          pushToast({ title: 'Semester Required', description: 'Select a semester for the current batch.', tone: 'error' });
                          return;
                        }
                        const input: CourseOfferingInput = {
                          offering_code: offeringCode || getOfferingCode(selectedCourse.course_code, selectedBatch.batch_name, selectedSection.section_name, semester.semester_number),
                          academic_year_id: selectedBatch.academic_year_id,
                          semester_id: semester.id,
                          course_id: selectedCourse.id,
                          department_id: selectedSection.department_id,
                          section_id: selectedSection.section_id,
                          faculty_id: offeringFacultyId,
                          max_capacity: Number(offeringCapacity || selectedSection.capacity),
                        };
                        offeringMutation.mutate(input);
                      }}
                    >
                      <BookOpen className="mr-1.5 h-4 w-4" /> Assign Subject & Faculty
                    </Button>
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="text-sm">Current Class Subject Assignments</CardTitle>
                  <CardDescription>Course offerings already assigned to the selected class.</CardDescription>
                </CardHeader>
                <CardContent>
                  {offeringsQuery.isLoading ? <Skeleton lines={3} /> : offeringsQuery.isError ? (
                    <p className="text-sm text-red-600">{offeringsQuery.error instanceof Error ? offeringsQuery.error.message : 'Unable to load course assignments.'}</p>
                  ) : activeOfferings.length ? (
                    <div className="space-y-2">
                      {activeOfferings.map((offering) => {
                        const course = (coursesQuery.data || []).find((item) => item.id === offering.course_id);
                        const assignedFaculty = faculty.find((item) => item.staff_id === offering.faculty_id);
                        return (
                          <div key={offering.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border-subtle)] p-3">
                            <div>
                              <p className="text-sm font-medium text-[var(--text-primary)]">{course?.course_code || offering.offering_code} • {course?.course_name || 'Course offering'}</p>
                              <p className="text-xs text-[var(--text-secondary)]">{selectedBatch ? getSemesterLabel(selectedBatch.current_semester_number, selectedBatch.total_semesters) : 'Current semester'} • {assignedFaculty?.name || 'Faculty assignment'}</p>
                            </div>
                            <Badge variant="emerald">{offering.status}</Badge>
                          </div>
                        );
                      })}
                    </div>
                  ) : (
                    <p className="py-4 text-center text-sm text-[var(--text-secondary)]">No subjects are assigned to this class yet.</p>
                  )}
                </CardContent>
              </Card>

              {canReadTimetable && (
                <Card>
                  <CardHeader>
                    <CardTitle className="text-sm">Class Hours & Timetable</CardTitle>
                    <CardDescription>Schedule assigned subjects for this class. Room and staff conflicts are checked by the timetable service.</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    {canManageTimetable && (
                      <form
                        className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3"
                        onSubmit={(event) => {
                          event.preventDefault();
                          timetableMutation.mutate();
                        }}
                      >
                        <div className="space-y-1.5">
                          <label htmlFor="admin-timetable-course" className="block text-xs font-medium text-[var(--text-secondary)]">Assigned Subject</label>
                          <select
                            id="admin-timetable-course"
                            required
                            value={slotForm.course_offering_id}
                            onChange={(event) => setSlotForm((current) => ({ ...current, course_offering_id: event.target.value }))}
                            className="h-11 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                          >
                            <option value="">Select a subject</option>
                            {activeOfferings.map((offering) => (
                              <option key={offering.id} value={offering.id}>{offering.offering_code}</option>
                            ))}
                          </select>
                        </div>
                        <div className="space-y-1.5">
                          <label htmlFor="admin-timetable-day" className="block text-xs font-medium text-[var(--text-secondary)]">Day</label>
                          <select
                            id="admin-timetable-day"
                            value={slotForm.day_of_week}
                            onChange={(event) => setSlotForm((current) => ({ ...current, day_of_week: event.target.value }))}
                            className="h-11 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                          >
                            {['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'].map((day) => <option key={day} value={day}>{day}</option>)}
                          </select>
                        </div>
                        <Input label="Room" minLength={2} required value={slotForm.room_code} onChange={(event) => setSlotForm((current) => ({ ...current, room_code: event.target.value }))} />
                        <Input label="Start Time" type="time" required value={slotForm.start_time} onChange={(event) => setSlotForm((current) => ({ ...current, start_time: event.target.value }))} />
                        <Input label="End Time" type="time" required value={slotForm.end_time} onChange={(event) => setSlotForm((current) => ({ ...current, end_time: event.target.value }))} />
                        <div className="space-y-1.5">
                          <label htmlFor="admin-timetable-type" className="block text-xs font-medium text-[var(--text-secondary)]">Slot Type</label>
                          <select
                            id="admin-timetable-type"
                            value={slotForm.slot_type}
                            onChange={(event) => setSlotForm((current) => ({ ...current, slot_type: event.target.value }))}
                            className="h-11 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                          >
                            <option value="LECTURE">Lecture</option>
                            <option value="LAB">Lab</option>
                            <option value="TUTORIAL">Tutorial</option>
                          </select>
                        </div>
                        <div className="flex justify-end gap-2 sm:col-span-2 lg:col-span-3">
                          {editingSlotId && (
                            <Button type="button" size="sm" variant="outline" onClick={() => {
                              setEditingSlotId(null);
                              setSlotForm({ course_offering_id: '', day_of_week: 'MON', start_time: '', end_time: '', room_code: '', slot_type: 'LECTURE' });
                            }}>
                              Cancel Edit
                            </Button>
                          )}
                          <Button type="submit" size="sm" variant="primary" loading={timetableMutation.isPending} disabled={!activeOfferings.length}>
                            <CalendarClock className="mr-1.5 h-4 w-4" /> {editingSlotId ? 'Save Slot' : 'Add Class Hour'}
                          </Button>
                        </div>
                      </form>
                    )}
                    {timetableQuery.isLoading ? <Skeleton lines={3} /> : timetableQuery.isError ? (
                      <p className="text-sm text-red-600">{timetableQuery.error instanceof Error ? timetableQuery.error.message : 'Unable to load class timetable.'}</p>
                    ) : currentTimetableSlots.length ? (
                      <div className="grid gap-2 md:grid-cols-2">
                        {currentTimetableSlots.map((slot: TimetableSlotResponse) => {
                          const offering = activeOfferings.find((item) => item.id === slot.course_offering_id);
                          const course = coursesQuery.data?.find((item) => item.id === offering?.course_id);
                          return (
                            <div key={slot.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border-subtle)] p-3">
                              <div>
                                <p className="text-sm font-medium text-[var(--text-primary)]">{course?.course_code || offering?.offering_code || 'Class subject'}</p>
                                <p className="text-xs text-[var(--text-secondary)]">{slot.day_of_week} • {slot.start_time.slice(0, 5)}–{slot.end_time.slice(0, 5)} • {slot.room_code} • {slot.slot_type}</p>
                              </div>
                              {canManageTimetable && (
                                <div className="flex gap-1">
                                  <Button
                                    size="sm"
                                    variant="ghost"
                                    aria-label="Edit class hour"
                                    onClick={() => {
                                      setEditingSlotId(slot.id);
                                      setSlotForm({
                                        course_offering_id: slot.course_offering_id,
                                        day_of_week: slot.day_of_week,
                                        start_time: slot.start_time.slice(0, 5),
                                        end_time: slot.end_time.slice(0, 5),
                                        room_code: slot.room_code,
                                        slot_type: slot.slot_type,
                                      });
                                    }}
                                  >
                                    <Pencil className="h-4 w-4" />
                                  </Button>
                                  <Button
                                    size="sm"
                                    variant="ghost"
                                    aria-label="Delete class hour"
                                    loading={deleteTimetableMutation.isPending}
                                    onClick={() => {
                                      if (window.confirm('Delete this class timetable slot?')) deleteTimetableMutation.mutate(slot.id);
                                    }}
                                  >
                                    <Trash2 className="h-4 w-4 text-red-600" />
                                  </Button>
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    ) : (
                      <p className="py-3 text-center text-sm text-[var(--text-secondary)]">No class hours are scheduled for this class yet.</p>
                    )}
                  </CardContent>
                </Card>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
};
