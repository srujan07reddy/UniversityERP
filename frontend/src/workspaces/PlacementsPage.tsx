import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Briefcase } from 'lucide-react';
import { useAuth } from '@/app/providers/AuthContext';
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle, Skeleton } from '@/design-system/components';
import { coreErpService } from '@/services/erp';

export const PlacementsPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const canRead = hasPermission('placement:drive:read');

  const { data: drives = [], isLoading } = useQuery({
    queryKey: ['placements', 'drives'],
    queryFn: () => coreErpService.listPlacementDrives(),
    enabled: canRead,
    retry: false,
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Corporate Placements & Drives</h2>
          <p className="text-xs text-[var(--text-secondary)]">
            CGPA-gated campus recruitment drives, interview pipelines, and verified corporate offers.
          </p>
        </div>
        <Badge variant="gold">{drives.length} Active Drives</Badge>
      </div>

      {!canRead ? (
        <Card>
          <CardContent className="py-10 text-center text-xs text-[var(--text-secondary)]">
            Placement drive access requires `placement:drive:read`.
          </CardContent>
        </Card>
      ) : isLoading ? (
        <Card><CardContent className="py-6"><Skeleton lines={3} /></CardContent></Card>
      ) : drives.length === 0 ? (
        <Card><CardContent className="py-10 text-center text-xs text-[var(--text-secondary)]">No corporate drives scheduled currently.</CardContent></Card>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {drives.map((drv) => (
            <Card key={drv.id}>
              <CardHeader className="flex-row items-center justify-between">
                <div className="flex items-center gap-2.5">
                  <Briefcase className="h-4 w-4 text-brand-emerald dark:text-brand-gold" />
                  <div>
                    <CardTitle className="text-sm">{drv.role_title}</CardTitle>
                    <CardDescription>{drv.drive_code} • Date: {drv.drive_date}</CardDescription>
                  </div>
                </div>
                <Badge variant="emerald">{drv.status}</Badge>
              </CardHeader>
              <CardContent className="flex items-center justify-between pt-3 text-xs">
                <span className="tabular-nums font-semibold text-[var(--text-primary)]">CTC: {drv.ctc_lpa} LPA</span>
                <span className="tabular-nums text-[var(--text-secondary)]">Min CGPA: {drv.min_cgpa}</span>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};
