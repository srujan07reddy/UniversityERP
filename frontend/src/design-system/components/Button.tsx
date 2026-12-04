import React from 'react';
import { Loader2 } from 'lucide-react';
import { cn } from '@/utilities';

export type ButtonVariant = 'primary' | 'gold' | 'outline' | 'ghost' | 'danger';
export type ButtonSize = 'sm' | 'md' | 'lg';

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  leftIcon?: React.ReactNode;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    'bg-brand-emerald text-white hover:bg-brand-emerald-dark border border-transparent shadow-sm focus-visible:ring-brand-emerald',
  gold:
    'bg-brand-gold text-brand-charcoal font-semibold hover:bg-[#b8913c] border border-brand-gold-dark/20 shadow-sm focus-visible:ring-brand-gold',
  outline:
    'bg-[var(--bg-surface)] text-[var(--text-primary)] border border-[var(--border-subtle)] hover:bg-[var(--bg-muted)] focus-visible:ring-brand-emerald',
  ghost:
    'bg-transparent text-[var(--text-primary)] hover:bg-[var(--bg-muted)] border border-transparent focus-visible:ring-brand-emerald',
  danger:
    'bg-red-700 text-white hover:bg-red-800 border border-transparent shadow-sm focus-visible:ring-red-600',
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: 'h-9 px-3 text-xs rounded-lg',
  md: 'min-h-[42px] px-4 py-2 text-sm rounded-xl',
  lg: 'min-h-[46px] px-5 py-2.5 text-sm rounded-xl',
};

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = 'primary', size = 'md', loading = false, leftIcon, disabled, children, ...props }, ref) => {
    return (
      <button
        ref={ref}
        disabled={disabled || loading}
        className={cn(
          'inline-flex items-center justify-center gap-2 font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-1 disabled:pointer-events-none disabled:opacity-55',
          VARIANT_CLASSES[variant],
          SIZE_CLASSES[size],
          className
        )}
        {...props}
      >
        {loading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : leftIcon}
        <span>{children}</span>
      </button>
    );
  }
);

Button.displayName = 'Button';
