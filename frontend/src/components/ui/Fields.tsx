import type {
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from "react";

const fieldBase =
  "w-full rounded-[10px] border border-line bg-[var(--bg-deep)] px-3 text-sm text-ink placeholder:text-[var(--text-dim)] transition-colors hover:border-[var(--border-strong)] focus:border-[var(--accent-border)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-soft)] disabled:opacity-50";

export function Label({
  children,
  htmlFor,
  hint,
}: {
  children: ReactNode;
  htmlFor?: string;
  hint?: string;
}) {
  return (
    <label htmlFor={htmlFor} className="mb-1.5 flex items-baseline justify-between gap-2">
      <span className="text-xs font-medium tracking-wide text-ink">{children}</span>
      {hint && <span className="text-[11px] text-muted">{hint}</span>}
    </label>
  );
}

interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  hint?: string;
  error?: string;
  leading?: ReactNode;
}

export function Input({ label, hint, error, leading, id, className = "", ...props }: InputProps) {
  const inputId = id ?? props.name;
  return (
    <div className={className}>
      {label && (
        <Label htmlFor={inputId} hint={hint}>
          {label}
        </Label>
      )}
      <div className="relative">
        {leading && (
          <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted">
            {leading}
          </span>
        )}
        <input
          id={inputId}
          className={`${fieldBase} h-9 ${leading ? "pl-9" : ""} ${
            error ? "border-[rgba(255,107,107,0.5)]" : ""
          }`}
          {...props}
        />
      </div>
      {error && <p className="mt-1 text-[11px] text-[var(--danger)]">{error}</p>}
    </div>
  );
}

interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
  hint?: string;
  className?: string;
}

export function Select({ label, hint, id, className = "", children, ...props }: SelectProps) {
  const selectId = id ?? props.name;
  return (
    <div className={className}>
      {label && (
        <Label htmlFor={selectId} hint={hint}>
          {label}
        </Label>
      )}
      <select id={selectId} className={`${fieldBase} h-9 pr-8`} {...props}>
        {children}
      </select>
    </div>
  );
}

interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  hint?: string;
  className?: string;
}

export function Textarea({ label, hint, id, className = "", ...props }: TextareaProps) {
  const textareaId = id ?? props.name;
  return (
    <div className={className}>
      {label && (
        <Label htmlFor={textareaId} hint={hint}>
          {label}
        </Label>
      )}
      <textarea id={textareaId} className={`${fieldBase} min-h-[90px] py-2.5`} {...props} />
    </div>
  );
}

export function Toggle({
  checked,
  onChange,
  label,
  description,
  disabled,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  label: string;
  description?: string;
  disabled?: boolean;
}) {
  return (
    <div className="flex items-start justify-between gap-4 py-2">
      <div>
        <p className="text-xs font-medium text-ink">{label}</p>
        {description && <p className="mt-0.5 text-[11px] text-muted">{description}</p>}
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={label}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`relative mt-0.5 h-5 w-9 shrink-0 rounded-full border transition-colors disabled:opacity-40 ${
          checked
            ? "border-[var(--accent-border)] bg-accent-soft"
            : "border-line bg-[var(--bg-deep)]"
        }`}
      >
        <span
          className={`absolute top-0.5 h-3.5 w-3.5 rounded-full transition-all ${
            checked ? "left-[18px] bg-accent" : "left-0.5 bg-[var(--text-dim)]"
          }`}
        />
      </button>
    </div>
  );
}
