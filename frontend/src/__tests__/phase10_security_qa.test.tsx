import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { createAppQueryClient } from '@/app/providers';
import { AuthProvider } from '@/app/providers/AuthContext';
import { RequireAuth, RequirePermission } from '@/app/guards/RouteGuard';
import { ThemeProvider } from '@/design-system/themes/ThemeContext';
import { ToastProvider } from '@/design-system/components';
import { NotificationsPage } from '@/workspaces/NotificationsPage';
import { tokenStorage } from '@/services/api';

describe('Phase 10 Frontend Security & Route Guard QA', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it('redirects unauthenticated visitors away from protected routes to /login', async () => {
    render(
      <QueryClientProvider client={createAppQueryClient()}>
        <ThemeProvider>
          <ToastProvider>
            <AuthProvider>
              <MemoryRouter initialEntries={['/protected']}>
                <Routes>
                  <Route path="/login" element={<div>Login Screen</div>} />
                  <Route
                    path="/protected"
                    element={
                      <RequireAuth>
                        <div>Protected Workspace</div>
                      </RequireAuth>
                    }
                  />
                </Routes>
              </MemoryRouter>
            </AuthProvider>
          </ToastProvider>
        </ThemeProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('Login Screen')).toBeInTheDocument();
      expect(screen.queryByText('Protected Workspace')).not.toBeInTheDocument();
    });
  });

  it('renders 403 Access Restricted surface when user lacks required permission', async () => {
    render(
      <QueryClientProvider client={createAppQueryClient()}>
        <ThemeProvider>
          <ToastProvider>
            <AuthProvider>
              <RequirePermission permission="audit:log:read">
                <div>Secret Audit Ledger</div>
              </RequirePermission>
            </AuthProvider>
          </ToastProvider>
        </ThemeProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText(/access restricted \(403\)/i)).toBeInTheDocument();
      expect(screen.queryByText('Secret Audit Ledger')).not.toBeInTheDocument();
    });
  });

  it('safely escapes script payloads inside rendered notification text (XSS defense)', async () => {
    tokenStorage.setTokens('valid-tok', 'refresh-tok');
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/auth/me')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              success: true,
              data: {
                id: 'u1',
                username: 'xss_test',
                email: 'xss@jeppiaar.ac.in',
                user_type: 'STUDENT',
                account_status: 'ACTIVE',
                email_verified: true,
                phone_verified: false,
                mfa_enabled: false,
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
              },
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } }
          )
        );
      }
      if (url.includes('/auth/footprint')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              success: true,
              data: { user_id: 'u1', username: 'xss_test', email: 'xss@jeppiaar.ac.in', user_type: 'STUDENT', account_status: 'ACTIVE', organization_memberships: [] },
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } }
          )
        );
      }
      if (url.includes('/notifications/me')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              success: true,
              data: [
                {
                  id: 'n1',
                  recipient_id: 'u1',
                  channel: 'IN_APP',
                  category: 'ALERT',
                  title: '<img src=x onerror=alert(1)>Notice',
                  message: '<script>window.__xss=true;</script>Safe body',
                  status: 'DELIVERED',
                  is_read: false,
                  retry_count: 0,
                  created_at: new Date().toISOString(),
                  delivery_logs: [],
                },
              ],
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } }
          )
        );
      }
      return Promise.resolve(
        new Response(
          JSON.stringify({ success: true, data: { user_id: 'u1', effective_permissions: [] } }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      );
    });
    vi.stubGlobal('fetch', fetchMock);

    render(
      <QueryClientProvider client={createAppQueryClient()}>
        <ThemeProvider>
          <ToastProvider>
            <AuthProvider>
              <NotificationsPage />
            </AuthProvider>
          </ToastProvider>
        </ThemeProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText(/Safe body/)).toBeInTheDocument();
      expect(document.querySelector('script')).toBeNull();
    });
  });
});
