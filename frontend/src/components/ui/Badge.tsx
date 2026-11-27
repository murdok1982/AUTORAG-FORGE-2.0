import type { ReactNode } from "react";

type Tone = "success" | "warning" | "danger" | "info" | "neutral" | "accent";

const tones: Record<Tone, string> = {
  success: "bg-[rgba(61,220,151,0.1)] text-accent border-[rgba(61,220,151,0.25)]",
  warning: "bg-[rgba(230,180,85,0.1)] text-warn border-[rgba(230,180,85,0.3)]",
  danger: "bg-[rgba(255,107,107,0.1)] text-[var(--danger)] border-[rgba(255,107,107,0.3)]",
  info: "bg-[rgba(106,169,255,0.1)] text-info border-[rgba(106,169,255,0.3)]",
  neutral: "bg-white/[0.04] text-muted border-line",
  accent: "bg-accent-soft text-accent border-[var(--accent-border)]",
};

interface BadgeProps {
  children: ReactNode;
  tone?: Tone;
  className?: string;
  dot?: boolean;
}

export function Badge({ children, tone = "neutral", className = "", dot = false }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium leading-5 tracking-wide ${tones[tone]} ${className}`}
    >
      {dot && <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden />}
      {children}
    </span>
  );
}
