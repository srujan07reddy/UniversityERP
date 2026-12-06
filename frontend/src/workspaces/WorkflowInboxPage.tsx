import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, CheckCircle2, FileWarning, XCircle } from 'lucide-react';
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
import { workflowInboxService } from '@/services/notifications';
import type { WorkflowTaskResponse } from '@/types';
import { formatInstitutionalDate } from '@/utilities';
import { LeavePage } from '@/workspaces/LeavePage';
import { StudentOnDutyPage } from '@/workspaces/StudentOnDutyPage';

type ApprovalTab = 'workflow' | 'staff-leave' | 'student-on-duty';

export const WorkflowInboxPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const canReviewStaffLeave = hasPermission('staff:leave:read');
  const canReviewStudentOnDuty = hasPermission('student:od:decide');
  const canRequestStaffLeave = hasPermission('staff:leave:request');
  const canRequestStudentOnDuty = hasPermission('student:od:request');
  const [activeTab, setActiveTab] = useState<ApprovalTab>('staff-leave');
  const [activeTask, setActiveTask] = useState<WorkflowTaskResponse | null>(null);
  const [decisionAction, setDecisionAction] = useState<'approve' | 'reject' | 'request-changes'>('approve');
  const [remarks, setRemarks] = useState('');

  const { data: tasks = [], isLoading } = useQuery({
    queryKey: ['workflows', 'my-tasks'],
    queryFn: () => workflowInboxService.listMyTasks(),
  });
  const tabs: Array<{ id: ApprovalTab; label: string }> = [
    { id: 'workflow', label: 'Workflow Tasks' },
    ...(canReviewStaffLeave || canRequestStaffLeave ? [{ id: 'staff-leave' as const, label: 'Staff Leave & OD' }] : []),
    ...(canReviewStudentOnDuty || canRequestStudentOnDuty ? [{ id: 'student-on-duty' as const, label: 'Student On Duty' }] : []),
  ];
  const preferredTab: ApprovalTab = canReviewStaffLeave || canRequestStaffLeave
    ? 'staff-leave'
    : canReviewStudentOnDuty || canRequestStudentOnDuty
      ? 'student-on-duty'
      : 'workflow';
  const selectedTab = tabs.some((tab) => tab.id === activeTab) ? activeTab : preferredTab;

  const claimMutation = useMutation({
    mutationFn: (taskId: string) => workflowInboxService.claimTask(taskId),
    onSuccess: () => {
      pushToast({ title: 'Task Claimed', description: 'Workflow task assigned to your queue.', tone: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['workflows', 'my-tasks'] });
    },
    onError: (err: Error) => {
      pushToast({ title: 'Claim Failed', description: err.message, tone: 'error' });
    },
  });

  const decisionMutation = useMutation({
    mutationFn: ({ task, action, note }: { task: WorkflowTaskResponse; action: 'approve' | 'reject' | 'request-changes'; note: string }) =>
      workflowInboxService.decideTask(
        task.id,
        action,
        action === 'reject' ? note.trim() : note || `Processed via web portal (${action})`,
        task.version
      ),
    onSuccess: () => {
      pushToast({ title: 'Decision Recorded', description: 'Workflow state & audit trail updated.', tone: 'success' });
      setActiveTask(null);
      setRemarks('');
      void queryClient.invalidateQueries({ queryKey: ['workflows', 'my-tasks'] });
    },
    onError: (err: Error) => {
      pushToast({ title: 'Action Rejected', description: err.message, tone: 'error' });
    },
  });

  const openModal = (task: WorkflowTaskResponse, action: 'approve' | 'reject' | 'request-changes') => {
    setActiveTask(task);
    setDecisionAction(action);
    setRemarks('');
  };

  const confirmDecision = () => {
    if (!activeTask) return;
    if (decisionAction === 'reject' && !remarks.trim()) {
      pushToast({ title: 'Reason Required', description: 'Enter a reason before rejecting a workflow task.', tone: 'error' });
      return;
    }
    decisionMutation.mutate({ task: activeTask, action: decisionAction, note: remarks });
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Approvals</h2>
          <p className="text-xs text-[var(--text-secondary)]">
            Review workflow tasks, staff leave and On Duty requests, and student On Duty requests from one place.
          </p>
        </div>
        {selectedTab === 'workflow' && <Badge variant="emerald">{tasks.length} Active Tasks</Badge>}
      </div>

      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Approval categories">
        {tabs.map((tab) => (
          <Button
            key={tab.id}
            role="tab"
            aria-selected={selectedTab === tab.id}
            variant={selectedTab === tab.id ? 'primary' : 'outline'}
            size="sm"
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label}
          </Button>
        ))}
      </div>

      {selectedTab === 'workflow' && (isLoading ? (
        <Card>
          <CardContent className="py-6">
            <Skeleton lines={4} />
          </CardContent>
        </Card>
      ) : tasks.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-12 text-center">
            <CheckCircle2 className="h-8 w-8 text-brand-emerald dark:text-brand-gold" />
            <p className="mt-2 text-sm font-semibold text-[var(--text-primary)]">No Pending Approval Tasks</p>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">All eligible workflow items in your scope have been processed.</p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {tasks.map((task) => (
            <Card key={task.id}>
              <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="text-sm">{task.stage_name}</CardTitle>
                  <CardDescription>
                    Stage: {task.stage_code} {task.branch_code ? `• Branch: ${task.branch_code}` : ''} • Due:{' '}
                    {formatInstitutionalDate(task.due_at)}
                  </CardDescription>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant={task.escalation_level > 0 ? 'danger' : 'gold'}>
                    {task.status} {task.escalation_level > 0 ? `• L${task.escalation_level}` : ''}
                  </Badge>
                </div>
              </CardHeader>
              <CardContent className="flex flex-wrap items-center justify-between gap-2 pt-3">
                <span className="tabular-nums text-xs text-[var(--text-secondary)]">
                  Role Pool: {task.assigned_role_code || 'Direct'} • OCC v{task.version}
                </span>
                <div className="flex flex-wrap gap-2">
                  {task.status === 'PENDING' && !task.assigned_user_id && (
                    <Button
                      size="sm"
                      variant="outline"
                      loading={claimMutation.isPending}
                      onClick={() => claimMutation.mutate(task.id)}
                    >
                      Claim
                    </Button>
                  )}
                  <Button
                    size="sm"
                    variant="primary"
                    leftIcon={<Check className="h-3.5 w-3.5" />}
                    onClick={() => openModal(task, 'approve')}
                  >
                    Approve
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    leftIcon={<FileWarning className="h-3.5 w-3.5" />}
                    onClick={() => openModal(task, 'request-changes')}
                  >
                    Changes
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    leftIcon={<XCircle className="h-3.5 w-3.5" />}
                    onClick={() => openModal(task, 'reject')}
                  >
                    Reject
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      ))}

      {selectedTab === 'staff-leave' && <LeavePage approvalMode />}
      {selectedTab === 'student-on-duty' && <StudentOnDutyPage approvalMode />}

      <Modal
        open={Boolean(activeTask)}
        onClose={() => setActiveTask(null)}
        title={`Confirm ${decisionAction.replace('-', ' ').toUpperCase()}`}
        description={activeTask ? `${activeTask.stage_name} (${activeTask.stage_code})` : undefined}
      >
        <div className="space-y-4">
          {decisionAction === 'reject' && (
            <Input
              label="Rejection Reason (required)"
              placeholder="Explain why this request is being rejected..."
              value={remarks}
              onChange={(e) => setRemarks(e.target.value)}
              aria-required
            />
          )}
          <div className="flex justify-end gap-2">
            <Button variant="outline" size="sm" onClick={() => setActiveTask(null)}>
              Cancel
            </Button>
            <Button
              variant={decisionAction === 'reject' ? 'danger' : 'primary'}
              size="sm"
              loading={decisionMutation.isPending}
              disabled={decisionAction === 'reject' && !remarks.trim()}
              onClick={confirmDecision}
            >
              Confirm Decision
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
};
