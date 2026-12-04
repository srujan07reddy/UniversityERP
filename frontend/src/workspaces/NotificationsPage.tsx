import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bell, CheckCheck } from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Skeleton,
  useToast,
} from '@/design-system/components';
import { notificationsService } from '@/services/notifications';
import { formatInstitutionalDate } from '@/utilities';

export const NotificationsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const [unreadOnly, setUnreadOnly] = useState(false);

  const { data: items = [], isLoading } = useQuery({
    queryKey: ['notifications', unreadOnly ? 'unread' : 'all'],
    queryFn: () => notificationsService.listMyNotifications(unreadOnly),
  });

  const markOneMutation = useMutation({
    mutationFn: (id: string) => notificationsService.markAsRead(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['notifications'] });
    },
  });

  const markAllMutation = useMutation({
    mutationFn: () => notificationsService.markAllAsRead(),
    onSuccess: (res) => {
      pushToast({ title: 'Inbox Cleared', description: `Marked ${res.marked_read} notifications as read.`, tone: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['notifications'] });
    },
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Institutional Notifications</h2>
          <p className="text-xs text-[var(--text-secondary)]">Multi-channel alerts across workflow, governance, and academic deadlines.</p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            size="sm"
            variant={unreadOnly ? 'primary' : 'outline'}
            onClick={() => setUnreadOnly((v) => !v)}
          >
            {unreadOnly ? 'Showing Unread' : 'Unread Filter'}
          </Button>
          <Button
            size="sm"
            variant="gold"
            leftIcon={<CheckCheck className="h-3.5 w-3.5" />}
            loading={markAllMutation.isPending}
            onClick={() => markAllMutation.mutate()}
          >
            Mark All Read
          </Button>
        </div>
      </div>

      {isLoading ? (
        <Card>
          <CardContent className="py-6">
            <Skeleton lines={4} />
          </CardContent>
        </Card>
      ) : items.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-12 text-center">
            <Bell className="h-8 w-8 text-[var(--text-secondary)]" />
            <p className="mt-2 text-sm font-semibold text-[var(--text-primary)]">Inbox Up To Date</p>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">No notifications match the current filter.</p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {items.map((notif) => (
            <Card key={notif.id} className={!notif.is_read ? 'border-l-4 border-l-brand-gold' : undefined}>
              <CardHeader className="flex-row flex-wrap items-start justify-between gap-2">
                <div>
                  <CardTitle className="text-sm">{notif.title}</CardTitle>
                  <CardDescription>
                    {notif.channel} • {notif.category} • {formatInstitutionalDate(notif.created_at)}
                  </CardDescription>
                </div>
                <Badge variant={notif.is_read ? 'neutral' : 'emerald'}>
                  {notif.is_read ? 'Read' : 'Unread'}
                </Badge>
              </CardHeader>
              <CardContent className="flex flex-wrap items-center justify-between gap-3 pt-3">
                <p className="text-xs leading-relaxed text-[var(--text-primary)]">{notif.message}</p>
                {!notif.is_read && (
                  <Button
                    size="sm"
                    variant="outline"
                    loading={markOneMutation.isPending}
                    onClick={() => markOneMutation.mutate(notif.id)}
                  >
                    Mark Read
                  </Button>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};
