import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { QueryClientProvider } from '@tanstack/react-query';
import { createAppQueryClient } from '@/app/providers';
import { ThemeProvider } from '@/design-system/themes/ThemeContext';
import { ToastProvider } from '@/design-system/components';
import { AuthProvider } from '@/app/providers/AuthContext';
import { AttendancePage } from '@/workspaces/AttendancePage';
import { FinancePage } from '@/workspaces/FinancePage';
import { tokenStorage } from '@/services/api';
import { coreErpService } from '@/services/erp';

describe('Phase 7 Core ERP Service Client & Workspace Views', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it('fetches Core ERP attendance summary and fee invoices via authenticated API client', async () => {
    tokenStorage.setTokens('access-tok', 'refresh-tok');

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            success: true,
            data: {
              student_id: 'stu-1',
              total_sessions: 20,
              attended_sessions: 18,
              attendance_percentage: 90.0,
              is_eligible_75: true,
            },
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            success: true,
            data: [
              {
                id: 'inv-1',
                invoice_number: 'INV-TUIT-001',
                student_id: 'stu-1',
                fee_structure_id: 'fs-1',
                total_amount: '50000.00',
                paid_amount: '50000.00',
                balance_amount: '0.00',
                status: 'PAID',
                due_date: '2026-09-01',
                payments: [],
              },
            ],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      );

    vi.stubGlobal('fetch', fetchMock);

    const summary = await coreErpService.getMyAttendanceSummary();
    expect(summary.attendance_percentage).toBe(90.0);
    expect(summary.is_eligible_75).toBe(true);

    const invoices = await coreErpService.listMyInvoices();
    expect(invoices).toHaveLength(1);
    expect(invoices[0].invoice_number).toBe('INV-TUIT-001');
    expect(invoices[0].status).toBe('PAID');
  });

  it('renders Attendance Compliance and Finance Ledger headers cleanly', async () => {
    render(
      <QueryClientProvider client={createAppQueryClient()}>
        <ThemeProvider>
          <ToastProvider>
            <AuthProvider>
              <AttendancePage />
              <FinancePage />
            </AuthProvider>
          </ToastProvider>
        </ThemeProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText(/attendance & eligibility compliance/i)).toBeInTheDocument();
      expect(screen.getByText(/finance & fee ledger/i)).toBeInTheDocument();
    });
  });
});
