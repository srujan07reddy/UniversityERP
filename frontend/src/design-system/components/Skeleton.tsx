import React from 'react';
import { cn } from '@/utilities';

interface SkeletonProps extends React.HTMLAttributes<HTMLDivElement> {
  lines?: number;
}

export const Skeleton: React.FC<SkeletonProps> = ({ className, lines = 1, ...props }) => {
  if (lines > 1) {
    return (
      <div className={cn('space-y-2', className)} {...props}>
        {Array.from({ length: lines }).map((_, idx) => (
          <div
            key={idx}
            className={cn(
              'h-3.5 animate-pulse rounded-lg bg-[var(--bg-muted)]',
              idx === lines - 1 && 'w-2/3'
            )}
          />
        ))}
      </div>
    );
  }

  return <div className={cn('h-4 animate-pulse rounded-lg bg-[var(--bg-muted)]', className)} {...props} />;
};
