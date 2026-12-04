import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { ReceiptIndianRupee } from 'lucide-react';
import { useAuth } from '@/app/providers/AuthContext';
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle, Skeleton } from '@/design-system/components';
import { coreErpService } from '@/services/erp';

export const FinancePage: React.FC = () => {
  const { user, hasPermission } = useAuth();
  const isStudent = user?.user_type?.toUpperCase() === 'STUDENT';
  const canReadInvoices = hasPermission('finance:fee:read');

  const { data: invoices = [], isLoading } = useQuery({
    queryKey: ['finance', 'invoices', isStudent ? 'me' : 'scoped'],
    queryFn: () => (isStudent ? coreErpService.listMyInvoices() : coreErpService.listInvoices()),
    enabled: isStudent || canReadInvoices,
    retry: false,
  });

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
      ) : invoices.length === 0 ? (
        <Card>
          <CardContent className="py-10 text-center text-xs text-[var(--text-secondary)]">
            No fee invoices issued for the current scope.
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {invoices.map((inv) => (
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
              <CardContent className="grid grid-cols-3 gap-3 pt-3 text-xs">
                <div className="rounded-xl bg-[var(--bg-muted)]/60 p-3">
                  <p className="text-[var(--text-secondary)]">Total Fee</p>
                  <p className="tabular-nums mt-1 font-semibold text-[var(--text-primary)]">INR {inv.total_amount}</p>
                </div>
                <div className="rounded-xl bg-[var(--bg-muted)]/60 p-3">
                  <p className="text-[var(--text-secondary)]">Paid</p>
                  <p className="tabular-nums mt-1 font-semibold text-brand-emerald dark:text-emerald-300">
                    INR {inv.paid_amount}
                  </p>
                </div>
                <div className="rounded-xl bg-[var(--bg-muted)]/60 p-3">
                  <p className="text-[var(--text-secondary)]">Balance</p>
                  <p className="tabular-nums mt-1 font-semibold text-[var(--text-primary)]">INR {inv.balance_amount}</p>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};
