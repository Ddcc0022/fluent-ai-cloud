import { cloneElement, isValidElement, type ReactElement, type ReactNode } from "react";

/** The four coloured plates used by the brand without tying a studio to icons. */
export type ProgressTone = "mint" | "coral" | "sun" | "lilac" | "sky";

export function StoreBadge({ children, tone = "mint", className = "" }: {
  children: ReactNode;
  tone?: ProgressTone;
  className?: string;
}) {
  return <span className={`ui-badge ui-tone-${tone} ${className}`}><span aria-hidden="true" />{children}</span>;
}

export function StoreButton({ children, className = "", variant = "primary", ...props }:
  React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "quiet" }) {
  return <button {...props} className={`ui-button ui-button-${variant} ${className}`}>{children}</button>;
}

export function StoreMeter({ value, maximum = 100, label, tone = "mint", id }: {
  value: number; maximum?: number; label: string; tone?: ProgressTone; id?: string;
}) {
  const safeMaximum = Math.max(1, Number.isFinite(maximum) ? maximum : 1);
  const safeValue = Math.min(safeMaximum, Math.max(0, Number.isFinite(value) ? value : 0));
  return (
    <div className="ui-meter" data-tone={tone}>
      <div id={id} role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={safeMaximum} aria-valuenow={safeValue}>
        <span style={{ width: `${(safeValue / safeMaximum) * 100}%` }} />
      </div>
    </div>
  );
}

export function StoreStep({ current, total, label }: { current: number; total: number; label: string }) {
  const safeTotal = Math.max(1, total);
  const safeCurrent = Math.min(safeTotal, Math.max(0, current));
  const dots = Array.from({ length: Math.min(safeTotal, 14) }, (_, index) => index < safeCurrent);
  return (
    <div className="ui-steps">
      <div className="ui-steps-heading"><span>{label}</span><span className="ui-numeric">{safeCurrent} / {safeTotal}</span></div>
      <div className="ui-dots" aria-hidden="true">{dots.map((done, index) => <span key={index} data-done={done || undefined} />)}</div>
    </div>
  );
}

export function ServiceNotice({ eyebrow, title, children, className = "" }: {
  eyebrow: string; title: string; children: ReactNode; className?: string;
}) {
  return (
    <aside className={`ui-notice ${className}`} aria-label={title}>
      <span className="ui-notice-mark" aria-hidden="true"><svg width="19" height="19" viewBox="0 0 20 20" fill="none"><path d="M10 2.8 17 6v4.3c0 3.8-2.9 6-7 7-4.1-1-7-3.2-7-7V6l7-3.2Z" stroke="currentColor" strokeWidth="1.7" /><path d="m7 10 2 2 4-4" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" /></svg></span>
      <div><span className="ui-notice-eyebrow">{eyebrow}</span><p className="ui-notice-title">{title}</p><p className="ui-notice-copy">{children}</p></div>
    </aside>
  );
}

export function FormField({ label, hint, error, children, name, required = true }: {
  label: string; hint?: string; error?: string; children: ReactNode; name: string; required?: boolean;
}) {
  const hintId = `${name}-hint`;
  const errorId = `${name}-error`;
  const descriptionIds = [hint ? hintId : "", error ? errorId : ""].filter(Boolean).join(" ");
  const originalElement = isValidElement(children) ? children as ReactElement<{ "aria-describedby"?: string; required?: boolean }> : null;
  const control = originalElement
    ? cloneElement(originalElement, {
        "aria-describedby": [descriptionIds, originalElement.props["aria-describedby"]]
          .filter(Boolean).join(" ") || undefined,
        required,
      })
    : children;
  return (
    <div className="ui-field">
      <label htmlFor={name}>{label}</label>
      {control}
      {hint && <p id={hintId} className="ui-field-hint">{hint}</p>}
      {error && <p id={errorId} className="ui-field-error" role="alert">{error}</p>}
    </div>
  );
}
