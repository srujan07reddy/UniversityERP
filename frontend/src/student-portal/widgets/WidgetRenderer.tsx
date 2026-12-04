import React from 'react';
import { motion } from 'motion/react';
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle, Skeleton } from '@/design-system/components';
import { MOTION_TIMINGS } from '@/design-system/tokens/institutional';
import type { PortalWidgetDefinition } from '@/types';

interface WidgetRendererProps {
  widgets: PortalWidgetDefinition[];
  isLoading?: boolean;
}

export const WidgetRenderer: React.FC<WidgetRendererProps> = ({ widgets, isLoading = false }) => {
  if (isLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {[1, 2, 3].map((idx) => (
          <Card key={idx}>
            <CardHeader>
              <Skeleton className="w-1/2" />
            </CardHeader>
            <CardContent>
              <Skeleton lines={3} />
            </CardContent>
          </Card>
        ))}
      </div>
    );
  }

  if (widgets.length === 0) {
    return (
      <Card>
        <CardContent className="py-10 text-center text-sm text-[var(--text-secondary)]">
          No portal widgets are provisioned for your current effective role scope.
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
      {widgets.map((widget, idx) => (
        <motion.div
          key={widget.id}
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: MOTION_TIMINGS.cardInteractionSec, delay: idx * 0.04 }}
        >
          <Card className="h-full border-t-2 border-t-[var(--dept-accent)] hover:shadow-elevated">
            <CardHeader className="flex-row items-start justify-between gap-2 border-b-0 pb-2">
              <div className="space-y-1">
                <CardTitle className="text-sm">{widget.title}</CardTitle>
                <CardDescription>{widget.description}</CardDescription>
              </div>
              {widget.badge && (
                <Badge variant={widget.category === 'GOVERNANCE' ? 'gold' : 'accent'}>
                  {widget.badge}
                </Badge>
              )}
            </CardHeader>
            <CardContent className="pt-2">
              {widget.metricLabel && widget.metricValue && (
                <div className="flex items-center justify-between rounded-xl bg-[var(--bg-muted)]/70 px-3.5 py-2.5 text-xs">
                  <span className="font-medium text-[var(--text-secondary)]">{widget.metricLabel}</span>
                  <span className="tabular-nums font-semibold text-[var(--text-primary)]">{widget.metricValue}</span>
                </div>
              )}
            </CardContent>
          </Card>
        </motion.div>
      ))}
    </div>
  );
};
