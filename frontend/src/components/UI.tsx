import React, { useEffect, useId, useRef } from 'react';
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from 'lucide-react';

export function Card({
  children,
  className = '',
  as: Component = 'section',
}: {
  children: React.ReactNode;
  className?: string;
  as?: 'section' | 'article' | 'div';
}) {
  return (
    <Component className={`card-surface p-4 md:p-6 ${className}`}>
      {children}
    </Component>
  );
}

type BadgeVariant = 'neutral' | 'success' | 'warning' | 'danger' | 'info' | 'teal' | 'navy';

const BADGE_CLASSES: Record<BadgeVariant, string> = {
  neutral: 'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:border-slate-700',
  success: 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800',
  warning: 'bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800',
  danger: 'bg-red-50 text-red-700 border-red-200 dark:bg-red-950/60 dark:text-red-300 dark:border-red-800',
  info: 'bg-sky-50 text-sky-700 border-sky-200 dark:bg-sky-950/60 dark:text-sky-300 dark:border-sky-800',
  teal: 'bg-teal-50 text-teal-800 border-teal-200 dark:bg-teal-950/60 dark:text-teal-300 dark:border-teal-800',
  navy: 'bg-slate-800 text-white border-slate-700',
};

export function Badge({
  children,
  variant = 'neutral',
  className = '',
}: {
  children: React.ReactNode;
  variant?: BadgeVariant;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium leading-tight ${BADGE_CLASSES[variant]} ${className}`}
    >
      {children}
    </span>
  );
}

export function statusVariant(status: string): BadgeVariant {
  const s = status.toLowerCase();
  if (s === 'critical' || s === 'out of stock' || s === 'expired' || s === 'rejected') return 'danger';
  if (s === 'high' || s === 'low stock' || s === 'warning' || s === 'pending approval') return 'warning';
  if (s === 'moderate' || s === 'medium' || s === 'in transit' || s === 'ordered' || s === 'draft') return 'info';
  if (s === 'healthy' || s === 'low' || s === 'completed' || s === 'approved' || s === 'active' || s === 'received') return 'success';
  return 'neutral';
}

export function Button({
  children,
  variant = 'primary',
  size = 'md',
  className = '',
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'outline' | 'danger' | 'ghost';
  size?: 'sm' | 'md';
}) {
  const base =
    'inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed';
  const sizes = {
    sm: 'px-3 py-1.5 text-xs',
    md: 'px-4 py-2 text-sm',
  };
  const variants = {
    primary: 'bg-[var(--color-navy)] text-white hover:bg-[var(--color-navy-hover)]',
    secondary: 'bg-[var(--color-teal)] text-white hover:bg-[var(--color-teal-hover)]',
    outline:
      'border border-[var(--color-border)] bg-[var(--color-surface)] text-[var(--color-text)] hover:bg-[var(--color-surface-subtle)]',
    danger: 'bg-red-600 text-white hover:bg-red-700',
    ghost: 'text-[var(--color-text-muted)] hover:bg-[var(--color-surface-subtle)] hover:text-[var(--color-text)]',
  };
  return (
    <button
      className={`${base} ${sizes[size]} ${variants[variant]} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}

export function StatCard({
  label,
  value,
  subtext,
  icon,
  tone = 'neutral',
  onClick,
}: {
  label: string;
  value: string | number;
  subtext?: string;
  icon: React.ReactNode;
  tone?: 'neutral' | 'teal' | 'warning' | 'danger' | 'success';
  onClick?: () => void;
}) {
  const toneColors = {
    neutral: 'text-[var(--color-navy)] bg-slate-100 dark:bg-slate-800 dark:text-slate-200',
    teal: 'text-[var(--color-teal)] bg-[var(--color-teal-soft)]',
    warning: 'text-[var(--color-warning)] bg-[var(--color-warning-soft)]',
    danger: 'text-[var(--color-danger)] bg-[var(--color-danger-soft)]',
    success: 'text-[var(--color-success)] bg-[var(--color-success-soft)]',
  };

  const content = (
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0">
        <p className="text-xs font-medium uppercase tracking-wider text-[var(--color-text-muted)]">
          {label}
        </p>
        <p className="mt-2 text-2xl font-bold tracking-tight text-[var(--color-text)]">
          {value}
        </p>
        {subtext && (
          <p className="mt-1 text-xs text-[var(--color-text-muted)] truncate">{subtext}</p>
        )}
      </div>
      <div className={`shrink-0 rounded-lg p-2.5 ${toneColors[tone]}`}>{icon}</div>
    </div>
  );

  if (onClick) {
    return (
      <button
        type="button"
        onClick={onClick}
        className="card-surface p-4 text-left transition-colors hover:border-[var(--color-teal)] w-full"
      >
        {content}
      </button>
    );
  }
  return <article className="card-surface p-4">{content}</article>;
}

export function Modal({
  open,
  onClose,
  title,
  subtitle,
  children,
  maxWidth = 'max-w-2xl',
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  maxWidth?: string;
}) {
  const titleId = useId();
  const dialogRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    dialogRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        className={`w-full ${maxWidth} max-h-[90vh] overflow-y-auto rounded-xl border border-[var(--color-border)] bg-[var(--color-surface)] p-6 shadow-xl outline-none`}
      >
        <div className="flex items-start justify-between gap-4 border-b border-[var(--color-border)] pb-4">
          <div>
            <h2 id={titleId} className="text-lg font-semibold text-[var(--color-text)]">
              {title}
            </h2>
            {subtitle && (
              <p className="mt-0.5 text-sm text-[var(--color-text-muted)]">{subtitle}</p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close dialog"
            className="rounded-lg p-1.5 text-[var(--color-text-muted)] hover:bg-[var(--color-surface-subtle)]"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="mt-4">{children}</div>
      </div>
    </div>
  );
}

export function ConfirmDialog({
  open,
  onClose,
  onConfirm,
  title,
  message,
  confirmLabel = 'Confirm',
  danger = false,
  loading = false,
}: {
  open: boolean;
  onClose: () => void;
  onConfirm: () => void;
  title: string;
  message: string;
  confirmLabel?: string;
  danger?: boolean;
  loading?: boolean;
}) {
  return (
    <Modal open={open} onClose={onClose} title={title} maxWidth="max-w-md">
      <p className="text-sm leading-relaxed text-[var(--color-text-muted)]">{message}</p>
      <div className="mt-6 flex justify-end gap-3">
        <Button variant="outline" onClick={onClose} disabled={loading}>
          Cancel
        </Button>
        <Button
          variant={danger ? 'danger' : 'secondary'}
          onClick={onConfirm}
          disabled={loading}
        >
          {loading ? 'Processing...' : confirmLabel}
        </Button>
      </div>
    </Modal>
  );
}

export function AlertBanner({
  type = 'info',
  title,
  message,
}: {
  type?: 'info' | 'warning' | 'danger' | 'success';
  title?: string;
  message: string;
}) {
  const styles = {
    info: 'bg-[var(--color-info-soft)] border-sky-200 text-sky-900 dark:border-sky-800 dark:text-sky-200',
    warning: 'bg-[var(--color-warning-soft)] border-amber-200 text-amber-900 dark:border-amber-800 dark:text-amber-200',
    danger: 'bg-[var(--color-danger-soft)] border-red-200 text-red-900 dark:border-red-800 dark:text-red-200',
    success: 'bg-[var(--color-success-soft)] border-emerald-200 text-emerald-900 dark:border-emerald-800 dark:text-emerald-200',
  };
  const icons = {
    info: <Info className="h-4 w-4 shrink-0" />,
    warning: <AlertTriangle className="h-4 w-4 shrink-0" />,
    danger: <XCircle className="h-4 w-4 shrink-0" />,
    success: <CheckCircle2 className="h-4 w-4 shrink-0" />,
  };
  return (
    <div
      role="status"
      aria-live="polite"
      className={`flex items-start gap-2.5 rounded-lg border p-3 text-sm ${styles[type]}`}
    >
      <span className="mt-0.5">{icons[type]}</span>
      <div>
        {title && <p className="font-semibold">{title}</p>}
        <p className="text-xs leading-relaxed opacity-90">{message}</p>
      </div>
    </div>
  );
}

export const INPUT_CLASS =
  'w-full rounded-lg border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-sm text-[var(--color-text)] placeholder:text-[var(--color-text-muted)] focus:border-[var(--color-teal)]';
