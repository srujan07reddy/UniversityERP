import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, CheckCircle2, FileWarning, XCircle } from 'lucide-react';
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

export const WorkflowInboxPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const [activeTask, setActiveTask] = useState<WorkflowTaskResponse | null>(null);
  const [decisionAction, setDecisionAction] = useState<'approve' | 'reject' | 'request-changes'>('approve');
  const [remarks, setRemarks] = useState('');

  const { data: tasks = [], isLoading } = useQuery({
    queryKey: ['workflows', 'my-tasks'],
    queryFn: () => workflowInboxService.listMyTasks(),
  });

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
      workflowInboxService.decideTask(task.id, action, note || `Processed via web portal (${action})`, task.version),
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

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Governance & Approval Queue</h2>
          <p className="text-xs text-[var(--text-secondary)]">
            Scoped tasks assigned to your institutional role, delegation, or direct ownership.
          </p>
        </div>
        <Badge variant="emerald">{tasks.length} Active Tasks</Badge>
      </div>

      {isLoading ? (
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
      )}

      <Modal
        open={Boolean(activeTask)}
        onClose={() => setActiveTask(null)}
        title={`Confirm ${decisionAction.replace('-', ' ').toUpperCase()}`}
        description={activeTask ? `${activeTask.stage_name} (${activeTask.stage_code})` : undefined}
      >
        <div className="space-y-4">
          <Input
            label="Decision Remarks"
            placeholder="Enter official review notes for the immutable audit ledger..."
            value={remarks}
            onChange={(e) => setRemarks(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <Button variant="outline" size="sm" onClick={() => setActiveTask(null)}>
              Cancel
            </Button>
            <Button
              variant={decisionAction === 'reject' ? 'danger' : 'primary'}
              size="sm"
              loading={decisionMutation.isPending}
              onClick={() =>
                activeTask && decisionMutation.mutate({ task: activeTask, action: decisionAction, note: remarks })
              }
            >
              Confirm Decision
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
};
