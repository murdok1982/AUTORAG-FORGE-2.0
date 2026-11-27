import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Loader2 } from "lucide-react";

type Variant = "primary" | "secondary" | "ghost" | "danger" | "quiet";
type Size = "sm" | "md" | "lg";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
  icon?: ReactNode;
}

const variants: Record<Variant, string> = {
  primary:
    "bg-accent text-[#04110b] hover:bg-accent-hover shadow-[0_8px_24px_-12px_var(--accent-glow)] border border-transparent",
  secondary:
    "bg-raised text-ink border border-line hover:border-[var(--border-strong)] hover:bg-[var(--surface-hover)]",
  ghost: "bg-transparent text-muted hover:text-ink hover:bg-white/[0.04] border border-transparent",
  danger:
    "bg-transparent text-[var(--danger)] border border-[rgba(255,107,107,0.35)] hover:bg-[rgba(255,107,107,0.1)]",
  quiet: "bg-accent-soft text-accent border border-[var(--accent-border)] hover:bg-[rgba(61,220,151,0.2)]",
};

const sizes: Record<Size, string> = {
  sm: "h-8 px-3 text-xs gap-1.5 rounded-lg",
  md: "h-[38px] px-4 text-sm gap-2 rounded-[10px]",
  lg: "h-11 px-5 text-sm gap-2 rounded-xl",
};

export function Button({
  variant = "secondary",
  size = "md",
  loading = false,
  icon,
  className = "",
  children,
  disabled,
  type = "button",
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={`inline-flex items-center justify-center font-medium transition-all duration-150 disabled:cursor-not-allowed disabled:opacity-45 active:translate-y-px ${variants[variant]} ${sizes[size]} ${className}`}
      {...props}
    >
      {loading ? <Loader2 size={15} className="animate-spin" /> : icon}
      {children}
    </button>
  );
}
