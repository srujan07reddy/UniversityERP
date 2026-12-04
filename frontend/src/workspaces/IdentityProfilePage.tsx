import React, { useEffect, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { KeyRound, Pencil, Save, ShieldCheck, UserCheck, UserCircle2, X } from 'lucide-react';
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
import { ApiClientError } from '@/services/api';
import { authService, type UserProfileData } from '@/services/authentication';

interface ProfileFormState {
  first_name: string;
  middle_name: string;
  last_name: string;
  display_name: string;
  date_of_birth: string;
  gender: string;
  blood_group: string;
  address_line1: string;
  address_line2: string;
  city: string;
  state: string;
  country: string;
  postal_code: string;
  emergency_contact_name: string;
  emergency_contact_phone: string;
  emergency_contact_relationship: string;
}

const toFormState = (profile?: UserProfileData | null): ProfileFormState => ({
  first_name: profile?.first_name ?? '',
  middle_name: profile?.middle_name ?? '',
  last_name: profile?.last_name ?? '',
  display_name: profile?.display_name ?? '',
  date_of_birth: profile?.date_of_birth ? profile.date_of_birth.slice(0, 10) : '',
  gender: profile?.gender ?? '',
  blood_group: profile?.blood_group ?? '',
  address_line1: profile?.address_line1 ?? '',
  address_line2: profile?.address_line2 ?? '',
  city: profile?.city ?? '',
  state: profile?.state ?? '',
  country: profile?.country ?? '',
  postal_code: profile?.postal_code ?? '',
  emergency_contact_name: profile?.emergency_contact_name ?? '',
  emergency_contact_phone: profile?.emergency_contact_phone ?? '',
  emergency_contact_relationship: profile?.emergency_contact_relationship ?? '',
});

export const IdentityProfilePage: React.FC = () => {
  const { user, footprint, permissions, portalContext, refreshSessionData } = useAuth();
  const { pushToast } = useToast();

  const activeRole = portalContext.workspaceRole;
  const isStudent = activeRole === 'STUDENT' || user?.user_type === 'STUDENT';
  const isAcademicLeader = activeRole === 'HOD' || activeRole === 'DEAN';
  const isAdminOrRegistrar =
    activeRole === 'EXECUTIVE' ||
    activeRole === 'COE' ||
    activeRole === 'FINANCE' ||
    permissions.some((p) => p.permission_code === 'access:role:manage');
  const isDean =
    activeRole === 'DEAN' ||
    portalContext.availableWorkspaces.includes('DEAN') ||
    permissions.some(
      (p) => p.permission_code === 'academic:attendance:approve' || p.permission_code === 'exam:results:process'
    );
  const canAssignRoles = isAdminOrRegistrar || isDean;
  const assignableRoleCodes = isAdminOrRegistrar
    ? ['DEAN', 'REGISTRAR', 'COE', 'HOD', 'FACULTY', 'STUDENT']
    : isDean
      ? ['HOD', 'FACULTY']
      : [];

  const { data: availableRoles = [] } = useQuery({
    queryKey: ['access-control', 'roles'],
    queryFn: () => authService.listRoles(),
    enabled: canAssignRoles,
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
      pushToast({
        title: 'Password Updated',
        description: 'Your institutional password has been changed.',
        tone: 'success',
      });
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
      const roleObj = availableRoles.find((r) => r.code === selectedRoleCode);
      if (!targetUserId.trim()) throw new Error('Enter a target User ID.');
      if (!roleObj) throw new Error('Select a valid role.');
      return authService.assignRole({
        user_id: targetUserId.trim(),
        role_id: roleObj.id,
        scope_type: scopeType,
        assignment_reason: assignReason.trim() || 'Institutional role assignment',
      });
    },
    onSuccess: () => {
      setTargetUserId('');
      pushToast({
        title: 'Role Assigned',
        description: `Assigned ${selectedRoleCode} (${scopeType}) successfully.`,
        tone: 'success',
      });
    },
    onError: (err) => {
      pushToast({
        title: 'Role Assignment Failed',
        description: err instanceof ApiClientError ? err.message : (err as Error).message,
        tone: 'error',
      });
    },
  });

  const roleSectionTitle = isStudent
    ? 'Student Profile & Guardian Contact'
    : isAcademicLeader
      ? 'Academic Leadership & Faculty Profile'
      : isAdminOrRegistrar
        ? 'Administrative & Governance Profile'
        : 'Personal & Institutional Information';

  const roleSectionDescription = isStudent
    ? 'Manage your student personal details, residential address, and parent/guardian emergency contact'
    : isAcademicLeader
      ? 'Manage your academic profile, department/school contact details, and emergency contact'
      : isAdminOrRegistrar
        ? 'Manage your administrative identity details and institutional emergency contact'
        : 'View and update your personal details, address, and emergency contact';
  const [isEditing, setIsEditing] = useState(false);
  const [form, setForm] = useState<ProfileFormState>(() => toFormState(user?.profile));
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [targetUserId, setTargetUserId] = useState('');
  const [selectedRoleCode, setSelectedRoleCode] = useState('');
  const [scopeType, setScopeType] = useState('UNIVERSITY');
  const [assignReason, setAssignReason] = useState('Assigned via Institutional Governance Portal');

  useEffect(() => {
    if (!isEditing) {
      setForm(toFormState(user?.profile));
    }
  }, [user?.profile, isEditing]);

  const updateMutation = useMutation({
    mutationFn: async (values: ProfileFormState) => {
      if (!user?.id) throw new Error('Authenticated user ID missing.');
      const payload: Partial<UserProfileData> = {
        first_name: values.first_name.trim() || undefined,
        middle_name: values.middle_name.trim() || undefined,
        last_name: values.last_name.trim() || undefined,
        display_name: values.display_name.trim() || undefined,
        date_of_birth: values.date_of_birth.trim() || undefined,
        gender: values.gender.trim() || undefined,
        blood_group: values.blood_group.trim() || undefined,
        address_line1: values.address_line1.trim() || undefined,
        address_line2: values.address_line2.trim() || undefined,
        city: values.city.trim() || undefined,
        state: values.state.trim() || undefined,
        country: values.country.trim() || undefined,
        postal_code: values.postal_code.trim() || undefined,
        emergency_contact_name: values.emergency_contact_name.trim() || undefined,
        emergency_contact_phone: values.emergency_contact_phone.trim() || undefined,
        emergency_contact_relationship: values.emergency_contact_relationship.trim() || undefined,
      };
      return authService.updateProfile(user.id, payload);
    },
    onSuccess: async () => {
      await refreshSessionData();
      setIsEditing(false);
      pushToast({
        title: 'Profile Updated',
        description: 'Your personal information has been saved.',
        tone: 'success',
      });
    },
    onError: (err) => {
      pushToast({
        title: 'Update Failed',
        description: err instanceof ApiClientError ? err.message : 'Could not update personal information.',
        tone: 'error',
      });
    },
  });

  const handleFieldChange = (field: keyof ProfileFormState) => (e: React.ChangeEvent<HTMLInputElement>) => {
    setForm((prev) => ({ ...prev, [field]: e.target.value }));
  };

  const handleCancel = () => {
    setForm(toFormState(user?.profile));
    setIsEditing(false);
  };

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader className="flex-row items-center justify-between">
          <div className="flex items-center gap-3">
            <UserCircle2 className="h-6 w-6 text-brand-emerald dark:text-brand-gold" />
            <div>
              <CardTitle>Institutional Identity & Footprint</CardTitle>
              <CardDescription>Synchronized directly with Identity & Access Control backend</CardDescription>
            </div>
          </div>
          <Badge variant="emerald">{user?.account_status || 'ACTIVE'}</Badge>
        </CardHeader>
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
            <p className="text-[var(--text-secondary)]">Classification</p>
            <p className="mt-1 font-semibold text-[var(--text-primary)]">{user?.user_type}</p>
          </div>
          <div className="rounded-xl bg-[var(--bg-muted)]/60 p-3">
            <p className="text-[var(--text-secondary)]">Resolved Template</p>
            <p className="mt-1 font-semibold text-[var(--text-primary)]">{portalContext.templateId}</p>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-row items-center justify-between gap-3">
          <div>
            <CardTitle>{roleSectionTitle}</CardTitle>
            <CardDescription>{roleSectionDescription}</CardDescription>
          </div>
          {!isEditing ? (
            <Button variant="outline" size="sm" onClick={() => setIsEditing(true)}>
              <Pencil className="h-3.5 w-3.5" />
              Edit Profile
            </Button>
          ) : (
            <div className="flex items-center gap-2">
              <Button variant="ghost" size="sm" onClick={handleCancel} disabled={updateMutation.isPending}>
                <X className="h-3.5 w-3.5" />
                Cancel
              </Button>
              <Button
                variant="primary"
                size="sm"
                loading={updateMutation.isPending}
                onClick={() => updateMutation.mutate(form)}
              >
                <Save className="h-3.5 w-3.5" />
                Save Changes
              </Button>
            </div>
          )}
        </CardHeader>
        <CardContent>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              updateMutation.mutate(form);
            }}
            className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3"
          >
            <Input
              label="First Name"
              value={form.first_name}
              onChange={handleFieldChange('first_name')}
              disabled={!isEditing}
              placeholder="First name"
            />
            <Input
              label="Middle Name"
              value={form.middle_name}
              onChange={handleFieldChange('middle_name')}
              disabled={!isEditing}
              placeholder="Middle name"
            />
            <Input
              label="Last Name"
              value={form.last_name}
              onChange={handleFieldChange('last_name')}
              disabled={!isEditing}
              placeholder="Last name"
            />
            <Input
              label="Display Name"
              value={form.display_name}
              onChange={handleFieldChange('display_name')}
              disabled={!isEditing}
              placeholder="Preferred display name"
            />
            <Input
              label="Date of Birth"
              type="date"
              value={form.date_of_birth}
              onChange={handleFieldChange('date_of_birth')}
              disabled={!isEditing}
            />
            <Input
              label="Gender"
              value={form.gender}
              onChange={handleFieldChange('gender')}
              disabled={!isEditing}
              placeholder="e.g. Female / Male / Other"
            />
            <Input
              label="Blood Group"
              value={form.blood_group}
              onChange={handleFieldChange('blood_group')}
              disabled={!isEditing}
              placeholder="e.g. O+"
            />
            <Input
              label="Address Line 1"
              value={form.address_line1}
              onChange={handleFieldChange('address_line1')}
              disabled={!isEditing}
              placeholder="Street / House No."
            />
            <Input
              label="Address Line 2"
              value={form.address_line2}
              onChange={handleFieldChange('address_line2')}
              disabled={!isEditing}
              placeholder="Area / Landmark"
            />
            <Input
              label="City"
              value={form.city}
              onChange={handleFieldChange('city')}
              disabled={!isEditing}
              placeholder="City"
            />
            <Input
              label="State"
              value={form.state}
              onChange={handleFieldChange('state')}
              disabled={!isEditing}
              placeholder="State"
            />
            <Input
              label="Country"
              value={form.country}
              onChange={handleFieldChange('country')}
              disabled={!isEditing}
              placeholder="Country"
            />
            <Input
              label="Postal Code"
              value={form.postal_code}
              onChange={handleFieldChange('postal_code')}
              disabled={!isEditing}
              placeholder="PIN / Postal code"
            />
            <Input
              label={isStudent ? 'Parent / Guardian Name' : 'Emergency Contact Name'}
              value={form.emergency_contact_name}
              onChange={handleFieldChange('emergency_contact_name')}
              disabled={!isEditing}
              placeholder={isStudent ? 'Parent or guardian full name' : 'Contact full name'}
            />
            <Input
              label={isStudent ? 'Parent / Guardian Phone' : 'Emergency Contact Phone'}
              value={form.emergency_contact_phone}
              onChange={handleFieldChange('emergency_contact_phone')}
              disabled={!isEditing}
              placeholder="+91-..."
            />
            <Input
              label={isStudent ? 'Guardian Relationship' : 'Emergency Relationship'}
              value={form.emergency_contact_relationship}
              onChange={handleFieldChange('emergency_contact_relationship')}
              disabled={!isEditing}
              placeholder={isStudent ? 'e.g. Father / Mother / Guardian' : 'e.g. Spouse / Sibling'}
            />
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-row items-center justify-between">
          <div className="flex items-center gap-2">
            <KeyRound className="h-5 w-5 text-brand-emerald dark:text-brand-gold" />
            <div>
              <CardTitle>Account Security & Password</CardTitle>
              <CardDescription>Update your institutional login password</CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              passwordMutation.mutate();
            }}
            className="grid grid-cols-1 gap-4 sm:grid-cols-3"
          >
            <Input
              label="Current Password"
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              placeholder="Enter current password"
            />
            <Input
              label="New Password"
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Minimum 8 characters"
            />
            <Input
              label="Confirm New Password"
              type="password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Re-enter new password"
            />
            <div className="sm:col-span-3 flex justify-end">
              <Button type="submit" variant="primary" size="sm" loading={passwordMutation.isPending}>
                Update Password
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {canAssignRoles && (
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <div className="flex items-center gap-2">
              <UserCheck className="h-5 w-5 text-brand-emerald dark:text-brand-gold" />
              <div>
                <CardTitle>Authority Role Assignment</CardTitle>
                <CardDescription>
                  {isAdminOrRegistrar
                    ? 'Admin authority: assign Deans, Registrars, HODs, Faculty, or Students'
                    : 'Dean authority: assign HOD and Faculty roles within your academic scope'}
                </CardDescription>
              </div>
            </div>
            <Badge variant="gold">{activeRole}</Badge>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                assignRoleMutation.mutate();
              }}
              className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4"
            >
              <Input
                label="Target User ID (UUID)"
                value={targetUserId}
                onChange={(e) => setTargetUserId(e.target.value)}
                placeholder="e.g. 8c7f..."
              />
              <div className="space-y-1.5">
                <label className="block text-xs font-medium text-[var(--text-secondary)]">Role to Assign</label>
                <select
                  value={selectedRoleCode}
                  onChange={(e) => setSelectedRoleCode(e.target.value)}
                  className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                >
                  <option value="">Select role...</option>
                  {assignableRoleCodes.map((code) => (
                    <option key={code} value={code}>
                      {code}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1.5">
                <label className="block text-xs font-medium text-[var(--text-secondary)]">Scope</label>
                <select
                  value={scopeType}
                  onChange={(e) => setScopeType(e.target.value)}
                  className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                >
                  <option value="UNIVERSITY">UNIVERSITY</option>
                  <option value="SCHOOL">SCHOOL</option>
                  <option value="DEPARTMENT">DEPARTMENT</option>
                </select>
              </div>
              <Input
                label="Assignment Reason"
                value={assignReason}
                onChange={(e) => setAssignReason(e.target.value)}
                placeholder="Reason for assignment"
              />
              <div className="sm:col-span-2 lg:col-span-4 flex justify-end">
                <Button type="submit" variant="primary" size="sm" loading={assignRoleMutation.isPending}>
                  Assign Role
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader className="flex-row items-center justify-between">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-brand-gold-dark dark:text-brand-gold" />
            <div>
              <CardTitle>Effective Authorization Scopes</CardTitle>
              <CardDescription>
                {permissions.length} granted permissions across {footprint?.organization_memberships.length || 0}{' '}
                organizational memberships
              </CardDescription>
            </div>
          </div>
        </CardHeader>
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
      </Card>
    </div>
  );
};
