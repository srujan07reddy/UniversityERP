import React, { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { useLocation, useNavigate } from 'react-router-dom';
import { motion } from 'motion/react';
import { Capacitor } from '@capacitor/core';
import { Eye, EyeOff, LockKeyhole, Moon, ShieldCheck, Sun } from 'lucide-react';
import { useAuth } from '@/app/providers/AuthContext';
import { InstitutionalMark } from '@/design-system/brand/InstitutionalMark';
import { Badge, Button, Card, CardContent, Input, useToast } from '@/design-system/components';
import { useTheme } from '@/design-system/themes/ThemeContext';
import { MOTION_TIMINGS } from '@/design-system/tokens/institutional';
import { ApiClientError } from '@/services/api';

const loginSchema = z.object({
  username_or_email: z
    .string()
    .trim()
    .min(3, 'Enter your institutional username or @jeppiaar.ac.in email'),
  password: z.string().min(1, 'Password is required'),
});

type LoginFormValues = z.infer<typeof loginSchema>;

export const LoginPage: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { login } = useAuth();
  const { mode, toggleMode } = useTheme();
  const { pushToast } = useToast();
  const [showPassword, setShowPassword] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);

  const fromPath = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname || '/';

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { username_or_email: '', password: '' },
  });

  const onSubmit = async (values: LoginFormValues) => {
    setServerError(null);
    const platform = Capacitor.isNativePlatform()
      ? `Capacitor ${Capacitor.getPlatform()} App`
      : 'Web Browser Portal';

    try {
      await login({
        username_or_email: values.username_or_email,
        password: values.password,
        device_info: platform,
      });
      pushToast({
        title: 'Authenticated',
        description: 'Welcome to Jeppiaar University ERP.',
        tone: 'success',
      });
      navigate(fromPath, { replace: true });
    } catch (err) {
      const msg =
        err instanceof ApiClientError
          ? err.message
          : 'Unable to reach institutional authentication service.';
      setServerError(msg);
    }
  };

  return (
    <div className="relative flex min-h-screen flex-col justify-between bg-[var(--bg-canvas)] px-4 py-6 sm:px-6">
      <div className="mx-auto flex w-full max-w-5xl items-center justify-between">
        <InstitutionalMark subtitle="Unified Campus Portal" />
        <Button variant="ghost" size="sm" onClick={toggleMode} aria-label="Toggle theme">
          {mode === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          <span className="hidden sm:inline">{mode === 'dark' ? 'Light Canvas' : 'Dark Mode'}</span>
        </Button>
      </div>

      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: MOTION_TIMINGS.pageTransitionSec }}
        className="mx-auto my-8 grid w-full max-w-5xl items-center gap-8 lg:grid-cols-12"
      >
        <div className="space-y-5 lg:col-span-6">
          <Badge variant="gold">Institutional Governance Platform</Badge>
          <h1 className="text-3xl font-bold tracking-tight text-[var(--text-primary)] sm:text-4xl">
            One University,{' '}
            <span className="text-brand-emerald dark:text-brand-gold">Centrally Governed.</span>
          </h1>
          <p className="max-w-lg text-sm leading-relaxed text-[var(--text-secondary)]">
            Sign in with your verified university credentials to access your role workspace, academic
            portal, multi-step approval workflows, and tamper-evident institutional records.
          </p>
          <div className="grid grid-cols-2 gap-3 pt-2 text-xs">
            <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3.5">
              <p className="font-semibold text-brand-emerald dark:text-brand-gold">RBAC + ABAC Security</p>
              <p className="mt-1 text-[var(--text-secondary)]">Scoped authorization validated on every API request.</p>
            </div>
            <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3.5">
              <p className="font-semibold text-brand-emerald dark:text-brand-gold">Web & Android APK</p>
              <p className="mt-1 text-[var(--text-secondary)]">Unified responsive design with Capacitor mobile runtime.</p>
            </div>
          </div>
        </div>

        <div className="lg:col-span-6">
          <Card className="mx-auto max-w-md border-t-4 border-t-brand-emerald shadow-elevated">
            <CardContent className="space-y-5 p-6 sm:p-8">
              <div className="space-y-1">
                <div className="flex items-center gap-2 text-brand-emerald dark:text-brand-gold">
                  <LockKeyhole className="h-4 w-4" />
                  <span className="text-xs font-semibold uppercase tracking-wider">Institutional Sign In</span>
                </div>
                <h2 className="text-xl font-semibold text-[var(--text-primary)]">Access Your Portal</h2>
              </div>

              {serverError && (
                <div
                  role="alert"
                  className="rounded-xl border border-red-500/35 bg-red-500/10 px-3.5 py-2.5 text-xs font-medium text-red-700 dark:text-red-300"
                >
                  {serverError}
                </div>
              )}

              <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
                <Input
                  label="Username or Email"
                  type="text"
                  autoComplete="username"
                  placeholder="student.john@jeppiaar.ac.in"
                  error={errors.username_or_email?.message}
                  {...register('username_or_email')}
                />

                <Input
                  label="Password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  placeholder="Enter your password"
                  error={errors.password?.message}
                  {...register('password')}
                  rightElement={
                    <button
                      type="button"
                      onClick={() => setShowPassword((prev) => !prev)}
                      className="rounded-lg p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-muted)]"
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                    >
                      {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  }
                />

                <Button type="submit" className="w-full" size="lg" loading={isSubmitting}>
                  Sign In to University ERP
                </Button>
              </form>

              <div className="flex items-center justify-between border-t border-[var(--border-subtle)] pt-4 text-[11px] text-[var(--text-secondary)]">
                <span className="inline-flex items-center gap-1.5">
                  <ShieldCheck className="h-3.5 w-3.5 text-brand-emerald dark:text-brand-gold" />
                  Argon2id & JWT Session Guard
                </span>
                <span>{Capacitor.isNativePlatform() ? 'Native Android' : 'Web Client'}</span>
              </div>
            </CardContent>
          </Card>
        </div>
      </motion.div>

      <footer className="mx-auto flex w-full max-w-5xl items-center justify-between border-t border-[var(--border-subtle)] pt-4 text-xs text-[var(--text-secondary)]">
        <span>Jeppiaar University ERP • Phase 6 Foundation</span>
        <span>Deep Emerald & Royal Gold System</span>
      </footer>
    </div>
  );
};
