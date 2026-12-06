import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ToastProvider } from '@/design-system/components';
import { WorkflowInboxPage } from '@/workspaces/WorkflowInboxPage';

const mocks = vi.hoisted(() => ({
  hasPermission: vi.fn(),
  listMyTasks: vi.fn(),
  listMyLeaveRequests: vi.fn(),
  listSchoolLeaveRequests: vi.fn(),
  listStudentOnDutyReviewQueue: vi.fn(),
}));

vi.mock('@/app/providers/AuthContext', () => ({
  useAuth: () => ({
    hasPermission: mocks.hasPermission,
    footprint: null,
  }),
}));

vi.mock('@/services/notifications', () => ({
  workflowInboxService: {
    listMyTasks: mocks.listMyTasks,
    claimTask: vi.fn(),
    decideTask: vi.fn(),
  },
}));

vi.mock('@/services/erp', () => ({
  coreErpService: {
    listMyLeaveRequests: mocks.listMyLeaveRequests,
    listSchoolLeaveRequests: mocks.listSchoolLeaveRequests,
    listStudentOnDutyReviewQueue: mocks.listStudentOnDutyReviewQueue,
  },
}));

describe('Approvals inbox', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.hasPermission.mockImplementation((permission: string) =>
      ['staff:leave:read', 'staff:leave:decide', 'student:od:decide'].includes(permission)
    );
    mocks.listMyTasks.mockResolvedValue([]);
    mocks.listMyLeaveRequests.mockResolvedValue([]);
    mocks.listSchoolLeaveRequests.mockResolvedValue([]);
    mocks.listStudentOnDutyReviewQueue.mockResolvedValue([]);
  });

  it('combines staff leave/OD and student OD review queues under Approvals', async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <WorkflowInboxPage />
        </ToastProvider>
      </QueryClientProvider>
    );

    expect(screen.getByRole('heading', { name: 'Approvals' })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Staff Leave & OD' })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Student On Duty' })).toBeInTheDocument();
    expect(await screen.findByText('No leave requests are awaiting your approval.')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Student On Duty' }));
    expect(await screen.findByText('No On Duty requests are awaiting your review.')).toBeInTheDocument();

    await waitFor(() => {
      expect(mocks.listSchoolLeaveRequests).toHaveBeenCalledOnce();
      expect(mocks.listStudentOnDutyReviewQueue).toHaveBeenCalledOnce();
    });
  });

  it('shows the staff rejection reason only after Reject is selected', async () => {
    mocks.listSchoolLeaveRequests.mockResolvedValue([{
      id: 'leave-1',
      staff_id: 'staff-1',
      staff_code: 'S001',
      staff_name: 'Staff One',
      department_id: 'department-1',
      leave_type: 'CASUAL',
      start_date: '2026-12-05',
      end_date: '2026-12-05',
      reason: 'Personal work',
      od_reason_other: false,
      status: 'PENDING',
      requester_role: 'FACULTY',
      current_approver_role: 'HOD',
      approvals: [],
      created_at: '2026-12-05T00:00:00Z',
      updated_at: '2026-12-05T00:00:00Z',
    }]);
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <WorkflowInboxPage />
        </ToastProvider>
      </QueryClientProvider>
    );

    expect(await screen.findByText('Staff One')).toBeInTheDocument();
    expect(screen.queryByRole('textbox', { name: /rejection reason/i })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /reject/i }));
    expect(await screen.findByRole('textbox', { name: /rejection reason/i })).toBeInTheDocument();
  });

  it('shows the student rejection reason only after Reject is selected', async () => {
    mocks.listStudentOnDutyReviewQueue.mockResolvedValue([{
      id: 'student-od-1',
      student_id: 'student-1',
      admission_number: 'A001',
      student_name: 'Student One',
      section_id: 'section-1',
      section_name: 'CSE-A',
      department_id: 'department-1',
      start_date: '2026-12-05',
      end_date: '2026-12-05',
      reason: 'Competition',
      od_reason_other: false,
      status: 'PENDING',
      current_stage: 'CLASS_COORDINATOR',
      actions: [],
      created_at: '2026-12-05T00:00:00Z',
      updated_at: '2026-12-05T00:00:00Z',
    }]);
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <WorkflowInboxPage />
        </ToastProvider>
      </QueryClientProvider>
    );
    fireEvent.click(screen.getByRole('tab', { name: 'Student On Duty' }));

    expect(await screen.findByText('Student One')).toBeInTheDocument();
    expect(screen.queryByRole('textbox', { name: /rejection reason/i })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /reject/i }));
    expect(await screen.findByRole('textbox', { name: /rejection reason/i })).toBeInTheDocument();
  });

  it('shows a workflow rejection reason only for the Reject decision', async () => {
    mocks.listMyTasks.mockResolvedValue([{
      id: 'task-1',
      instance_id: 'instance-1',
      stage_code: 'HOD_REVIEW',
      stage_name: 'HOD Review',
      is_mandatory: true,
      status: 'PENDING',
      sla_paused: false,
      escalation_level: 0,
      version: 1,
      created_at: '2026-12-05T00:00:00Z',
    }]);
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <WorkflowInboxPage />
        </ToastProvider>
      </QueryClientProvider>
    );
    fireEvent.click(screen.getByRole('tab', { name: 'Workflow Tasks' }));

    fireEvent.click(await screen.findByRole('button', { name: 'Approve' }));
    expect(screen.queryByRole('textbox', { name: /rejection reason/i })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));

    fireEvent.click(screen.getByRole('button', { name: 'Reject' }));
    expect(await screen.findByRole('textbox', { name: /rejection reason/i })).toBeInTheDocument();
  });

  it('keeps staff leave requests available inside the Approvals workspace', async () => {
    mocks.hasPermission.mockImplementation((permission: string) =>
      ['staff:leave:request', 'staff:leave:read'].includes(permission)
    );
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <WorkflowInboxPage />
        </ToastProvider>
      </QueryClientProvider>
    );

    expect(await screen.findByText('Apply for Leave or On Duty')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Staff Leave & OD' })).toBeInTheDocument();
  });
});
