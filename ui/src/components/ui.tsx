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
  pill = false,
  className,
  children,
  disabled,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: Variant;
  busy?: boolean;
  /** Full-rounded shape for hero/primary-action CTAs. */
  pill?: boolean;
}) {
  const styles: Record<Variant, string> = {
    primary:
      "bg-primary text-on-primary hover:bg-primary-strong border-transparent font-semibold shadow-pop",
    secondary: "bg-surface-2 hover:bg-line border-line font-medium",
    ghost: "bg-transparent hover:bg-surface-2 border-transparent font-medium",
    danger: "bg-transparent text-danger hover:bg-danger/10 border-transparent font-medium",
  };
  return (
    <button
      className={clsx(
        "inline-flex h-9 min-w-9 cursor-pointer items-center justify-center gap-2 border px-3.5 text-sm transition-all duration-150",
        "active:scale-[0.97]",
        "disabled:cursor-not-allowed disabled:opacity-50 disabled:active:scale-100",
        pill ? "rounded-full" : "rounded-lg",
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

export function Card({
  className,
  elevated = false,
  ...props
}: HTMLAttributes<HTMLDivElement> & { elevated?: boolean }) {
  return (
    <div
      className={clsx(
        "rounded-xl border border-line bg-surface p-4 shadow-card",
        elevated && "bg-surface-2",
        className,
      )}
      {...props}
    />
  );
}

const ICON_TILE_TONES = {
  neutral: "bg-surface-2 text-ink-muted group-hover:bg-line group-hover:text-ink",
  primary: "bg-primary/12 text-primary-strong group-hover:bg-primary group-hover:text-on-primary",
  accent: "bg-accent/12 text-accent group-hover:bg-accent group-hover:text-on-primary",
} as const;

/** Tinted icon-in-rounded-square used to badge a card by content type
 * (dictation vs. voice note vs. meeting). Pair with a `group` ancestor for
 * the hover fill-in. */
export function IconTile({
  icon: Icon,
  tone = "neutral",
  className,
}: {
  icon: typeof Loader2;
  tone?: keyof typeof ICON_TILE_TONES;
  className?: string;
}) {
  return (
    <div
      className={clsx(
        "flex size-10 shrink-0 items-center justify-center rounded-lg transition-colors duration-150",
        ICON_TILE_TONES[tone],
        className,
      )}
    >
      <Icon className="size-[18px]" aria-hidden />
    </div>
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
