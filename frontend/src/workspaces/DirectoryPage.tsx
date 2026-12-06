import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { GraduationCap, Trash2, Users } from 'lucide-react';
import { useAuth } from '@/app/providers/AuthContext';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Modal,
  useToast,
} from '@/design-system/components';
import { ApiClientError } from '@/services/api';
import { authService } from '@/services/authentication';

type DirectoryView = 'staff' | 'students';
type RoleToggle = 'ALL' | 'HOD' | 'DEAN';
type SortBy = 'school' | 'name' | 'id' | 'designation' | 'role';

const DetailField: React.FC<{ label: string; value: React.ReactNode }> = ({ label, value }) => (
  <div className="min-w-0">
    <p className="text-[var(--text-secondary)]">{label}</p>
    <p className="break-words font-medium text-[var(--text-primary)]">{value === '' ? '—' : value ?? '—'}</p>
  </div>
);

export const DirectoryPage: React.FC = () => {
  const { hasPermission, portalContext } = useAuth();
  const { pushToast } = useToast();
  const queryClient = useQueryClient();
  const canOverrideSod = hasPermission('access:role:manage');
  const isSchoolDean = portalContext.workspaceRole === 'DEAN' || hasPermission('staff:leave:read');
  const canEditStaff = hasPermission('staff:profile:update');
  const canAssignRoles = hasPermission('access:assignment:create');

  const [view, setView] = useState<DirectoryView>('staff');
  const [schoolFilter, setSchoolFilter] = useState<string>('ALL');
  const [designationFilter, setDesignationFilter] = useState<string>('ALL');
  const [roleToggle, setRoleToggle] = useState<RoleToggle>('ALL');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [sortBy, setSortBy] = useState<SortBy>('school');
  const [selectedStaffId, setSelectedStaffId] = useState<string>('');
  const [editDesigByStaff, setEditDesigByStaff] = useState<Record<string, string>>({});
  const [editRoleByStaff, setEditRoleByStaff] = useState<Record<string, string>>({});
  const [editSchoolByStaff, setEditSchoolByStaff] = useState<Record<string, string>>({});
  const [allowSodOverride, setAllowSodOverride] = useState(false);
  const [sodOverrideReason, setSodOverrideReason] = useState('');
  const [showSodOverride, setShowSodOverride] = useState(false);

  const { data: staffList = [], isLoading: loadingStaff, isError: staffLoadFailed, error: staffLoadError } = useQuery({
    queryKey: ['staff', 'assignable'],
    queryFn: () => authService.listStaff(),
  });

  const {
    data: selectedStaffDetail,
    isLoading: loadingStaffDetail,
    isError: staffDetailFailed,
    error: staffDetailError,
  } = useQuery({
    queryKey: ['staff', 'detail', selectedStaffId],
    queryFn: () => authService.getStaffDetail(selectedStaffId),
    enabled: Boolean(selectedStaffId && view === 'staff'),
  });

  const { data: studentsList = [], isLoading: loadingStudents } = useQuery({
    queryKey: ['students', 'directory'],
    queryFn: () => authService.listStudents(),
  });

  const { data: activeAssignments = [] } = useQuery({
    queryKey: ['access-control', 'assignments'],
    queryFn: () => authService.listAssignments(),
  });

  const { data: rolesList = [] } = useQuery({
    queryKey: ['access-control', 'roles'],
    queryFn: () => authService.listRoles(),
  });

  const { data: universities = [] } = useQuery({
    queryKey: ['organization', 'universities'],
    queryFn: () => authService.listUniversities(),
  });

  const universityId = universities[0]?.id;

  const { data: orgUnits = [] } = useQuery({
    queryKey: ['organization', 'units', universityId],
    queryFn: () => authService.listOrgUnits(universityId),
    enabled: Boolean(universityId),
  });

  const schools = (Array.isArray(orgUnits) ? orgUnits : []).filter((u) => u.unit_type === 'SCHOOL');
  const getStaffSchoolId = (staff: { school_id?: string | null; department_id?: string | null }) => {
    if (staff.school_id) return staff.school_id;
    let unit = orgUnits.find((candidate) => candidate.id === staff.department_id);
    const visited = new Set<string>();
    while (unit && unit.unit_type !== 'SCHOOL' && unit.parent_unit_id && !visited.has(unit.id)) {
      visited.add(unit.id);
      unit = orgUnits.find((candidate) => candidate.id === unit?.parent_unit_id);
    }
    return unit?.unit_type === 'SCHOOL' ? unit.id : '';
  };

  const updateDesignationMutation = useMutation({
    mutationFn: async ({ staffId, designation }: { staffId: string; designation: string }) =>
      authService.updateStaff(staffId, { designation }),
    onSuccess: async (_data, variables) => {
      queryClient.setQueryData(
        ['staff', 'assignable'],
        (old: Array<{ id: string; designation?: string | null }> | undefined) =>
          Array.isArray(old)
            ? old.map((item) =>
                item.id === variables.staffId ? { ...item, designation: variables.designation } : item
              )
            : old
      );
      await queryClient.refetchQueries({ queryKey: ['staff', 'assignable'] });
      setSelectedStaffId('');
      pushToast({ title: 'Designation Updated', description: 'Staff designation saved.', tone: 'success' });
    },
    onError: (err) => {
      pushToast({
        title: 'Update Failed',
        description: err instanceof ApiClientError ? err.message : (err as Error).message,
        tone: 'error',
      });
    },
  });

  const addRoleMutation = useMutation({
    mutationFn: async ({
      staffId,
      userId,
      roleCode,
      schoolId,
      designation,
      allowSodOverride,
      sodOverrideReason,
    }: {
      staffId: string;
      userId: string;
      roleCode: string;
      schoolId: string;
      designation: string;
      allowSodOverride: boolean;
      sodOverrideReason: string;
    }) => {
      const roleObj = rolesList.find((r) => r.code === roleCode);
      if (!roleObj) throw new Error(`Role ${roleCode} not found.`);

      const scopeType = schoolId ? 'SCHOOL' : 'UNIVERSITY';
      const activeUserAssignments = (Array.isArray(activeAssignments) ? activeAssignments : []).filter(
        (assignment) => assignment.status === 'ACTIVE' && assignment.user_id === userId
      );
      const alreadyAssigned = activeUserAssignments.some(
        (assignment) =>
          (assignment.role?.code === roleCode ||
            assignment.role_code === roleCode ||
            assignment.role_id === roleObj.id) &&
          (assignment.scope_type ?? 'UNIVERSITY') === scopeType &&
          (assignment.scope_unit_id ?? null) === (schoolId || null)
      );
      const replaceAssignmentIds = activeUserAssignments
        .filter((assignment) => {
          const assignedRoleCode =
            assignment.role?.code ||
            assignment.role_code ||
            rolesList.find((candidate) => candidate.id === assignment.role_id)?.code;
          return (
            ['FACULTY', 'HOD', 'DEAN', 'COE'].includes(assignedRoleCode || '') &&
            !(
              assignedRoleCode === roleCode &&
              (assignment.scope_type ?? 'UNIVERSITY') === scopeType &&
              (assignment.scope_unit_id ?? null) === (schoolId || null)
            )
          );
        })
        .map((assignment) => assignment.id);

      if (!alreadyAssigned || replaceAssignmentIds.length > 0) {
        await authService.assignRole({
          user_id: userId,
          role_id: roleObj.id,
          scope_type: scopeType,
          scope_unit_id: schoolId || undefined,
          assignment_reason: 'Updated from Staff & Student Directory',
          replace_assignment_ids: replaceAssignmentIds,
          allow_sod_override: allowSodOverride,
          sod_override_reason: allowSodOverride ? sodOverrideReason.trim() : undefined,
        });
      }
      const currentStaff = (Array.isArray(staffList) ? staffList : []).find((s) => s.id === staffId);
      const currentSchoolId = currentStaff?.school_id || '';
      await authService.updateStaff(staffId, {
        school_id: schoolId && schoolId !== currentSchoolId ? schoolId : undefined,
        designation,
      });
      return { replaceAssignmentIds };
    },
    onSuccess: async (result, variables) => {
      const roleObj = rolesList.find((r) => r.code === variables.roleCode);
      queryClient.setQueryData(
        ['access-control', 'assignments'],
        (
          old:
            | Array<{
                id: string;
                user_id: string;
                role_id: string;
                role_code?: string | null;
                status: string;
                role?: { code: string; name: string } | null;
                scope_type?: string;
                scope_unit_id?: string | null;
              }>
            | undefined
        ) => {
          const replacedIds = new Set(result.replaceAssignmentIds);
          const base = Array.isArray(old) ? old.filter((assignment) => !replacedIds.has(assignment.id)) : [];
          const scopeType = variables.schoolId ? 'SCHOOL' : 'UNIVERSITY';
          const alreadyPresent = base.some((assignment) =>
            assignment.status === 'ACTIVE' &&
            assignment.user_id === variables.userId &&
            (assignment.role?.code === variables.roleCode ||
              assignment.role_code === variables.roleCode ||
              assignment.role_id === roleObj?.id) &&
            (assignment.scope_type ?? 'UNIVERSITY') === scopeType &&
            (assignment.scope_unit_id ?? null) === (variables.schoolId || null)
          );
          if (alreadyPresent) return base;
          return [
            ...base,
            {
              id: `local-${Date.now()}`,
              user_id: variables.userId,
              role_id: roleObj?.id || '',
              role_code: variables.roleCode,
              status: 'ACTIVE',
              role: { code: variables.roleCode, name: variables.roleCode },
              scope_type: scopeType,
              scope_unit_id: variables.schoolId || null,
            },
          ];
        }
      );
      await Promise.all([
        queryClient.refetchQueries({ queryKey: ['access-control', 'assignments'] }),
        queryClient.refetchQueries({ queryKey: ['staff', 'assignable'] }),
      ]);
      setAllowSodOverride(false);
      setSodOverrideReason('');
      setShowSodOverride(false);
      setSelectedStaffId('');
      pushToast({ title: 'Role & School Updated', description: 'Role, school, and designation saved.', tone: 'success' });
    },
    onError: (err) => {
      if (canOverrideSod && err instanceof ApiClientError && err.errorCode === 'SOD_CONFLICT_DETECTED') {
        setShowSodOverride(true);
      }
      const isExamMarksSodConflict =
        err instanceof ApiClientError &&
        err.errorCode === 'SOD_CONFLICT_DETECTED' &&
        err.message.includes('exam:marks:enter') &&
        err.message.includes('exam:marks:verify');
      pushToast({
        title: 'Role Assignment Failed',
        description:
          isExamMarksSodConflict
            ? 'This person can enter exam marks, while the selected role allows verification. Combining these duties risks self-verification. An authorized administrator may override with an audited reason.'
            : err instanceof ApiClientError && err.errorCode === 'SOD_CONFLICT_DETECTED'
              ? 'This role conflicts with duties already assigned to this person. An authorized administrator can explicitly override this conflict and provide an audit reason.'
            : err instanceof ApiClientError && err.errorCode === 'SOD_OVERRIDE_NOT_AUTHORIZED'
              ? 'Your account does not have administrator authority to override this separation-of-duties conflict.'
              : err instanceof ApiClientError
                ? err.message
                : (err as Error).message,
        tone: 'error',
      });
    },
  });

  const deleteStaffMutation = useMutation({
    mutationFn: async (staffId: string) => authService.deleteStaff(staffId),
    onSuccess: async (_data, staffId) => {
      setSelectedStaffId((selectedId) => (selectedId === staffId ? '' : selectedId));
      await queryClient.invalidateQueries({ queryKey: ['staff', 'assignable'] });
      pushToast({ title: 'Staff Removed', description: 'Staff record deactivated.', tone: 'success' });
    },
    onError: (err) => {
      pushToast({
        title: 'Delete Failed',
        description: err instanceof ApiClientError ? err.message : (err as Error).message,
        tone: 'error',
      });
    },
  });

  const deleteAllStaffMutation = useMutation({
    mutationFn: async () => {
      for (const s of filteredStaff) {
        await authService.deleteStaff(s.id);
      }
    },
    onSuccess: async () => {
      setSelectedStaffId('');
      await queryClient.invalidateQueries({ queryKey: ['staff', 'assignable'] });
      pushToast({ title: 'All Filtered Staff Removed', description: 'Cleared listed staff records.', tone: 'success' });
    },
    onError: (err) => {
      pushToast({
        title: 'Delete All Failed',
        description: err instanceof ApiClientError ? err.message : (err as Error).message,
        tone: 'error',
      });
    },
  });

  const hodRoleId = rolesList.find((r) => r.code === 'HOD')?.id;
  const deanRoleId = rolesList.find((r) => r.code === 'DEAN')?.id;
  const coeRoleId = rolesList.find((r) => r.code === 'COE')?.id;

  const hodUserIds = new Set(
    (Array.isArray(activeAssignments) ? activeAssignments : [])
      .filter((a) => a.status === 'ACTIVE' && (a.role?.code === 'HOD' || (hodRoleId && a.role_id === hodRoleId)))
      .map((a) => a.user_id)
  );
  const deanUserIds = new Set(
    (Array.isArray(activeAssignments) ? activeAssignments : [])
      .filter((a) => a.status === 'ACTIVE' && (a.role?.code === 'DEAN' || (deanRoleId && a.role_id === deanRoleId)))
      .map((a) => a.user_id)
  );
  const coeUserIds = new Set(
    (Array.isArray(activeAssignments) ? activeAssignments : [])
      .filter((a) => a.status === 'ACTIVE' && (a.role?.code === 'COE' || (coeRoleId && a.role_id === coeRoleId)))
      .map((a) => a.user_id)
  );

  const facultyRoleId = rolesList.find((r) => r.code === 'FACULTY')?.id;

  const facultyUserIds = new Set(
    (Array.isArray(activeAssignments) ? activeAssignments : [])
      .filter((a) => a.status === 'ACTIVE' && (a.role?.code === 'FACULTY' || (facultyRoleId && a.role_id === facultyRoleId)))
      .map((a) => a.user_id)
  );

  const getRoleLabel = (userId?: string | null) => {
    if (!userId) return 'Unassigned';
    const labels = [
      deanUserIds.has(userId) ? 'DEAN' : '',
      hodUserIds.has(userId) ? 'HOD' : '',
      coeUserIds.has(userId) ? 'COE' : '',
      facultyUserIds.has(userId) ? 'FACULTY' : '',
    ].filter(Boolean);
    return labels.length > 0 ? labels.join(', ') : 'Unassigned';
  };

  const filteredStaff = (Array.isArray(staffList) ? staffList : [])
    .filter((s) => {
      const empStatus = (s as { employment_status?: string }).employment_status;
      if (empStatus === 'TERMINATED' || empStatus === 'INACTIVE') return false;
      if (schoolFilter !== 'ALL') {
        if (getStaffSchoolId(s) !== schoolFilter) return false;
      }
      if (designationFilter !== 'ALL') {
        if ((s.designation || '').toLowerCase() !== designationFilter.toLowerCase()) return false;
      }
      if (roleToggle === 'HOD' && (!s.user_id || !hodUserIds.has(s.user_id))) return false;
      if (roleToggle === 'DEAN' && (!s.user_id || !deanUserIds.has(s.user_id))) return false;
      if (searchQuery.trim()) {
        const q = searchQuery.trim().toLowerCase();
        const staffCode = ((s as { staff_id?: string }).staff_id || s.employee_code || '').toLowerCase();
        const fullName = `${s.first_name} ${s.last_name}`.toLowerCase();
        const desig = (s.designation || '').toLowerCase();
        const roleText = getRoleLabel(s.user_id).toLowerCase();
        const schoolName = (orgUnits.find((u) => u.id === getStaffSchoolId(s))?.name || '').toLowerCase();
        const email = ((s as { institutional_email?: string | null }).institutional_email || '').toLowerCase();
        const phone = ((s as { phone_number?: string | null }).phone_number || '').toLowerCase();
        if (
          !staffCode.includes(q) &&
          !fullName.includes(q) &&
          !desig.includes(q) &&
          !roleText.includes(q) &&
          !schoolName.includes(q) &&
          !email.includes(q) &&
          !phone.includes(q)
        ) {
          return false;
        }
      }
      return true;
    })
    .sort((a, b) => {
      if (sortBy === 'name') {
        return `${a.first_name} ${a.last_name}`.localeCompare(`${b.first_name} ${b.last_name}`);
      }
      if (sortBy === 'id') {
        const idA = (a as { staff_id?: string }).staff_id || a.employee_code || '';
        const idB = (b as { staff_id?: string }).staff_id || b.employee_code || '';
        return idA.localeCompare(idB);
      }
      if (sortBy === 'designation') {
        return (a.designation || '').localeCompare(b.designation || '');
      }
      if (sortBy === 'role') {
        return getRoleLabel(a.user_id).localeCompare(getRoleLabel(b.user_id));
      }
      const unitA = orgUnits.find((u) => u.id === getStaffSchoolId(a))?.name || '';
      const unitB = orgUnits.find((u) => u.id === getStaffSchoolId(b))?.name || '';
      return unitA.localeCompare(unitB);
    });

  const selectedStaff = filteredStaff.find((s) => s.id === selectedStaffId) || null;
  const selectedStaffUnit = selectedStaff
    ? orgUnits.find((u) => u.id === getStaffSchoolId(selectedStaff))
    : null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Staff & Student Directory</h2>
          <p className="text-xs text-[var(--text-secondary)]">
            {isSchoolDean
              ? 'View the full profiles and employment dossiers of staff associated with your school.'
              : 'Click any row to open full details, edit designation, or assign roles.'}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant={view === 'staff' ? 'primary' : 'outline'} size="sm" onClick={() => setView('staff')}>
            <Users className="h-3.5 w-3.5" />
            Staff ({filteredStaff.length})
          </Button>
          <Button variant={view === 'students' ? 'primary' : 'outline'} size="sm" onClick={() => setView('students')}>
            <GraduationCap className="h-3.5 w-3.5" />
            Students ({Array.isArray(studentsList) ? studentsList.length : 0})
          </Button>
        </div>
      </div>

      {view === 'staff' && (
        <Card>
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle>Faculty & Staff Sheet</CardTitle>
              <CardDescription>
                {isSchoolDean ? 'Staff associated with your assigned school_id' : 'Click a row to inspect or edit'}
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search name, ID, role, school..."
                className="h-9 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-xs text-[var(--text-primary)]"
              />

              <select
                id="directory-sort-by"
                name="sort_by"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as SortBy)}
                className="h-9 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-xs text-[var(--text-primary)]"
              >
                <option value="school">Sort: School</option>
                <option value="name">Sort: Name</option>
                <option value="id">Sort: Staff ID</option>
                <option value="designation">Sort: Designation</option>
                <option value="role">Sort: Role</option>
              </select>

              {!isSchoolDean && (
                <select
                  id="directory-school-filter"
                  name="school_filter"
                  value={schoolFilter}
                  onChange={(e) => setSchoolFilter(e.target.value)}
                  className="h-9 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-xs text-[var(--text-primary)]"
                >
                  <option value="ALL">All Schools</option>
                  {schools.map((sch) => (
                    <option key={sch.id} value={sch.id}>
                      {sch.name} ({sch.code})
                    </option>
                  ))}
                </select>
              )}

              <select
                id="directory-designation-filter"
                name="designation_filter"
                value={designationFilter}
                onChange={(e) => setDesignationFilter(e.target.value)}
                className="h-9 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-xs text-[var(--text-primary)]"
              >
                <option value="ALL">All Designations</option>
                <option value="Professor">Professor</option>
                <option value="Associate Professor">Associate Professor</option>
                <option value="Assistant Professor">Assistant Professor</option>
              </select>

              <div className="flex items-center gap-1 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-muted)]/40 p-1">
                {(['ALL', 'HOD', 'DEAN'] as RoleToggle[]).map((rt) => (
                  <button
                    key={rt}
                    type="button"
                    onClick={() => setRoleToggle(rt)}
                    className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                      roleToggle === rt
                        ? 'bg-brand-emerald text-white dark:bg-brand-gold dark:text-black'
                        : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                    }`}
                  >
                    {rt === 'ALL' ? 'All Roles' : rt}
                  </button>
                ))}
              </div>

              {!isSchoolDean && filteredStaff.length > 0 && (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  loading={deleteAllStaffMutation.isPending}
                  onClick={() => deleteAllStaffMutation.mutate()}
                >
                  <Trash2 className="h-3.5 w-3.5 text-red-600" />
                  Delete All
                </Button>
              )}
            </div>
          </CardHeader>
          <CardContent>
            {loadingStaff ? (
              <p className="text-xs text-[var(--text-secondary)]">Loading staff sheet...</p>
            ) : staffLoadFailed ? (
              <p className="text-xs text-red-600">
                {staffLoadError instanceof Error ? staffLoadError.message : 'Unable to load staff directory.'}
              </p>
            ) : filteredStaff.length === 0 ? (
              <p className="text-xs text-[var(--text-secondary)]">No staff match the selected filters.</p>
            ) : (
              <div className="overflow-x-auto rounded-xl border border-[var(--border-subtle)]">
                <table className="w-full text-left text-xs">
                  <thead className="bg-[var(--bg-muted)]/60 text-[var(--text-secondary)]">
                    <tr>
                      <th className="px-3 py-2.5 font-semibold">S.No</th>
                      <th className="px-3 py-2.5 font-semibold">Staff ID</th>
                      <th className="px-3 py-2.5 font-semibold">Name</th>
                      <th className="px-3 py-2.5 font-semibold">School</th>
                      <th className="px-3 py-2.5 font-semibold">Designation</th>
                      <th className="px-3 py-2.5 font-semibold">Role</th>
                      <th className="px-3 py-2.5 font-semibold">Phone Number</th>
                      <th className="px-3 py-2.5 font-semibold">Mail ID</th>
                      <th className="px-3 py-2.5 text-right font-semibold">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {filteredStaff.map((s, idx) => {
                      const staffCode = (s as { staff_id?: string }).staff_id || s.employee_code;
                      const phone = (s as { phone_number?: string | null }).phone_number || '—';
                      const email = (s as { institutional_email?: string | null }).institutional_email || '—';
                      const isHod = Boolean(s.user_id && hodUserIds.has(s.user_id));
                      const isDean = Boolean(s.user_id && deanUserIds.has(s.user_id));
                      const roleLabel = getRoleLabel(s.user_id);
                      const schoolObj = orgUnits.find((u) => u.id === getStaffSchoolId(s));
                      return (
                        <tr
                          key={s.id}
                          className="group cursor-pointer transition-colors hover:bg-[var(--bg-muted)]/40"
                          onClick={() => {
                            const safeDesig =
                              s.designation && s.designation !== 'Faculty' && s.designation !== 'Unassigned'
                                ? s.designation
                                : 'Professor';
                            const currentRole = isDean ? 'DEAN' : isHod ? 'HOD' : coeUserIds.has(s.user_id || '') ? 'COE' : 'FACULTY';
                            setSelectedStaffId(s.id);
                            setEditDesigByStaff((prev) => ({
                              ...prev,
                              [s.id]: prev[s.id] && prev[s.id] !== 'Faculty' ? prev[s.id] : safeDesig,
                            }));
                            setEditSchoolByStaff((prev) => ({
                              ...prev,
                              [s.id]: prev[s.id] || getStaffSchoolId(s),
                            }));
                            setEditRoleByStaff((prev) => ({
                              ...prev,
                              [s.id]: prev[s.id] ?? currentRole,
                            }));
                          }}
                        >
                          <td className="px-3 py-2.5 text-[var(--text-secondary)]">{idx + 1}</td>
                          <td className="px-3 py-2.5 font-medium text-[var(--text-primary)]">{staffCode}</td>
                          <td className="px-3 py-2.5 font-semibold text-[var(--text-primary)]">
                            {s.first_name} {s.last_name}
                          </td>
                          <td className="px-3 py-2.5 text-[var(--text-secondary)]">
                            {schoolObj ? `${schoolObj.code}` : isSchoolDean ? 'Not linked' : '—'}
                          </td>
                          <td className="px-3 py-2.5">
                            <Badge variant="neutral">
                              {s.designation && s.designation !== 'Faculty' ? s.designation : 'Unassigned'}
                            </Badge>
                          </td>
                          <td className="px-3 py-2.5">
                            <Badge variant={isDean ? 'gold' : isHod ? 'emerald' : 'neutral'}>{roleLabel}</Badge>
                          </td>
                          <td className="px-3 py-2.5 text-[var(--text-secondary)]">{phone}</td>
                          <td className="px-3 py-2.5 text-[var(--text-secondary)]">{email}</td>
                          <td className="px-3 py-2.5 text-right">
                            {!isSchoolDean && (
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              loading={deleteStaffMutation.isPending && deleteStaffMutation.variables === s.id}
                              aria-label={`Delete ${s.first_name} ${s.last_name}`}
                              title="Delete staff"
                              className="opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100"
                              onClick={(event) => {
                                event.stopPropagation();
                                deleteStaffMutation.mutate(s.id);
                              }}
                            >
                              <Trash2 className="h-3.5 w-3.5 text-red-600" />
                              Delete
                            </Button>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {view === 'students' && (
        <Card>
          <CardHeader>
            <CardTitle>Enrolled Students Sheet</CardTitle>
            <CardDescription>Registered students in the university</CardDescription>
          </CardHeader>
          <CardContent>
            {loadingStudents ? (
              <p className="text-xs text-[var(--text-secondary)]">Loading students...</p>
            ) : !Array.isArray(studentsList) || studentsList.length === 0 ? (
              <p className="text-xs text-[var(--text-secondary)]">No students registered yet.</p>
            ) : (
              <div className="overflow-x-auto rounded-xl border border-[var(--border-subtle)]">
                <table className="w-full text-left text-xs">
                  <thead className="bg-[var(--bg-muted)]/60 text-[var(--text-secondary)]">
                    <tr>
                      <th className="px-3 py-2.5 font-semibold">S.No</th>
                      <th className="px-3 py-2.5 font-semibold">Admission ID</th>
                      <th className="px-3 py-2.5 font-semibold">Name</th>
                      <th className="px-3 py-2.5 font-semibold">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {studentsList.map(
                      (
                        st: {
                          id: string;
                          admission_number?: string;
                          first_name?: string;
                          last_name?: string;
                          student_status?: string;
                        },
                        idx: number
                      ) => (
                        <tr key={st.id} className="hover:bg-[var(--bg-muted)]/40">
                          <td className="px-3 py-2.5 text-[var(--text-secondary)]">{idx + 1}</td>
                          <td className="px-3 py-2.5 font-medium text-[var(--text-primary)]">
                            {st.admission_number || st.id}
                          </td>
                          <td className="px-3 py-2.5 font-semibold text-[var(--text-primary)]">
                            {st.first_name || 'Student'} {st.last_name || ''}
                          </td>
                          <td className="px-3 py-2.5">
                            <Badge variant="emerald">{st.student_status || 'ACTIVE'}</Badge>
                          </td>
                        </tr>
                      )
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      <Modal
        open={Boolean(selectedStaff)}
        onClose={() => {
          setSelectedStaffId('');
          setAllowSodOverride(false);
          setSodOverrideReason('');
          setShowSodOverride(false);
        }}
        title={selectedStaff ? `${selectedStaff.first_name} ${selectedStaff.last_name}` : 'Staff Details'}
      >
        {selectedStaff && (
          <div className="max-h-[70vh] space-y-4 overflow-y-auto pr-1 text-xs">
            {loadingStaffDetail ? (
              <p className="py-6 text-center text-[var(--text-secondary)]">Loading full staff dossier...</p>
            ) : staffDetailFailed ? (
              <p className="py-6 text-red-600">
                {staffDetailError instanceof Error ? staffDetailError.message : 'Unable to load full staff dossier.'}
              </p>
            ) : selectedStaffDetail ? (
              <>
                <section className="space-y-2 rounded-xl border border-[var(--border-subtle)] p-3">
                  <h3 className="font-semibold text-[var(--text-primary)]">Identity & Employment</h3>
                  <div className="grid grid-cols-2 gap-3">
                    <DetailField label="Staff ID" value={selectedStaffDetail.staff_id} />
                    <DetailField label="User ID" value={selectedStaffDetail.user_id} />
                    <DetailField label="Biometric ID" value={selectedStaffDetail.biometric_id} />
                    <DetailField label="Date of Birth" value={selectedStaffDetail.date_of_birth} />
                    <DetailField label="Gender" value={selectedStaffDetail.gender} />
                    <DetailField label="Blood Group" value={selectedStaffDetail.blood_group} />
                    <DetailField label="Nationality" value={selectedStaffDetail.nationality} />
                    <DetailField label="PAN" value={selectedStaffDetail.pan_number} />
                    <DetailField label="Aadhaar" value={selectedStaffDetail.aadhar_number} />
                    <DetailField label="Staff Type" value={selectedStaffDetail.staff_type} />
                    <DetailField label="Employment Type" value={selectedStaffDetail.employment_type} />
                    <DetailField label="Employment Status" value={selectedStaffDetail.employment_status} />
                    <DetailField label="Designation" value={selectedStaffDetail.designation} />
                    <DetailField label="Highest Qualification" value={selectedStaffDetail.highest_qualification} />
                    <DetailField label="Specialization" value={selectedStaffDetail.specialization_area} />
                    <DetailField label="Department ID" value={selectedStaffDetail.department_id} />
                    <DetailField
                      label="School"
                      value={selectedStaffDetail.school_id
                        ? `${selectedStaffUnit?.name || 'School'} (${selectedStaffDetail.school_id})`
                        : selectedStaffUnit?.name || 'Not linked'}
                    />
                    <DetailField label="Date Joined" value={selectedStaffDetail.date_of_joining} />
                    <DetailField label="Probation End" value={selectedStaffDetail.probation_end_date} />
                    <DetailField label="Date Relieved" value={selectedStaffDetail.date_of_relieving} />
                    <DetailField label="Relieving Reason" value={selectedStaffDetail.relieving_reason} />
                    <DetailField label="Notice Period (days)" value={selectedStaffDetail.notice_period_days} />
                    <DetailField label="Status Change Date" value={selectedStaffDetail.status_change_date} />
                    <DetailField label="Status Reason" value={selectedStaffDetail.status_reason} />
                  </div>
                </section>

                <section className="space-y-2 rounded-xl border border-[var(--border-subtle)] p-3">
                  <h3 className="font-semibold text-[var(--text-primary)]">Contact & Address</h3>
                  <div className="grid grid-cols-2 gap-3">
                    <DetailField label="Institutional Email" value={selectedStaffDetail.institutional_email} />
                    <DetailField label="Personal Email" value={selectedStaffDetail.personal_email} />
                    <DetailField label="Phone" value={selectedStaffDetail.phone_number} />
                    <DetailField label="Emergency Contact" value={selectedStaffDetail.emergency_contact_name} />
                    <DetailField label="Emergency Phone" value={selectedStaffDetail.emergency_contact_phone} />
                    <DetailField label="Emergency Relationship" value={selectedStaffDetail.emergency_contact_relationship} />
                    <DetailField label="Permanent Address" value={selectedStaffDetail.permanent_address} />
                    <DetailField label="Current Address" value={selectedStaffDetail.current_address} />
                  </div>
                </section>

                <section className="space-y-2 rounded-xl border border-[var(--border-subtle)] p-3">
                  <h3 className="font-semibold text-[var(--text-primary)]">Qualifications</h3>
                  {selectedStaffDetail.qualifications.length ? selectedStaffDetail.qualifications.map((item) => (
                    <div key={item.id} className="grid grid-cols-2 gap-3 border-t border-[var(--border-subtle)] pt-2">
                      <DetailField label="Degree" value={item.degree} />
                      <DetailField label="Field" value={item.discipline_or_field} />
                      <DetailField label="Institution" value={item.institution_name} />
                      <DetailField label="Board / University" value={item.board_or_university} />
                      <DetailField label="Year" value={item.year_of_passing} />
                      <DetailField label="Grade" value={item.percentage_or_cgpa} />
                      <DetailField label="Certificate" value={item.certificate_url} />
                      <DetailField label="Remarks" value={item.remarks} />
                    </div>
                  )) : <p className="text-[var(--text-secondary)]">No qualifications recorded.</p>}
                </section>

                <section className="space-y-2 rounded-xl border border-[var(--border-subtle)] p-3">
                  <h3 className="font-semibold text-[var(--text-primary)]">Experience</h3>
                  {selectedStaffDetail.experience_records.length ? selectedStaffDetail.experience_records.map((item) => (
                    <div key={item.id} className="grid grid-cols-2 gap-3 border-t border-[var(--border-subtle)] pt-2">
                      <DetailField label="Organization" value={item.organization_name} />
                      <DetailField label="Designation" value={item.designation} />
                      <DetailField label="Type" value={item.experience_type} />
                      <DetailField label="Period" value={`${item.start_date} – ${item.end_date || 'Present'}`} />
                      <DetailField label="Responsibilities" value={item.roles_and_responsibilities} />
                      <DetailField label="Relieving Reason" value={item.relieving_reason} />
                    </div>
                  )) : <p className="text-[var(--text-secondary)]">No experience records.</p>}
                </section>

                <section className="space-y-2 rounded-xl border border-[var(--border-subtle)] p-3">
                  <h3 className="font-semibold text-[var(--text-primary)]">Department Affiliations</h3>
                  {selectedStaffDetail.department_affiliations.length ? selectedStaffDetail.department_affiliations.map((item) => (
                    <div key={item.id} className="grid grid-cols-2 gap-3 border-t border-[var(--border-subtle)] pt-2">
                      <DetailField
                        label="Department"
                        value={orgUnits.find((unit) => unit.id === item.department_id)?.name || item.department_id}
                      />
                      <DetailField label="Affiliation Type" value={item.affiliation_type} />
                      <DetailField label="Role Title" value={item.role_title} />
                      <DetailField label="Period" value={`${item.start_date} – ${item.end_date || 'Current'}`} />
                      <DetailField label="Active" value={item.is_active ? 'Yes' : 'No'} />
                      <DetailField label="Remarks" value={item.remarks} />
                    </div>
                  )) : <p className="text-[var(--text-secondary)]">No department affiliations.</p>}
                </section>

                <section className="space-y-2 rounded-xl border border-[var(--border-subtle)] p-3">
                  <h3 className="font-semibold text-[var(--text-primary)]">Employment History</h3>
                  {selectedStaffDetail.lifecycle_events.length ? selectedStaffDetail.lifecycle_events.map((item) => (
                    <div key={item.id} className="space-y-2 border-t border-[var(--border-subtle)] pt-2">
                      <div className="grid grid-cols-2 gap-3">
                        <DetailField label="Event" value={item.event_type} />
                        <DetailField label="Recorded" value={item.created_at} />
                        <DetailField label="Previous Status" value={item.previous_status} />
                        <DetailField label="New Status" value={item.new_status} />
                        <DetailField label="Performed By" value={item.performed_by_id} />
                        <DetailField label="Reason" value={item.reason} />
                      </div>
                      {item.metadata_json && (
                        <pre className="overflow-x-auto rounded-lg bg-[var(--bg-muted)] p-2 text-[10px]">
                          {JSON.stringify(item.metadata_json, null, 2)}
                        </pre>
                      )}
                    </div>
                  )) : <p className="text-[var(--text-secondary)]">No lifecycle events.</p>}
                </section>

                {selectedStaffDetail.extra_data && Object.keys(selectedStaffDetail.extra_data).length > 0 && (
                  <section className="space-y-2 rounded-xl border border-[var(--border-subtle)] p-3">
                    <h3 className="font-semibold text-[var(--text-primary)]">Additional Details</h3>
                    <pre className="overflow-x-auto rounded-lg bg-[var(--bg-muted)] p-2 text-[10px]">
                      {JSON.stringify(selectedStaffDetail.extra_data, null, 2)}
                    </pre>
                  </section>
                )}
              </>
            ) : null}

            {!isSchoolDean && selectedStaffDetail && canEditStaff && (
              <div className="space-y-2">
                <p className="font-semibold text-[var(--text-primary)]">Update Designation</p>
                <select
                  value={editDesigByStaff[selectedStaff.id] ?? selectedStaff.designation ?? 'Professor'}
                  onChange={(e) => setEditDesigByStaff((prev) => ({ ...prev, [selectedStaff.id]: e.target.value }))}
                  className="h-9 w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 text-xs text-[var(--text-primary)]"
                >
                  <option value="Professor">Professor</option>
                  <option value="Associate Professor">Associate Professor</option>
                  <option value="Assistant Professor">Assistant Professor</option>
                </select>
              </div>
            )}

            {!isSchoolDean && canAssignRoles && selectedStaff.user_id && (
              <div className="space-y-2">
                <p className="font-semibold text-[var(--text-primary)]">Assign Role & School</p>
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    value={editRoleByStaff[selectedStaff.id] ?? 'FACULTY'}
                    onChange={(e) => {
                      setEditRoleByStaff((prev) => ({ ...prev, [selectedStaff.id]: e.target.value }));
                      setAllowSodOverride(false);
                      setSodOverrideReason('');
                      setShowSodOverride(false);
                    }}
                    className="h-9 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 text-xs text-[var(--text-primary)]"
                  >
                    <option value="FACULTY">FACULTY</option>
                    <option value="HOD">HOD</option>
                    <option value="DEAN">DEAN</option>
                    <option value="COE">COE</option>
                  </select>
                  <select
                    value={editSchoolByStaff[selectedStaff.id] ?? ''}
                    onChange={(e) => {
                      setEditSchoolByStaff((prev) => ({ ...prev, [selectedStaff.id]: e.target.value }));
                      setAllowSodOverride(false);
                      setSodOverrideReason('');
                      setShowSodOverride(false);
                    }}
                    className="h-9 min-w-0 flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 text-xs text-[var(--text-primary)]"
                  >
                    <option value="">Select school...</option>
                    {schools.map((sch) => (
                      <option key={sch.id} value={sch.id}>{sch.name} ({sch.code})</option>
                    ))}
                  </select>
                </div>
                {canOverrideSod && showSodOverride && (
                  <div className="space-y-2 rounded-lg border border-amber-500/30 bg-amber-500/5 p-3">
                    <label className="flex items-start gap-2 text-[var(--text-primary)]">
                      <input
                        type="checkbox"
                        checked={allowSodOverride}
                        onChange={(event) => setAllowSodOverride(event.target.checked)}
                        className="mt-0.5 accent-amber-600"
                      />
                      <span>
                        Override separation-of-duties conflict
                        <span className="block text-[var(--text-secondary)]">
                          Use only when approved; the override is recorded in the audit log.
                        </span>
                      </span>
                    </label>
                    {allowSodOverride && (
                      <input
                        type="text"
                        value={sodOverrideReason}
                        onChange={(event) => setSodOverrideReason(event.target.value)}
                        minLength={5}
                        maxLength={500}
                        required
                        aria-label="Reason for separation-of-duties override"
                        placeholder="Required audit reason"
                        className="h-9 w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 text-xs text-[var(--text-primary)]"
                      />
                    )}
                  </div>
                )}
              </div>
            )}

            {!isSchoolDean && (canEditStaff || (canAssignRoles && selectedStaff.user_id)) && (
              <div className="flex justify-end border-t border-[var(--border-subtle)] pt-3">
                <Button
                  type="button"
                  size="sm"
                  variant="primary"
                  loading={updateDesignationMutation.isPending || addRoleMutation.isPending}
                  onClick={async () => {
                    const designation = editDesigByStaff[selectedStaff.id] ?? selectedStaff.designation ?? 'Professor';
                    if (selectedStaff.user_id && canAssignRoles) {
                      await addRoleMutation.mutateAsync({
                        staffId: selectedStaff.id,
                        userId: selectedStaff.user_id,
                        roleCode: editRoleByStaff[selectedStaff.id] ?? 'FACULTY',
                        schoolId: editSchoolByStaff[selectedStaff.id] ?? '',
                        designation,
                        allowSodOverride: canOverrideSod && allowSodOverride,
                        sodOverrideReason,
                      });
                    } else if (canEditStaff) {
                      await updateDesignationMutation.mutateAsync({
                        staffId: selectedStaff.id,
                        designation,
                      });
                    }
                  }}
                  disabled={allowSodOverride && sodOverrideReason.trim().length < 5}
                >
                  Save
                </Button>
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
};
