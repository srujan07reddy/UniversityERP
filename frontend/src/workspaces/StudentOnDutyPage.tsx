import React, { useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarDays, Check, Download, Send, X } from 'lucide-react';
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
  Modal,
  Skeleton,
  useToast,
} from '@/design-system/components';
import { ApiClientError } from '@/services/api';
import { coreErpService } from '@/services/erp';
import { saveBlob, validateOnDutyProofFile } from '@/utilities/onDuty';
import type {
  StudentOnDutyRequestInput,
  StudentOnDutyRequestResponse,
} from '@/types';

const initialForm: StudentOnDutyRequestInput = {
  start_date: '',
  end_date: '',
  reason: '',
  od_reason_id: undefined,
  od_reason_other: false,
};

const stageLabel = (stage?: string | null) =>
  stage?.replace(/_/g, ' ').toLowerCase().replace(/\b\w/g, (letter) => letter.toUpperCase()) || 'Complete';

const StudentDetailField: React.FC<{ label: string; value: React.ReactNode }> = ({ label, value }) => (
  <div className="min-w-0">
    <p className="text-[var(--text-secondary)]">{label}</p>
    <p className="break-words font-medium text-[var(--text-primary)]">
      {value === '' || value === null || value === undefined ? '—' : value}
    </p>
  </div>
);

export const StudentOnDutyPage: React.FC<{ approvalMode?: boolean }> = ({ approvalMode = false }) => {
  const { hasPermission } = useAuth();
  const { pushToast } = useToast();
  const queryClient = useQueryClient();
  const canRequest = hasPermission('student:od:request');
  const canDecide = hasPermission('student:od:decide');
  const canViewStudentProfile = hasPermission('student:profile:read');
  const [form, setForm] = useState(initialForm);
  const [proofFile, setProofFile] = useState<File | null>(null);
  const proofInputRef = useRef<HTMLInputElement>(null);
  const [remarks, setRemarks] = useState('');
  const [rejectingRequestId, setRejectingRequestId] = useState<string | null>(null);
  const [rosterPage, setRosterPage] = useState(1);
  const [selectedStudentId, setSelectedStudentId] = useState('');

  const reasonsQuery = useQuery({
    queryKey: ['on-duty-reasons', 'student'],
    queryFn: () => coreErpService.listStudentOnDutyReasons(),
    enabled: canRequest,
  });
  const mineQuery = useQuery({
    queryKey: ['student-on-duty', 'mine'],
    queryFn: () => coreErpService.listMyStudentOnDutyRequests(),
    enabled: canRequest,
  });
  const queueQuery = useQuery({
    queryKey: ['student-on-duty', 'review'],
    queryFn: () => coreErpService.listStudentOnDutyReviewQueue(),
    enabled: canDecide && approvalMode,
  });
  const myClassRosterQuery = useQuery({
    queryKey: ['class-coordinator-roster', rosterPage],
    queryFn: () => coreErpService.getMyClassRoster(rosterPage),
    enabled: canDecide && canViewStudentProfile && !approvalMode,
  });
  const selectedStudentQuery = useQuery({
    queryKey: ['class-coordinator-student-detail', selectedStudentId],
    queryFn: () => coreErpService.getMyClassStudentDetail(selectedStudentId),
    enabled: Boolean(selectedStudentId) && !approvalMode,
  });

  const submitMutation = useMutation({
    mutationFn: (proof: File) => coreErpService.submitStudentOnDutyRequest(form, proof),
    onSuccess: async (created) => {
      setForm(initialForm);
      setProofFile(null);
      if (proofInputRef.current) proofInputRef.current.value = '';
      pushToast({
        title: 'On Duty Request Submitted',
        description: `Your request is pending ${stageLabel(created.current_stage)} review.`,
        tone: 'success',
      });
      await queryClient.invalidateQueries({ queryKey: ['student-on-duty'] });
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
      request: StudentOnDutyRequestResponse;
      decision: 'APPROVED' | 'REJECTED' | 'FORWARD_TO_DEAN';
      reason?: string;
    }) => coreErpService.decideStudentOnDutyRequest(request.id, decision, reason),
    onSuccess: async (updated, variables) => {
      setRemarks('');
      setRejectingRequestId(null);
      const description =
        updated.current_stage === 'HOD'
          ? 'The request has been sent to the HOD.'
          : updated.current_stage === 'DEAN'
            ? 'The request has been forwarded to the Dean.'
            : 'The On Duty decision has been recorded.';
      pushToast({
        title: variables.decision === 'REJECTED' ? 'Request Rejected' : 'Request Updated',
        description,
        tone: 'success',
      });
      await queryClient.invalidateQueries({ queryKey: ['student-on-duty'] });
    },
    onError: (error) => {
      pushToast({
        title: 'Decision Failed',
        description: error instanceof ApiClientError ? error.message : (error as Error).message,
        tone: 'error',
      });
    },
  });

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (form.end_date < form.start_date) {
      pushToast({ title: 'Invalid Dates', description: 'End date must be on or after start date.', tone: 'error' });
      return;
    }
    if (!proofFile) {
      pushToast({ title: 'Proof Required', description: 'Attach a proof file for On Duty.', tone: 'error' });
      return;
    }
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
    submitMutation.mutate(proofFile);
  };

  const decide = (
    request: StudentOnDutyRequestResponse,
    decision: 'APPROVED' | 'REJECTED' | 'FORWARD_TO_DEAN'
  ) => {
    if (decision === 'REJECTED') {
      setRemarks('');
      setRejectingRequestId(request.id);
      return;
    }
    decisionMutation.mutate({ request, decision });
  };

  const confirmRejection = (request: StudentOnDutyRequestResponse) => {
    if (!remarks.trim()) {
      pushToast({ title: 'Reason Required', description: 'Enter a reason before rejecting a request.', tone: 'error' });
      return;
    }
    decisionMutation.mutate({ request, decision: 'REJECTED', reason: remarks.trim() });
  };

  const downloadProof = async (request: StudentOnDutyRequestResponse) => {
    try {
      const blob = await coreErpService.downloadStudentOnDutyProof(request.id);
      saveBlob(blob, request.proof_file_name || 'on-duty-proof');
    } catch (error) {
      pushToast({
        title: 'Download Failed',
        description: error instanceof Error ? error.message : 'Unable to download the proof file.',
        tone: 'error',
      });
    }
  };

  const requestCard = (request: StudentOnDutyRequestResponse, review = false) => (
    <Card key={request.id}>
      <CardContent className="space-y-3 p-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <p className="text-sm font-semibold text-[var(--text-primary)]">
              {review ? request.student_name : `On Duty • ${request.section_name}`}
            </p>
            <p className="text-xs text-[var(--text-secondary)]">
              {review ? `${request.admission_number} • Section ${request.section_name}` : `Approval stage: ${stageLabel(request.current_stage)}`}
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
          <Button size="sm" variant="outline" onClick={() => void downloadProof(request)}>
            <Download className="mr-1.5 h-4 w-4" /> {request.proof_file_name}
          </Button>
        )}
        {request.actions.length > 0 && (
          <div className="space-y-1 border-t border-[var(--border-subtle)] pt-2">
            {request.actions.map((action, index) => (
              <p key={`${action.stage}-${index}`} className="text-xs text-[var(--text-secondary)]">
                {stageLabel(action.stage)}: {action.decision.replace(/_/g, ' ').toLowerCase()}
                {action.remarks ? ` — ${action.remarks}` : ''}
              </p>
            ))}
          </div>
        )}
        {review && request.current_stage && (
          <div className="flex flex-wrap gap-2 border-t border-[var(--border-subtle)] pt-3">
            {rejectingRequestId === request.id ? (
              <div className="w-full space-y-3">
                <Input
                  label="Rejection reason (required)"
                  value={remarks}
                  onChange={(event) => setRemarks(event.target.value)}
                  placeholder="Explain why this request is being rejected"
                  aria-required
                />
                <div className="flex justify-end gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setRejectingRequestId(null);
                      setRemarks('');
                    }}
                  >
                    Cancel
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    loading={decisionMutation.isPending}
                    disabled={!remarks.trim()}
                    onClick={() => confirmRejection(request)}
                  >
                    Confirm Rejection
                  </Button>
                </div>
              </div>
            ) : (
              <>
                {request.current_stage === 'CLASS_COORDINATOR' && (
                  <Button
                    size="sm"
                    variant="primary"
                    loading={decisionMutation.isPending}
                    onClick={() => decide(request, 'APPROVED')}
                  >
                    <Send className="mr-1.5 h-4 w-4" /> Send to HOD
                  </Button>
                )}
                {request.current_stage === 'HOD' && (
                  <>
                    <Button
                      size="sm"
                      variant="primary"
                      loading={decisionMutation.isPending}
                      onClick={() => decide(request, 'APPROVED')}
                    >
                      <Check className="mr-1.5 h-4 w-4" /> Approve as Final
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      loading={decisionMutation.isPending}
                      onClick={() => decide(request, 'FORWARD_TO_DEAN')}
                    >
                      <Send className="mr-1.5 h-4 w-4" /> Forward to Dean
                    </Button>
                  </>
                )}
                {request.current_stage === 'DEAN' && (
                  <Button
                    size="sm"
                    variant="primary"
                    loading={decisionMutation.isPending}
                    onClick={() => decide(request, 'APPROVED')}
                  >
                    <Check className="mr-1.5 h-4 w-4" /> Approve
                  </Button>
                )}
                <Button
                  size="sm"
                  variant="outline"
                  loading={decisionMutation.isPending}
                  onClick={() => decide(request, 'REJECTED')}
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
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Student On Duty</h2>
          <p className="text-xs text-[var(--text-secondary)]">
            Students submit to their class coordinator, then the HOD. Review requests from the Approvals page.
          </p>
        </div>
      )}

      {canRequest && (
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Apply for On Duty</CardTitle>
            <CardDescription>Your request will be sent to the coordinator assigned to your section.</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={submit} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Input
                label="Start Date"
                type="date"
                required
                value={form.start_date}
                onChange={(event) => setForm((current) => ({ ...current, start_date: event.target.value }))}
              />
              <Input
                label="End Date"
                type="date"
                required
                value={form.end_date}
                onChange={(event) => setForm((current) => ({ ...current, end_date: event.target.value }))}
              />
              <div className="space-y-1.5 sm:col-span-2">
                <label htmlFor="student-od-purpose" className="block text-xs font-medium text-[var(--text-secondary)]">
                  On Duty Purpose
                </label>
                <select
                  id="student-od-purpose"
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
                  {(reasonsQuery.data || []).map((reason) => (
                    <option key={reason.id} value={reason.id}>{reason.label}</option>
                  ))}
                  <option value="OTHER">Other</option>
                </select>
                {reasonsQuery.isError && (
                  <p className="text-xs text-red-600">
                    {reasonsQuery.error instanceof Error ? reasonsQuery.error.message : 'Unable to load purposes.'}
                  </p>
                )}
              </div>
              <div className="space-y-1.5 sm:col-span-2">
                <label htmlFor="student-od-proof" className="block text-xs font-medium text-[var(--text-secondary)]">
                  Proof (PDF or image, max 1 MB)
                </label>
                <input
                  ref={proofInputRef}
                  id="student-od-proof"
                  type="file"
                  required
                  accept=".pdf,.jpg,.jpeg,.png,.gif,.webp,.bmp,.tif,.tiff,application/pdf,image/jpeg,image/png,image/gif,image/webp,image/bmp,image/tiff"
                  onChange={(event) => setProofFile(event.target.files?.[0] || null)}
                  className="block w-full text-sm text-[var(--text-secondary)]"
                />
                {proofFile && <p className="text-xs text-[var(--text-secondary)]">{proofFile.name}</p>}
              </div>
              <div className="space-y-1.5 sm:col-span-2">
                <label htmlFor="student-od-reason" className="block text-xs font-medium text-[var(--text-secondary)]">
                  {form.od_reason_other ? 'Details (required for Other)' : 'Details (optional)'}
                </label>
                <textarea
                  id="student-od-reason"
                  required={form.od_reason_other}
                  minLength={form.od_reason_other ? 3 : undefined}
                  maxLength={2000}
                  rows={3}
                  value={form.reason}
                  onChange={(event) => setForm((current) => ({ ...current, reason: event.target.value }))}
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
          {mineQuery.isLoading ? <Skeleton lines={3} /> : mineQuery.isError ? (
            <Card><CardContent className="py-6 text-sm text-red-600">{mineQuery.error instanceof Error ? mineQuery.error.message : 'Unable to load your requests.'}</CardContent></Card>
          ) : mineQuery.data?.length ? (
            <div className="grid gap-3 md:grid-cols-2">{mineQuery.data.map((request) => requestCard(request))}</div>
          ) : (
            <Card><CardContent className="py-6 text-center text-sm text-[var(--text-secondary)]">No On Duty requests yet.</CardContent></Card>
          )}
        </section>
      )}

      {approvalMode && canDecide && (
        <section className="space-y-3">
          <div>
            <h3 className="text-sm font-semibold text-[var(--text-primary)]">Student On Duty Requests</h3>
            <p className="text-xs text-[var(--text-secondary)]">Only requests assigned to your coordinator, HOD, or Dean stage are shown.</p>
          </div>
          {queueQuery.isLoading ? <Skeleton lines={4} /> : queueQuery.isError ? (
            <Card><CardContent className="py-6 text-sm text-red-600">{queueQuery.error instanceof Error ? queueQuery.error.message : 'Unable to load the review queue.'}</CardContent></Card>
          ) : queueQuery.data?.length ? (
            <div className="grid gap-3 md:grid-cols-2">{queueQuery.data.map((request) => requestCard(request, true))}</div>
          ) : (
            <Card><CardContent className="py-6 text-center text-sm text-[var(--text-secondary)]">No On Duty requests are awaiting your review.</CardContent></Card>
          )}
        </section>
      )}

      {!approvalMode && canDecide && canViewStudentProfile && (
        <section className="space-y-3">
          <div>
            <h3 className="text-sm font-semibold text-[var(--text-primary)]">My Class Students</h3>
            <p className="text-xs text-[var(--text-secondary)]">
              View the roster for your assigned class and open a student's full profile and academic dossier.
            </p>
          </div>
          {myClassRosterQuery.isLoading ? <Skeleton lines={4} /> : myClassRosterQuery.isError ? (
            <Card>
              <CardContent className="py-6 text-sm text-red-600">
                {myClassRosterQuery.error instanceof Error
                  ? myClassRosterQuery.error.message
                  : 'Unable to load your class roster.'}
              </CardContent>
            </Card>
          ) : !myClassRosterQuery.data?.section ? (
            <Card>
              <CardContent className="py-6 text-center text-sm text-[var(--text-secondary)]">
                No active class is assigned to you as coordinator.
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardHeader>
                <CardTitle className="text-sm">
                  {myClassRosterQuery.data.section.program_name} • {myClassRosterQuery.data.section.batch_name} •{' '}
                  {myClassRosterQuery.data.section.section_name}
                </CardTitle>
                <CardDescription>
                  {myClassRosterQuery.data.section.department_name} • {myClassRosterQuery.data.total} students
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {myClassRosterQuery.data.students.length ? (
                  <div className="overflow-x-auto rounded-xl border border-[var(--border-subtle)]">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-[var(--bg-muted)]/60 text-[var(--text-secondary)]">
                        <tr>
                          <th className="px-3 py-2.5 font-semibold">Roll No.</th>
                          <th className="px-3 py-2.5 font-semibold">Admission No.</th>
                          <th className="px-3 py-2.5 font-semibold">Student Name</th>
                          <th className="px-3 py-2.5 font-semibold">Semester</th>
                          <th className="px-3 py-2.5 font-semibold">Status</th>
                          <th className="px-3 py-2.5 text-right font-semibold">Profile</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border-subtle)]">
                        {myClassRosterQuery.data.students.map((student) => (
                          <tr key={student.student_id}>
                            <td className="px-3 py-2.5 text-[var(--text-secondary)]">{student.roll_number || '—'}</td>
                            <td className="px-3 py-2.5 font-medium text-[var(--text-primary)]">
                              {student.admission_number}
                            </td>
                            <td className="px-3 py-2.5 font-semibold text-[var(--text-primary)]">
                              {[student.first_name, student.middle_name, student.last_name].filter(Boolean).join(' ')}
                            </td>
                            <td className="px-3 py-2.5 text-[var(--text-secondary)]">{student.current_semester}</td>
                            <td className="px-3 py-2.5 text-[var(--text-secondary)]">{student.student_status}</td>
                            <td className="px-3 py-2.5 text-right">
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => setSelectedStudentId(student.student_id)}
                              >
                                View Full Profile
                              </Button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="py-6 text-center text-sm text-[var(--text-secondary)]">
                    There are no student records assigned to this class.
                  </p>
                )}
                {myClassRosterQuery.data.total > myClassRosterQuery.data.page_size && (
                  <div className="flex items-center justify-between">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={rosterPage <= 1}
                      onClick={() => setRosterPage((page) => Math.max(1, page - 1))}
                    >
                      Previous
                    </Button>
                    <span className="text-xs text-[var(--text-secondary)]">
                      Page {myClassRosterQuery.data.page} of{' '}
                      {Math.ceil(myClassRosterQuery.data.total / myClassRosterQuery.data.page_size)}
                    </span>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={rosterPage * myClassRosterQuery.data.page_size >= myClassRosterQuery.data.total}
                      onClick={() => setRosterPage((page) => page + 1)}
                    >
                      Next
                    </Button>
                  </div>
                )}
              </CardContent>
            </Card>
          )}
        </section>
      )}

      <Modal
        open={!approvalMode && Boolean(selectedStudentId)}
        onClose={() => setSelectedStudentId('')}
        title={
          selectedStudentQuery.data
            ? [
                selectedStudentQuery.data.first_name,
                selectedStudentQuery.data.middle_name,
                selectedStudentQuery.data.last_name,
              ]
                .filter(Boolean)
                .join(' ')
            : 'Student Full Profile'
        }
        description="Full student profile, contact details, academic records, enrollments, and lifecycle history."
      >
        <div className="max-h-[70vh] space-y-4 overflow-y-auto pr-1 text-xs">
          {selectedStudentQuery.isLoading ? (
            <p className="py-6 text-center text-[var(--text-secondary)]">Loading full student dossier...</p>
          ) : selectedStudentQuery.isError ? (
            <p className="py-6 text-red-600">
              {selectedStudentQuery.error instanceof Error
                ? selectedStudentQuery.error.message
                : 'Unable to load the student dossier.'}
            </p>
          ) : selectedStudentQuery.data ? (
            <>
              <section className="space-y-2 rounded-xl border border-[var(--border-subtle)] p-3">
                <h3 className="font-semibold text-[var(--text-primary)]">Identity & Academic Status</h3>
                <div className="grid grid-cols-2 gap-3">
                  <StudentDetailField label="Admission Number" value={selectedStudentQuery.data.admission_number} />
                  <StudentDetailField label="Register Number" value={selectedStudentQuery.data.register_number} />
                  <StudentDetailField label="Roll Number" value={selectedStudentQuery.data.roll_number} />
                  <StudentDetailField label="Date of Birth" value={selectedStudentQuery.data.date_of_birth} />
                  <StudentDetailField label="Gender" value={selectedStudentQuery.data.gender} />
                  <StudentDetailField label="Blood Group" value={selectedStudentQuery.data.blood_group} />
                  <StudentDetailField label="Nationality" value={selectedStudentQuery.data.nationality} />
                  <StudentDetailField label="Religion" value={selectedStudentQuery.data.religion} />
                  <StudentDetailField label="Community" value={selectedStudentQuery.data.community} />
                  <StudentDetailField label="Caste" value={selectedStudentQuery.data.caste} />
                  <StudentDetailField label="Aadhaar Number" value={selectedStudentQuery.data.aadhar_number} />
                  <StudentDetailField label="Department ID" value={selectedStudentQuery.data.department_id} />
                  <StudentDetailField label="Program ID" value={selectedStudentQuery.data.program_id} />
                  <StudentDetailField label="Batch ID" value={selectedStudentQuery.data.batch_id} />
                  <StudentDetailField label="Section ID" value={selectedStudentQuery.data.section_id} />
                  <StudentDetailField label="Admission Date" value={selectedStudentQuery.data.admission_date} />
                  <StudentDetailField label="Admission Category" value={selectedStudentQuery.data.admission_category} />
                  <StudentDetailField label="Current Semester" value={selectedStudentQuery.data.current_semester} />
                  <StudentDetailField label="Student Status" value={selectedStudentQuery.data.student_status} />
                  <StudentDetailField label="Status Change Date" value={selectedStudentQuery.data.status_change_date} />
                  <StudentDetailField label="Status Reason" value={selectedStudentQuery.data.status_reason} />
                </div>
              </section>

              <section className="space-y-2 rounded-xl border border-[var(--border-subtle)] p-3">
                <h3 className="font-semibold text-[var(--text-primary)]">Contact & Address</h3>
                <div className="grid grid-cols-2 gap-3">
                  <StudentDetailField label="Institutional Email" value={selectedStudentQuery.data.institutional_email} />
                  <StudentDetailField label="Personal Email" value={selectedStudentQuery.data.personal_email} />
                  <StudentDetailField label="Phone" value={selectedStudentQuery.data.phone_number} />
                  <StudentDetailField label="Permanent Address" value={selectedStudentQuery.data.permanent_address} />
                  <StudentDetailField label="Current Address" value={selectedStudentQuery.data.current_address} />
                  <StudentDetailField label="Emergency Contact" value={selectedStudentQuery.data.emergency_contact_name} />
                  <StudentDetailField label="Emergency Phone" value={selectedStudentQuery.data.emergency_contact_phone} />
                  <StudentDetailField
                    label="Emergency Relationship"
                    value={selectedStudentQuery.data.emergency_contact_relationship}
                  />
                </div>
              </section>

              <section className="space-y-2 rounded-xl border border-[var(--border-subtle)] p-3">
                <h3 className="font-semibold text-[var(--text-primary)]">Parents & Guardians</h3>
                <div className="grid grid-cols-2 gap-3">
                  <StudentDetailField label="Father Name" value={selectedStudentQuery.data.father_name} />
                  <StudentDetailField label="Father Phone" value={selectedStudentQuery.data.father_phone} />
                  <StudentDetailField label="Father Occupation" value={selectedStudentQuery.data.father_occupation} />
                  <StudentDetailField label="Mother Name" value={selectedStudentQuery.data.mother_name} />
                  <StudentDetailField label="Mother Phone" value={selectedStudentQuery.data.mother_phone} />
                  <StudentDetailField label="Mother Occupation" value={selectedStudentQuery.data.mother_occupation} />
                  <StudentDetailField label="Guardian Name" value={selectedStudentQuery.data.guardian_name} />
                  <StudentDetailField label="Guardian Phone" value={selectedStudentQuery.data.guardian_phone} />
                </div>
              </section>

              <section className="space-y-2 rounded-xl border border-[var(--border-subtle)] p-3">
                <h3 className="font-semibold text-[var(--text-primary)]">Previous Academic Records</h3>
                {selectedStudentQuery.data.academic_records.length ? (
                  selectedStudentQuery.data.academic_records.map((record) => (
                    <div key={record.id} className="grid grid-cols-2 gap-3 border-t border-[var(--border-subtle)] pt-2">
                      <StudentDetailField label="Qualification" value={record.qualification} />
                      <StudentDetailField label="Institution" value={record.institution_name} />
                      <StudentDetailField label="Board / University" value={record.board_or_university} />
                      <StudentDetailField label="Year of Passing" value={record.year_of_passing} />
                      <StudentDetailField label="Percentage / CGPA" value={record.percentage_or_cgpa} />
                      <StudentDetailField label="Register Number" value={record.register_number} />
                      <StudentDetailField label="Stream / Specialization" value={record.stream_or_specialization} />
                      <StudentDetailField label="Remarks" value={record.remarks} />
                    </div>
                  ))
                ) : (
                  <p className="text-[var(--text-secondary)]">No previous academic records.</p>
                )}
              </section>

              <section className="space-y-2 rounded-xl border border-[var(--border-subtle)] p-3">
                <h3 className="font-semibold text-[var(--text-primary)]">Enrollments</h3>
                {selectedStudentQuery.data.enrollments.length ? (
                  selectedStudentQuery.data.enrollments.map((enrollment) => (
                    <div key={enrollment.id} className="grid grid-cols-2 gap-3 border-t border-[var(--border-subtle)] pt-2">
                      <StudentDetailField label="Semester" value={enrollment.semester_number} />
                      <StudentDetailField label="Enrollment Date" value={enrollment.enrollment_date} />
                      <StudentDetailField label="Enrollment Status" value={enrollment.enrollment_status} />
                      <StudentDetailField label="Academic Year ID" value={enrollment.academic_year_id} />
                      <StudentDetailField label="Program ID" value={enrollment.program_id} />
                      <StudentDetailField label="Batch ID" value={enrollment.batch_id} />
                      <StudentDetailField label="Section ID" value={enrollment.section_id} />
                      <StudentDetailField label="Remarks" value={enrollment.remarks} />
                    </div>
                  ))
                ) : (
                  <p className="text-[var(--text-secondary)]">No enrollment history.</p>
                )}
              </section>

              <section className="space-y-2 rounded-xl border border-[var(--border-subtle)] p-3">
                <h3 className="font-semibold text-[var(--text-primary)]">Student Lifecycle History</h3>
                {selectedStudentQuery.data.lifecycle_events.length ? (
                  selectedStudentQuery.data.lifecycle_events.map((event) => (
                    <div key={event.id} className="space-y-2 border-t border-[var(--border-subtle)] pt-2">
                      <div className="grid grid-cols-2 gap-3">
                        <StudentDetailField label="Event" value={event.event_type} />
                        <StudentDetailField label="Recorded" value={event.created_at} />
                        <StudentDetailField label="Previous Status" value={event.previous_status} />
                        <StudentDetailField label="New Status" value={event.new_status} />
                        <StudentDetailField label="Reason" value={event.reason} />
                        <StudentDetailField label="Performed By" value={event.performed_by_id} />
                      </div>
                      {event.metadata_json && (
                        <pre className="overflow-x-auto rounded-lg bg-[var(--bg-muted)] p-2 text-[10px]">
                          {JSON.stringify(event.metadata_json, null, 2)}
                        </pre>
                      )}
                    </div>
                  ))
                ) : (
                  <p className="text-[var(--text-secondary)]">No lifecycle events.</p>
                )}
              </section>

              {selectedStudentQuery.data.extra_data &&
                Object.keys(selectedStudentQuery.data.extra_data).length > 0 && (
                  <section className="space-y-2 rounded-xl border border-[var(--border-subtle)] p-3">
                    <h3 className="font-semibold text-[var(--text-primary)]">Additional Details</h3>
                    <pre className="overflow-x-auto rounded-lg bg-[var(--bg-muted)] p-2 text-[10px]">
                      {JSON.stringify(selectedStudentQuery.data.extra_data, null, 2)}
                    </pre>
                  </section>
                )}
            </>
          ) : null}
        </div>
      </Modal>
    </div>
  );
};
