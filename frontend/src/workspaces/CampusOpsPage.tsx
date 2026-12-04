import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Building2, Bus, Library } from 'lucide-react';
import { useAuth } from '@/app/providers/AuthContext';
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/design-system/components';
import { coreErpService } from '@/services/erp';

export const CampusOpsPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const canRead = hasPermission('operations:facility:read');

  const { data: rooms = [] } = useQuery({
    queryKey: ['ops', 'hostel-rooms'],
    queryFn: () => coreErpService.listHostelRooms(),
    enabled: canRead,
    retry: false,
  });

  const { data: routes = [] } = useQuery({
    queryKey: ['ops', 'transport-routes'],
    queryFn: () => coreErpService.listTransportRoutes(),
    enabled: canRead,
    retry: false,
  });

  const { data: books = [] } = useQuery({
    queryKey: ['ops', 'library-books'],
    queryFn: () => coreErpService.listLibraryBooks(),
    enabled: canRead,
    retry: false,
  });

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Campus Facility Operations</h2>
        <p className="text-xs text-[var(--text-secondary)]">
          Unified capacity & circulation tracking across Hostel Residences, Bus Routes, and University Library.
        </p>
      </div>

      {!canRead ? (
        <Card>
          <CardContent className="py-10 text-center text-xs text-[var(--text-secondary)]">
            Facility directory access requires `operations:facility:read`.
          </CardContent>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Card>
            <CardHeader className="flex-row items-center justify-between">
              <div className="flex items-center gap-2">
                <Building2 className="h-4 w-4 text-brand-emerald dark:text-brand-gold" />
                <div>
                  <CardTitle className="text-sm">Hostel Rooms</CardTitle>
                  <CardDescription>{rooms.length} inventory rooms</CardDescription>
                </div>
              </div>
              <Badge variant="emerald">Active</Badge>
            </CardHeader>
            <CardContent className="space-y-2 pt-3 text-xs">
              {rooms.slice(0, 4).map((r) => (
                <div key={r.id} className="flex justify-between rounded-lg bg-[var(--bg-muted)]/50 px-3 py-1.5">
                  <span>Room {r.room_number}</span>
                  <span className="tabular-nums font-medium">{r.occupied_count}/{r.capacity}</span>
                </div>
              ))}
              {rooms.length === 0 && <p className="text-[var(--text-secondary)]">No rooms listed.</p>}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex-row items-center justify-between">
              <div className="flex items-center gap-2">
                <Bus className="h-4 w-4 text-[var(--dept-accent)]" />
                <div>
                  <CardTitle className="text-sm">Transport Fleet</CardTitle>
                  <CardDescription>{routes.length} active routes</CardDescription>
                </div>
              </div>
              <Badge variant="gold">Live</Badge>
            </CardHeader>
            <CardContent className="space-y-2 pt-3 text-xs">
              {routes.slice(0, 4).map((rt) => (
                <div key={rt.id} className="flex justify-between rounded-lg bg-[var(--bg-muted)]/50 px-3 py-1.5">
                  <span>{rt.route_code}</span>
                  <span className="tabular-nums font-medium">{rt.occupied_seats}/{rt.seat_capacity}</span>
                </div>
              ))}
              {routes.length === 0 && <p className="text-[var(--text-secondary)]">No bus routes listed.</p>}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex-row items-center justify-between">
              <div className="flex items-center gap-2">
                <Library className="h-4 w-4 text-brand-gold-dark dark:text-brand-gold" />
                <div>
                  <CardTitle className="text-sm">Library Catalog</CardTitle>
                  <CardDescription>{books.length} cataloged titles</CardDescription>
                </div>
              </div>
              <Badge variant="neutral">Circulation</Badge>
            </CardHeader>
            <CardContent className="space-y-2 pt-3 text-xs">
              {books.slice(0, 4).map((b) => (
                <div key={b.id} className="flex justify-between gap-2 rounded-lg bg-[var(--bg-muted)]/50 px-3 py-1.5">
                  <span className="truncate">{b.title}</span>
                  <span className="tabular-nums shrink-0 font-medium">{b.available_copies}/{b.total_copies}</span>
                </div>
              ))}
              {books.length === 0 && <p className="text-[var(--text-secondary)]">No books cataloged.</p>}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
};
