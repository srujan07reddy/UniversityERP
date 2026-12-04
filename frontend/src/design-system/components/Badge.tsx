import React from 'react';
import { cn } from '@/utilities';

export type BadgeVariant = 'emerald' | 'gold' | 'neutral' | 'danger' | 'accent';

const BADGE_CLASSES: Record<BadgeVariant, string> = {
  emerald: 'bg-brand-emerald/10 text-brand-emerald dark:bg-emerald-900/40 dark:text-emerald-200 border-brand-emerald/20',
  gold: 'bg-brand-gold/15 text-brand-gold-dark dark:text-brand-gold border-brand-gold/30',
  neutral: 'bg-[var(--bg-muted)] text-[var(--text-secondary)] border-[var(--border-subtle)]',
  danger: 'bg-red-500/10 text-red-700 dark:text-red-300 border-red-500/25',
  accent: 'border-[var(--dept-accent)]/30 bg-[var(--dept-accent-soft)] text-[var(--dept-accent)]',
};

interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
}

export const Badge: React.FC<BadgeProps> = ({ variant = 'neutral', className, children, ...props }) => (
  <span
    className={cn(
      'inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide',
      BADGE_CLASSES[variant],
      className
    )}
    {...props}
  >
    {children}
  </span>
);
