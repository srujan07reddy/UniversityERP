import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarDays, Check, X } from 'lucide-react';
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
import { coreErpService } from '@/services/erp';
import type { StaffLeaveRequestInput, StaffLeaveRequestResponse } from '@/types';

const initialForm: StaffLeaveRequestInput = {
  leave_type: 'CASUAL',
  start_date: '',
  end_date: '',
  reason: '',
};

export const LeavePage: React.FC = () => {
  const { hasPermission } = useAuth();
  const { pushToast } = useToast();
  const queryClient = useQueryClient();
  const canRequest = hasPermission('staff:leave:request');
  const canReadSchool = hasPermission('staff:leave:read');
  const canDecide = hasPermission('staff:leave:decide');
  const [form, setForm] = useState(initialForm);
  const [statusFilter, setStatusFilter] = useState('PENDING');
  const [decisionReason, setDecisionReason] = useState('');

  const { data: mine = [], isLoading: loadingMine, isError: mineFailed, error: mineError } = useQuery({
    queryKey: ['staff-leave', 'mine'],
    queryFn: () => coreErpService.listMyLeaveRequests(),
    enabled: canRequest,
  });

  const {
    data: schoolRequests = [],
    isLoading: loadingSchool,
    isError: schoolFailed,
    error: schoolError,
  } = useQuery({
    queryKey: ['staff-leave', 'school', statusFilter],
    queryFn: () => coreErpService.listSchoolLeaveRequests(statusFilter || undefined),
    enabled: canReadSchool,
  });

  const submitMutation = useMutation({
    mutationFn: () => coreErpService.submitLeaveRequest(form),
    onSuccess: async () => {
      setForm(initialForm);
      pushToast({ title: 'Leave Request Submitted', description: 'Your request is pending Dean review.', tone: 'success' });
      await queryClient.invalidateQueries({ queryKey: ['staff-leave'] });
    },
    onError: (error) => {
      pushToast({
        title: 'Request Failed',
        description: error instanceof ApiClientError ? error.message : (error as Error).message,
        tone: 'error',
      });
    },
  });

  const decisionMutation = useMutation({
    mutationFn: ({ request, decision }: { request: StaffLeaveRequestResponse; decision: 'APPROVED' | 'REJECTED' }) =>
      coreErpService.decideLeaveRequest(request.id, decision, decisionReason.trim() || undefined),
    onSuccess: async (_request, variables) => {
      setDecisionReason('');
      pushToast({
        title: `Request ${variables.decision === 'APPROVED' ? 'Approved' : 'Rejected'}`,
        description: 'The leave decision has been recorded.',
        tone: 'success',
      });
      await queryClient.invalidateQueries({ queryKey: ['staff-leave'] });
    },
    onError: (error) => {
      pushToast({
        title: 'Decision Failed',
        description: error instanceof ApiClientError ? error.message : (error as Error).message,
        tone: 'error',
      });
    },
  });

  const updateForm = (field: keyof StaffLeaveRequestInput, value: string) => {
    setForm((current) => ({ ...current, [field]: value }));
  };

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (form.end_date < form.start_date) {
      pushToast({ title: 'Invalid Dates', description: 'End date must be on or after start date.', tone: 'error' });
      return;
    }
    submitMutation.mutate();
  };

  const decide = (request: StaffLeaveRequestResponse, decision: 'APPROVED' | 'REJECTED') => {
    if (decision === 'REJECTED' && !decisionReason.trim()) {
      pushToast({ title: 'Reason Required', description: 'Enter a reason before rejecting a request.', tone: 'error' });
      return;
    }
    decisionMutation.mutate({ request, decision });
  };

  const requestCard = (request: StaffLeaveRequestResponse, review: boolean) => (
    <Card key={request.id}>
      <CardContent className="space-y-3 p-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <p className="text-sm font-semibold text-[var(--text-primary)]">
              {review ? request.staff_name : request.leave_type}
            </p>
            <p className="text-xs text-[var(--text-secondary)]">
              {review ? `${request.staff_code} • ${request.leave_type}` : 'Leave request'}
            </p>
          </div>
          <Badge variant={request.status === 'APPROVED' ? 'emerald' : request.status === 'REJECTED' ? 'danger' : 'gold'}>
            {request.status}
          </Badge>
        </div>
        <div className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
          <CalendarDays className="h-4 w-4" />
          <span>{request.start_date} to {request.end_date}</span>
        </div>
        <p className="whitespace-pre-wrap text-sm text-[var(--text-primary)]">{request.reason}</p>
        {request.decision_reason && (
          <p className="rounded-lg bg-[var(--bg-muted)] p-2 text-xs text-[var(--text-secondary)]">
            Decision note: {request.decision_reason}
          </p>
        )}
        {review && canDecide && request.status === 'PENDING' && (
          <div className="flex flex-wrap gap-2 border-t border-[var(--border-subtle)] pt-3">
            <Button
              size="sm"
              variant="primary"
              loading={decisionMutation.isPending}
              onClick={() => decide(request, 'APPROVED')}
            >
              <Check className="mr-1.5 h-4 w-4" /> Approve
            </Button>
            <Button
              size="sm"
              variant="outline"
              loading={decisionMutation.isPending}
              onClick={() => decide(request, 'REJECTED')}
            >
              <X className="mr-1.5 h-4 w-4" /> Reject
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  );

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Staff Leave</h2>
        <p className="text-xs text-[var(--text-secondary)]">
          Submit leave requests or review requests from staff within your school.
        </p>
      </div>

      {canRequest && (
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Submit Leave Request</CardTitle>
            <CardDescription>Your request will be sent to the Dean for review.</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={submit} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label htmlFor="leave-type" className="block text-xs font-medium text-[var(--text-secondary)]">Leave Type</label>
                <select
                  id="leave-type"
                  value={form.leave_type}
                  onChange={(event) => updateForm('leave_type', event.target.value)}
                  className="h-11 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                >
                  <option value="CASUAL">Casual</option>
                  <option value="SICK">Sick</option>
                  <option value="ANNUAL">Annual</option>
                  <option value="MATERNITY">Maternity</option>
                  <option value="OTHER">Other</option>
                </select>
              </div>
              <Input
                label="Start Date"
                type="date"
                required
                value={form.start_date}
                onChange={(event) => updateForm('start_date', event.target.value)}
              />
              <Input
                label="End Date"
                type="date"
                required
                value={form.end_date}
                onChange={(event) => updateForm('end_date', event.target.value)}
              />
              <div className="space-y-1.5 sm:col-span-2">
                <label htmlFor="leave-reason" className="block text-xs font-medium text-[var(--text-secondary)]">Reason</label>
                <textarea
                  id="leave-reason"
                  required
                  minLength={3}
                  maxLength={2000}
                  rows={3}
                  value={form.reason}
                  onChange={(event) => updateForm('reason', event.target.value)}
                  className="w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-2.5 text-sm text-[var(--text-primary)]"
                />
              </div>
              <div className="sm:col-span-2 flex justify-end">
                <Button type="submit" variant="primary" loading={submitMutation.isPending}>
                  Submit Request
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {canRequest && (
        <section className="space-y-3">
          <h3 className="text-sm font-semibold text-[var(--text-primary)]">My Requests</h3>
          {loadingMine ? <Skeleton lines={3} /> : mineFailed ? (
            <Card><CardContent className="py-6 text-sm text-red-600">{mineError instanceof Error ? mineError.message : 'Unable to load your leave requests.'}</CardContent></Card>
          ) : mine.length ? (
            <div className="grid gap-3 md:grid-cols-2">{mine.map((request) => requestCard(request, false))}</div>
          ) : (
            <Card><CardContent className="py-6 text-center text-sm text-[var(--text-secondary)]">No leave requests yet.</CardContent></Card>
          )}
        </section>
      )}

      {canReadSchool && (
        <section className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-[var(--text-primary)]">School Requests</h3>
              <p className="text-xs text-[var(--text-secondary)]">Only staff in your authorized school scope are shown.</p>
            </div>
            <select
              aria-label="Filter leave requests by status"
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
              className="h-9 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-xs text-[var(--text-primary)]"
            >
              <option value="PENDING">Pending</option>
              <option value="APPROVED">Approved</option>
              <option value="REJECTED">Rejected</option>
              <option value="">All statuses</option>
            </select>
          </div>
          {canDecide && statusFilter !== 'REJECTED' && statusFilter !== 'APPROVED' && (
            <Input
              label="Decision note (required for rejection)"
              value={decisionReason}
              onChange={(event) => setDecisionReason(event.target.value)}
              placeholder="Explain the decision"
            />
          )}
          {loadingSchool ? <Skeleton lines={4} /> : schoolFailed ? (
            <Card><CardContent className="py-6 text-sm text-red-600">{schoolError instanceof Error ? schoolError.message : 'Unable to load school leave requests.'}</CardContent></Card>
          ) : schoolRequests.length ? (
            <div className="grid gap-3 md:grid-cols-2">{schoolRequests.map((request) => requestCard(request, true))}</div>
          ) : (
            <Card><CardContent className="py-6 text-center text-sm text-[var(--text-secondary)]">No matching school leave requests.</CardContent></Card>
          )}
        </section>
      )}
    </div>
  );
};
