import { ApiClientError, apiRequest, tokenStorage } from '@/services/api';
import type {
  IdentityFootprintResponse,
  CrossSchoolFacultyCandidate,
  StaffDetailResponse,
  StaffDirectoryEntry,
  TokenResponse,
  UserEffectiveScopesResponse,
  ProfileFieldConfigurationInput,
  ProfileFormResponse,
  ProfileRole,
  UserResponse,
} from '@/types';

export interface LoginCredentials {
  username_or_email: string;
  password: string;
  device_info?: string;
}

export interface StudentDirectoryEntry {
  id: string;
  admission_number: string;
  register_number?: string | null;
  first_name: string;
  last_name: string;
  department_id?: string | null;
  student_status?: string;
}

export const authService = {
  async login(credentials: LoginCredentials): Promise<TokenResponse> {
    const res = await apiRequest<TokenResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(credentials),
      skipAuth: true,
    });
    tokenStorage.setTokens(res.data.access_token, res.data.refresh_token);
    return res.data;
  },

  async logout(): Promise<void> {
    const refreshToken = tokenStorage.getRefreshToken();
    try {
      if (tokenStorage.getAccessToken()) {
        await apiRequest<null>('/auth/logout', {
          method: 'POST',
          body: JSON.stringify({ refresh_token: refreshToken }),
          retryOnUnauthorized: false,
        });
      }
    } finally {
      tokenStorage.clearTokens();
    }
  },

  async getMe(): Promise<UserResponse> {
    const res = await apiRequest<UserResponse>('/auth/me');
    return res.data;
  },

  async getFootprint(): Promise<IdentityFootprintResponse> {
    const res = await apiRequest<IdentityFootprintResponse>('/auth/footprint');
    return res.data;
  },

  async getAuthorizationSummary(): Promise<UserEffectiveScopesResponse> {
    const res = await apiRequest<UserEffectiveScopesResponse>('/access-control/me/authorization-summary');
    return res.data;
  },

  async listProfileFormRoles(): Promise<ProfileRole[]> {
    const res = await apiRequest<ProfileRole[]>('/profile-forms/admin/roles');
    return res.data;
  },

  async getProfileFormConfiguration(roleCode: string): Promise<ProfileFormResponse> {
    const res = await apiRequest<ProfileFormResponse>(
      `/profile-forms/admin/roles/${encodeURIComponent(roleCode)}`
    );
    return res.data;
  },

  async saveProfileFormConfiguration(
    roleCode: string,
    fields: ProfileFieldConfigurationInput[]
  ): Promise<ProfileFormResponse> {
    const res = await apiRequest<ProfileFormResponse>(
      `/profile-forms/admin/roles/${encodeURIComponent(roleCode)}`,
      { method: 'PUT', body: JSON.stringify({ fields }) }
    );
    return res.data;
  },

  async getMyProfileForm(roleCode: string): Promise<ProfileFormResponse> {
    const res = await apiRequest<ProfileFormResponse>(
      `/profile-forms/me?role_code=${encodeURIComponent(roleCode)}`
    );
    return res.data;
  },

  async updateMyProfileForm(roleCode: string, values: Record<string, unknown>): Promise<ProfileFormResponse> {
    const res = await apiRequest<ProfileFormResponse>('/profile-forms/me', {
      method: 'PATCH',
      body: JSON.stringify({ role_code: roleCode, values }),
    });
    return res.data;
  },

  async changePassword(userId: string, currentPassword: string, newPassword: string): Promise<void> {
    await apiRequest<null>(`/identity/users/${userId}/password`, {
      method: 'POST',
      body: JSON.stringify({
        current_password: currentPassword,
        new_password: newPassword,
      }),
    });
  },

  async listRoles(): Promise<Array<{ id: string; code: string; name: string; status: string }>> {
    const res = await apiRequest<Array<{ id: string; code: string; name: string; status: string }>>(
      '/access-control/roles?status=ACTIVE'
    );
    return res.data;
  },

  async listStaff(): Promise<StaffDirectoryEntry[]> {
    const items: StaffDirectoryEntry[] = [];
    let page = 1;
    while (true) {
      const res = await apiRequest<StaffDirectoryEntry[]>(`/staff?page=${page}&page_size=100`);
      if (!Array.isArray(res.data)) {
        throw new Error('Staff directory response was not a list.');
      }
      items.push(...res.data);
      if (res.data.length < 100) return items;
      page += 1;
    }
  },

  async getStaffDetail(staffId: string): Promise<StaffDetailResponse> {
    const res = await apiRequest<StaffDetailResponse>(`/staff/${encodeURIComponent(staffId)}/detail`);
    return res.data;
  },

  async listCrossSchoolFaculty(): Promise<CrossSchoolFacultyCandidate[]> {
    const res = await apiRequest<CrossSchoolFacultyCandidate[]>('/staff/cross-school-faculty');
    return res.data;
  },

  async listAssignments(): Promise<
    Array<{
      id: string;
      user_id: string;
      role_id: string;
      status: string;
      role_code?: string | null;
      role?: { code: string; name: string } | null;
      scope_type?: string;
      scope_unit_id?: string | null;
    }>
  > {
    const res = await apiRequest<
      Array<{
        id: string;
        user_id: string;
        role_id: string;
        status: string;
        role_code?: string | null;
        role?: { code: string; name: string } | null;
        scope_type?: string;
        scope_unit_id?: string | null;
      }>
    >('/access-control/assignments?status=ACTIVE');
    return res.data;
  },

  async listUniversities(): Promise<Array<{ id: string; code: string; name: string }>> {
    const universities: Array<{ id: string; code: string; name: string }> = [];
    let offset = 0;
    const limit = 100;
    while (true) {
      const params = new URLSearchParams({ offset: String(offset), limit: String(limit) });
      const res = await apiRequest<typeof universities>(`/organization/universities?${params.toString()}`);
      if (!Array.isArray(res.data)) {
        throw new Error('University response was not a list.');
      }
      universities.push(...res.data);
      if (res.data.length < limit) return universities;
      offset += limit;
    }
  },

  async createSchool(payload: {
    university_id: string;
    code: string;
    name: string;
    unit_type: 'SCHOOL';
  }): Promise<unknown> {
    const res = await apiRequest<unknown>('/organization/units', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  async deleteSchool(schoolId: string): Promise<void> {
    await apiRequest<unknown>(`/organization/units/${encodeURIComponent(schoolId)}`, {
      method: 'DELETE',
    });
  },

  async assignRole(payload: {
    user_id: string;
    role_id: string;
    scope_type: string;
    scope_unit_id?: string;
    assignment_reason: string;
    replace_assignment_ids?: string[];
    allow_sod_override?: boolean;
    sod_override_reason?: string;
  }): Promise<unknown> {
    try {
      const res = await apiRequest<unknown>('/access-control/assignments', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      return res.data;
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 409 && err.errorCode === 'DUPLICATE_ROLE_ASSIGNMENT') {
        return { already_assigned: true };
      }
      throw err;
    }
  },

  async listOrgUnits(universityId?: string): Promise<
    Array<{
      id: string;
      code: string;
      name: string;
      unit_type: string;
      status?: string;
      parent_unit_id?: string | null;
    }>
  > {
    if (!universityId) return [];
    const units: Array<{
      id: string;
      code: string;
      name: string;
      unit_type: string;
      status?: string;
      parent_unit_id?: string | null;
    }> = [];
    let offset = 0;
    const limit = 100;
    while (true) {
      const params = new URLSearchParams({
        university_id: universityId,
        offset: String(offset),
        limit: String(limit),
      });
      const res = await apiRequest<typeof units>(`/organization/units?${params.toString()}`);
      if (!Array.isArray(res.data)) {
        throw new Error('Organizational unit response was not a list.');
      }
      units.push(...res.data);
      if (res.data.length < limit) break;
      offset += limit;
    }
    return units.filter((unit) => !unit.status || unit.status.toLowerCase() === 'active');
  },

  async listStudents(options: { page?: number; pageSize?: number; search?: string } = {}): Promise<StudentDirectoryEntry[]> {
    const params = new URLSearchParams({
      page: String(options.page ?? 1),
      page_size: String(options.pageSize ?? 100),
    });
    if (options.search?.trim()) params.set('search', options.search.trim());
    const res = await apiRequest<StudentDirectoryEntry[]>(`/students?${params.toString()}`);
    return Array.isArray(res.data) ? res.data : [];
  },

  async requestCrossSchoolAffiliation(
    staffId: string,
    payload: {
      department_id: string;
      affiliation_type: 'SECONDARY' | 'VISITING';
      remarks: string;
    }
  ): Promise<unknown> {
    const res = await apiRequest<unknown>(`/staff/${staffId}/affiliations`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  async createStaff(payload: {
    staff_id: string;
    first_name: string;
    last_name: string;
    date_of_birth: string;
    gender: string;
    institutional_email?: string;
    phone_number?: string;
    staff_type: string;
    designation: string;
    department_id: string;
    date_of_joining: string;
    login_password?: string;
  }): Promise<unknown> {
    const { login_password, ...staffPayload } = payload;
    const staffRes = await apiRequest<{ id: string }>('/staff', {
      method: 'POST',
      body: JSON.stringify(staffPayload),
    });
    const createdStaff = staffRes.data;

    if (payload.institutional_email && createdStaff?.id) {
      const username = payload.staff_id.toLowerCase().replace(/[^a-z0-9_]/g, '_');
      const userType = payload.designation.toLowerCase().includes('dean') ? 'FACULTY' : 'STAFF';
      try {
        const userRes = await apiRequest<{ id: string }>('/identity/users?auto_activate=true', {
          method: 'POST',
          body: JSON.stringify({
            username,
            email: payload.institutional_email,
            password: login_password || 'TestPass123!',
            user_type: userType,
            first_name: payload.first_name,
            last_name: payload.last_name,
          }),
        });
        if (userRes.data?.id) {
          await apiRequest<unknown>('/identity/relationships/link-staff', {
            method: 'POST',
            body: JSON.stringify({
              user_id: userRes.data.id,
              staff_id: createdStaff.id,
            }),
          });
        }
      } catch (err) {
        if (!(err instanceof ApiClientError && err.status === 409)) {
          throw err;
        }
      }
    }
    return createdStaff;
  },

  async updateStaff(
    staffId: string,
    payload: {
      first_name?: string;
      last_name?: string;
      institutional_email?: string;
      phone_number?: string;
      designation?: string;
      department_id?: string;
      school_id?: string | null;
    }
  ): Promise<unknown> {
    const { designation, department_id, ...profileFields } = payload;
    let lastRes: unknown = null;
    if (Object.values(profileFields).some((v) => v !== undefined)) {
      const res = await apiRequest<unknown>(`/staff/${staffId}`, {
        method: 'PATCH',
        body: JSON.stringify(profileFields),
      });
      lastRes = res.data;
    }
    if (designation) {
      const res = await apiRequest<unknown>(`/staff/${staffId}/designation`, {
        method: 'POST',
        body: JSON.stringify({ new_designation: designation, reason: 'Updated via Directory' }),
      });
      lastRes = res.data;
    }
    if (department_id) {
      const res = await apiRequest<unknown>(`/staff/${staffId}/transfer`, {
        method: 'POST',
        body: JSON.stringify({
          new_department_id: department_id,
          reason: 'Updated via Directory',
        }),
      });
      lastRes = res.data;
    }
    return lastRes;
  },

  async deleteStaff(staffId: string): Promise<void> {
    await apiRequest<unknown>(`/staff/${staffId}/status`, {
      method: 'POST',
      body: JSON.stringify({
        new_status: 'TERMINATED',
        reason: 'Removed via Staff & Student Directory',
      }),
    });
  },

  async activateStaff(staffId: string): Promise<void> {
    await apiRequest<unknown>(`/staff/${staffId}/status`, {
      method: 'POST',
      body: JSON.stringify({
        new_status: 'ACTIVE',
        reason: 'Re-imported via Bulk CSV',
      }),
    });
  },
};
