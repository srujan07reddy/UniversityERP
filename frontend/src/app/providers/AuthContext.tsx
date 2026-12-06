import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { registerSessionExpiredHandler, tokenStorage } from '@/services/api';
import { authService, type LoginCredentials } from '@/services/authentication';
import { resolvePortalContext } from '@/student-portal/engine/contextResolver';
import { useTheme } from '@/design-system/themes/ThemeContext';
import type {
  EffectivePermissionItem,
  IdentityFootprintResponse,
  PortalContext,
  UserResponse,
  WorkspaceRoleKey,
} from '@/types';

interface AuthContextValue {
  user: UserResponse | null;
  footprint: IdentityFootprintResponse | null;
  permissions: EffectivePermissionItem[];
  portalContext: PortalContext;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (credentials: LoginCredentials) => Promise<void>;
  logout: () => Promise<void>;
  refreshSessionData: () => Promise<void>;
  updateProfileDisplayName: (displayName: string | null) => void;
  switchWorkspace: (workspace: WorkspaceRoleKey) => void;
  hasPermission: (permissionCode: string) => boolean;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const queryClient = useQueryClient();
  const { setDepartmentCode } = useTheme();

  const [user, setUser] = useState<UserResponse | null>(null);
  const [footprint, setFootprint] = useState<IdentityFootprintResponse | null>(null);
  const [permissions, setPermissions] = useState<EffectivePermissionItem[]>([]);
  const [selectedWorkspace, setSelectedWorkspace] = useState<WorkspaceRoleKey | undefined>(undefined);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  const clearSessionState = useCallback(() => {
    tokenStorage.clearTokens();
    setUser(null);
    setFootprint(null);
    setPermissions([]);
    setSelectedWorkspace(undefined);
    setDepartmentCode('DEFAULT');
    queryClient.clear();
  }, [queryClient, setDepartmentCode]);

  const hydrateUserSession = useCallback(async () => {
    const token = tokenStorage.getAccessToken();
    if (!token) {
      setIsLoading(false);
      return;
    }
    try {
      const [meData, fpData, authzData] = await Promise.all([
        authService.getMe(),
        authService.getFootprint(),
        authService.getAuthorizationSummary().catch(() => ({ user_id: '', effective_permissions: [] })),
      ]);
      setUser(meData);
      setFootprint(fpData);
      setPermissions(authzData.effective_permissions || []);
    } catch {
      clearSessionState();
    } finally {
      setIsLoading(false);
    }
  }, [clearSessionState]);

  useEffect(() => {
    registerSessionExpiredHandler(clearSessionState);
    void hydrateUserSession();
  }, [clearSessionState, hydrateUserSession]);

  const portalContext = useMemo(
    () => resolvePortalContext(footprint, permissions, selectedWorkspace),
    [footprint, permissions, selectedWorkspace]
  );

  useEffect(() => {
    setDepartmentCode(portalContext.departmentCode);
  }, [portalContext.departmentCode, setDepartmentCode]);

  const login = useCallback(
    async (credentials: LoginCredentials) => {
      setIsLoading(true);
      try {
        const tokenRes = await authService.login(credentials);
        setUser(tokenRes.user);
        const [fpData, authzData] = await Promise.all([
          authService.getFootprint().catch(() => null),
          authService.getAuthorizationSummary().catch(() => ({ user_id: tokenRes.user.id, effective_permissions: [] })),
        ]);
        if (fpData) setFootprint(fpData);
        setPermissions(authzData.effective_permissions || []);
      } finally {
        setIsLoading(false);
      }
    },
    []
  );

  const logout = useCallback(async () => {
    setIsLoading(true);
    try {
      await authService.logout();
    } finally {
      clearSessionState();
      setIsLoading(false);
    }
  }, [clearSessionState]);

  const updateProfileDisplayName = useCallback((displayName: string | null) => {
    setUser((currentUser) => currentUser
      ? {
          ...currentUser,
          profile: {
            ...(currentUser.profile ?? {}),
            display_name: displayName,
          },
        }
      : currentUser);
  }, []);

  const hasPermission = useCallback(
    (permissionCode: string) => {
      const permSet = new Set(permissions.map((p) => p.permission_code));
      return permSet.has('access:role:manage') || permSet.has(permissionCode);
    },
    [permissions]
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      footprint,
      permissions,
      portalContext,
      isAuthenticated: Boolean(user),
      isLoading,
      login,
      logout,
      refreshSessionData: hydrateUserSession,
      updateProfileDisplayName,
      switchWorkspace: setSelectedWorkspace,
      hasPermission,
    }),
    [user, footprint, permissions, portalContext, isLoading, login, logout, hydrateUserSession, updateProfileDisplayName, hasPermission]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within an AuthProvider');
  return ctx;
}
