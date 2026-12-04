import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { ShieldAlert } from 'lucide-react';
import { useAuth } from '@/app/providers/AuthContext';
import { Button, Card, CardContent, CardHeader, CardTitle, Skeleton } from '@/design-system/components';

export const RequireAuth: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isAuthenticated, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[var(--bg-canvas)] p-6">
        <Card className="w-full max-w-md">
          <CardHeader>
            <CardTitle>Verifying Institutional Session</CardTitle>
          </CardHeader>
          <CardContent>
            <Skeleton lines={4} />
          </CardContent>
        </Card>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return <>{children}</>;
};

export const RequirePermission: React.FC<{ permission: string; children: React.ReactNode }> = ({
  permission,
  children,
}) => {
  const { hasPermission } = useAuth();
  if (!hasPermission(permission)) {
    return (
      <Card className="mx-auto my-10 max-w-lg border-red-500/30">
        <CardHeader>
          <div className="flex items-center gap-2 text-red-700 dark:text-red-400">
            <ShieldAlert className="h-5 w-5" />
            <CardTitle>Access Restricted (403)</CardTitle>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-[var(--text-secondary)]">
            Your active institutional role does not grant <code className="font-mono text-xs">{permission}</code>.
          </p>
          <Button variant="outline" onClick={() => window.history.back()}>
            Return to Previous Workspace
          </Button>
        </CardContent>
      </Card>
    );
  }
  return <>{children}</>;
};
