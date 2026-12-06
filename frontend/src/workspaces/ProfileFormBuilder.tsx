import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ChevronDown, ChevronUp, Plus, Save, SlidersHorizontal } from 'lucide-react';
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
import { authService } from '@/services/authentication';
import type { ProfileFieldType, ProfileFormField } from '@/types';

const FIELD_TYPES: ProfileFieldType[] = ['text', 'textarea', 'number', 'date', 'email', 'phone', 'select', 'boolean'];

const toOptions = (value: string) =>
  Array.from(new Set(value.split(',').map((option) => option.trim()).filter(Boolean)));

export const ProfileFormBuilder: React.FC = () => {
  const { hasPermission, portalContext } = useAuth();
  const { pushToast } = useToast();
  const queryClient = useQueryClient();
  const isSystemAdmin =
    portalContext.workspaceRole === 'SYSTEM_ADMIN' && hasPermission('identity:profile-form:manage');
  const [isOpen, setIsOpen] = useState(false);
  const [selectedRole, setSelectedRole] = useState('');
  const [fields, setFields] = useState<ProfileFormField[]>([]);
  const [newLabel, setNewLabel] = useState('');
  const [newType, setNewType] = useState<ProfileFieldType>('text');
  const [newOptions, setNewOptions] = useState('');

  const rolesQuery = useQuery({
    queryKey: ['profile-forms', 'admin', 'roles'],
    queryFn: () => authService.listProfileFormRoles(),
    enabled: isSystemAdmin,
  });
  const configurationQuery = useQuery({
    queryKey: ['profile-forms', 'admin', selectedRole],
    queryFn: () => authService.getProfileFormConfiguration(selectedRole),
    enabled: isSystemAdmin && Boolean(selectedRole),
  });

  useEffect(() => {
    if (!selectedRole && rolesQuery.data?.length) {
      setSelectedRole(rolesQuery.data.find((role) => role.code === 'DEAN')?.code || rolesQuery.data[0].code);
    }
  }, [rolesQuery.data, selectedRole]);

  useEffect(() => {
    setFields(configurationQuery.data?.fields || []);
  }, [configurationQuery.data]);

  const saveMutation = useMutation({
    mutationFn: () =>
      authService.saveProfileFormConfiguration(
        selectedRole,
        fields.map(({ custom: _custom, ...field }) => field)
      ),
    onSuccess: async (configuration) => {
      setFields(configuration.fields);
      await queryClient.invalidateQueries({ queryKey: ['profile-forms', 'admin', selectedRole] });
      pushToast({ title: 'Profile Form Saved', description: `${configuration.role_name} fields were updated.`, tone: 'success' });
    },
    onError: (error) => {
      pushToast({
        title: 'Save Failed',
        description: error instanceof ApiClientError ? error.message : (error as Error).message,
        tone: 'error',
      });
    },
  });

  if (!isSystemAdmin) return null;

  const updateField = (key: string, updates: Partial<ProfileFormField>) => {
    setFields((current) => current.map((field) => field.key === key ? { ...field, ...updates } : field));
  };

  const addCustomField = () => {
    const label = newLabel.trim();
    if (!label) {
      pushToast({ title: 'Field Name Required', description: 'Enter a label for the new profile field.', tone: 'error' });
      return;
    }
    const slug = label
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '_')
      .replace(/^_+|_+$/g, '')
      .slice(0, 80);
    const key = `custom_${slug || 'field'}`;
    if (fields.some((field) => field.key === key)) {
      pushToast({ title: 'Field Already Exists', description: 'Use a different label to create a unique field.', tone: 'error' });
      return;
    }
    const options = newType === 'select' ? toOptions(newOptions) : [];
    if (newType === 'select' && !options.length) {
      pushToast({ title: 'Options Required', description: 'Add comma-separated options for this dropdown field.', tone: 'error' });
      return;
    }
    const field: ProfileFormField = {
      key,
      label,
      field_type: newType,
      enabled: true,
      required: false,
      custom: true,
      options,
      order: fields.length ? Math.max(...fields.map((item) => item.order)) + 1 : 0,
    };
    setFields((current) => [...current, field]);
    setNewLabel('');
    setNewType('text');
    setNewOptions('');
  };

  return (
    <Card>
      <CardHeader
        onClick={() => setIsOpen((v) => !v)}
        className="cursor-pointer flex-row items-center justify-between gap-3 select-none hover:bg-[var(--bg-muted)]/30"
      >
        <div className="flex items-center gap-3">
          <SlidersHorizontal className="h-5 w-5 text-brand-emerald dark:text-brand-gold" />
          <div>
            <CardTitle className="text-sm">Role Profile Form Builder</CardTitle>
            <CardDescription>
              Configure which profile details users can edit for each ERP role. Only System Admin can change these forms.
            </CardDescription>
          </div>
        </div>
        {isOpen ? (
          <ChevronUp className="h-4 w-4 text-[var(--text-secondary)]" />
        ) : (
          <ChevronDown className="h-4 w-4 text-[var(--text-secondary)]" />
        )}
      </CardHeader>
      {isOpen && (
      <CardContent className="space-y-5">
        {rolesQuery.isLoading ? <Skeleton lines={2} /> : rolesQuery.isError ? (
          <p className="text-sm text-red-600">
            {rolesQuery.error instanceof Error ? rolesQuery.error.message : 'Unable to load ERP roles.'}
          </p>
        ) : !rolesQuery.data?.length ? (
          <p className="text-sm text-[var(--text-secondary)]">No active roles are available to configure.</p>
        ) : (
          <>
            <div className="grid gap-3 md:grid-cols-[minmax(0,1fr)_auto] md:items-end">
              <div className="space-y-1.5">
                <label htmlFor="profile-form-role" className="block text-xs font-medium text-[var(--text-secondary)]">
                  ERP Role
                </label>
                <select
                  id="profile-form-role"
                  value={selectedRole}
                  onChange={(event) => setSelectedRole(event.target.value)}
                  className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                >
                  {rolesQuery.data.map((role) => <option key={role.code} value={role.code}>{role.name}</option>)}
                </select>
              </div>
              <Button
                type="button"
                variant="primary"
                loading={saveMutation.isPending}
                disabled={!selectedRole || configurationQuery.isLoading || configurationQuery.isError}
                onClick={() => saveMutation.mutate()}
              >
                <Save className="mr-1.5 h-4 w-4" /> Save Form
              </Button>
            </div>

            {configurationQuery.isLoading ? <Skeleton lines={5} /> : configurationQuery.isError ? (
              <p className="text-sm text-red-600">
                {configurationQuery.error instanceof Error
                  ? configurationQuery.error.message
                  : 'Unable to load this role profile form.'}
              </p>
            ) : (
              <>
                <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                  {fields.map((field) => (
                    <div key={field.key} className="space-y-3 rounded-xl border border-[var(--border-subtle)] p-3">
                      <div className="flex items-center justify-between gap-3">
                        <div className="flex items-center gap-2">
                          <Badge variant={field.custom ? 'gold' : 'neutral'}>
                            {field.custom ? 'Custom' : field.field_type}
                          </Badge>
                          {!field.custom && <span className="text-xs text-[var(--text-secondary)]">{field.key}</span>}
                        </div>
                        <label className="flex items-center gap-2 text-xs text-[var(--text-primary)]">
                          <input
                            type="checkbox"
                            checked={field.enabled}
                            onChange={(event) => updateField(field.key, { enabled: event.target.checked })}
                          />
                          Enabled
                        </label>
                      </div>
                      <Input
                        label="Field Label"
                        value={field.label}
                        maxLength={150}
                        onChange={(event) => updateField(field.key, { label: event.target.value })}
                      />
                      {field.custom && (
                        <div className="space-y-1.5">
                          <label htmlFor={`profile-field-type-${field.key}`} className="block text-xs font-medium text-[var(--text-secondary)]">
                            Data Type
                          </label>
                          <select
                            id={`profile-field-type-${field.key}`}
                            value={field.field_type}
                            onChange={(event) => updateField(field.key, {
                              field_type: event.target.value as ProfileFieldType,
                              options: event.target.value === 'select' ? field.options : [],
                            })}
                            className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                          >
                            {FIELD_TYPES.map((type) => <option key={type} value={type}>{type}</option>)}
                          </select>
                        </div>
                      )}
                      {field.field_type === 'select' && (
                        <Input
                          label="Dropdown Options (comma-separated)"
                          value={field.options.join(', ')}
                          onChange={(event) => updateField(field.key, { options: toOptions(event.target.value) })}
                          placeholder="Option one, Option two"
                        />
                      )}
                      <label className="flex items-center gap-2 text-xs text-[var(--text-primary)]">
                        <input
                          type="checkbox"
                          checked={field.required}
                          disabled={!field.enabled}
                          onChange={(event) => updateField(field.key, { required: event.target.checked })}
                        />
                        Required
                      </label>
                    </div>
                  ))}
                </div>

                <div className="grid gap-3 rounded-xl bg-[var(--bg-muted)]/40 p-3 md:grid-cols-[minmax(0,1fr)_180px_minmax(0,1fr)_auto] md:items-end">
                  <Input
                    label="New Custom Field"
                    value={newLabel}
                    maxLength={150}
                    onChange={(event) => setNewLabel(event.target.value)}
                    placeholder="e.g. Professional Membership"
                  />
                  <div className="space-y-1.5">
                    <label htmlFor="new-profile-field-type" className="block text-xs font-medium text-[var(--text-secondary)]">
                      Data Type
                    </label>
                    <select
                      id="new-profile-field-type"
                      value={newType}
                      onChange={(event) => setNewType(event.target.value as ProfileFieldType)}
                      className="h-10 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                    >
                      {FIELD_TYPES.map((type) => <option key={type} value={type}>{type}</option>)}
                    </select>
                  </div>
                  {newType === 'select' ? (
                    <Input
                      label="Dropdown Options"
                      value={newOptions}
                      onChange={(event) => setNewOptions(event.target.value)}
                      placeholder="Option one, Option two"
                    />
                  ) : <div />}
                  <Button type="button" variant="outline" onClick={addCustomField}>
                    <Plus className="mr-1.5 h-4 w-4" /> Add Field
                  </Button>
                </div>
              </>
            )}
          </>
        )}
      </CardContent>
      )}
    </Card>
  );
};
