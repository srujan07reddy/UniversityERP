import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ToastProvider } from '@/design-system/components';
import { ProfileFormBuilder } from '@/workspaces/ProfileFormBuilder';
import { ProfileModal } from '@/workspaces/ProfileModal';

const mocks = vi.hoisted(() => ({
  role: 'DEAN',
  hasPermission: vi.fn(),
  refreshSessionData: vi.fn(),
  updateProfileDisplayName: vi.fn(),
  getMyProfileForm: vi.fn(),
  updateMyProfileForm: vi.fn(),
  listProfileFormRoles: vi.fn(),
  getProfileFormConfiguration: vi.fn(),
  saveProfileFormConfiguration: vi.fn(),
}));

vi.mock('@/app/providers/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'user-1', username: 'JU009', email: 'dean@example.edu' },
    portalContext: { workspaceRole: mocks.role },
    hasPermission: mocks.hasPermission,
    refreshSessionData: mocks.refreshSessionData,
    updateProfileDisplayName: mocks.updateProfileDisplayName,
  }),
}));

vi.mock('@/services/authentication', () => ({
  authService: {
    getMyProfileForm: mocks.getMyProfileForm,
    updateMyProfileForm: mocks.updateMyProfileForm,
    listProfileFormRoles: mocks.listProfileFormRoles,
    getProfileFormConfiguration: mocks.getProfileFormConfiguration,
    saveProfileFormConfiguration: mocks.saveProfileFormConfiguration,
  },
}));

const formResponse = {
  role_code: 'DEAN',
  role_name: 'Dean',
  fields: [
    {
      key: 'display_name',
      label: 'Display Name',
      field_type: 'text' as const,
      enabled: true,
      required: false,
      custom: false,
      options: [],
      order: 0,
    },
    {
      key: 'custom_preferred_name',
      label: 'Preferred Name',
      field_type: 'text' as const,
      enabled: true,
      required: false,
      custom: true,
      options: [],
      order: 1,
    },
  ],
  values: { display_name: 'Dean', custom_preferred_name: 'Dean' },
};

const renderWithQuery = (component: React.ReactNode) => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>{component}</ToastProvider>
    </QueryClientProvider>
  );
};

describe('role-based profile forms', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.role = 'DEAN';
    mocks.hasPermission.mockReturnValue(false);
    mocks.refreshSessionData.mockResolvedValue(undefined);
    mocks.getMyProfileForm.mockResolvedValue(formResponse);
    mocks.updateMyProfileForm.mockResolvedValue({
      ...formResponse,
      values: { display_name: 'Dean Reddy', custom_preferred_name: 'Dean' },
    });
    mocks.listProfileFormRoles.mockResolvedValue([{ code: 'DEAN', name: 'Dean' }]);
    mocks.getProfileFormConfiguration.mockResolvedValue(formResponse);
    mocks.saveProfileFormConfiguration.mockResolvedValue(formResponse);
  });

  it('lets the signed-in user update fields configured for their active role', async () => {
    renderWithQuery(<ProfileModal open onClose={vi.fn()} />);

    const displayNameField = await screen.findByLabelText('Display Name');
    fireEvent.change(displayNameField, { target: { value: 'Dean Reddy' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Profile' }));

    await waitFor(() => {
      expect(mocks.updateMyProfileForm).toHaveBeenCalledWith('DEAN', {
        display_name: 'Dean Reddy',
        custom_preferred_name: 'Dean',
      });
      expect(mocks.updateProfileDisplayName).toHaveBeenCalledWith('Dean Reddy');
    });
  });

  it('shows the configurable form builder to System Admin and supports typed custom fields', async () => {
    mocks.role = 'SYSTEM_ADMIN';
    mocks.hasPermission.mockImplementation((permission: string) => permission === 'identity:profile-form:manage');
    mocks.listProfileFormRoles.mockResolvedValue([{ code: 'DEAN', name: 'Dean' }]);
    mocks.getProfileFormConfiguration.mockResolvedValue({
      ...formResponse,
      fields: [],
      values: {},
    });
    renderWithQuery(<ProfileFormBuilder />);

    const builderHeader = await screen.findByText('Role Profile Form Builder');
    fireEvent.click(builderHeader);
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Save Form' })).toBeEnabled();
    });
    fireEvent.change(await screen.findByLabelText('New Custom Field'), {
      target: { value: 'Faculty Category' },
    });
    fireEvent.change(screen.getByLabelText('Data Type'), {
      target: { value: 'select' },
    });
    fireEvent.change(screen.getByLabelText('Dropdown Options'), {
      target: { value: 'Teaching, Research' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Add Field' }));

    expect(screen.getByLabelText('Field Label')).toHaveValue('Faculty Category');
    fireEvent.click(screen.getByRole('button', { name: 'Save Form' }));

    await waitFor(() => {
      expect(mocks.saveProfileFormConfiguration).toHaveBeenCalledWith('DEAN', [
        expect.objectContaining({
          key: 'custom_faculty_category',
          field_type: 'select',
          options: ['Teaching', 'Research'],
        }),
      ]);
    });
  });

  it('does not expose profile form configuration to Executive', () => {
    mocks.role = 'EXECUTIVE';
    mocks.hasPermission.mockReturnValue(true);
    const { container } = renderWithQuery(<ProfileFormBuilder />);

    expect(container.querySelector('h3')).not.toBeInTheDocument();
    expect(mocks.listProfileFormRoles).not.toHaveBeenCalled();
  });
});
