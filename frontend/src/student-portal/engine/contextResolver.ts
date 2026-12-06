import {
  SPECIALIZED_PORTAL_TEMPLATES,
  UNIVERSITY_SHARED_WIDGETS,
  type PortalTemplateConfig,
} from '@/student-portal/registries/templateRegistry';
import type {
  EffectivePermissionItem,
  IdentityFootprintResponse,
  PortalContext,
  PortalWidgetDefinition,
  WorkspaceRoleKey,
} from '@/types';

/**
 * Derives allowed workspace views strictly from verified backend footprint and role grants.
 * Visual switching never elevates authorization — every API mutation remains backend-guarded.
 */
export function resolveAvailableWorkspaces(
  footprint: IdentityFootprintResponse | null,
  permissions: EffectivePermissionItem[]
): WorkspaceRoleKey[] {
  const permCodes = new Set(permissions.map((p) => p.permission_code));
  const roles = new Set<WorkspaceRoleKey>();
  const workspaceRolePriority: WorkspaceRoleKey[] = [
    'SYSTEM_ADMIN',
    'EXECUTIVE',
    'DEAN',
    'HOD',
    'FACULTY',
    'COE',
    'FINANCE',
    'PLACEMENT',
    'STUDENT',
  ];
  const assignedRoleCodes = new Set(
    permissions.flatMap((permission) =>
      (permission.scopes || []).map((scope) =>
        scope.role_code.replace(/\s*\(DELEGATED\)$/i, '').toUpperCase()
      )
    )
  );
  for (const role of workspaceRolePriority) {
    if (assignedRoleCodes.has(role)) roles.add(role);
  }

  if (permCodes.has('access:role:manage')) roles.add('SYSTEM_ADMIN');
  if (permCodes.has('audit:log:read')) roles.add('EXECUTIVE');
  if (permCodes.has('exam:results:publish') || permCodes.has('exam:schedule:manage')) roles.add('COE');
  if (permCodes.has('finance:fee:verify') || permCodes.has('finance:waiver:approve')) roles.add('FINANCE');
  if (permCodes.has('staff:profile:update') || permCodes.has('academic:timetable:manage')) roles.add('HOD');
  if (permCodes.has('exam:marks:enter') || permCodes.has('academic:attendance:mark')) roles.add('FACULTY');

  const userType = (footprint?.user_type || '').toUpperCase();
  if (userType === 'STUDENT' || footprint?.linked_student) {
    roles.add('STUDENT');
  } else if (userType === 'FACULTY' || userType === 'STAFF' || Boolean(footprint?.linked_staff)) {
    roles.add('FACULTY');
  } else if (roles.size === 0) {
    roles.add('STUDENT');
  }

  return Array.from(roles);
}

/**
 * Resolves hierarchical institutional context (University -> School -> Dept -> Programme -> Specialization)
 * directly from backend identity & enrollment records.
 */
export function resolvePortalContext(
  footprint: IdentityFootprintResponse | null,
  permissions: EffectivePermissionItem[],
  selectedWorkspace?: WorkspaceRoleKey
): PortalContext {
  const availableWorkspaces = resolveAvailableWorkspaces(footprint, permissions);
  const workspaceRole =
    selectedWorkspace && availableWorkspaces.includes(selectedWorkspace)
      ? selectedWorkspace
      : availableWorkspaces[0] || 'STUDENT';

  const studentMeta = (footprint?.linked_student || {}) as Record<string, unknown>;
  const staffMeta = (footprint?.linked_staff || {}) as Record<string, unknown>;

  const rawDept = String(
    studentMeta.department_code ||
      staffMeta.department_code ||
      studentMeta.department_name ||
      staffMeta.department_name ||
      'INSTITUTIONAL'
  ).toUpperCase();

  const rawProgramme = String(studentMeta.program_code || studentMeta.programme || '').toUpperCase();
  const rawSpec = String(studentMeta.specialization_code || '').toUpperCase();

  let template: PortalTemplateConfig = {
    templateId: 'university-default',
    templateTitle: `${workspaceRole.replace('_', ' ')} Institutional Workspace`,
    schoolCode: 'JU',
    departmentCode: rawDept,
    programmeCode: rawProgramme || 'CORE',
    specializationCode: rawSpec || 'GENERAL',
    layoutVariant: 'institutional',
    widgets: UNIVERSITY_SHARED_WIDGETS,
  };

  if (workspaceRole === 'STUDENT') {
    if (rawDept.includes('CSE') && rawSpec.includes('CYBER')) {
      template = SPECIALIZED_PORTAL_TEMPLATES['cse-cyber-security'];
    } else if (rawDept.includes('MBA') || rawProgramme.includes('MBA')) {
      template = SPECIALIZED_PORTAL_TEMPLATES['mba-finance'];
    } else if (rawProgramme.includes('BSC') || rawSpec.includes('PHYSICS')) {
      template = SPECIALIZED_PORTAL_TEMPLATES['bsc-physics'];
    } else {
      template = {
        ...template,
        templateId: 'student-general',
        templateTitle: 'Student Academic Portal',
      };
    }
  } else if (workspaceRole === 'SYSTEM_ADMIN' || workspaceRole === 'EXECUTIVE') {
    const governanceWidgets: PortalWidgetDefinition[] = [
      {
        id: 'gov-workflows',
        title: 'Institutional Workflow Governance',
        description: 'Live multi-step approval queues, quorum decisions, and SLA monitoring.',
        category: 'GOVERNANCE',
        badge: 'Phase 5 Engine',
        metricLabel: 'Workflow State',
        metricValue: 'Active',
      },
      {
        id: 'gov-audit-ledger',
        title: 'Tamper-Evident Audit Chain',
        description: 'Write-once SHA-256 hash-chained operational & authorization ledger.',
        category: 'GOVERNANCE',
        requiredPermission: 'audit:log:read',
        badge: 'Immutable DB',
        metricLabel: 'Cryptographic Seal',
        metricValue: 'SHA-256',
      },
      ...UNIVERSITY_SHARED_WIDGETS.slice(0, 2),
    ];
    template = {
      ...template,
      templateId: 'executive-governance',
      templateTitle: 'Executive & Governance Control Tower',
      widgets: governanceWidgets,
    };
  }

  return {
    workspaceRole,
    availableWorkspaces,
    schoolCode: template.schoolCode,
    departmentCode: template.departmentCode,
    programmeCode: template.programmeCode,
    specializationCode: template.specializationCode,
    templateId: template.templateId,
    templateTitle: template.templateTitle,
    layoutVariant: template.layoutVariant,
    widgets: filterPermittedWidgets(template.widgets, permissions),
  };
}

export function filterPermittedWidgets(
  widgets: PortalWidgetDefinition[],
  permissions: EffectivePermissionItem[]
): PortalWidgetDefinition[] {
  const permSet = new Set(permissions.map((p) => p.permission_code));
  const isAdmin = permSet.has('access:role:manage');

  return widgets.filter((w) => {
    if (!w.requiredPermission) return true;
    return isAdmin || permSet.has(w.requiredPermission);
  });
}
