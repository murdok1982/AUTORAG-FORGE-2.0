import type { ReactNode } from "react";

export function Stat({
  label,
  value,
  hint,
  icon,
  tone = "default",
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  icon?: ReactNode;
  tone?: "default" | "accent" | "warning" | "danger" | "info";
}) {
  const valueTone = {
    default: "text-ink",
    accent: "text-accent",
    warning: "text-warn",
    danger: "text-[var(--danger)]",
    info: "text-info",
  }[tone];
  return (
    <div className="panel group relative overflow-hidden p-4">
      <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-white/10 to-transparent" />
      <div className="flex items-start justify-between gap-2">
        <p className="text-[10.5px] font-medium uppercase tracking-[0.14em] text-muted">{label}</p>
        {icon && <span className="text-[var(--text-dim)] transition-colors group-hover:text-accent">{icon}</span>}
      </div>
      <p className={`mt-2 font-display text-[26px] leading-none font-semibold tabular-nums ${valueTone}`}>
        {value}
      </p>
      {hint && <p className="mt-2 text-[11px] leading-snug text-muted">{hint}</p>}
    </div>
  );
}
