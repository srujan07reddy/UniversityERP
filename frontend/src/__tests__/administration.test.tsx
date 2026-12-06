import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ToastProvider } from '@/design-system/components';
import { AdministrationPage } from '@/workspaces/AdministrationPage';

const mocks = vi.hoisted(() => ({
  hasPermission: vi.fn(),
  getPermissions: vi.fn(),
  getClassCoordinatorDirectory: vi.fn(),
  promoteBatchSemester: vi.fn(),
  listUniversities: vi.fn(),
  listOrgUnits: vi.fn(),
}));

vi.mock('@/app/providers/AuthContext', () => ({
  useAuth: () => ({
    hasPermission: mocks.hasPermission,
    permissions: mocks.getPermissions(),
    portalContext: { workspaceRole: 'DEAN' },
  }),
}));

vi.mock('@/services/authentication', () => ({
  authService: {
    listUniversities: mocks.listUniversities,
    listOrgUnits: mocks.listOrgUnits,
  },
}));

vi.mock('@/services/erp', () => ({
  coreErpService: {
    getClassCoordinatorDirectory: mocks.getClassCoordinatorDirectory,
    promoteBatchSemester: mocks.promoteBatchSemester,
  },
}));

describe('Administration workspace', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.hasPermission.mockImplementation((permission: string) => permission === 'academic:coordinator:manage');
    mocks.getPermissions.mockReturnValue([{
      scopes: [{
        role_code: 'DEAN',
        scope_type: 'SCHOOL',
        scope_unit_id: 'school-1',
      }],
    }]);
    mocks.getClassCoordinatorDirectory.mockResolvedValue({
      sections: [],
      batches: [{
        batch_id: 'batch-1',
        batch_name: 'CSE 2026-2030',
        program_id: 'program-1',
        program_name: 'B.Tech CSE',
        department_name: 'Engineering',
        academic_year_id: 'academic-year-1',
        current_semester_number: 1,
        total_semesters: 8,
      }],
      faculty: [],
    });
    mocks.promoteBatchSemester.mockResolvedValue({});
    mocks.listUniversities.mockResolvedValue([{ id: 'university-1' }]);
    mocks.listOrgUnits.mockResolvedValue([
      { id: 'school-1', code: 'SET', name: 'School of Engineering', unit_type: 'SCHOOL' },
      { id: 'department-1', code: 'CSE', name: 'Computer Science', unit_type: 'DEPARTMENT', parent_unit_id: 'school-1' },
      { id: 'school-2', code: 'SOM', name: 'School of Management', unit_type: 'SCHOOL' },
      { id: 'department-2', code: 'MBA', name: 'Management Studies', unit_type: 'DEPARTMENT', parent_unit_id: 'school-2' },
    ]);
    vi.spyOn(window, 'confirm').mockReturnValue(true);
  });

  it('offers one-semester batch progression and class creation in Administration', async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <AdministrationPage />
        </ToastProvider>
      </QueryClientProvider>
    );

    expect(await screen.findByText('Semester Progression')).toBeInTheDocument();
    expect(screen.getByText('1st Year • Semester 1 / 8')).toBeInTheDocument();
    expect(screen.getByText('Create a Class')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Promote to Sem 2' }));

    await waitFor(() => {
      expect(mocks.promoteBatchSemester).toHaveBeenCalledWith('batch-1');
    });
  });

  it('shows Dean department cards only for the assigned school', async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <AdministrationPage />
        </ToastProvider>
      </QueryClientProvider>
    );

    fireEvent.click(screen.getByRole('tab', { name: 'Departments' }));

    expect(await screen.findByText('Computer Science')).toBeInTheDocument();
    expect(screen.getByText('School of Engineering')).toBeInTheDocument();
    expect(screen.queryByText('Management Studies')).not.toBeInTheDocument();
  });
});
