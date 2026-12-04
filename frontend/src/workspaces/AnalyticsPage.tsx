import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { BarChart3, Fingerprint, Megaphone, TrendingUp } from 'lucide-react';
import { useAuth } from '@/app/providers/AuthContext';
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle, Skeleton } from '@/design-system/components';
import { coreErpService } from '@/services/erp';

export const AnalyticsPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const canView = hasPermission('analytics:report:read');

  const { data: kpis, isLoading } = useQuery({
    queryKey: ['intelligence', 'executive-kpis'],
    queryFn: () => coreErpService.getExecutiveKPIs(),
    enabled: canView,
    retry: false,
  });

  const { data: campaigns = [] } = useQuery({
    queryKey: ['intelligence', 'campaigns'],
    queryFn: () => coreErpService.listCampaigns(),
    enabled: canView,
    retry: false,
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Executive Intelligence & Integrations</h2>
          <p className="text-xs text-[var(--text-secondary)]">
            Cross-domain university KPIs, scheduled compliance snapshots, broadcast pipelines, and biometric telemetry.
          </p>
        </div>
        <Badge variant="gold">Live PostgreSQL Telemetry</Badge>
      </div>

      {!canView ? (
        <Card>
          <CardContent className="py-10 text-center text-xs text-[var(--text-secondary)]">
            Executive analytics require `analytics:report:read`.
          </CardContent>
        </Card>
      ) : isLoading ? (
        <Card>
          <CardContent className="py-6">
            <Skeleton lines={4} />
          </CardContent>
        </Card>
      ) : kpis ? (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <CardHeader className="flex-row items-center justify-between border-b-0 pb-1">
                <CardDescription>Active Enrollment & Staff</CardDescription>
                <TrendingUp className="h-4 w-4 text-brand-emerald dark:text-brand-gold" />
              </CardHeader>
              <CardContent className="pt-1">
                <p className="tabular-nums text-2xl font-bold">{kpis.active_students}</p>
                <p className="tabular-nums text-xs text-[var(--text-secondary)]">
                  Students • {kpis.active_staff} Staff • {kpis.active_course_offerings} Offerings
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="flex-row items-center justify-between border-b-0 pb-1">
                <CardDescription>Finance Fee Collections</CardDescription>
                <BarChart3 className="h-4 w-4 text-brand-gold-dark dark:text-brand-gold" />
              </CardHeader>
              <CardContent className="pt-1">
                <p className="tabular-nums text-2xl font-bold">INR {kpis.total_fee_collected.toLocaleString('en-IN')}</p>
                <p className="tabular-nums text-xs text-[var(--text-secondary)]">
                  Outstanding: INR {kpis.total_fee_outstanding.toLocaleString('en-IN')}
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="flex-row items-center justify-between border-b-0 pb-1">
                <CardDescription>Research & Placements</CardDescription>
                <TrendingUp className="h-4 w-4 text-[var(--dept-accent)]" />
              </CardHeader>
              <CardContent className="pt-1">
                <p className="tabular-nums text-2xl font-bold">{kpis.verified_placement_offers}</p>
                <p className="tabular-nums text-xs text-[var(--text-secondary)]">
                  Verified Offers • {kpis.active_research_projects} Grants • {kpis.iqac_verified_records} IQAC
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="flex-row items-center justify-between border-b-0 pb-1">
                <CardDescription>Biometrics & Campus</CardDescription>
                <Fingerprint className="h-4 w-4 text-brand-emerald dark:text-brand-gold" />
              </CardHeader>
              <CardContent className="pt-1">
                <p className="tabular-nums text-2xl font-bold">{kpis.biometric_punches_logged}</p>
                <p className="tabular-nums text-xs text-[var(--text-secondary)]">
                  Punches • {kpis.hostel_beds_occupied} Hostel • {kpis.transport_seats_occupied} Bus
                </p>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader className="flex-row items-center justify-between">
              <div className="flex items-center gap-2">
                <Megaphone className="h-4 w-4 text-brand-gold-dark dark:text-brand-gold" />
                <div>
                  <CardTitle className="text-sm">Multi-Channel Broadcast Campaigns</CardTitle>
                  <CardDescription>Automated institutional announcements via IN_APP, EMAIL, PUSH, and SMS</CardDescription>
                </div>
              </div>
              <Badge variant="emerald">{campaigns.length} Campaigns</Badge>
            </CardHeader>
            <CardContent className="space-y-2 pt-3 text-xs">
              {campaigns.length === 0 ? (
                <p className="text-[var(--text-secondary)]">No institutional broadcast campaigns dispatched yet.</p>
              ) : (
                campaigns.slice(0, 6).map((c) => (
                  <div key={c.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[var(--bg-muted)]/50 px-3.5 py-2.5">
                    <div>
                      <p className="font-semibold text-[var(--text-primary)]">{c.title}</p>
                      <p className="text-[var(--text-secondary)]">{c.campaign_code} • {c.channel} • {c.target_audience}</p>
                    </div>
                    <Badge variant="gold">{c.dispatched_count} Sent</Badge>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
};
