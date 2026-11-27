import type { ReactNode } from "react";
import { AlertTriangle, Inbox, RefreshCw } from "lucide-react";
import { Button } from "./Button";

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`skeleton ${className}`} role="status" aria-label="Cargando" />;
}

export function SkeletonRows({ rows = 4, className = "" }: { rows?: number; className?: string }) {
  return (
    <div className={`space-y-2.5 ${className}`} role="status" aria-label="Cargando">
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="flex items-center gap-3">
          <Skeleton className="h-9 w-9 shrink-0 rounded-lg" />
          <div className="flex-1 space-y-1.5">
            <Skeleton className="h-3 w-[55%]" />
            <Skeleton className="h-2.5 w-[35%]" />
          </div>
          <Skeleton className="h-5 w-16 rounded-full" />
        </div>
      ))}
    </div>
  );
}

export function SkeletonStats({ count = 4 }: { count?: number }) {
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {Array.from({ length: count }).map((_, index) => (
        <div key={index} className="panel p-4">
          <Skeleton className="h-2.5 w-20" />
          <Skeleton className="mt-3 h-7 w-24" />
          <Skeleton className="mt-2 h-2.5 w-16" />
        </div>
      ))}
    </div>
  );
}

interface EmptyStateProps {
  title: string;
  description?: string;
  action?: ReactNode;
  icon?: ReactNode;
  compact?: boolean;
}

export function EmptyState({
  title,
  description,
  action,
  icon,
  compact = false,
}: EmptyStateProps) {
  return (
    <div
      className={`flex flex-col items-center justify-center rounded-xl border border-dashed border-line bg-white/[0.012] text-center ${
        compact ? "px-4 py-7" : "px-6 py-12"
      }`}
    >
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl border border-line bg-raised text-muted">
        {icon ?? <Inbox size={19} />}
      </div>
      <h3 className="font-display text-sm font-semibold text-ink">{title}</h3>
      {description && (
        <p className="mt-1 max-w-md text-xs leading-relaxed text-muted">{description}</p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({
  error,
  onRetry,
  compact = false,
}: {
  error: unknown;
  onRetry?: () => void;
  compact?: boolean;
}) {
  const message =
    error instanceof Error ? error.message : "Se produjo un error al cargar los datos.";
  return (
    <div
      className={`rounded-xl border border-[rgba(255,107,107,0.3)] bg-[rgba(255,107,107,0.06)] ${
        compact ? "p-4" : "p-6"
      }`}
      role="alert"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle size={18} className="mt-0.5 shrink-0 text-[var(--danger)]" />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-ink">No se pudieron cargar los datos</p>
          <p className="mt-0.5 break-words text-xs leading-relaxed text-muted">{message}</p>
        </div>
        {onRetry && (
          <Button size="sm" variant="secondary" icon={<RefreshCw size={13} />} onClick={onRetry}>
            Reintentar
          </Button>
        )}
      </div>
    </div>
  );
}
