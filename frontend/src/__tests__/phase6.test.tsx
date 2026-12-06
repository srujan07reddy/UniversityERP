import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { BRAND_TOKENS } from '@/design-system/tokens/institutional';
import { ThemeProvider, useTheme } from '@/design-system/themes/ThemeContext';
import { ToastProvider } from '@/design-system/components';
import { createAppQueryClient } from '@/app/providers';
import { AuthProvider } from '@/app/providers/AuthContext';
import { LoginPage } from '@/features/authentication/LoginPage';
import { filterPermittedWidgets, resolvePortalContext } from '@/student-portal/engine/contextResolver';
import { apiRequest, tokenStorage } from '@/services/api';
import type { IdentityFootprintResponse } from '@/types';

describe('Phase 6 Institutional Design System & Theme', () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.classList.remove('dark');
  });

  it('defines Jeppiaar University Deep Emerald and Royal Gold brand tokens', () => {
    expect(BRAND_TOKENS.deepEmerald).toBe('#064E3B');
    expect(BRAND_TOKENS.royalGold).toBe('#C5A04B');
  });

  it('toggles light/dark mode and applies department accent CSS custom property', () => {
    const ThemeProbe: React.FC = () => {
      const { mode, toggleMode, setDepartmentCode, departmentTheme } = useTheme();
      return (
        <div>
          <span data-testid="mode">{mode}</span>
          <span data-testid="dept-accent">{departmentTheme.accentHex}</span>
          <button onClick={toggleMode}>Toggle</button>
          <button onClick={() => setDepartmentCode('CSE')}>Set CSE</button>
        </div>
      );
    };

    render(
      <ThemeProvider>
        <ThemeProbe />
      </ThemeProvider>
    );

    expect(screen.getByTestId('mode')).toHaveTextContent('light');
    fireEvent.click(screen.getByText('Toggle'));
    expect(screen.getByTestId('mode')).toHaveTextContent('dark');
    expect(document.documentElement.classList.contains('dark')).toBe(true);

    fireEvent.click(screen.getByText('Set CSE'));
    expect(screen.getByTestId('dept-accent')).toHaveTextContent('#2563EB');
    expect(document.documentElement.style.getPropertyValue('--dept-accent')).toBe('#2563EB');
  });
});

describe('Phase 6 Student Portal Context & Permission Widget Engine', () => {
  it('resolves specialized CSE Cyber Security, MBA Finance, and B.Sc Physics portal templates', () => {
    const baseFootprint: IdentityFootprintResponse = {
      user_id: 'u1',
      username: 'stu1',
      email: 'stu1@jeppiaar.ac.in',
      user_type: 'STUDENT',
      account_status: 'ACTIVE',
      organization_memberships: [],
    };

    const cseCtx = resolvePortalContext(
      {
        ...baseFootprint,
        linked_student: { department_code: 'CSE', program_code: 'BTECH', specialization_code: 'CYBER_SECURITY' },
      },
      [{ permission_code: 'academic:attendance:read', scope_type: 'PERSONAL' }]
    );
    expect(cseCtx.templateId).toBe('cse-cyber-security');
    expect(cseCtx.widgets.some((w) => w.id === 'cse-coding-labs')).toBe(true);
    expect(cseCtx.widgets.some((w) => w.id === 'academic-attendance')).toBe(true);
    expect(cseCtx.widgets.some((w) => w.id === 'finance-ledger')).toBe(false);

    const mbaCtx = resolvePortalContext(
      {
        ...baseFootprint,
        linked_student: { department_code: 'MBA', program_code: 'MBA', specialization_code: 'FINANCE' },
      },
      []
    );
    expect(mbaCtx.templateId).toBe('mba-finance');
    expect(mbaCtx.layoutVariant).toBe('management');

    const bscCtx = resolvePortalContext(
      {
        ...baseFootprint,
        linked_student: { department_code: 'BSC', program_code: 'BSC', specialization_code: 'PHYSICS' },
      },
      []
    );
    expect(bscCtx.templateId).toBe('bsc-physics');
    expect(bscCtx.layoutVariant).toBe('scientific');
  });

  it('uses the assigned Dean role ahead of a linked student identity', () => {
    const deanCtx = resolvePortalContext(
      {
        user_id: 'u2',
        username: 'dean',
        email: 'dean@jeppiaar.ac.in',
        user_type: 'STUDENT',
        account_status: 'ACTIVE',
        linked_student: { department_code: 'CSE', program_code: 'BTECH' },
        organization_memberships: [],
      },
      [
        {
          permission_code: 'staff:profile:read',
          scope_type: 'SCHOOL',
          scopes: [{ role_code: 'DEAN', scope_type: 'SCHOOL' }],
        },
      ]
    );

    expect(deanCtx.availableWorkspaces).toContain('DEAN');
    expect(deanCtx.workspaceRole).toBe('DEAN');
  });

  it('filters out unauthorized widgets when permission is absent', () => {
    const visible = filterPermittedWidgets(
      [
        { id: 'open', title: 'Open', description: 'Public', category: 'ACADEMIC' },
        {
          id: 'restricted',
          title: 'Audit Ledger',
          description: 'Restricted',
          category: 'GOVERNANCE',
          requiredPermission: 'audit:log:read',
        },
      ],
      [{ permission_code: 'student:profile:read', scope_type: 'PERSONAL' }]
    );
    expect(visible.map((v) => v.id)).toEqual(['open']);
  });
});

describe('Phase 6 API Client & Login Flow', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it('performs silent refresh on 401 and retries the original request cleanly', async () => {
    tokenStorage.setTokens('expired-access', 'valid-refresh');

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ success: false, error_code: 'TOKEN_EXPIRED', message: 'Expired' }), {
          status: 401,
          headers: { 'Content-Type': 'application/json' },
        })
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            success: true,
            data: { access_token: 'fresh-access', refresh_token: 'fresh-refresh', token_type: 'bearer', expires_in: 900 },
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ success: true, data: { ok: true } }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      );

    vi.stubGlobal('fetch', fetchMock);

    const res = await apiRequest<{ ok: boolean }>('/notifications/me');
    expect(res.data.ok).toBe(true);
    expect(tokenStorage.getAccessToken()).toBe('fresh-access');
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it('validates login inputs with Zod before submitting', async () => {
    render(
      <QueryClientProvider client={createAppQueryClient()}>
        <ThemeProvider>
          <ToastProvider>
            <AuthProvider>
              <MemoryRouter>
                <LoginPage />
              </MemoryRouter>
            </AuthProvider>
          </ToastProvider>
        </ThemeProvider>
      </QueryClientProvider>
    );

    fireEvent.click(screen.getByRole('button', { name: /sign in to university erp/i }));

    await waitFor(() => {
      expect(screen.getByText(/enter your institutional username/i)).toBeInTheDocument();
      expect(screen.getByText(/password is required/i)).toBeInTheDocument();
    });
  });
});
