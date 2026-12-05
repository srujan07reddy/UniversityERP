import React, { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ReceiptIndianRupee } from 'lucide-react';
import { useAuth } from '@/app/providers/AuthContext';
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle, Skeleton } from '@/design-system/components';
import { coreErpService } from '@/services/erp';

export const FinancePage: React.FC = () => {
  const { user, hasPermission } = useAuth();
  const isStudent = user?.user_type?.toUpperCase() === 'STUDENT';
  const canReadInvoices = hasPermission('finance:fee:read');
  const [invoiceFilter, setInvoiceFilter] = useState<'ALL' | 'DUE' | 'OVERDUE' | 'PAID'>('ALL');

  const { data: invoices = [], isLoading, error } = useQuery({
    queryKey: ['finance', 'invoices', isStudent ? 'me' : 'scoped'],
    queryFn: () => (isStudent ? coreErpService.listMyInvoices() : coreErpService.listInvoices()),
    enabled: isStudent || canReadInvoices,
    retry: false,
  });

  const today = new Date();
  const todayIso = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`;
  const outstandingInvoices = invoices.filter(
    (invoice) => Number(invoice.balance_amount) > 0 && !['PAID', 'WAIVED', 'CANCELLED'].includes(invoice.status)
  );
  const overdueInvoices = outstandingInvoices.filter((invoice) => invoice.due_date < todayIso);
  const filteredInvoices = useMemo(
    () =>
      invoices.filter((invoice) => {
        const isOutstanding =
          Number(invoice.balance_amount) > 0 && !['PAID', 'WAIVED', 'CANCELLED'].includes(invoice.status);
        const isOverdue = isOutstanding && invoice.due_date < todayIso;
        if (invoiceFilter === 'DUE') return isOutstanding;
        if (invoiceFilter === 'OVERDUE') return isOverdue;
        if (invoiceFilter === 'PAID') return invoice.status === 'PAID';
        return true;
      }),
    [invoices, invoiceFilter, todayIso]
  );
  const totalOutstanding = outstandingInvoices.reduce((sum, invoice) => sum + Number(invoice.balance_amount), 0);
  const totalOverdue = overdueInvoices.reduce((sum, invoice) => sum + Number(invoice.balance_amount), 0);
  const formatCurrency = (amount: number) =>
    new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 }).format(amount);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Finance & Fee Ledger</h2>
          <p className="text-xs text-[var(--text-secondary)]">
            Institutional tuition invoices, payment receipts, and verified clearance status.
          </p>
        </div>
        <Badge variant="gold">{invoices.length} Invoices</Badge>
      </div>

      {!isStudent && !canReadInvoices ? (
        <Card>
          <CardContent className="py-10 text-center text-xs text-[var(--text-secondary)]">
            Financial ledger records require finance authorization (`finance:fee:read`) or a student profile.
          </CardContent>
        </Card>
      ) : isLoading ? (
        <Card>
          <CardContent className="py-6">
            <Skeleton lines={4} />
          </CardContent>
        </Card>
      ) : error ? (
        <Card>
          <CardContent className="py-8 text-center text-xs text-red-600">
            Unable to load fee invoices: {error.message}
          </CardContent>
        </Card>
      ) : invoices.length === 0 ? (
        <Card>
          <CardContent className="py-10 text-center text-xs text-[var(--text-secondary)]">
            No fee invoices issued for the current scope.
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <Card>
              <CardContent className="p-4">
                <p className="text-xs text-[var(--text-secondary)]">Outstanding Invoices</p>
                <p className="tabular-nums mt-1 text-xl font-bold text-[var(--text-primary)]">
                  {outstandingInvoices.length}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <p className="text-xs text-[var(--text-secondary)]">Total Fee Dues</p>
                <p className="tabular-nums mt-1 text-xl font-bold text-[var(--text-primary)]">
                  {formatCurrency(totalOutstanding)}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <p className="text-xs text-[var(--text-secondary)]">Overdue Dues</p>
                <p className="tabular-nums mt-1 text-xl font-bold text-red-600">
                  {formatCurrency(totalOverdue)}
                </p>
                <p className="mt-1 text-[11px] text-[var(--text-secondary)]">{overdueInvoices.length} overdue invoices</p>
              </CardContent>
            </Card>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs text-[var(--text-secondary)]">Filter invoices by payment status</p>
            <select
              value={invoiceFilter}
              onChange={(event) => setInvoiceFilter(event.target.value as typeof invoiceFilter)}
              aria-label="Filter fee invoices"
              className="h-9 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-xs text-[var(--text-primary)]"
            >
              <option value="ALL">All invoices</option>
              <option value="DUE">Outstanding</option>
              <option value="OVERDUE">Overdue</option>
              <option value="PAID">Paid</option>
            </select>
          </div>

          {filteredInvoices.length === 0 ? (
            <Card>
              <CardContent className="py-8 text-center text-xs text-[var(--text-secondary)]">
                No invoices match this filter.
              </CardContent>
            </Card>
          ) : filteredInvoices.map((inv) => (
            <Card key={inv.id}>
              <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <ReceiptIndianRupee className="h-4 w-4 text-brand-emerald dark:text-brand-gold" />
                  <div>
                    <CardTitle className="text-sm">{inv.invoice_number}</CardTitle>
                    <CardDescription>Due Date: {inv.due_date}</CardDescription>
                  </div>
                </div>
                <Badge variant={inv.status === 'PAID' ? 'emerald' : 'gold'}>{inv.status}</Badge>
              </CardHeader>
              <CardContent className="grid grid-cols-2 gap-3 pt-3 text-xs sm:grid-cols-4">
                <div className="rounded-xl bg-[var(--bg-muted)]/60 p-3">
                  <p className="text-[var(--text-secondary)]">Student ID</p>
                  <p className="mt-1 break-all font-medium text-[var(--text-primary)]">{inv.student_id}</p>
                </div>
                <div className="rounded-xl bg-[var(--bg-muted)]/60 p-3">
                  <p className="text-[var(--text-secondary)]">Total Fee</p>
                  <p className="tabular-nums mt-1 font-semibold text-[var(--text-primary)]">{formatCurrency(Number(inv.total_amount))}</p>
                </div>
                <div className="rounded-xl bg-[var(--bg-muted)]/60 p-3">
                  <p className="text-[var(--text-secondary)]">Paid</p>
                  <p className="tabular-nums mt-1 font-semibold text-brand-emerald dark:text-emerald-300">
                    {formatCurrency(Number(inv.paid_amount))}
                  </p>
                </div>
                <div className="rounded-xl bg-[var(--bg-muted)]/60 p-3">
                  <p className="text-[var(--text-secondary)]">Balance</p>
                  <p className="tabular-nums mt-1 font-semibold text-[var(--text-primary)]">
                    {formatCurrency(Number(inv.balance_amount))}
                  </p>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};
