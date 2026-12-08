"use client";
import * as M from "@radix-ui/react-dropdown-menu";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Bell, BookOpenText, ChevronsLeft, ChevronsRight, Database, FileText, FlaskConical, Gauge, GitBranch, LogOut, Menu, Network, Radar, Search, Settings, SlidersHorizontal, Waypoints } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api";
import { ago, cn } from "@/lib/utils";
import type { Overview } from "@/types";

const NAV = [
  ["/", "Overview", Gauge], ["/signals", "Signal Intelligence", Radar], ["/documents", "Documents", FileText], ["/research", "Regulatory Research", BookOpenText], ["/graph", "Knowledge Graph", Network],
  ["/retrieval", "Retrieval Lab", SlidersHorizontal], ["/evaluation", "Evaluation", Activity], ["/traces", "Decision Traces", GitBranch], ["/sources", "Data Sources", Database], ["/settings", "Settings", Settings],
] as const;

export function Logo({ compact }: { compact?: boolean }) {
  return (
    <span className="flex items-center gap-2.5">
      <svg viewBox="0 0 24 24" className="size-6 shrink-0" fill="none" stroke="var(--accent)" strokeWidth="1.8" aria-hidden><path d="M5 3v18M5 3h14M5 12h8M5 21h4" /><circle cx="17" cy="17" r="4" /></svg>
      {!compact && <span className="text-sm font-semibold tracking-[0.04em]">REGULENS <span className="font-normal text-accent">AI</span></span>}
    </span>
  );
}

function GlobalSearch() {
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLInputElement>(null);
  const router = useRouter();
  useEffect(() => { const t = setTimeout(() => setTerm(q.trim()), 200); return () => clearTimeout(t); }, [q]);
  useEffect(() => {
    const f = (e: KeyboardEvent) => { if ((e.metaKey || e.ctrlKey) && e.key === "k") { e.preventDefault(); ref.current?.focus(); } };
    addEventListener("keydown", f);
    return () => removeEventListener("keydown", f);
  }, []);
  type R = { id: string; title: string; sub: string | null };
  const res = useQuery({ queryKey: ["search", term], queryFn: () => api<Record<"signals" | "documents" | "entities", R[]>>(`/search?q=${encodeURIComponent(term)}`), enabled: term.length >= 2 });
  const go = (h: string) => { router.push(h); setOpen(false); setQ(""); ref.current?.blur(); };
  const groups = res.data ? ([["Signals", res.data.signals, (r: R) => `/signals/${r.id}`], ["Documents", res.data.documents, (r: R) => `/documents/${r.id}`], ["Entities", res.data.entities, (r: R) => `/graph?entity=${r.id}`]] as const).filter((g) => g[1].length) : [];
  return (
    <div className="relative w-full max-w-md" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false); }}>
      <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-2" />
      <input ref={ref} value={q} onChange={(e) => { setQ(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)} aria-label="Search everything" placeholder="Search signals, documents, facilities"
        onKeyDown={(e) => { if (e.key === "Escape") { setOpen(false); ref.current?.blur(); } if (e.key === "Enter" && q.trim()) go(`/signals?q=${encodeURIComponent(q.trim())}`); }}
        className="h-9 w-full rounded-md border bg-surface pr-12 pl-9 text-[13px] placeholder:text-ink-2/80" />
      <kbd className="absolute top-1/2 right-3 hidden -translate-y-1/2 font-mono text-[11px] text-ink-2 sm:block">⌘K</kbd>
      {open && term.length >= 2 && res.data && (
        <div className="absolute inset-x-0 top-11 z-40 max-h-96 overflow-y-auto rounded-md border bg-elevated py-2 shadow-2xl">
          {!groups.length && <p className="px-4 py-3 text-[13px] text-ink-2">No matches. Press Enter to search all signals.</p>}
          {groups.map(([name, rows, href]) => (
            <div key={name}><p className="px-4 pt-2 pb-1 text-xs text-ink-2">{name}</p>{rows.map((r) => <button key={r.id} onClick={() => go(href(r))} className="block w-full px-4 py-1.5 text-left hover:bg-line/50 focus-visible:bg-line/50"><span className="block truncate text-[13px]">{r.title}</span>{r.sub && <span className="block truncate text-xs text-ink-2">{r.sub}</span>}</button>)}</div>
          ))}
        </div>
      )}
    </div>
  );
}

const menu = "z-50 rounded-md border bg-elevated p-1.5 shadow-2xl";

function Notifications() {
  const q = useQuery({ queryKey: ["notifications"], queryFn: () => api<{ kind: string; title: string; detail: string; href: string; at: string }[]>("/notifications"), refetchInterval: 60_000 });
  const n = q.data?.length ?? 0;
  return (
    <M.Root>
      <M.Trigger aria-label={`Notifications (${n})`} className="relative grid size-9 place-items-center rounded-md text-ink-2 hover:bg-elevated hover:text-ink"><Bell className="size-4" />{n > 0 && <span className="absolute top-1.5 right-1.5 size-2 rounded-full bg-accent ring-2 ring-bg" />}</M.Trigger>
      <M.Portal><M.Content align="end" sideOffset={6} className={cn(menu, "max-h-96 w-80 overflow-y-auto")}>
        {!n && <p className="px-3 py-4 text-[13px] text-ink-2">Nothing needs your attention.</p>}
        {q.data?.map((x, i) => <M.Item key={i} asChild><Link href={x.href} className="block rounded px-3 py-2 outline-none data-[highlighted]:bg-line/50"><span className="block truncate text-[13px]">{x.title}</span><span className={cn("text-xs", x.kind === "failed" ? "text-danger" : "text-ink-2")}>{x.detail}</span></Link></M.Item>)}
      </M.Content></M.Portal>
    </M.Root>
  );
}

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const { me, error } = useSession();
  const qc = useQueryClient();
  const [small, setSmall] = useState(false);
  const [drawer, setDrawer] = useState(false);
  useEffect(() => { setSmall(localStorage.getItem("sidebar") === "small"); }, []);
  useEffect(() => setDrawer(false), [path]);
  const ov = useQuery({ queryKey: ["overview"], queryFn: () => api<Overview>("/overview"), enabled: !!me });
  const toggle = () => { setSmall((s) => { localStorage.setItem("sidebar", s ? "full" : "small"); return !s; }); };
  const compact = small && !drawer;

  if (error && !me) return <div className="grid min-h-screen place-items-center p-6 text-center"><div><p className="font-medium">REGULENS cannot reach its server</p><p className="mt-1 text-ink-2">{error.message}</p><button className="mt-4 text-accent" onClick={() => location.reload()}>Reload</button></div></div>;
  if (!me) return <div className="grid min-h-screen place-items-center"><Logo /></div>;

  const synced = ov.data?.last_sync;
  const demo = (ov.data?.origins?.synthetic ?? 0) > 0;
  return (
    <div className="flex min-h-screen">
      {drawer && <button aria-label="Close menu" className="fixed inset-0 z-30 bg-black/60 lg:hidden" onClick={() => setDrawer(false)} />}
      <aside className={cn("fixed inset-y-0 left-0 z-40 flex flex-col border-r bg-surface transition-[width,transform] lg:sticky lg:top-0 lg:h-screen lg:translate-x-0", compact ? "w-16" : "w-60", drawer ? "translate-x-0" : "-translate-x-full")}>
        <Link href="/" aria-label="REGULENS AI overview" className={cn("flex h-15 items-center", compact ? "justify-center" : "px-5")}><Logo compact={compact} /></Link>
        <nav aria-label="Main" className="flex-1 space-y-0.5 overflow-y-auto px-2.5 py-2">
          {NAV.map(([href, label, I], i) => {
            const on = href === "/" ? path === "/" : path.startsWith(href);
            return (
              <div key={href} className={cn((i === 5 || i === 8) && "mt-2 border-t pt-2")}>
                <Link href={href} title={compact ? label : undefined} aria-label={label} aria-current={on ? "page" : undefined} className={cn("flex h-9 items-center gap-3 rounded-md text-[13px] transition-colors", compact ? "justify-center" : "px-3", on ? "bg-elevated text-ink" : "text-ink-2 hover:bg-surface-2 hover:text-ink")}>
                  <I className={cn("size-4 shrink-0", on && "text-accent")} />{!compact && label}
                </Link>
              </div>
            );
          })}
        </nav>
        <button onClick={toggle} aria-label={small ? "Expand sidebar" : "Collapse sidebar"} className={cn("hidden h-12 items-center gap-3 border-t text-xs text-ink-2 hover:text-ink lg:flex", compact ? "justify-center" : "px-5.5")}>{small ? <ChevronsRight className="size-4" /> : <><ChevronsLeft className="size-4" />Collapse</>}</button>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-15 items-center gap-3 border-b bg-bg/95 px-4 backdrop-blur lg:px-8">
          <button aria-label="Open menu" onClick={() => setDrawer(true)} className="grid size-9 shrink-0 place-items-center text-ink-2 lg:hidden"><Menu className="size-5" /></button>
          <GlobalSearch />
          <div className="ml-auto flex shrink-0 items-center gap-2">
            <Link href="/sources" className="hidden items-center gap-2 rounded-md px-2.5 py-1.5 text-xs text-ink-2 hover:bg-elevated hover:text-ink xl:flex"><Waypoints className={cn("size-3.5", synced && "text-success")} />{synced ? `Sources synced ${ago(synced)}` : "Sources never synced"}</Link>
            <span className="hidden max-w-52 truncate border-l pl-3 text-xs text-ink-2 md:block" title="Workspace">{me.workspace}</span>
            <Notifications />
            <M.Root>
              <M.Trigger aria-label="Account" className="grid size-8 place-items-center rounded-full border bg-elevated text-xs">{me.name.split(" ").map((w) => w[0]).slice(0, 2).join("")}</M.Trigger>
              <M.Portal><M.Content align="end" sideOffset={6} className={cn(menu, "w-56")}>
                <div className="border-b px-3 pt-1 pb-2.5"><p className="text-[13px]">{me.name}</p><p className="truncate text-xs text-ink-2">{me.email}</p><p className="mt-1 text-xs text-ink-2">Role: {me.role}</p></div>
                <M.Item onSelect={async () => { await api("/auth/logout", { method: "POST" }); qc.clear(); location.assign("/login"); }} className="mt-1 flex items-center gap-2.5 rounded px-3 py-2 text-[13px] outline-none data-[highlighted]:bg-line/50"><LogOut className="size-4" />Sign out</M.Item>
              </M.Content></M.Portal>
            </M.Root>
          </div>
        </header>
        {demo && path === "/" && <div className="flex items-center gap-2 border-b bg-warning/5 px-4 py-2 text-xs text-warning lg:px-8"><FlaskConical className="size-3.5 shrink-0" />This workspace contains synthetic demonstration documents. The companies, agencies and permits in them are fictional.</div>}
        <main className="mx-auto w-full max-w-[1520px] flex-1 p-4 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
