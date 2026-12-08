"use client";
// shadcn/ui-style primitives on Radix, themed through the CSS variables in globals.css.
import * as D from "@radix-ui/react-dialog";
import { Slot } from "@radix-ui/react-slot";
import * as T from "@radix-ui/react-tabs";
import { cva, type VariantProps } from "class-variance-authority";
import { CircleAlert, Loader2, X } from "lucide-react";
import { cn } from "@/lib/utils";

const button = cva("inline-flex items-center justify-center gap-2 rounded-md font-medium whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-45 [&_svg]:size-4 [&_svg]:shrink-0", {
  variants: {
    variant: {
      primary: "bg-accent text-[#08222a] hover:bg-[#a5e2f0]",
      outline: "border bg-surface-2 text-ink hover:bg-elevated",
      ghost: "text-ink-2 hover:bg-elevated hover:text-ink",
      danger: "border border-danger/40 bg-danger/10 text-danger hover:bg-danger/20",
    },
    size: { md: "h-9 px-3.5 text-[13px]", sm: "h-7.5 px-2.5 text-xs [&_svg]:size-3.5", icon: "size-9" },
  },
  defaultVariants: { variant: "outline", size: "md" },
});
export function Button({ className, variant, size, asChild, loading, children, ...p }: React.ComponentProps<"button"> & VariantProps<typeof button> & { asChild?: boolean; loading?: boolean }) {
  const cls = cn(button({ variant, size }), className);
  if (asChild) return <Slot className={cls} {...p}>{children}</Slot>;
  return <button type="button" className={cls} {...p} disabled={p.disabled || loading}>{loading && <Loader2 className="animate-spin" />}{children}</button>;
}

export function Panel({ className, title, hint, action, children, flush }: { className?: string; title?: React.ReactNode; hint?: React.ReactNode; action?: React.ReactNode; children: React.ReactNode; flush?: boolean }) {
  return (
    <section className={cn("min-w-0 rounded-lg border bg-surface", className)}>
      {title && (
        <header className="flex items-start justify-between gap-3 px-5 pt-4 pb-3">
          <div className="min-w-0"><h2 className="text-[13px] font-medium">{title}</h2>{hint && <p className="mt-0.5 text-xs text-ink-2">{hint}</p>}</div>
          {action}
        </header>
      )}
      <div className={cn(!flush && (title ? "px-5 pb-5" : "p-5"))}>{children}</div>
    </section>
  );
}

export function PageHeader({ title, sub, children }: { title: React.ReactNode; sub?: React.ReactNode; children?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0"><h1 className="text-[22px] leading-tight font-semibold tracking-[-0.015em]">{title}</h1>{sub && <p className="mt-1.5 max-w-[70ch] text-ink-2">{sub}</p>}</div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  );
}

const field = "h-9 rounded-md border bg-surface-2 px-3 text-[13px] text-ink placeholder:text-ink-2/70 hover:border-[#34465a] disabled:opacity-50";
export const Input = ({ className, ...p }: React.ComponentProps<"input">) => <input className={cn(field, className)} {...p} />;
export const Textarea = ({ className, ...p }: React.ComponentProps<"textarea">) => <textarea className={cn(field, "h-auto py-2 leading-normal", className)} {...p} />;
export const Select = ({ className, ...p }: React.ComponentProps<"select">) => <select className={cn(field, "pr-7", className)} {...p} />;
export function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return <label className="flex min-w-0 flex-col gap-1.5 text-xs text-ink-2"><span>{label}</span>{children}{hint && <span className="text-[11px] opacity-80">{hint}</span>}</label>;
}

const tones = { neutral: "border-line text-ink-2", accent: "border-accent/35 text-accent", warning: "border-warning/40 text-warning", danger: "border-danger/45 text-danger", success: "border-success/40 text-success" };
export type Tone = keyof typeof tones;
export const Badge = ({ tone = "neutral", className, ...p }: React.ComponentProps<"span"> & { tone?: Tone }) => (
  <span className={cn("inline-flex h-5.5 items-center gap-1.5 rounded border px-1.5 text-[11.5px] leading-none whitespace-nowrap [&_svg]:size-3", tones[tone], className)} {...p} />
);

export const Skeleton = ({ className }: { className?: string }) => <div className={cn("animate-pulse rounded-md bg-elevated/60", className)} />;
export function Empty({ title, children, icon: I }: { title: string; children?: React.ReactNode; icon?: React.ComponentType<{ className?: string }> }) {
  return <div className="flex flex-col items-center gap-2 px-6 py-12 text-center">{I && <I className="mb-1 size-6 text-ink-2" />}<p className="font-medium">{title}</p>{children && <div className="max-w-[46ch] text-[13px] text-ink-2">{children}</div>}</div>;
}
export function ErrorNote({ error, retry }: { error: Error; retry?: () => void }) {
  return <div role="alert" className="flex items-center gap-3 rounded-lg border border-danger/40 bg-danger/5 px-4 py-3 text-[13px]"><CircleAlert className="size-4 text-danger" /><span className="flex-1">{error.message}</span>{retry && <Button size="sm" onClick={retry}>Try again</Button>}</div>;
}
/** Loading and error states for a query. */
export function Load<D>({ q, children, height = "h-64" }: { q: { data: D | undefined; error: Error | null; refetch: () => unknown }; children: (d: D) => React.ReactNode; height?: string }) {
  if (q.data !== undefined) return <>{children(q.data)}</>;
  if (q.error) return <ErrorNote error={q.error} retry={() => q.refetch()} />;
  return <Skeleton className={cn("w-full", height)} />;
}

export function Dialog({ open, onOpenChange, title, description, children, wide }: { open: boolean; onOpenChange: (o: boolean) => void; title: string; description?: string; children: React.ReactNode; wide?: boolean }) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-50 bg-black/60" />
        <D.Content {...(description ? {} : { "aria-describedby": undefined })} className={cn("fixed top-1/2 left-1/2 z-50 max-h-[88vh] w-[calc(100vw-2rem)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-lg border bg-surface p-6 shadow-2xl", wide ? "max-w-3xl" : "max-w-lg")}>
          <div className="mb-4 flex items-start justify-between gap-4">
            <div><D.Title className="text-base font-semibold">{title}</D.Title>{description && <D.Description className="mt-1 text-[13px] text-ink-2">{description}</D.Description>}</div>
            <D.Close aria-label="Close" className="text-ink-2 hover:text-ink"><X className="size-4" /></D.Close>
          </div>
          {children}
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}

export function Tabs({ tabs, value, onChange, children }: { tabs: { id: string; label: string }[]; value: string; onChange: (v: string) => void; children?: React.ReactNode }) {
  return (
    <T.Root value={value} onValueChange={onChange}>
      <T.List className="mb-5 flex gap-5 overflow-x-auto border-b">
        {tabs.map((t) => <T.Trigger key={t.id} value={t.id} className="-mb-px border-b-2 border-transparent pb-2.5 text-[13px] whitespace-nowrap text-ink-2 hover:text-ink data-[state=active]:border-accent data-[state=active]:text-ink">{t.label}</T.Trigger>)}
      </T.List>
      {children}
    </T.Root>
  );
}
export const TabBody = ({ id, children }: { id: string; children: React.ReactNode }) => <T.Content value={id}>{children}</T.Content>;

export function Facts({ rows }: { rows: [string, React.ReactNode][] }) {
  return <dl className="divide-y text-[13px]">{rows.map(([k, v]) => <div key={k} className="grid grid-cols-[minmax(96px,38%)_1fr] gap-3 py-2"><dt className="text-ink-2">{k}</dt><dd className="min-w-0 break-words">{v === null || v === undefined || v === "" ? <span className="text-ink-2">Not stated</span> : v}</dd></div>)}</dl>;
}
