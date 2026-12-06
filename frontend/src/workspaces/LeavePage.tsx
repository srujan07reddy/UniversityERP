import React, { useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarDays, Check, Download, X } from 'lucide-react';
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
import { saveBlob, validateOnDutyProofFile } from '@/utilities/onDuty';
import type { StaffLeaveRequestInput, StaffLeaveRequestResponse } from '@/types';

const initialForm: StaffLeaveRequestInput = {
  leave_type: 'CASUAL',
  start_date: '',
  end_date: '',
  reason: '',
  od_reason_id: undefined,
  od_reason_other: false,
};

const leaveTypeLabel = (leaveType: string) =>
  ({
    CASUAL: 'Casual Leave',
    SICK: 'Sick Leave',
    ANNUAL: 'Annual Leave',
    MATERNITY: 'Maternity Leave',
    ON_DUTY: 'On Duty (OD)',
    OTHER: 'Other',
  })[leaveType] || leaveType.replace(/_/g, ' ');

export const LeavePage: React.FC<{ approvalMode?: boolean }> = ({ approvalMode = false }) => {
  const { hasPermission, footprint } = useAuth();
  const { pushToast } = useToast();
  const queryClient = useQueryClient();
  const canRequest = hasPermission('staff:leave:request');
  const canReadSchool = hasPermission('staff:leave:read');
  const canDecide = hasPermission('staff:leave:decide');
  const currentStaffId =
    typeof footprint?.linked_staff?.id === 'string' ? footprint.linked_staff.id : undefined;
  const [form, setForm] = useState(initialForm);
  const [decisionReason, setDecisionReason] = useState('');
  const [rejectingRequestId, setRejectingRequestId] = useState<string | null>(null);
  const [proofFile, setProofFile] = useState<File | null>(null);
  const proofInputRef = useRef<HTMLInputElement>(null);

  const odReasonsQuery = useQuery({
    queryKey: ['on-duty-reasons', 'staff'],
    queryFn: () => coreErpService.listStaffOnDutyReasons(),
    enabled: canRequest && form.leave_type === 'ON_DUTY',
  });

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
    queryKey: ['staff-leave', 'approval-queue'],
    queryFn: () => coreErpService.listSchoolLeaveRequests(),
    enabled: approvalMode && canReadSchool,
  });

  const submitMutation = useMutation({
    mutationFn: () =>
      coreErpService.submitLeaveRequest(form, form.leave_type === 'ON_DUTY' ? proofFile ?? undefined : undefined),
    onSuccess: async (created) => {
      setForm(initialForm);
      setProofFile(null);
      if (proofInputRef.current) proofInputRef.current.value = '';
      pushToast({
        title: 'Leave Request Submitted',
        description: `Your request is pending ${created.current_approver_role || 'review'}.`,
        tone: 'success',
      });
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
    mutationFn: ({
      request,
      decision,
      reason,
    }: {
      request: StaffLeaveRequestResponse;
      decision: 'APPROVED' | 'REJECTED';
      reason?: string;
    }) => coreErpService.decideLeaveRequest(request.id, decision, reason),
    onSuccess: async (updated, variables) => {
      setDecisionReason('');
      setRejectingRequestId(null);
      pushToast({
        title: `Request ${variables.decision === 'APPROVED' ? 'Approved' : 'Rejected'}`,
        description:
          updated.status === 'PENDING' && updated.current_approver_role
            ? `Approved at your stage and forwarded to ${updated.current_approver_role}.`
            : 'The leave decision has been recorded.',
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

  const updateForm = (field: 'leave_type' | 'start_date' | 'end_date' | 'reason', value: string) => {
    setForm((current) => ({ ...current, [field]: value }));
  };

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (form.end_date < form.start_date) {
      pushToast({ title: 'Invalid Dates', description: 'End date must be on or after start date.', tone: 'error' });
      return;
    }
    if (form.leave_type === 'ON_DUTY') {
      const proofError = validateOnDutyProofFile(proofFile);
      if (proofError) {
        pushToast({ title: 'Proof Required', description: proofError, tone: 'error' });
        return;
      }
      if (!form.od_reason_other && !form.od_reason_id) {
        pushToast({ title: 'Purpose Required', description: 'Select an On Duty purpose or choose Other.', tone: 'error' });
        return;
      }
      if (form.od_reason_other && form.reason.trim().length < 3) {
        pushToast({ title: 'Details Required', description: 'Provide details when choosing Other.', tone: 'error' });
        return;
      }
    } else if (form.reason.trim().length < 3) {
      pushToast({ title: 'Reason Required', description: 'Enter at least three characters.', tone: 'error' });
      return;
    }
    submitMutation.mutate();
  };

  const decide = (request: StaffLeaveRequestResponse) => {
    if (!decisionReason.trim()) {
      pushToast({ title: 'Reason Required', description: 'Enter a reason before rejecting a request.', tone: 'error' });
      return;
    }
    decisionMutation.mutate({ request, decision: 'REJECTED', reason: decisionReason.trim() });
  };

  const downloadProof = async (request: StaffLeaveRequestResponse, review: boolean) => {
    try {
      const blob = review
        ? await coreErpService.downloadStaffLeaveProof(request.id)
        : await coreErpService.downloadMyLeaveProof(request.id);
      saveBlob(blob, request.proof_file_name || 'on-duty-proof');
    } catch (error) {
      pushToast({
        title: 'Download Failed',
        description: error instanceof Error ? error.message : 'Unable to download the proof file.',
        tone: 'error',
      });
    }
  };

  const requestCard = (request: StaffLeaveRequestResponse, review: boolean) => (
    <Card key={request.id}>
      <CardContent className="space-y-3 p-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <p className="text-sm font-semibold text-[var(--text-primary)]">
              {review ? request.staff_name : leaveTypeLabel(request.leave_type)}
            </p>
            <p className="text-xs text-[var(--text-secondary)]">
              {review ? `${request.staff_code} • ${leaveTypeLabel(request.leave_type)}` : 'Leave / On Duty request'}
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
        {request.reason && (
          <p className="whitespace-pre-wrap text-sm text-[var(--text-primary)]">{request.reason}</p>
        )}
        {request.od_reason_label && (
          <p className="text-sm text-[var(--text-primary)]">On Duty purpose: {request.od_reason_label}</p>
        )}
        {request.proof_file_name && (
          <Button size="sm" variant="outline" onClick={() => void downloadProof(request, review)}>
            <Download className="mr-1.5 h-4 w-4" /> {request.proof_file_name}
          </Button>
        )}
        {request.decision_reason && (
          <p className="rounded-lg bg-[var(--bg-muted)] p-2 text-xs text-[var(--text-secondary)]">
            Decision note: {request.decision_reason}
          </p>
        )}
        {request.status === 'PENDING' && request.current_approver_role && (
          <p className="text-xs font-medium text-[var(--text-secondary)]">
            Awaiting {request.current_approver_role.replace(/_/g, ' ')} approval
          </p>
        )}
        {request.approvals.length > 0 && (
          <div className="space-y-1 border-t border-[var(--border-subtle)] pt-2">
            {request.approvals.map((approval, index) => (
              <p key={`${approval.stage_role}-${index}`} className="text-xs text-[var(--text-secondary)]">
                {approval.stage_role.replace(/_/g, ' ')}: {approval.decision.toLowerCase()}
                {approval.decision_reason ? ` — ${approval.decision_reason}` : ''}
              </p>
            ))}
          </div>
        )}
        {review && canDecide && request.status === 'PENDING' && request.staff_id !== currentStaffId && (
          <div className="flex flex-wrap gap-2 border-t border-[var(--border-subtle)] pt-3">
            {rejectingRequestId === request.id ? (
              <div className="w-full space-y-3">
                <Input
                  label="Rejection reason (required)"
                  value={decisionReason}
                  onChange={(event) => setDecisionReason(event.target.value)}
                  placeholder="Explain why this request is being rejected"
                  aria-required
                />
                <div className="flex justify-end gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setRejectingRequestId(null);
                      setDecisionReason('');
                    }}
                  >
                    Cancel
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    loading={decisionMutation.isPending}
                    disabled={!decisionReason.trim()}
                    onClick={() => decide(request)}
                  >
                    Confirm Rejection
                  </Button>
                </div>
              </div>
            ) : (
              <>
                <Button
                  size="sm"
                  variant="primary"
                  loading={decisionMutation.isPending}
                  onClick={() => decisionMutation.mutate({ request, decision: 'APPROVED' })}
                >
                  <Check className="mr-1.5 h-4 w-4" /> Approve
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  loading={decisionMutation.isPending}
                  onClick={() => {
                    setDecisionReason('');
                    setRejectingRequestId(request.id);
                  }}
                >
                  <X className="mr-1.5 h-4 w-4" /> Reject
                </Button>
              </>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );

  return (
    <div className="space-y-5">
      {!approvalMode && (
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Leave & On Duty</h2>
          <p className="text-xs text-[var(--text-secondary)]">
            Apply for leave or On Duty (OD) and track approval. Review requests from the Approvals page.
          </p>
        </div>
      )}

      {canRequest && (
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Apply for Leave or On Duty</CardTitle>
            <CardDescription>Choose a request type, dates, and reason. Your request will follow its assigned approval route.</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={submit} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label htmlFor="leave-type" className="block text-xs font-medium text-[var(--text-secondary)]">Request Type</label>
                <select
                  id="leave-type"
                  value={form.leave_type}
                  onChange={(event) => {
                    setForm((current) => ({
                      ...current,
                      leave_type: event.target.value,
                      od_reason_id: undefined,
                      od_reason_other: false,
                    }));
                    setProofFile(null);
                    if (proofInputRef.current) proofInputRef.current.value = '';
                  }}
                  className="h-11 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                >
                  <option value="CASUAL">Casual</option>
                  <option value="SICK">Sick</option>
                  <option value="ANNUAL">Annual</option>
                  <option value="MATERNITY">Maternity</option>
                  <option value="ON_DUTY">On Duty (OD)</option>
                  <option value="OTHER">Other</option>
                </select>
              </div>
              {form.leave_type === 'ON_DUTY' && (
                <>
                  <div className="space-y-1.5">
                    <label htmlFor="staff-od-purpose" className="block text-xs font-medium text-[var(--text-secondary)]">
                      On Duty Purpose
                    </label>
                    <select
                      id="staff-od-purpose"
                      required
                      value={form.od_reason_other ? 'OTHER' : form.od_reason_id || ''}
                      onChange={(event) => {
                        const value = event.target.value;
                        setForm((current) => ({
                          ...current,
                          od_reason_id: value && value !== 'OTHER' ? value : undefined,
                          od_reason_other: value === 'OTHER',
                          reason: value === 'OTHER' ? current.reason : '',
                        }));
                      }}
                      className="h-11 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                    >
                      <option value="">Select a purpose</option>
                      {(odReasonsQuery.data || []).map((reason) => (
                        <option key={reason.id} value={reason.id}>{reason.label}</option>
                      ))}
                      <option value="OTHER">Other</option>
                    </select>
                    {odReasonsQuery.isError && (
                      <p className="text-xs text-red-600">
                        {odReasonsQuery.error instanceof Error ? odReasonsQuery.error.message : 'Unable to load purposes.'}
                      </p>
                    )}
                  </div>
                  <div className="space-y-1.5 sm:col-span-2">
                    <label htmlFor="staff-od-proof" className="block text-xs font-medium text-[var(--text-secondary)]">
                      Proof (PDF or image, max 1 MB)
                    </label>
                    <input
                      ref={proofInputRef}
                      id="staff-od-proof"
                      type="file"
                      required
                      accept=".pdf,.jpg,.jpeg,.png,.gif,.webp,.bmp,.tif,.tiff,application/pdf,image/jpeg,image/png,image/gif,image/webp,image/bmp,image/tiff"
                      onChange={(event) => setProofFile(event.target.files?.[0] || null)}
                      className="block w-full text-sm text-[var(--text-secondary)]"
                    />
                    {proofFile && <p className="text-xs text-[var(--text-secondary)]">{proofFile.name}</p>}
                  </div>
                </>
              )}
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
                <label htmlFor="leave-reason" className="block text-xs font-medium text-[var(--text-secondary)]">
                  {form.leave_type === 'ON_DUTY' ? 'Details (required for Other)' : 'Reason'}
                </label>
                <textarea
                  id="leave-reason"
                  required={form.leave_type !== 'ON_DUTY' || form.od_reason_other}
                  minLength={form.leave_type !== 'ON_DUTY' || form.od_reason_other ? 3 : undefined}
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
            <Card><CardContent className="py-6 text-center text-sm text-[var(--text-secondary)]">No leave or On Duty requests yet.</CardContent></Card>
          )}
        </section>
      )}

      {approvalMode && canReadSchool && (
        <section className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-[var(--text-primary)]">Staff Leave & On Duty Requests</h3>
              <p className="text-xs text-[var(--text-secondary)]">Only requests at your approval stage and within your authorized scope are shown.</p>
            </div>
          </div>
          {loadingSchool ? <Skeleton lines={4} /> : schoolFailed ? (
            <Card><CardContent className="py-6 text-sm text-red-600">{schoolError instanceof Error ? schoolError.message : 'Unable to load school leave requests.'}</CardContent></Card>
          ) : schoolRequests.length ? (
            <div className="grid gap-3 md:grid-cols-2">{schoolRequests.map((request) => requestCard(request, true))}</div>
          ) : (
            <Card><CardContent className="py-6 text-center text-sm text-[var(--text-secondary)]">No leave requests are awaiting your approval.</CardContent></Card>
          )}
        </section>
      )}
    </div>
  );
};
