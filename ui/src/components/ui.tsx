/** Minimal shadcn-style primitives on the app's semantic tokens. */
import { clsx } from "clsx";
import { Loader2 } from "lucide-react";
import type {
  ButtonHTMLAttributes,
  HTMLAttributes,
  InputHTMLAttributes,
  LabelHTMLAttributes,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";

export function Button({
  variant = "secondary",
  busy = false,
  className,
  children,
  disabled,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; busy?: boolean }) {
  const styles: Record<Variant, string> = {
    primary:
      "bg-primary text-on-primary hover:bg-primary-strong border-transparent font-medium",
    secondary: "bg-surface-2 hover:bg-line border-line",
    ghost: "bg-transparent hover:bg-surface-2 border-transparent",
    danger: "bg-transparent text-danger hover:bg-danger/10 border-transparent",
  };
  return (
    <button
      className={clsx(
        "inline-flex h-9 min-w-9 cursor-pointer items-center justify-center gap-2 rounded-lg border px-3.5 text-sm transition-colors duration-150",
        "disabled:cursor-not-allowed disabled:opacity-50",
        styles[variant],
        className,
      )}
      disabled={disabled || busy}
      {...props}
    >
      {busy && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function Card({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={clsx("rounded-xl border border-line bg-surface p-4", className)}
      {...props}
    />
  );
}

export function Input({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={clsx(
        "h-9 w-full rounded-lg border border-line bg-surface-2 px-3 text-sm",
        "placeholder:text-ink-muted",
        className,
      )}
      {...props}
    />
  );
}

export function Textarea({
  className,
  ...props
}: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={clsx(
        "w-full rounded-lg border border-line bg-surface-2 px-3 py-2 text-sm",
        "placeholder:text-ink-muted",
        className,
      )}
      {...props}
    />
  );
}

export function Select({
  className,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={clsx(
        "h-9 w-full cursor-pointer rounded-lg border border-line bg-surface-2 px-2.5 text-sm",
        className,
      )}
      {...props}
    />
  );
}

export function Label({ className, ...props }: LabelHTMLAttributes<HTMLLabelElement>) {
  return (
    <label
      className={clsx("mb-1.5 block text-xs font-medium text-ink-muted", className)}
      {...props}
    />
  );
}

export function Badge({
  tone = "neutral",
  className,
  ...props
}: HTMLAttributes<HTMLSpanElement> & { tone?: "neutral" | "primary" | "accent" }) {
  const tones = {
    neutral: "bg-surface-2 text-ink-muted",
    primary: "bg-primary/15 text-primary-strong",
    accent: "bg-accent/15 text-accent",
  };
  return (
    <span
      className={clsx(
        "inline-flex items-center rounded-md px-1.5 py-0.5 text-[11px] font-medium",
        tones[tone],
        className,
      )}
      {...props}
    />
  );
}

export function EmptyState({
  title,
  hint,
}: {
  title: string;
  hint?: string;
}) {
  return (
    <div className="flex flex-col items-center gap-1 rounded-xl border border-dashed border-line py-10 text-center">
      <p className="text-sm text-ink-muted">{title}</p>
      {hint && <p className="text-xs text-ink-muted/70">{hint}</p>}
    </div>
  );
}

export function SectionTitle({ className, ...props }: HTMLAttributes<HTMLHeadingElement>) {
  return (
    <h2
      className={clsx("mb-3 font-display text-base font-semibold tracking-tight", className)}
      {...props}
    />
  );
}
