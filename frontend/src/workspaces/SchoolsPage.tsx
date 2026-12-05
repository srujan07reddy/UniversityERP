import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Building, PlusCircle, Trash2, UserCheck } from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
  useToast,
} from '@/design-system/components';
import { ApiClientError } from '@/services/api';
import { authService } from '@/services/authentication';

export const SchoolsPage: React.FC = () => {
  const { pushToast } = useToast();
  const queryClient = useQueryClient();

  const [schoolCode, setSchoolCode] = useState('');
  const [schoolName, setSchoolName] = useState('');
  const [selectedSchoolId, setSelectedSchoolId] = useState('');
  const [selectedDeanUserId, setSelectedDeanUserId] = useState('');
  const [inspectSchoolId, setInspectSchoolId] = useState('');

  const { data: universities = [] } = useQuery({
    queryKey: ['organization', 'universities'],
    queryFn: () => authService.listUniversities(),
  });

  const universityId = universities[0]?.id;

  const { data: orgUnits = [], isLoading: loadingUnits } = useQuery({
    queryKey: ['organization', 'units', universityId],
    queryFn: () => authService.listOrgUnits(universityId),
    enabled: Boolean(universityId),
  });

  const { data: staffList = [] } = useQuery({
    queryKey: ['staff', 'assignable'],
    queryFn: () => authService.listStaff(),
  });

  const { data: roles = [] } = useQuery({
    queryKey: ['access-control', 'roles'],
    queryFn: () => authService.listRoles(),
  });

  const { data: activeAssignments = [] } = useQuery({
    queryKey: ['access-control', 'assignments'],
    queryFn: () => authService.listAssignments(),
  });

  const { data: studentsList = [] } = useQuery({
    queryKey: ['students', 'school-strength'],
    queryFn: () => authService.listStudents(),
  });

  const schools = (Array.isArray(orgUnits) ? orgUnits : []).filter((u) => u.unit_type === 'SCHOOL');
  const deanRole = roles.find((r) => r.code === 'DEAN');
  const eligibleStaff = Array.isArray(staffList) ? staffList : [];
  const inspectedSchool = schools.find((s) => s.id === inspectSchoolId) || null;
  const inspectedSchoolDeans = inspectedSchool
    ? (Array.isArray(activeAssignments) ? activeAssignments : []).filter(
        (a) =>
          a.status === 'ACTIVE' &&
          (a.role?.code === 'DEAN' || (deanRole && a.role_id === deanRole.id)) &&
          (a as { scope_unit_id?: string | null }).scope_unit_id === inspectedSchool.id
      )
    : [];
  const inspectedDepartments = inspectedSchool
    ? (Array.isArray(orgUnits) ? orgUnits : []).filter(
        (u) => u.unit_type === 'DEPARTMENT' && u.parent_unit_id === inspectedSchool.id
      )
    : [];
  const inspectedDeptIds = new Set(inspectedDepartments.map((d) => d.id));
  const schoolStaffCount = inspectedSchool
    ? eligibleStaff.filter((s) => {
        const deptId = (s as { department_id?: string | null }).department_id;
        return deptId === inspectedSchool.id || (deptId ? inspectedDeptIds.has(deptId) : false);
      }).length
    : 0;
  const schoolStudentCount = inspectedSchool
    ? (Array.isArray(studentsList) ? studentsList : []).filter(
        (st) => st.department_id === inspectedSchool.id || (st.department_id ? inspectedDeptIds.has(st.department_id) : false)
      ).length
    : 0;

  const createSchoolMutation = useMutation({
    mutationFn: async () => {
      const universityId = universities[0]?.id;
      if (!universityId) throw new Error('No university record found.');
      if (!schoolCode.trim() || !schoolName.trim()) throw new Error('School code and name are required.');
      return authService.createSchool({
        university_id: universityId,
        code: schoolCode.trim().toUpperCase(),
        name: schoolName.trim(),
        unit_type: 'SCHOOL',
      });
    },
    onSuccess: async () => {
      setSchoolCode('');
      setSchoolName('');
      await queryClient.invalidateQueries({ queryKey: ['organization', 'units'] });
      pushToast({
        title: 'School Created',
        description: 'New school added to institutional hierarchy.',
        tone: 'success',
      });
    },
    onError: (err) => {
      pushToast({
        title: 'Create Failed',
        description: err instanceof ApiClientError ? err.message : (err as Error).message,
        tone: 'error',
      });
    },
  });

  const deleteSchoolMutation = useMutation({
    mutationFn: async (school: { id: string; name: string }) => authService.deleteSchool(school.id),
    onSuccess: async (_data, school) => {
      if (inspectSchoolId === school.id) setInspectSchoolId('');
      if (selectedSchoolId === school.id) setSelectedSchoolId('');
      await queryClient.invalidateQueries({ queryKey: ['organization', 'units'] });
      pushToast({
        title: 'School Deleted',
        description: 'The school was deactivated and removed from active lists. Historical records are retained.',
        tone: 'success',
      });
    },
    onError: (err) => {
      pushToast({
        title: 'Delete Failed',
        description: err instanceof ApiClientError ? err.message : (err as Error).message,
        tone: 'error',
      });
    },
  });

  const assignDeanMutation = useMutation({
    mutationFn: async () => {
      if (!selectedSchoolId) throw new Error('Select a school.');
      if (!selectedDeanUserId) throw new Error('Select a faculty/staff member.');
      const chosen = eligibleStaff.find((s) => (s.user_id || s.id) === selectedDeanUserId);
      if (chosen && !chosen.user_id) {
        throw new Error('Selected staff member has no linked login account (user_id) yet.');
      }
      if (!deanRole) throw new Error('DEAN role not found.');
      return authService.assignRole({
        user_id: selectedDeanUserId,
        role_id: deanRole.id,
        scope_type: 'SCHOOL',
        scope_unit_id: selectedSchoolId,
        assignment_reason: 'Dean assigned to School via Admin Schools Portal',
      });
    },
    onSuccess: async () => {
      setSelectedDeanUserId('');
      await queryClient.invalidateQueries({ queryKey: ['access-control', 'assignments'] });
      pushToast({
        title: 'Dean Assigned',
        description: 'DEAN role assigned to the selected school.',
        tone: 'success',
      });
    },
    onError: (err) => {
      pushToast({
        title: 'Assignment Failed',
        description: err instanceof ApiClientError ? err.message : (err as Error).message,
        tone: 'error',
      });
    },
  });

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader className="flex-row items-center justify-between">
          <div className="flex items-center gap-3">
            <Building className="h-6 w-6 text-brand-emerald dark:text-brand-gold" />
            <div>
              <CardTitle>University Schools</CardTitle>
              <CardDescription>All constituent schools registered in the institutional hierarchy</CardDescription>
            </div>
          </div>
          <Badge variant="emerald">{schools.length} Schools</Badge>
        </CardHeader>
        <CardContent>
          {loadingUnits ? (
            <p className="text-xs text-[var(--text-secondary)]">Loading schools...</p>
          ) : schools.length === 0 ? (
            <p className="text-xs text-[var(--text-secondary)]">No schools registered yet.</p>
          ) : (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {schools.map((school) => {
                const isSelected = school.id === inspectSchoolId;
                return (
                  <div key={school.id} className="group relative">
                    <button
                      type="button"
                      onClick={() => setInspectSchoolId(isSelected ? '' : school.id)}
                      className={`w-full rounded-xl border p-3.5 pb-12 text-left transition-colors ${
                        isSelected
                          ? 'border-brand-emerald bg-brand-emerald/10 dark:border-brand-gold dark:bg-brand-gold/10'
                          : 'border-[var(--border-subtle)] bg-[var(--bg-muted)]/40 hover:border-brand-emerald/60'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-semibold text-[var(--text-primary)]">{school.name}</span>
                        <Badge variant="gold">{school.code}</Badge>
                      </div>
                      <p className="mt-1 text-[11px] text-[var(--text-secondary)]">
                        {isSelected ? 'Selected — click to collapse' : 'Click to view school details'}
                      </p>
                    </button>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      aria-label={`Delete ${school.name}`}
                      title="Delete school"
                      loading={deleteSchoolMutation.isPending && deleteSchoolMutation.variables?.id === school.id}
                      className="absolute bottom-2 right-2 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100"
                      onClick={() => {
                        if (
                          window.confirm(
                            `Delete ${school.name}? The school will be deactivated, and its historical records will be retained.`
                          )
                        ) {
                          deleteSchoolMutation.mutate({ id: school.id, name: school.name });
                        }
                      }}
                    >
                      <Trash2 className="h-3.5 w-3.5 text-red-600" />
                      Delete
                    </Button>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      {inspectedSchool && (
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <div>
              <CardTitle>
                {inspectedSchool.name} ({inspectedSchool.code})
              </CardTitle>
              <CardDescription>School ID: {inspectedSchool.id}</CardDescription>
            </div>
            <Badge variant="emerald">ACTIVE</Badge>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-xl bg-[var(--bg-muted)]/60 p-3">
                <p className="text-[var(--text-secondary)]">Departments</p>
                <p className="mt-1 text-base font-bold text-[var(--text-primary)]">{inspectedDepartments.length}</p>
              </div>
              <div className="rounded-xl bg-[var(--bg-muted)]/60 p-3">
                <p className="text-[var(--text-secondary)]">Faculty Strength</p>
                <p className="mt-1 text-base font-bold text-[var(--text-primary)]">{schoolStaffCount}</p>
              </div>
              <div className="rounded-xl bg-[var(--bg-muted)]/60 p-3">
                <p className="text-[var(--text-secondary)]">Student Strength</p>
                <p className="mt-1 text-base font-bold text-[var(--text-primary)]">{schoolStudentCount}</p>
              </div>
              <div className="rounded-xl bg-[var(--bg-muted)]/60 p-3">
                <p className="text-[var(--text-secondary)]">Assigned Deans</p>
                <p className="mt-1 text-base font-bold text-[var(--text-primary)]">{inspectedSchoolDeans.length}</p>
              </div>
            </div>

            <div>
              <p className="font-semibold text-[var(--text-primary)]">Assigned Deans ({inspectedSchoolDeans.length})</p>
              {inspectedSchoolDeans.length === 0 ? (
                <p className="mt-1 text-[var(--text-secondary)]">No Dean assigned to this school yet.</p>
              ) : (
                <div className="mt-1.5 flex flex-wrap gap-2">
                  {inspectedSchoolDeans.map((d) => {
                    const staff = eligibleStaff.find((s) => s.user_id === d.user_id);
                    return (
                      <Badge key={d.id} variant="gold">
                        {staff ? `${staff.first_name} ${staff.last_name} (${staff.employee_code})` : d.user_id}
                      </Badge>
                    );
                  })}
                </div>
              )}
            </div>

            <div>
              <p className="font-semibold text-[var(--text-primary)]">
                Department Breakdown ({inspectedDepartments.length})
              </p>
              {inspectedDepartments.length === 0 ? (
                <p className="mt-1 text-[var(--text-secondary)]">
                  No departments registered under this school yet.
                </p>
              ) : (
                <div className="mt-2 grid grid-cols-1 gap-3 md:grid-cols-2">
                  {inspectedDepartments.map((dept) => {
                    const deptFaculty = eligibleStaff.filter(
                      (s) => (s as { department_id?: string | null }).department_id === dept.id
                    ).length;
                    const deptStudents = (Array.isArray(studentsList) ? studentsList : []).filter(
                      (st) => st.department_id === dept.id
                    ).length;
                    return (
                      <div
                        key={dept.id}
                        className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-muted)]/30 p-3"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-[var(--text-primary)]">{dept.name}</span>
                          <Badge variant="neutral">{dept.code}</Badge>
                        </div>
                        <p className="mt-1 text-[var(--text-secondary)]">
                          Faculty: <strong className="text-[var(--text-primary)]">{deptFaculty}</strong> • Students:{' '}
                          <strong className="text-[var(--text-primary)]">{deptStudents}</strong>
                        </p>
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          <Link to="/academics" className="rounded-md bg-[var(--bg-surface)] px-2 py-1 text-[11px] font-medium hover:underline">
                            Academics
                          </Link>
                          <Link to="/attendance" className="rounded-md bg-[var(--bg-surface)] px-2 py-1 text-[11px] font-medium hover:underline">
                            Attendance
                          </Link>
                          <Link to="/finance" className="rounded-md bg-[var(--bg-surface)] px-2 py-1 text-[11px] font-medium hover:underline">
                            Fee Payment
                          </Link>
                          <Link to="/placements" className="rounded-md bg-[var(--bg-surface)] px-2 py-1 text-[11px] font-medium hover:underline">
                            Skills & Placements
                          </Link>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader className="flex-row items-center justify-between">
          <div className="flex items-center gap-2">
            <PlusCircle className="h-5 w-5 text-brand-emerald dark:text-brand-gold" />
            <div>
              <CardTitle>Add School</CardTitle>
              <CardDescription>Create a new constituent school under the university</CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              createSchoolMutation.mutate();
            }}
            className="grid grid-cols-1 gap-4 sm:grid-cols-3"
          >
            <Input
              label="School Code"
              value={schoolCode}
              onChange={(e) => setSchoolCode(e.target.value)}
              placeholder="e.g. SET / SOM"
            />
            <Input
              label="School Name"
              value={schoolName}
              onChange={(e) => setSchoolName(e.target.value)}
              placeholder="e.g. School of Engineering & Technology"
            />
            <div className="flex items-end">
              <Button type="submit" variant="primary" size="sm" loading={createSchoolMutation.isPending}>
                Add School
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-row items-center justify-between">
          <div className="flex items-center gap-2">
            <UserCheck className="h-5 w-5 text-brand-emerald dark:text-brand-gold" />
            <div>
              <CardTitle>Assign Dean to School</CardTitle>
              <CardDescription>Grant DEAN authority scoped to a specific university school</CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              assignDeanMutation.mutate();
            }}
            className="grid grid-cols-1 gap-4 sm:grid-cols-3"
          >
            <div className="space-y-1.5">
              <label className="block text-xs font-medium text-[var(--text-secondary)]">Select School</label>
              <select
                value={selectedSchoolId}
                onChange={(e) => setSelectedSchoolId(e.target.value)}
                className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
              >
                <option value="">Choose school...</option>
                {schools.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} ({s.code})
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5">
              <label className="block text-xs font-medium text-[var(--text-secondary)]">Select Dean</label>
              <select
                value={selectedDeanUserId}
                onChange={(e) => setSelectedDeanUserId(e.target.value)}
                className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
              >
                <option value="">Choose faculty/staff...</option>
                {eligibleStaff.map((s) => (
                  <option key={s.id} value={s.user_id || s.id}>
                    {s.first_name} {s.last_name} ({s.designation || s.staff_type}
                    {s.user_id ? '' : ' — No Login Account'})
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end">
              <Button type="submit" variant="primary" size="sm" loading={assignDeanMutation.isPending}>
                Assign Dean
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
};
