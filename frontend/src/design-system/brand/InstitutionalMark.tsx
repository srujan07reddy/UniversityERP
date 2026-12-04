import React from 'react';
import { cn } from '@/utilities';

interface InstitutionalMarkProps {
  compact?: boolean;
  subtitle?: string;
  className?: string;
}

export const InstitutionalMark: React.FC<InstitutionalMarkProps> = ({
  compact = false,
  subtitle = 'Enterprise Resource Portal',
  className,
}) => {
  return (
    <div className={cn('flex items-center gap-3 select-none', className)}>
      <div
        className="relative flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-emerald text-brand-gold shadow-sm ring-1 ring-brand-gold/40"
        aria-hidden="true"
      >
        <svg viewBox="0 0 36 36" className="h-6 w-6" fill="none">
          <path
            d="M18 3L5 8.5V16.8C5 24.4 10.5 30.8 18 33C25.5 30.8 31 24.4 31 16.8V8.5L18 3Z"
            stroke="currentColor"
            strokeWidth="2"
            fill="rgba(197, 160, 75, 0.14)"
          />
          <text
            x="18"
            y="21.5"
            textAnchor="middle"
            fill="currentColor"
            fontSize="12"
            fontWeight="700"
            fontFamily="Inter, system-ui, sans-serif"
          >
            JU
          </text>
        </svg>
      </div>
      {!compact && (
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold tracking-tight text-[var(--text-primary)]">
            Jeppiaar University
          </p>
          <p className="truncate text-[11px] font-medium text-brand-gold-dark dark:text-brand-gold">
            {subtitle}
          </p>
        </div>
      )}
    </div>
  );
};
