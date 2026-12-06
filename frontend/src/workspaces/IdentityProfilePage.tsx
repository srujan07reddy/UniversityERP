import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ChevronDown,
  ChevronUp,
  KeyRound,
  Pencil,
  PlusCircle,
  ShieldCheck,
  UserCheck,
  UserCircle2,
  UserPlus,
} from 'lucide-react';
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
  useToast,
} from '@/design-system/components';
import { ApiClientError, apiRequest } from '@/services/api';
import { authService } from '@/services/authentication';
import { ProfileFormBuilder } from '@/workspaces/ProfileFormBuilder';

type CardKey = 'identity' | 'profile' | 'security' | 'executives' | 'add_staff' | 'bulk_staff' | 'assign_role' | 'scopes';

const generateTempPhone = () => `9${Math.floor(100000000 + Math.random() * 900000000)}`;

export const IdentityProfilePage: React.FC = () => {
  const { user, footprint, permissions, portalContext, refreshSessionData, hasPermission } = useAuth();
  const { pushToast } = useToast();
  const queryClient = useQueryClient();

  const [openCard, setOpenCard] = useState<CardKey | null>(null);
  const toggleCard = (key: CardKey) => setOpenCard((prev) => (prev === key ? null : key));

  const activeRole = portalContext.workspaceRole;
  const isSystemAdmin =
    activeRole === 'SYSTEM_ADMIN' && hasPermission('identity:profile-form:manage');
  const isAdminOrRegistrar =
    activeRole === 'EXECUTIVE' ||
    activeRole === 'COE' ||
    activeRole === 'FINANCE' ||
    permissions.some((p) => p.permission_code === 'access:role:manage');
  const canAddExecutiveRole =
    activeRole === 'SYSTEM_ADMIN' && hasPermission('access:role:manage');
  const isDean =
    activeRole === 'DEAN' ||
    portalContext.availableWorkspaces.includes('DEAN') ||
    permissions.some(
      (p) => p.permission_code === 'academic:attendance:approve' || p.permission_code === 'exam:results:process'
    );
  const canAssignRoles = isAdminOrRegistrar || isDean;
  const assignableRoleCodes = isAdminOrRegistrar
    ? [...(canAddExecutiveRole ? ['EXECUTIVE'] : []), 'DEAN', 'COE', 'HOD', 'FACULTY', 'STUDENT']
    : isDean
      ? ['HOD', 'FACULTY']
      : [];

  const [targetUserId, setTargetUserId] = useState('');
  const [selectedRoleCode, setSelectedRoleCode] = useState('');
  const [scopeType, setScopeType] = useState('UNIVERSITY');
  const [assignReason, setAssignReason] = useState('Assigned via Institutional Governance Portal');

  const [newStaffCode, setNewStaffCode] = useState('');
  const [newStaffFirst, setNewStaffFirst] = useState('');
  const [newStaffLast, setNewStaffLast] = useState('');
  const [newStaffEmail, setNewStaffEmail] = useState('');
  const [newStaffPhone, setNewStaffPhone] = useState(generateTempPhone);
  const [newStaffDesignation, setNewStaffDesignation] = useState('Vice-Chancellor');
  const [newStaffDeptId, setNewStaffDeptId] = useState('');
  const [newStaffGender, setNewStaffGender] = useState('MALE');
  const [newStaffDob, setNewStaffDob] = useState('1985-01-01');
  const [newStaffJoining, setNewStaffJoining] = useState('2026-01-01');
  const [execRoleTitle, setExecRoleTitle] = useState('Vice-Chancellor');
  const [execExistingStaffId, setExecExistingStaffId] = useState('');
  const [execName, setExecName] = useState('');
  const [execStaffId, setExecStaffId] = useState('');
  const [execEmail, setExecEmail] = useState('');
  const [execPhone, setExecPhone] = useState(generateTempPhone);
  const [editingExecId, setEditingExecId] = useState('');
  const [bulkLines, setBulkLines] = useState('');
  const [allowBulkUpdate, setAllowBulkUpdate] = useState(false);

  const downloadCsvTemplate = () => {
    const csv = 'name,staff_id,phone,email,school_id\nAnita Rao,FAC-101,9876543210,anita@jeppiaar.ac.in,SET\n';
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'faculty_template.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleCsvFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const text = String(reader.result || '');
      const lines = text
        .split(/\r?\n/)
        .map((l) => l.trim())
        .filter((l) => l && !l.toLowerCase().startsWith('name,'));
      setBulkLines(lines.join('\n'));
    };
    reader.readAsText(file);
  };

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');

  const { data: availableRoles = [] } = useQuery({
    queryKey: ['access-control', 'roles'],
    queryFn: () => authService.listRoles(),
    enabled: canAssignRoles,
  });

  const { data: staffList = [] } = useQuery({
    queryKey: ['staff', 'assignable'],
    queryFn: () => authService.listStaff(),
    enabled: canAssignRoles,
  });

  const { data: activeAssignments = [] } = useQuery({
    queryKey: ['access-control', 'assignments'],
    queryFn: () => authService.listAssignments(),
    enabled: canAssignRoles,
  });

  const { data: universities = [] } = useQuery({
    queryKey: ['organization', 'universities'],
    queryFn: () => authService.listUniversities(),
    enabled: canAssignRoles,
  });

  const universityId = universities[0]?.id;

  const { data: orgUnits = [] } = useQuery({
    queryKey: ['organization', 'units', universityId],
    queryFn: () => authService.listOrgUnits(universityId),
    enabled: canAssignRoles && Boolean(universityId),
  });

  const selectedRoleObj = availableRoles.find((r) => r.code === selectedRoleCode);
  const assignedUserIdsForSelectedRole = new Set(
    (Array.isArray(activeAssignments) ? activeAssignments : [])
      .filter(
        (a) =>
          a.status === 'ACTIVE' &&
          (a.role?.code === selectedRoleCode || (selectedRoleObj && a.role_id === selectedRoleObj.id))
      )
      .map((a) => a.user_id)
  );

  const eligibleStaff = (Array.isArray(staffList) ? staffList : []).filter((s) => {
    if (!s.user_id) return false;
    if (selectedRoleCode && assignedUserIdsForSelectedRole.has(s.user_id)) return false;
    const assignedSeparateRole = activeAssignments.some((assignment) => {
      const assignedRoleCode = assignment.role?.code || assignment.role_code;
      return (
        assignment.status === 'ACTIVE' &&
        assignment.user_id === s.user_id &&
        ['SYSTEM_ADMIN', 'EXECUTIVE', 'DEAN', 'HOD'].includes(assignedRoleCode || '') &&
        assignedRoleCode !== selectedRoleCode
      );
    });
    if (assignedSeparateRole) return false;
    if (selectedRoleCode === 'HOD') {
      const desig = (s.designation || '').toLowerCase();
      if (!desig.includes('professor') || desig.includes('assistant') || desig.includes('associate')) {
        return false;
      }
    }
    return true;
  });

  const passwordMutation = useMutation({
    mutationFn: async () => {
      if (!user?.id) throw new Error('Authenticated user ID missing.');
      if (newPassword.length < 8) throw new Error('New password must be at least 8 characters.');
      if (newPassword !== confirmPassword) throw new Error('New password and confirmation do not match.');
      return authService.changePassword(user.id, currentPassword, newPassword);
    },
    onSuccess: () => {
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      pushToast({ title: 'Password Updated', description: 'Your institutional password has been changed.', tone: 'success' });
    },
    onError: (err) => {
      pushToast({
        title: 'Password Change Failed',
        description: err instanceof ApiClientError ? err.message : (err as Error).message,
        tone: 'error',
      });
    },
  });

  const assignRoleMutation = useMutation({
    mutationFn: async () => {
      if (!targetUserId.trim()) throw new Error('Select a faculty/staff member.');
      if (!selectedRoleObj) throw new Error('Select a valid role.');
      return authService.assignRole({
        user_id: targetUserId.trim(),
        role_id: selectedRoleObj.id,
        scope_type: scopeType,
        assignment_reason: assignReason.trim() || 'Institutional role assignment',
      });
    },
    onSuccess: async () => {
      setTargetUserId('');
      setSelectedRoleCode('');
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['access-control', 'assignments'] }),
        refreshSessionData(),
      ]);
      pushToast({ title: 'Role Added', description: `Assigned ${selectedRoleCode} (${scopeType}) successfully.`, tone: 'success' });
    },
    onError: (err) => {
      pushToast({
        title: 'Role Assignment Failed',
        description: err instanceof ApiClientError ? err.message : (err as Error).message,
        tone: 'error',
      });
    },
  });

  const execRoleObj = availableRoles.find((r) => r.code === 'EXECUTIVE');
  const execUserIds = new Set(
    (Array.isArray(activeAssignments) ? activeAssignments : [])
      .filter((a) => a.status === 'ACTIVE' && (a.role?.code === 'EXECUTIVE' || (execRoleObj && a.role_id === execRoleObj.id)))
      .map((a) => a.user_id)
  );
  const executivesList = (Array.isArray(staffList) ? staffList : []).filter(
    (s) =>
      (s.user_id && execUserIds.has(s.user_id)) ||
      ['vice-chancellor', 'pro-vice-chancellor', 'chancellor', 'pro-chancellor', 'registrar'].includes(
        (s.designation || '').toLowerCase()
      )
  );

  const appointExecutiveMutation = useMutation({
    mutationFn: async () => {
      if (editingExecId) {
        if (!execName.trim() || !execEmail.trim() || !execPhone.trim()) {
          throw new Error('Name, Email, and Phone Number are required.');
        }
        const parts = execName.trim().split(/\s+/);
        const firstName = parts[0] || execName.trim();
        const lastName = parts.slice(1).join(' ') || 'Executive';
        const target = executivesList.find((e) => e.id === editingExecId);
        await authService.updateStaff(editingExecId, {
          first_name: firstName,
          last_name: lastName,
          institutional_email: execEmail.trim(),
          phone_number: execPhone.trim(),
          designation: execRoleTitle,
        });
        if (target?.user_id) {
          await apiRequest<unknown>(`/identity/users/${target.user_id}/profile`, {
            method: 'PATCH',
            body: JSON.stringify({
              first_name: firstName,
              last_name: lastName,
              display_name: `${execName.trim()} (${execRoleTitle})`,
            }),
          });
        }
        return { mode: 'updated' as const };
      }

      if (execExistingStaffId) {
        const chosen = (Array.isArray(staffList) ? staffList : []).find((s) => s.id === execExistingStaffId);
        if (!chosen || !chosen.user_id) throw new Error('Selected faculty must have a linked login account.');
        await authService.updateStaff(chosen.id, { designation: execRoleTitle });
        if (execRoleObj) {
          await authService.assignRole({
            user_id: chosen.user_id,
            role_id: execRoleObj.id,
            scope_type: 'UNIVERSITY',
            assignment_reason: `Appointed as ${execRoleTitle}`,
          });
        }
        return { mode: 'appointed' as const };
      }

      if (!execName.trim() || !execStaffId.trim() || !execEmail.trim() || !execPhone.trim()) {
        throw new Error('Name, Staff ID, Email, and Phone Number are required.');
      }
      const parts = execName.trim().split(/\s+/);
      const firstName = parts[0] || execName.trim();
      const lastName = parts.slice(1).join(' ') || 'Executive';
      const defaultUnitId = (Array.isArray(orgUnits) ? orgUnits : [])[0]?.id;
      if (!defaultUnitId) throw new Error('Create at least one school/unit first.');

      // Check if an Executive already holds this designation -> transfer/update profile & credentials
      const existingHolder = executivesList.find(
        (e) => (e.designation || '').toLowerCase() === execRoleTitle.toLowerCase()
      );
      if (existingHolder) {
        await authService.updateStaff(existingHolder.id, {
          first_name: firstName,
          last_name: lastName,
          institutional_email: execEmail.trim(),
          phone_number: execPhone.trim(),
        });
        if (existingHolder.user_id) {
          await apiRequest<unknown>(`/identity/users/${existingHolder.user_id}/profile`, {
            method: 'PATCH',
            body: JSON.stringify({
              first_name: firstName,
              last_name: lastName,
              display_name: `${execName.trim()} (${execRoleTitle})`,
            }),
          });
        }
        return { mode: 'transferred' as const };
      }

      const created = (await authService.createStaff({
        staff_id: execStaffId.trim(),
        first_name: firstName,
        last_name: lastName,
        date_of_birth: '1975-01-01',
        gender: 'OTHER',
        institutional_email: execEmail.trim(),
        phone_number: execPhone.trim(),
        staff_type: 'EXECUTIVE',
        designation: execRoleTitle,
        department_id: defaultUnitId,
        date_of_joining: '2026-01-01',
        login_password: execPhone.trim(),
      })) as { user_id?: string | null };

      if (created?.user_id && execRoleObj) {
        await authService.assignRole({
          user_id: created.user_id,
          role_id: execRoleObj.id,
          scope_type: 'UNIVERSITY',
          assignment_reason: `Appointed as ${execRoleTitle}`,
        });
      }
      return { mode: 'created' as const };
    },
    onSuccess: async (res) => {
      const usedPass = execPhone.trim();
      setEditingExecId('');
      setExecExistingStaffId('');
      setExecName('');
      setExecStaffId('');
      setExecEmail('');
      setExecPhone(generateTempPhone());
      await Promise.all([
        queryClient.refetchQueries({ queryKey: ['staff', 'assignable'] }),
        queryClient.refetchQueries({ queryKey: ['access-control', 'assignments'] }),
      ]);
      pushToast({
        title:
          res.mode === 'updated'
            ? 'Executive Updated'
            : res.mode === 'transferred'
              ? 'Executive Transferred'
              : 'Executive Appointed',
        description:
          res.mode === 'updated'
            ? `${execRoleTitle} details updated.`
            : res.mode === 'appointed'
              ? `${execRoleTitle} role assigned to existing faculty.`
              : `${execRoleTitle} saved. Login password (phone): ${usedPass}`,
        tone: 'success',
      });
    },
    onError: (err) => {
      pushToast({
        title: 'Executive Action Failed',
        description: err instanceof ApiClientError ? err.message : (err as Error).message,
        tone: 'error',
      });
    },
  });

  const createStaffMutation = useMutation({
    mutationFn: async () => {
      if (!newStaffCode.trim() || !newStaffFirst.trim() || !newStaffLast.trim()) {
        throw new Error('Staff code, first name, and last name are required.');
      }
      if (!newStaffDeptId) throw new Error('Select a primary department.');
      return authService.createStaff({
        staff_id: newStaffCode.trim(),
        first_name: newStaffFirst.trim(),
        last_name: newStaffLast.trim(),
        date_of_birth: newStaffDob,
        gender: newStaffGender,
        institutional_email: newStaffEmail.trim() || undefined,
        phone_number: newStaffPhone.trim() || undefined,
        staff_type: 'TEACHING',
        designation: newStaffDesignation,
        department_id: newStaffDeptId,
        date_of_joining: newStaffJoining,
        login_password: newStaffPhone.trim() || generateTempPhone(),
      });
    },
    onSuccess: async () => {
      const usedTempPass = newStaffPhone.trim();
      setNewStaffCode('');
      setNewStaffFirst('');
      setNewStaffLast('');
      setNewStaffEmail('');
      setNewStaffPhone(generateTempPhone());
      await queryClient.invalidateQueries({ queryKey: ['staff', 'assignable'] });
      pushToast({
        title: 'Faculty Added',
        description: `Faculty created. Temp password (phone): ${usedTempPass}`,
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

  const bulkStaffMutation = useMutation({
    mutationFn: async () => {
      const defaultUnitId = (Array.isArray(orgUnits) ? orgUnits : [])[0]?.id;
      if (!defaultUnitId) throw new Error('Create at least one school/department first.');
      const rows = bulkLines
        .split('\n')
        .map((line) => line.trim())
        .filter(Boolean);
      if (rows.length === 0) throw new Error('Enter at least one faculty line.');

      let added = 0;
      let updated = 0;
      let ignored = 0;
      const existingList = Array.isArray(staffList) ? staffList : [];

      for (const row of rows) {
        const parts = row.split(',').map((p) => p.trim());
        if (parts.length < 4) {
          throw new Error(`Invalid line "${row}". Format: Name, ID, Phone, Email`);
        }
        const [fullName, staffId, rawPhone, email, schoolCodeOrId] = parts;
        const phone = rawPhone.replace(/\s+/g, '');
        const matchedUnit = schoolCodeOrId
          ? (Array.isArray(orgUnits) ? orgUnits : []).find(
              (u) =>
                u.code.toLowerCase() === schoolCodeOrId.toLowerCase() ||
                u.name.toLowerCase().includes(schoolCodeOrId.toLowerCase()) ||
                u.id === schoolCodeOrId
            )
          : undefined;
        const targetUnitId = matchedUnit?.id || defaultUnitId;
        const nameParts = fullName.split(/\s+/);
        const firstName = nameParts[0] || fullName;
        const lastName = nameParts.slice(1).join(' ') || 'Faculty';

        const existing = existingList.find((s) => {
          const code = (s as { staff_id?: string; employee_code?: string }).staff_id || s.employee_code || '';
          const mail = (s as { institutional_email?: string | null }).institutional_email || '';
          return code.toLowerCase() === staffId.toLowerCase() || (email && mail.toLowerCase() === email.toLowerCase());
        }) as
          | {
              id: string;
              first_name: string;
              last_name: string;
              designation?: string | null;
              institutional_email?: string | null;
              phone_number?: string | null;
            }
          | undefined;

        if (existing) {
          const existingDeptId = (existing as { department_id?: string | null }).department_id || '';
          const empStatus = (existing as { employment_status?: string }).employment_status;
          if (empStatus === 'TERMINATED' || empStatus === 'INACTIVE') {
            await authService.activateStaff(existing.id);
            await authService.updateStaff(existing.id, {
              first_name: firstName,
              last_name: lastName,
              institutional_email: email,
              phone_number: phone,
              department_id: existingDeptId !== targetUnitId ? targetUnitId : undefined,
            });
            added += 1;
            continue;
          }

          const isSame =
            existing.first_name === firstName &&
            existing.last_name === lastName &&
            (existing.institutional_email || '') === email &&
            (existing.phone_number || '') === phone &&
            existingDeptId === targetUnitId;

          if (isSame || !allowBulkUpdate) {
            ignored += 1;
            continue;
          }

          await authService.updateStaff(existing.id, {
            first_name: firstName,
            last_name: lastName,
            institutional_email: email,
            phone_number: phone,
            department_id: existingDeptId !== targetUnitId ? targetUnitId : undefined,
          });
          updated += 1;
          continue;
        }

        await authService.createStaff({
          staff_id: staffId,
          first_name: firstName,
          last_name: lastName,
          date_of_birth: '1985-01-01',
          gender: 'OTHER',
          institutional_email: email,
          phone_number: phone,
          staff_type: 'TEACHING',
          designation: 'Faculty',
          department_id: targetUnitId,
          date_of_joining: '2026-01-01',
          login_password: phone,
        });
        added += 1;
      }
      return { added, updated, ignored };
    },
    onSuccess: async ({ added, updated, ignored }) => {
      setBulkLines('');
      await queryClient.invalidateQueries({ queryKey: ['staff', 'assignable'] });
      pushToast({
        title: 'Bulk CSV Processed',
        description: `Added: ${added} | Updated: ${updated} | Ignored: ${ignored}`,
        tone: 'success',
      });
    },
    onError: (err) => {
      pushToast({
        title: 'Bulk Import Failed',
        description: err instanceof ApiClientError ? err.message : (err as Error).message,
        tone: 'error',
      });
    },
  });

  const renderToggleHeader = (key: CardKey, icon: React.ReactNode, title: string, subtitle: string, badge?: React.ReactNode) => (
    <CardHeader
      onClick={() => toggleCard(key)}
      className="cursor-pointer flex-row items-center justify-between gap-3 select-none hover:bg-[var(--bg-muted)]/30"
    >
      <div className="flex items-center gap-3">
        {icon}
        <div>
          <CardTitle>{title}</CardTitle>
          <CardDescription>{subtitle}</CardDescription>
        </div>
      </div>
      <div className="flex items-center gap-2">
        {badge}
        {openCard === key ? <ChevronUp className="h-4 w-4 text-[var(--text-secondary)]" /> : <ChevronDown className="h-4 w-4 text-[var(--text-secondary)]" />}
      </div>
    </CardHeader>
  );

  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
      {isSystemAdmin && (
        <div className="md:col-span-2 lg:col-span-3">
          <ProfileFormBuilder />
        </div>
      )}
      <Card className={openCard === 'identity' ? 'md:col-span-2 lg:col-span-3' : ''}>
        {renderToggleHeader(
          'identity',
          <UserCircle2 className="h-5 w-5 text-brand-emerald dark:text-brand-gold" />,
          'Institutional Identity & Footprint',
          `${user?.profile?.display_name || user?.username || 'Member'} • ${user?.email || ''}`,
          <Badge variant="emerald">{user?.account_status || 'ACTIVE'}</Badge>
        )}
        {openCard === 'identity' && (
          <CardContent className="grid grid-cols-1 gap-4 text-xs sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl bg-[var(--bg-muted)]/60 p-3">
              <p className="text-[var(--text-secondary)]">Username</p>
              <p className="mt-1 font-semibold text-[var(--text-primary)]">{user?.username}</p>
            </div>
            <div className="rounded-xl bg-[var(--bg-muted)]/60 p-3">
              <p className="text-[var(--text-secondary)]">Email</p>
              <p className="mt-1 font-semibold text-[var(--text-primary)]">{user?.email}</p>
            </div>
            <div className="rounded-xl bg-[var(--bg-muted)]/60 p-3">
              <p className="text-[var(--text-secondary)]">Display Name</p>
              <p className="mt-1 font-semibold text-[var(--text-primary)]">{user?.profile?.display_name || user?.username}</p>
            </div>
            <div className="rounded-xl bg-[var(--bg-muted)]/60 p-3">
              <p className="text-[var(--text-secondary)]">Resolved Template</p>
              <p className="mt-1 font-semibold text-[var(--text-primary)]">{portalContext.templateId}</p>
            </div>
          </CardContent>
        )}
      </Card>

      <Card className={openCard === 'profile' ? 'md:col-span-2 lg:col-span-3' : ''}>
        {renderToggleHeader(
          'profile',
          <UserCheck className="h-5 w-5 text-brand-emerald dark:text-brand-gold" />,
          'Personal Profile',
          'Review fields available for your current role'
        )}
        {openCard === 'profile' && (
          <CardContent>
            <p className="text-sm text-[var(--text-secondary)]">
              Your editable profile fields are controlled by the System Admin. Use your account button at the bottom of the sidebar to open your configured profile form.
            </p>
          </CardContent>
        )}
      </Card>

      <Card className={openCard === 'security' ? 'md:col-span-2 lg:col-span-3' : ''}>
        {renderToggleHeader(
          'security',
          <KeyRound className="h-5 w-5 text-brand-emerald dark:text-brand-gold" />,
          'Account Security & Password',
          'Update your institutional login password'
        )}
        {openCard === 'security' && (
          <CardContent>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                passwordMutation.mutate();
              }}
              className="grid grid-cols-1 gap-4 sm:grid-cols-3"
            >
              <Input label="Current Password" type="password" value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} />
              <Input label="New Password" type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
              <Input label="Confirm New Password" type="password" value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} />
              <div className="sm:col-span-3 flex justify-end">
                <Button type="submit" variant="primary" size="sm" loading={passwordMutation.isPending}>
                  Update Password
                </Button>
              </div>
            </form>
          </CardContent>
        )}
      </Card>

      {isAdminOrRegistrar && (
        <Card className={openCard === 'executives' ? 'md:col-span-2 lg:col-span-3' : ''}>
          {renderToggleHeader(
            'executives',
            <UserCheck className="h-5 w-5 text-brand-emerald dark:text-brand-gold" />,
            'Executives',
            'View, appoint, or transfer University Executives',
            <Badge variant="gold">{executivesList.length} Executives</Badge>
          )}
          {openCard === 'executives' && (
            <CardContent className="space-y-5">
              {executivesList.length > 0 && (
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {executivesList.map((ex) => {
                    const exAny = ex as { staff_id?: string; institutional_email?: string | null; phone_number?: string | null };
                    return (
                      <div key={ex.id} className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-muted)]/40 p-3 text-xs">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[var(--text-primary)]">
                            {ex.first_name} {ex.last_name}
                          </span>
                          <div className="flex items-center gap-1.5">
                            <Badge variant="gold">{ex.designation}</Badge>
                            <button
                              type="button"
                              onClick={() => {
                                setEditingExecId(ex.id);
                                setExecExistingStaffId('');
                                setExecRoleTitle(ex.designation || 'Vice-Chancellor');
                                setExecName(`${ex.first_name} ${ex.last_name}`);
                                setExecStaffId(exAny.staff_id || ex.employee_code || '');
                                setExecEmail(exAny.institutional_email || '');
                                setExecPhone(exAny.phone_number || '');
                              }}
                              className="rounded-lg p-1 text-[var(--text-secondary)] hover:bg-[var(--bg-muted)]"
                              title="Edit executive details"
                            >
                              <Pencil className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </div>
                        <p className="mt-1 text-[var(--text-secondary)]">ID: {exAny.staff_id || ex.employee_code}</p>
                        <p className="text-[var(--text-secondary)]">Email: {exAny.institutional_email || '—'}</p>
                        <p className="text-[var(--text-secondary)]">Phone / Temp Pass: {exAny.phone_number || '—'}</p>
                      </div>
                    );
                  })}
                </div>
              )}

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  appointExecutiveMutation.mutate();
                }}
                className="grid grid-cols-1 gap-4 border-t border-[var(--border-subtle)] pt-4 sm:grid-cols-2 lg:grid-cols-3"
              >
                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-[var(--text-secondary)]">Executive Role</label>
                  <select
                    value={execRoleTitle}
                    onChange={(e) => setExecRoleTitle(e.target.value)}
                    className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                  >
                    <option value="Vice-Chancellor">Vice-Chancellor</option>
                    <option value="Pro-Vice-Chancellor">Pro-Vice-Chancellor</option>
                    <option value="Chancellor">Chancellor</option>
                    <option value="Pro-Chancellor">Pro-Chancellor</option>
                    <option value="Registrar">Registrar</option>
                  </select>
                </div>
                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-[var(--text-secondary)]">
                    Select Registered Faculty (Optional)
                  </label>
                  <select
                    value={execExistingStaffId}
                    onChange={(e) => {
                      const sid = e.target.value;
                      setExecExistingStaffId(sid);
                      const chosen = (Array.isArray(staffList) ? staffList : []).find((s) => s.id === sid) as
                        | {
                            id: string;
                            staff_id?: string;
                            employee_code: string;
                            first_name: string;
                            last_name: string;
                            institutional_email?: string | null;
                            phone_number?: string | null;
                          }
                        | undefined;
                      if (chosen) {
                        setExecName(`${chosen.first_name} ${chosen.last_name}`);
                        setExecStaffId(chosen.staff_id || chosen.employee_code || '');
                        setExecEmail(chosen.institutional_email || '');
                        setExecPhone(chosen.phone_number || generateTempPhone());
                      }
                    }}
                    className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                  >
                    <option value="">-- Or enter new executive below --</option>
                    {(Array.isArray(staffList) ? staffList : [])
                      .filter((s) => Boolean(s.user_id))
                      .map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.first_name} {s.last_name} ({(s as { staff_id?: string }).staff_id || s.employee_code})
                        </option>
                      ))}
                  </select>
                </div>
                <Input label="Full Name" value={execName} onChange={(e) => setExecName(e.target.value)} placeholder="Dr. R Baskaran" />
                <Input label="Staff ID" value={execStaffId} onChange={(e) => setExecStaffId(e.target.value)} placeholder="e.g. VC-001" />
                <Input label="Mail ID (Login)" type="email" value={execEmail} onChange={(e) => setExecEmail(e.target.value)} placeholder="vc@jeppiaaruniversity.ac.in" />
                <Input label="Phone Number (Temp Password)" value={execPhone} onChange={(e) => setExecPhone(e.target.value)} />
                <div className="flex items-end gap-2">
                  <Button type="submit" variant="primary" size="sm" loading={appointExecutiveMutation.isPending}>
                    {editingExecId ? 'Save Executive Details' : 'Appoint / Transfer Executive'}
                  </Button>
                  {editingExecId && (
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => {
                        setEditingExecId('');
                        setExecName('');
                        setExecStaffId('');
                        setExecEmail('');
                        setExecPhone(generateTempPhone());
                      }}
                    >
                      Cancel
                    </Button>
                  )}
                </div>
              </form>
            </CardContent>
          )}
        </Card>
      )}

      {canAssignRoles && (
        <Card className={openCard === 'add_staff' ? 'md:col-span-2 lg:col-span-3' : ''}>
          {renderToggleHeader(
            'add_staff',
            <UserPlus className="h-5 w-5 text-brand-emerald dark:text-brand-gold" />,
            'Add Faculty / Staff',
            'Register a new faculty member with automatic login account',
            <Badge variant="emerald">{Array.isArray(staffList) ? staffList.length : 0} Staff</Badge>
          )}
          {openCard === 'add_staff' && (
            <CardContent>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  createStaffMutation.mutate();
                }}
                className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3"
              >
                <Input label="Staff / Employee Code" value={newStaffCode} onChange={(e) => setNewStaffCode(e.target.value)} placeholder="e.g. FAC-2026-001" />
                <Input label="First Name" value={newStaffFirst} onChange={(e) => setNewStaffFirst(e.target.value)} />
                <Input label="Last Name" value={newStaffLast} onChange={(e) => setNewStaffLast(e.target.value)} />
                <Input label="Institutional Email (for Login)" type="email" value={newStaffEmail} onChange={(e) => setNewStaffEmail(e.target.value)} placeholder="dean@jeppiaar.ac.in" />
                <Input label="Phone Number (Temp Password)" type="text" value={newStaffPhone} onChange={(e) => setNewStaffPhone(e.target.value)} />
                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-[var(--text-secondary)]">Designation</label>
                  <select
                    value={newStaffDesignation}
                    onChange={(e) => setNewStaffDesignation(e.target.value)}
                    className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                  >
                    {isAdminOrRegistrar && (
                      <>
                        <option value="Vice-Chancellor">Vice-Chancellor</option>
                        <option value="Pro-Vice-Chancellor">Pro-Vice-Chancellor</option>
                        <option value="Chancellor">Chancellor</option>
                        <option value="Pro-Chancellor">Pro-Chancellor</option>
                        <option value="Registrar">Registrar</option>
                      </>
                    )}
                    <option value="Professor">Professor</option>
                    <option value="Associate Professor">Associate Professor</option>
                    <option value="Assistant Professor">Assistant Professor</option>
                  </select>
                </div>
                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-[var(--text-secondary)]">Primary Department</label>
                  <select
                    value={newStaffDeptId}
                    onChange={(e) => setNewStaffDeptId(e.target.value)}
                    className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                  >
                    <option value="">Select department...</option>
                    {(Array.isArray(orgUnits) ? orgUnits : []).map((u) => (
                      <option key={u.id} value={u.id}>
                        {u.name} ({u.unit_type})
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-[var(--text-secondary)]">Gender</label>
                  <select
                    value={newStaffGender}
                    onChange={(e) => setNewStaffGender(e.target.value)}
                    className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                  >
                    <option value="MALE">MALE</option>
                    <option value="FEMALE">FEMALE</option>
                    <option value="OTHER">OTHER</option>
                  </select>
                </div>
                <Input label="Date of Birth" type="date" value={newStaffDob} onChange={(e) => setNewStaffDob(e.target.value)} />
                <Input label="Date of Joining" type="date" value={newStaffJoining} onChange={(e) => setNewStaffJoining(e.target.value)} />
                <div className="sm:col-span-2 lg:col-span-3 flex justify-end">
                  <Button type="submit" variant="primary" size="sm" loading={createStaffMutation.isPending}>
                    Add Faculty
                  </Button>
                </div>
              </form>
            </CardContent>
          )}
        </Card>
      )}

      {canAssignRoles && (
        <Card className={openCard === 'bulk_staff' ? 'md:col-span-2 lg:col-span-3' : ''}>
          {renderToggleHeader(
            'bulk_staff',
            <UserPlus className="h-5 w-5 text-brand-emerald dark:text-brand-gold" />,
            'Bulk Add Faculty',
            'Paste Name, ID, Phone (temp password), and Email — one per line'
          )}
          {openCard === 'bulk_staff' && (
            <CardContent>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  bulkStaffMutation.mutate();
                }}
                className="space-y-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <Button type="button" variant="outline" size="sm" onClick={downloadCsvTemplate}>
                      Download CSV Template
                    </Button>
                    <label className="cursor-pointer rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-muted)]">
                      Upload .csv File
                      <input type="file" accept=".csv,text/csv" onChange={handleCsvFileUpload} className="hidden" />
                    </label>
                  </div>
                  <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
                    <input
                      type="checkbox"
                      checked={allowBulkUpdate}
                      onChange={(e) => setAllowBulkUpdate(e.target.checked)}
                      className="rounded border-[var(--border-subtle)]"
                    />
                    Allow updating existing faculty details
                  </label>
                </div>
                <div className="space-y-1.5">
                  <label htmlFor="bulk-faculty-csv" className="block text-xs font-medium text-[var(--text-secondary)]">
                    Faculty CSV Rows (Format: Name, Staff ID, Phone, Email, School Code/ID)
                  </label>
                  <textarea
                    id="bulk-faculty-csv"
                    name="bulk_faculty_csv"
                    rows={4}
                    value={bulkLines}
                    onChange={(e) => setBulkLines(e.target.value)}
                    placeholder={'Anita Rao, FAC-101, 9876543210, anita@jeppiaar.ac.in\nKarthik S, FAC-102, 9876543211, karthik@jeppiaar.ac.in'}
                    className="w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 text-xs text-[var(--text-primary)]"
                  />
                </div>
                <div className="flex justify-end">
                  <Button type="submit" variant="primary" size="sm" loading={bulkStaffMutation.isPending}>
                    Bulk Add Faculty
                  </Button>
                </div>
              </form>
            </CardContent>
          )}
        </Card>
      )}

      {canAssignRoles && (
        <Card className={openCard === 'assign_role' ? 'md:col-span-2 lg:col-span-3' : ''}>
          {renderToggleHeader(
            'assign_role',
            <UserCheck className="h-5 w-5 text-brand-emerald dark:text-brand-gold" />,
            'Add Role',
            'Select a role to expand assignment options',
            <Badge variant="gold">{activeRole}</Badge>
          )}
          {openCard === 'assign_role' && (
            <CardContent>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  assignRoleMutation.mutate();
                }}
                className="space-y-4"
              >
                <div className="space-y-1.5">
                  <label htmlFor="add-role-select" className="block text-xs font-medium text-[var(--text-secondary)]">Role to Add</label>
                  <select
                    id="add-role-select"
                    name="role_to_add"
                    value={selectedRoleCode}
                    onChange={(e) => {
                      const roleCode = e.target.value;
                      setSelectedRoleCode(roleCode);
                      setTargetUserId('');
                      if (roleCode === 'EXECUTIVE') setScopeType('UNIVERSITY');
                    }}
                    className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                  >
                    <option value="">Choose a role to configure...</option>
                    {assignableRoleCodes.map((code) => (
                      <option key={code} value={code}>
                        {code}
                      </option>
                    ))}
                  </select>
                </div>

                {selectedRoleCode && (
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                    <div className="space-y-1.5">
                      <label htmlFor="assign-staff-select" className="block text-xs font-medium text-[var(--text-secondary)]">Available Faculty / Staff</label>
                      <select
                        id="assign-staff-select"
                        name="assign_staff_id"
                        value={targetUserId}
                        onChange={(e) => setTargetUserId(e.target.value)}
                        className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                      >
                        <option value="">
                          {eligibleStaff.length === 0 ? 'No eligible faculty available' : 'Select faculty/staff...'}
                        </option>
                        {eligibleStaff.map((s) => (
                          <option key={s.id} value={s.user_id || ''}>
                            {s.first_name} {s.last_name} ({s.designation || s.staff_type} — {s.employee_code})
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="space-y-1.5">
                      <label htmlFor="assign-scope-select" className="block text-xs font-medium text-[var(--text-secondary)]">Scope</label>
                      <select
                        id="assign-scope-select"
                        name="assign_scope"
                        value={scopeType}
                        onChange={(e) => setScopeType(e.target.value)}
                        disabled={selectedRoleCode === 'EXECUTIVE'}
                        className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                      >
                        <option value="UNIVERSITY">UNIVERSITY</option>
                        <option value="SCHOOL">SCHOOL</option>
                        <option value="DEPARTMENT">DEPARTMENT</option>
                      </select>
                    </div>
                    <Input label="Assignment Reason" value={assignReason} onChange={(e) => setAssignReason(e.target.value)} />
                    <div className="sm:col-span-3 flex justify-end">
                      <Button type="submit" variant="primary" size="sm" loading={assignRoleMutation.isPending}>
                        <PlusCircle className="h-3.5 w-3.5" />
                        Add Role
                      </Button>
                    </div>
                  </div>
                )}
              </form>
            </CardContent>
          )}
        </Card>
      )}

      <Card className={openCard === 'scopes' ? 'md:col-span-2 lg:col-span-3' : ''}>
        {renderToggleHeader(
          'scopes',
          <ShieldCheck className="h-5 w-5 text-brand-gold-dark dark:text-brand-gold" />,
          'Effective Authorization Scopes',
          `${permissions.length} granted permissions across ${footprint?.organization_memberships.length || 0} memberships`
        )}
        {openCard === 'scopes' && (
          <CardContent>
            {permissions.length === 0 ? (
              <p className="text-xs text-[var(--text-secondary)]">
                No explicit RBAC scope grants returned beyond baseline authenticated profile access.
              </p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {permissions.map((perm, idx) => (
                  <Badge key={`${perm.permission_code}-${idx}`} variant="neutral">
                    {perm.permission_code} ({perm.scope_type})
                  </Badge>
                ))}
              </div>
            )}
          </CardContent>
        )}
      </Card>
    </div>
  );
};
