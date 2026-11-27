export function Progress({
  value,
  tone = "accent",
  label,
  className = "",
}: {
  value: number;
  tone?: "accent" | "warning" | "danger" | "info";
  label?: string;
  className?: string;
}) {
  const clamped = Math.max(0, Math.min(1, value));
  const colors = {
    accent: "bg-accent",
    warning: "bg-warn",
    danger: "bg-[var(--danger)]",
    info: "bg-info",
  };
  return (
    <div className={className}>
      {label && (
        <div className="mb-1 flex items-center justify-between text-[10px] uppercase tracking-wider text-muted">
          <span>{label}</span>
          <span className="font-mono">{Math.round(clamped * 100)}%</span>
        </div>
      )}
      <div
        className="h-1.5 overflow-hidden rounded-full bg-[var(--bg-deep)]"
        role="progressbar"
        aria-valuenow={Math.round(clamped * 100)}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className={`h-full rounded-full transition-all duration-500 ${colors[tone]}`}
          style={{ width: `${clamped * 100}%` }}
        />
      </div>
    </div>
  );
}
