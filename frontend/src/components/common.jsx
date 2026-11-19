import { AlertCircle, Inbox, Loader2 } from "lucide-react";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { PRIORITY_TONE, STATUS_TONE } from "@/lib/fmt";
import { cn } from "@/lib/utils";

export function Chip({ tone = "neutral", children, plain = false, className = "", ...rest }) {
  return (
    <span className={cn("chip", `tone-${tone}`, plain && "chip-plain", className)} {...rest}>
      {children}
    </span>
  );
}

export const StatusChip = ({ status, label, ...rest }) => (
  <Chip tone={STATUS_TONE[status] || "neutral"} {...rest}>
    {label}
  </Chip>
);

export const PriorityChip = ({ priority, label, ...rest }) => (
  <Chip tone={PRIORITY_TONE[priority] || "neutral"} plain className="uppercase tracking-wide text-[10px]" {...rest}>
    {label}
  </Chip>
);

export const DemoBadge = ({ show = true, className = "" }) =>
  show ? (
    <span data-testid="demo-badge" className={cn("rounded-md border border-dashed border-[var(--c-warning)] px-1.5 py-px text-[10px] font-bold uppercase tracking-wider text-[var(--c-warning)]", className)}>
      Demo
    </span>
  ) : null;

export function PageHeader({ title, subtitle, actions, children }) {
  return (
    <div className="mb-6 flex flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <h1 data-testid="page-title" className="text-2xl font-bold tracking-tight">
            {title}
          </h1>
          {subtitle ? <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p> : null}
        </div>
        {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
      </div>
      {children}
    </div>
  );
}

export function Card({ title, action, children, className = "", bodyClass = "p-5", testId }) {
  return (
    <section data-testid={testId} className={cn("fp-card fade-up", className)}>
      {title ? (
        <header className="flex items-center justify-between gap-3 border-b border-border px-5 py-3.5">
          <h2 className="text-sm font-semibold">{title}</h2>
          {action}
        </header>
      ) : null}
      <div className={bodyClass}>{children}</div>
    </section>
  );
}

export function Empty({ title = "Nothing here yet", hint, icon: Icon = Inbox, testId = "empty-state" }) {
  return (
    <div data-testid={testId} className="flex flex-col items-center justify-center gap-2 px-6 py-12 text-center">
      <span className="mb-1 flex h-11 w-11 items-center justify-center rounded-full bg-muted text-muted-foreground">
        <Icon className="h-5 w-5" />
      </span>
      <p className="text-sm font-semibold">{title}</p>
      {hint ? <p className="max-w-sm text-sm text-muted-foreground">{hint}</p> : null}
    </div>
  );
}

export function Loading({ rows = 5 }) {
  return (
    <div data-testid="loading-state" className="space-y-2 p-4">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="h-10 animate-pulse rounded-lg bg-muted" style={{ opacity: 1 - i * 0.12 }} />
      ))}
    </div>
  );
}

export function Spinner({ className = "h-4 w-4" }) {
  return <Loader2 className={cn("animate-spin", className)} />;
}

export function ErrorBox({ error, onRetry, testId = "error-state" }) {
  if (!error) return null;
  return (
    <div data-testid={testId} role="alert" className="tone-error flex items-start gap-2 rounded-lg px-4 py-3 text-sm font-medium">
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
      <span className="flex-1">{error.message || String(error)}</span>
      {onRetry ? (
        <button className="underline underline-offset-2" onClick={onRetry} data-testid="error-retry-button">
          Retry
        </button>
      ) : null}
    </div>
  );
}

export function Banner({ tone = "warning", children, testId }) {
  return (
    <div data-testid={testId} className={cn(`tone-${tone}`, "rounded-lg px-4 py-2.5 text-sm font-medium")}>
      {children}
    </div>
  );
}

export function Field({ label, htmlFor, error, hint, children, className = "" }) {
  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      {label ? (
        <label htmlFor={htmlFor} className="text-xs font-semibold text-muted-foreground">
          {label}
        </label>
      ) : null}
      {children}
      {error ? (
        <p className="text-xs font-medium text-[var(--c-error)]" data-testid={`${htmlFor}-error`}>
          {error}
        </p>
      ) : hint ? (
        <p className="text-xs text-muted-foreground">{hint}</p>
      ) : null}
    </div>
  );
}

export function Select({ value, onChange, options, placeholder, className = "", ...rest }) {
  return (
    <select value={value ?? ""} onChange={(e) => onChange(e.target.value)} className={cn("fp-input pr-8", className)} {...rest}>
      {placeholder !== undefined ? <option value="">{placeholder}</option> : null}
      {options.map(([v, l]) => (
        <option key={v} value={v}>
          {l}
        </option>
      ))}
    </select>
  );
}

export function Segmented({ value, onChange, options, testId, size = "md" }) {
  return (
    <div role="tablist" data-testid={testId} className="inline-flex rounded-lg border border-border bg-muted/60 p-0.5">
      {options.map(([v, l]) => (
        <button
          key={v}
          role="tab"
          aria-selected={value === v}
          data-testid={`${testId}-${v}`}
          onClick={() => onChange(v)}
          className={cn(
            "rounded-md font-semibold transition-all",
            size === "sm" ? "px-2.5 py-1 text-xs" : "px-3 py-1.5 text-sm",
            value === v ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground",
          )}
        >
          {l}
        </button>
      ))}
    </div>
  );
}

export function Modal({ open, onOpenChange, title, description, children, footer, className = "", testId }) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent data-testid={testId} className={cn("max-h-[90vh] overflow-y-auto sm:max-w-lg [&>*]:min-w-0", className)}>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          {description ? <DialogDescription>{description}</DialogDescription> : null}
        </DialogHeader>
        {children}
        {footer ? <DialogFooter className="gap-2">{footer}</DialogFooter> : null}
      </DialogContent>
    </Dialog>
  );
}

export function Kv({ label, children, testId }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">{label}</span>
      <span data-testid={testId} className="text-sm">
        {children ?? "—"}
      </span>
    </div>
  );
}

export function Avatar({ name = "", className = "" }) {
  const initials = name
    .split(" ")
    .map((p) => p[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
  return (
    <span className={cn("flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-secondary text-[11px] font-bold text-secondary-foreground", className)}>
      {initials}
    </span>
  );
}
