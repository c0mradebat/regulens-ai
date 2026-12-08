"use client";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ChevronRight } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { RunStatus } from "@/components/badges";
import { Badge, Load, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { cn, fmtMs, fmtTime, words } from "@/lib/utils";
import type { Stage, Trace } from "@/types";

const BAR: Record<string, string> = { ok: "var(--series-1)", skipped: "#5b6b7c", warning: "var(--warning)", failed: "var(--danger)" };
type Sel = Record<string, { heading: string; node_id: string; score: number; page: number; why: string }[]>;

function Value({ v }: { v: unknown }) {
  if (v === null || v === undefined || v === "") return <span className="text-ink-2">none</span>;
  if (Array.isArray(v)) { if (!v.length) return <span className="text-ink-2">none</span>; return <ul className="space-y-1">{v.map((x, i) => <li key={i}>{typeof x === "object" ? <Value v={x} /> : String(x)}</li>)}</ul>; }
  if (typeof v === "object") return <dl className="space-y-1">{Object.entries(v).map(([k, x]) => <div key={k} className="grid grid-cols-[130px_1fr] gap-3"><dt className="text-ink-2">{words(k)}</dt><dd className="min-w-0 break-words"><Value v={x} /></dd></div>)}</dl>;
  return <>{String(v)}</>;
}

function Output({ s }: { s: Stage }) {
  const { selected, misses, ...rest } = s.outputs as { selected?: Sel; misses?: string[] };
  return (
    <div className="space-y-4 text-[13px]">
      {s.error && <p className="rounded border border-danger/40 bg-danger/5 px-3 py-2 text-danger">{s.error}</p>}
      {selected && <div><p className="mb-2 text-xs text-ink-2">Sections selected as evidence</p><div className="space-y-3">{Object.entries(selected).map(([c, ms]) => <div key={c}><p className="font-mono text-xs text-accent">{c}</p>{ms.map((m) => <div key={m.node_id} className="mt-1.5 border-l pl-3"><p className="flex justify-between gap-3"><span>{m.heading} <span className="text-ink-2">page {m.page}</span></span><span className="font-mono text-xs">{m.score}</span></p><p className="text-xs text-ink-2">{m.why}</p></div>)}</div>)}</div></div>}
      {misses && misses.length > 0 && <div><p className="mb-1.5 text-xs text-ink-2">Retrieval misses: no section matched these categories</p><div className="flex flex-wrap gap-1">{misses.map((m) => <Badge key={m}>{m}</Badge>)}</div></div>}
      {Object.keys(s.inputs).length > 0 && <div><p className="mb-1.5 text-xs text-ink-2">Inputs</p><Value v={s.inputs} /></div>}
      {Object.keys(rest).length > 0 && <div><p className="mb-1.5 text-xs text-ink-2">Outputs</p><Value v={rest} /></div>}
      <p className="text-xs text-ink-2">Started {new Date(s.started_at).toLocaleTimeString()}{s.provider && <>, ran on <span className="font-mono">{s.provider}</span></>}{s.tokens_in + s.tokens_out > 0 && `, ${s.tokens_in} tokens in, ${s.tokens_out} out, $${s.cost_usd.toFixed(4)}`}</p>
    </div>
  );
}

export function TraceDetail() {
  const { id } = useParams<{ id: string }>();
  const [open, setOpen] = useState<Set<string>>(new Set());
  const q = useQuery({ queryKey: ["trace", id], queryFn: () => api<Trace & { stages: Stage[] }>(`/traces/${id}`), refetchInterval: (x) => (x.state.data?.status === "running" ? 1500 : false) });
  return (
    <>
      <Link href="/traces" className="mb-4 inline-flex items-center gap-1.5 text-xs text-ink-2 hover:text-ink"><ArrowLeft className="size-3.5" />All traces</Link>
      <Load q={q}>{(t) => {
        const t0 = t.stages.length ? new Date(t.stages[0].started_at).getTime() : 0;
        const span = Math.max(1, ...t.stages.map((s) => new Date(s.started_at).getTime() - t0 + s.duration_ms));
        return (
          <>
            <PageHeader title={t.name} sub={<span className="flex flex-wrap items-center gap-3 text-[13px]"><RunStatus status={t.status} /><span>{fmtTime(t.created_at)}</span><span>{fmtMs(t.duration_ms)}</span><span className="font-mono text-xs">{t.id}</span>{t.document_id && <Link href={`/documents/${t.document_id}`} className="text-accent hover:underline">Open document</Link>}</span>} />
            {t.error && <p role="alert" className="mb-4 rounded-md border border-danger/40 bg-danger/5 px-4 py-3 text-[13px]">{t.error}</p>}
            <ol className="divide-y overflow-hidden rounded-lg border bg-surface">{t.stages.map((s) => { const on = open.has(s.id) || s.status === "failed"; return (
              <li key={s.id}>
                <button aria-expanded={on} onClick={() => setOpen((o) => { const n = new Set(o); if (n.has(s.id)) n.delete(s.id); else n.add(s.id); return n; })} className="grid w-full grid-cols-[16px_minmax(120px,190px)_1fr_auto] items-center gap-3 px-4 py-3 text-left hover:bg-surface-2">
                  <ChevronRight className={cn("size-4 text-ink-2 transition-transform", on && "rotate-90")} /><span className="truncate text-[13px]">{words(s.stage)}</span>
                  <span className="relative hidden h-2 sm:block"><span className="absolute inset-y-0 rounded-sm" style={{ left: `${((new Date(s.started_at).getTime() - t0) / span) * 100}%`, width: `max(3px, ${(s.duration_ms / span) * 100}%)`, background: BAR[s.status] }} /></span>
                  <span className="col-start-4 flex items-center gap-3"><span className="font-mono text-xs text-ink-2">{fmtMs(s.duration_ms)}</span>{s.status !== "ok" && <RunStatus status={s.status} />}</span>
                </button>
                {on && <div className="border-t bg-bg/40 px-5 py-4 sm:pl-12"><Output s={s} /></div>}
              </li>); })}</ol>
          </>
        );
      }}</Load>
    </>
  );
}
