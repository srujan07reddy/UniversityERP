import { apiRequest } from '@/services/api';
import type {
  NotificationResponse,
  WorkflowAnalyticsResponse,
  WorkflowTaskResponse,
} from '@/types';

export const notificationsService = {
  async listMyNotifications(unreadOnly = false): Promise<NotificationResponse[]> {
    const res = await apiRequest<NotificationResponse[]>(
      `/notifications/me?unread_only=${unreadOnly ? 'true' : 'false'}&limit=50`
    );
    return res.data;
  },

  async markAsRead(notificationId: string): Promise<NotificationResponse> {
    const res = await apiRequest<NotificationResponse>(`/notifications/me/${notificationId}/read`, {
      method: 'POST',
    });
    return res.data;
  },

  async markAllAsRead(): Promise<{ marked_read: number }> {
    const res = await apiRequest<{ marked_read: number }>('/notifications/me/read-all', {
      method: 'POST',
    });
    return res.data;
  },
};

export const workflowInboxService = {
  async listMyTasks(): Promise<WorkflowTaskResponse[]> {
    const res = await apiRequest<WorkflowTaskResponse[]>('/workflows/tasks/my-tasks');
    return res.data;
  },

  async claimTask(taskId: string): Promise<WorkflowTaskResponse> {
    const res = await apiRequest<WorkflowTaskResponse>(`/workflows/tasks/${taskId}/claim`, {
      method: 'POST',
    });
    return res.data;
  },

  async decideTask(
    taskId: string,
    decision: 'approve' | 'reject' | 'request-changes',
    remarks: string,
    currentVersion?: number
  ): Promise<unknown> {
    const res = await apiRequest(`/workflows/tasks/${taskId}/${decision}`, {
      method: 'POST',
      body: JSON.stringify({
        remarks,
        current_version: currentVersion,
      }),
    });
    return res.data;
  },

  async getAnalytics(): Promise<WorkflowAnalyticsResponse> {
    const res = await apiRequest<WorkflowAnalyticsResponse>('/workflows/analytics');
    return res.data;
  },
};
