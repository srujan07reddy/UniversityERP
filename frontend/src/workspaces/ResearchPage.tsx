import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { FlaskConical } from 'lucide-react';
import { useAuth } from '@/app/providers/AuthContext';
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle, Skeleton } from '@/design-system/components';
import { coreErpService } from '@/services/erp';

export const ResearchPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const canRead = hasPermission('research:project:read');

  const { data: projects = [], isLoading } = useQuery({
    queryKey: ['research', 'projects'],
    queryFn: () => coreErpService.listResearchProjects(),
    enabled: canRead,
    retry: false,
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Research Grants & IQAC</h2>
          <p className="text-xs text-[var(--text-secondary)]">
            Sponsored research grants, indexed publications, and NAAC/NBA accreditation evidence.
          </p>
        </div>
        <Badge variant="emerald">{projects.length} Grants</Badge>
      </div>

      {!canRead ? (
        <Card><CardContent className="py-10 text-center text-xs text-[var(--text-secondary)]">Research ledger requires `research:project:read`.</CardContent></Card>
      ) : isLoading ? (
        <Card><CardContent className="py-6"><Skeleton lines={3} /></CardContent></Card>
      ) : projects.length === 0 ? (
        <Card><CardContent className="py-10 text-center text-xs text-[var(--text-secondary)]">No sponsored research projects in current scope.</CardContent></Card>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {projects.map((p) => (
            <Card key={p.id}>
              <CardHeader className="flex-row items-center justify-between">
                <div className="flex items-center gap-2.5">
                  <FlaskConical className="h-4 w-4 text-[var(--dept-accent)]" />
                  <div>
                    <CardTitle className="text-sm">{p.title}</CardTitle>
                    <CardDescription>{p.project_code} • {p.funding_agency}</CardDescription>
                  </div>
                </div>
                <Badge variant="gold">{p.status}</Badge>
              </CardHeader>
              <CardContent className="flex items-center justify-between pt-3 text-xs">
                <span className="tabular-nums font-semibold text-[var(--text-primary)]">INR {p.sanctioned_amount}</span>
                <span className="text-[var(--text-secondary)]">Start: {p.start_date}</span>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};
