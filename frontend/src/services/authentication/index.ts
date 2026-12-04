import { apiRequest, tokenStorage } from '@/services/api';
import type {
  IdentityFootprintResponse,
  TokenResponse,
  UserEffectiveScopesResponse,
  UserResponse,
} from '@/types';

export type UserProfileData = NonNullable<UserResponse['profile']>;

export interface LoginCredentials {
  username_or_email: string;
  password: string;
  device_info?: string;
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

  async updateProfile(userId: string, data: Partial<UserProfileData>): Promise<UserProfileData> {
    const res = await apiRequest<UserProfileData>(`/identity/users/${userId}/profile`, {
      method: 'PATCH',
      body: JSON.stringify(data),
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
      '/access-control/roles'
    );
    return res.data;
  },

  async assignRole(payload: {
    user_id: string;
    role_id: string;
    scope_type: string;
    assignment_reason: string;
  }): Promise<unknown> {
    const res = await apiRequest<unknown>('/access-control/assignments', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    return res.data;
  },
};
