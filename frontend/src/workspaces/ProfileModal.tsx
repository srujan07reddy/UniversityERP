import React, { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Save, UserRound } from 'lucide-react';
import { useAuth } from '@/app/providers/AuthContext';
import { Button, Input, Modal, Skeleton, useToast } from '@/design-system/components';
import { ApiClientError } from '@/services/api';
import { authService } from '@/services/authentication';
import type { ProfileFieldType, ProfileFormField } from '@/types';

type ProfileValue = string | number | boolean | null;
type ProfileValues = Record<string, ProfileValue>;

const asProfileValues = (values: Record<string, unknown>): ProfileValues =>
  Object.fromEntries(
    Object.entries(values).map(([key, value]) => [
      key,
      typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean' || value === null
        ? value
        : String(value),
    ])
  );

const fieldInputType = (type: Exclude<ProfileFieldType, 'textarea' | 'select' | 'boolean'>) => {
  if (type === 'phone') return 'tel';
  return type;
};

export const ProfileModal: React.FC<{ open: boolean; onClose: () => void }> = ({ open, onClose }) => {
  const { user, portalContext, refreshSessionData, updateProfileDisplayName } = useAuth();
  const { pushToast } = useToast();
  const queryClient = useQueryClient();
  const roleCode = portalContext.workspaceRole;
  const [values, setValues] = useState<ProfileValues>({});

  const profileQuery = useQuery({
    queryKey: ['profile-forms', 'me', roleCode],
    queryFn: () => authService.getMyProfileForm(roleCode),
    enabled: open && Boolean(user) && Boolean(roleCode),
  });
  const fields = useMemo(() => profileQuery.data?.fields || [], [profileQuery.data?.fields]);

  useEffect(() => {
    if (profileQuery.data) setValues(asProfileValues(profileQuery.data.values));
  }, [profileQuery.data]);

  const updateMutation = useMutation({
    mutationFn: () => authService.updateMyProfileForm(roleCode, values),
    onSuccess: async (data) => {
      setValues(asProfileValues(data.values));
      if (Object.prototype.hasOwnProperty.call(data.values, 'display_name')) {
        const displayName = data.values.display_name;
        if (displayName === null || typeof displayName === 'string') {
          updateProfileDisplayName(displayName);
        }
      }
      await refreshSessionData();
      await queryClient.invalidateQueries({ queryKey: ['profile-forms', 'me'] });
      pushToast({ title: 'Profile Updated', description: 'Your configured profile details were saved.', tone: 'success' });
    },
    onError: (error) => {
      pushToast({
        title: 'Profile Update Failed',
        description: error instanceof ApiClientError ? error.message : (error as Error).message,
        tone: 'error',
      });
    },
  });

  const setFieldValue = (field: ProfileFormField, value: ProfileValue) => {
    setValues((current) => ({ ...current, [field.key]: value }));
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="My Profile"
      description={`Update details enabled for your ${roleCode.replace(/_/g, ' ')} role.`}
    >
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          updateMutation.mutate();
        }}
      >
        <div className="flex items-center gap-2 rounded-lg bg-[var(--bg-muted)]/50 px-3 py-2 text-xs">
          <UserRound className="h-4 w-4 text-brand-emerald dark:text-brand-gold" />
          <span className="font-semibold text-[var(--text-primary)]">{user?.username}</span>
          <span className="truncate text-[var(--text-secondary)]">{user?.email}</span>
        </div>

        <div className="max-h-[58vh] space-y-4 overflow-y-auto pr-1">
          {profileQuery.isLoading ? <Skeleton lines={5} /> : profileQuery.isError ? (
            <p className="text-sm text-red-600">
              {profileQuery.error instanceof Error ? profileQuery.error.message : 'Unable to load your profile form.'}
            </p>
          ) : fields.length ? (
            fields.map((field) => {
              const value = values[field.key];
              if (field.field_type === 'boolean') {
                return (
                  <label key={field.key} className="flex items-center gap-2 text-sm text-[var(--text-primary)]">
                    <input
                      type="checkbox"
                      checked={Boolean(value)}
                      onChange={(event) => setFieldValue(field, event.target.checked)}
                    />
                    {field.label}{field.required ? ' *' : ''}
                  </label>
                );
              }
              if (field.field_type === 'select') {
                return (
                  <div key={field.key} className="space-y-1.5">
                    <label htmlFor={`profile-field-${field.key}`} className="block text-xs font-medium text-[var(--text-secondary)]">
                      {field.label}{field.required ? ' *' : ''}
                    </label>
                    <select
                      id={`profile-field-${field.key}`}
                      required={field.required}
                      value={typeof value === 'string' ? value : ''}
                      onChange={(event) => setFieldValue(field, event.target.value || null)}
                      className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                    >
                      <option value="">Select...</option>
                      {field.options.map((option) => <option key={option} value={option}>{option}</option>)}
                    </select>
                  </div>
                );
              }
              if (field.field_type === 'textarea') {
                return (
                  <div key={field.key} className="space-y-1.5">
                    <label htmlFor={`profile-field-${field.key}`} className="block text-xs font-medium text-[var(--text-secondary)]">
                      {field.label}{field.required ? ' *' : ''}
                    </label>
                    <textarea
                      id={`profile-field-${field.key}`}
                      required={field.required}
                      maxLength={4000}
                      value={typeof value === 'string' ? value : ''}
                      onChange={(event) => setFieldValue(field, event.target.value)}
                      className="min-h-24 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-sm text-[var(--text-primary)]"
                    />
                  </div>
                );
              }
              return (
                <Input
                  key={field.key}
                  label={`${field.label}${field.required ? ' *' : ''}`}
                  type={fieldInputType(field.field_type)}
                  required={field.required}
                  maxLength={field.field_type === 'number' || field.field_type === 'date' ? undefined : 500}
                  value={value === null || value === undefined ? '' : String(value)}
                  onChange={(event) => {
                    const inputValue = event.target.value;
                    setFieldValue(field, field.field_type === 'number' && inputValue !== ''
                      ? Number(inputValue)
                      : inputValue || null);
                  }}
                />
              );
            })
          ) : (
            <p className="rounded-lg bg-[var(--bg-muted)]/50 p-3 text-sm text-[var(--text-secondary)]">
              Your System Admin has not enabled any editable fields for this role yet.
            </p>
          )}
        </div>

        <div className="flex justify-end gap-2 border-t border-[var(--border-subtle)] pt-3">
          <Button type="button" variant="outline" onClick={onClose}>Close</Button>
          <Button type="submit" variant="primary" loading={updateMutation.isPending} disabled={!fields.length || profileQuery.isLoading || profileQuery.isError}>
            <Save className="mr-1.5 h-4 w-4" /> Save Profile
          </Button>
        </div>
      </form>
    </Modal>
  );
};
