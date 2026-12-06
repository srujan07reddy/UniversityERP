import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ToastProvider } from '@/design-system/components';
import { IdentityProfilePage } from '@/workspaces/IdentityProfilePage';

const mocks = vi.hoisted(() => ({
  role: 'SYSTEM_ADMIN',
  hasPermission: vi.fn(),
  listRoles: vi.fn(),
  listStaff: vi.fn(),
  listAssignments: vi.fn(),
  listUniversities: vi.fn(),
  listOrgUnits: vi.fn(),
  listProfileFormRoles: vi.fn(),
}));

vi.mock('@/app/providers/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'admin-1', username: 'admin', email: 'admin@example.edu', account_status: 'ACTIVE' },
    footprint: { organization_memberships: [] },
    permissions: [{ permission_code: 'access:role:manage' }],
    portalContext: {
      workspaceRole: mocks.role,
      availableWorkspaces: [mocks.role],
      templateId: 'system-admin',
    },
    refreshSessionData: vi.fn(),
    hasPermission: mocks.hasPermission,
  }),
}));

vi.mock('@/services/authentication', () => ({
  authService: {
    listRoles: mocks.listRoles,
    listStaff: mocks.listStaff,
    listAssignments: mocks.listAssignments,
    listUniversities: mocks.listUniversities,
    listOrgUnits: mocks.listOrgUnits,
    listProfileFormRoles: mocks.listProfileFormRoles,
  },
}));

vi.mock('@/workspaces/ProfileFormBuilder', () => ({
  ProfileFormBuilder: () => null,
}));

const renderPage = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <IdentityProfilePage />
      </ToastProvider>
    </QueryClientProvider>
  );
};

describe('System Admin role assignment', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.role = 'SYSTEM_ADMIN';
    mocks.hasPermission.mockImplementation((permission: string) =>
      ['access:role:manage', 'identity:profile-form:manage'].includes(permission)
    );
    mocks.listRoles.mockResolvedValue([
      { id: 'executive-role', code: 'EXECUTIVE', name: 'University Executive' },
      { id: 'dean-role', code: 'DEAN', name: 'Dean' },
    ]);
    mocks.listStaff.mockResolvedValue([
      {
        id: 'staff-dean',
        user_id: 'user-dean',
        staff_id: 'STAFF-1',
        employee_code: 'STAFF-1',
        department_id: 'department-1',
        first_name: 'Current',
        last_name: 'Dean',
        designation: 'Professor',
        staff_type: 'TEACHING',
      },
      {
        id: 'staff-available',
        user_id: 'user-available',
        staff_id: 'STAFF-2',
        employee_code: 'STAFF-2',
        department_id: 'department-1',
        first_name: 'Available',
        last_name: 'Member',
        designation: 'Professor',
        staff_type: 'TEACHING',
      },
    ]);
    mocks.listAssignments.mockResolvedValue([
      {
        user_id: 'user-dean',
        role_id: 'dean-role',
        role_code: 'DEAN',
        role: { code: 'DEAN', name: 'Dean' },
        status: 'ACTIVE',
      },
    ]);
    mocks.listUniversities.mockResolvedValue([{ id: 'university-1', code: 'JU', name: 'University' }]);
    mocks.listOrgUnits.mockResolvedValue([]);
    mocks.listProfileFormRoles.mockResolvedValue([]);
  });

  it('lets System Admin assign Executive only to a separate account at university scope', async () => {
    renderPage();
    fireEvent.click(screen.getByText('Add Role'));

    const roleSelect = screen.getByLabelText('Role to Add');
    expect(within(roleSelect).getByRole('option', { name: 'EXECUTIVE' })).toBeInTheDocument();
    fireEvent.change(roleSelect, { target: { value: 'EXECUTIVE' } });

    const scopeSelect = screen.getByLabelText('Scope');
    expect(scopeSelect).toHaveValue('UNIVERSITY');
    expect(scopeSelect).toBeDisabled();

    const memberSelect = screen.getByLabelText('Available Faculty / Staff');
    await within(memberSelect).findByRole('option', { name: /Available Member/ });
    expect(within(memberSelect).queryByRole('option', { name: /Current Dean/ })).not.toBeInTheDocument();
    expect(within(memberSelect).getByRole('option', { name: /Available Member/ })).toBeInTheDocument();
  });

  it('does not offer Executive assignment to an Executive user', () => {
    mocks.role = 'EXECUTIVE';
    renderPage();
    fireEvent.click(screen.getByText('Add Role'));

    expect(within(screen.getByLabelText('Role to Add')).queryByRole('option', { name: 'EXECUTIVE' }))
      .not.toBeInTheDocument();
  });
});
