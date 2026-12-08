"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUp, GitBranch, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Origin } from "@/components/badges";
import { Badge, Button, Select, type Tone } from "@/components/ui";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api";
import { ago, cn, words } from "@/lib/utils";
import type { Answer, Facets } from "@/types";

const ASK = ["Find facilities with recent capacity expansion approvals.", "Compare the last two permits for Port Linden.", "Identify significant environmental compliance changes.", "Which facilities have recorded repeated violations?", "Summarize the most important regulatory developments this month.", "What is the daily maximum copper limit at Outfall 001?"];
const TONE: Record<string, Tone> = { high: "success", moderate: "accent", low: "warning", insufficient: "danger" };
interface Msg { id: string; role: string; content: string; payload: Partial<Answer> }

export function Research() {
  const qc = useQueryClient();
  const { canEdit } = useSession();
  const [cid, setCid] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [juris, setJuris] = useState("");
  const [focus, setFocus] = useState<{ m: string; n: number } | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const convs = useQuery({ queryKey: ["conversations"], queryFn: () => api<{ id: string; title: string; updated_at: string }[]>("/research/conversations") });
  const conv = useQuery({ queryKey: ["conversation", cid], queryFn: () => api<{ messages: Msg[] }>(`/research/conversations/${cid}`), enabled: !!cid });
  const facets = useQuery({ queryKey: ["facets"], queryFn: () => api<Facets>("/signals/facets") });
  const ask = useMutation({
    mutationFn: (question: string) => api<Answer & { conversation_id: string }>("/research/query", { method: "POST", json: { question, conversation_id: cid, jurisdiction: juris || null } }),
    onSuccess: async (a) => { setText(""); setFocus(null); await qc.invalidateQueries({ queryKey: ["conversation", a.conversation_id] }); setCid(a.conversation_id); qc.invalidateQueries({ queryKey: ["conversations"] }); },
  });
  const del = useMutation({ mutationFn: (id: string) => api(`/research/conversations/${id}`, { method: "DELETE" }), onSuccess: (_, id) => { if (id === cid) setCid(null); qc.invalidateQueries({ queryKey: ["conversations"] }); } });
  const msgs = cid ? conv.data?.messages ?? [] : [];
  const answers = msgs.filter((m) => m.role === "assistant");
  const current = answers.find((m) => m.id === focus?.m) ?? answers.at(-1);
  useEffect(() => { [...(end.current?.parentElement?.querySelectorAll("h2") ?? [])].at(-1)?.scrollIntoView({ behavior: "smooth", block: "start" }); }, [msgs.length, ask.isPending]);
  useEffect(() => { if (focus) document.getElementById(`cite-${focus.n}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" }); }, [focus]);
  const submit = (t: string) => { if (t.trim().length > 2 && !ask.isPending) { setText(t); ask.mutate(t.trim()); } };
  const p = current?.payload;
  return (
    <div className="-m-4 grid lg:-m-8 lg:h-[calc(100vh-3.75rem)] lg:grid-cols-[230px_minmax(0,1fr)] xl:grid-cols-[230px_minmax(0,1fr)_400px]">
      <aside className="hidden min-h-0 flex-col border-r lg:flex">
        <div className="p-3"><Button className="w-full" onClick={() => { setCid(null); setFocus(null); }}><Plus />New inquiry</Button></div>
        <ul className="min-h-0 flex-1 space-y-0.5 overflow-y-auto px-2">{convs.data?.map((c) => <li key={c.id} className={cn("group flex items-center rounded-md", c.id === cid ? "bg-elevated" : "hover:bg-surface-2")}><button className="min-w-0 flex-1 px-3 py-2 text-left" onClick={() => { setCid(c.id); setFocus(null); }}><span className="block truncate text-[13px]">{c.title}</span><span className="text-xs text-ink-2">{ago(c.updated_at)}</span></button><button aria-label="Delete inquiry" className="p-2 text-ink-2 opacity-0 group-hover:opacity-100 hover:text-danger focus-visible:opacity-100" onClick={() => del.mutate(c.id)}><Trash2 className="size-3.5" /></button></li>)}</ul>
      </aside>
      <section className="flex min-h-[70vh] min-w-0 flex-col lg:min-h-0">
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-8 lg:px-10">
          <div className="mx-auto max-w-3xl">
            {!msgs.length && !ask.isPending && <><h1 className="text-[26px] leading-tight font-semibold tracking-[-0.02em]">What do you need to establish?</h1><p className="mt-2 max-w-[60ch] text-ink-2">Answers draw only on documents in this workspace. When the evidence falls short, you will be told so.</p><ul className="mt-8 divide-y border-y">{ASK.map((a) => <li key={a}><button disabled={!canEdit} onClick={() => submit(a)} className="w-full py-3 text-left hover:text-accent disabled:opacity-50">{a}</button></li>)}</ul></>}
            {msgs.map((m) => m.role === "user" ? <h2 key={m.id} className="mt-10 mb-4 scroll-mt-6 text-lg leading-snug font-medium first:mt-0">{m.content}</h2> : (
              <article key={m.id} data-testid="answer" className="border-l-2 border-line pl-5">
                <div className="mb-3 flex flex-wrap items-center gap-2"><Badge tone="accent">{m.payload.strategy_label}</Badge><Badge tone={TONE[m.payload.confidence ?? ""]}>{m.payload.sufficient ? `${words(m.payload.confidence!)} confidence` : "Insufficient evidence"}</Badge>{m.payload.trace_id && <Link href={`/traces/${m.payload.trace_id}`} className="inline-flex items-center gap-1 text-xs text-ink-2 hover:text-accent"><GitBranch className="size-3.5" />How this was answered</Link>}</div>
                {m.payload.sufficient ? <ul className="space-y-3 text-[15px] leading-relaxed">{m.payload.claims?.map((c, i) => <li key={i}>{c.text} {c.citations.map((n) => <button key={n} aria-label={`Show evidence ${n}`} onClick={() => setFocus({ m: m.id, n })} className={cn("mx-0.5 inline-grid size-5 place-items-center rounded border align-text-bottom font-mono text-[11px]", focus?.m === m.id && focus.n === n ? "border-accent bg-accent text-[#08222a]" : "text-accent hover:border-accent")}>{n}</button>)}</li>)}</ul> : <p className="text-[15px]">{m.content}</p>}
                {m.payload.limitations?.map((l) => <p key={l} className="mt-3 text-xs text-ink-2">{l}</p>)}
              </article>))}
            {ask.isPending && <><h2 className="mt-10 mb-4 text-lg font-medium">{ask.variables}</h2><p className="animate-pulse border-l-2 border-accent pl-5 text-ink-2">Searching and checking evidence…</p></>}
            <div ref={end} />
          </div>
        </div>
        <form className="border-t p-4 lg:px-10" onSubmit={(e) => { e.preventDefault(); submit(text); }}>
          <div className="mx-auto max-w-3xl rounded-lg border bg-surface focus-within:border-accent/60">
            <textarea aria-label="Research question" disabled={!canEdit} rows={2} value={text} placeholder={canEdit ? "Ask about facilities, permits or changes" : "Viewers can read inquiries but not start them"} className="w-full resize-none bg-transparent px-4 pt-3 outline-none placeholder:text-ink-2" onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(text); } }} />
            <div className="flex items-center justify-between gap-2 px-2.5 pb-2.5"><Select aria-label="Limit to jurisdiction" className="h-8 text-xs" value={juris} onChange={(e) => setJuris(e.target.value)}><option value="">All jurisdictions</option>{facets.data?.jurisdictions.map((j) => <option key={j}>{j}</option>)}</Select><Button type="submit" variant="primary" size="sm" aria-label="Ask" loading={ask.isPending} disabled={text.trim().length < 3 || !canEdit}><ArrowUp />Ask</Button></div>
          </div>
        </form>
      </section>
      <aside aria-label="Evidence" className="min-h-0 overflow-y-auto border-t bg-surface p-5 lg:col-span-2 xl:col-span-1 xl:border-t-0 xl:border-l">
        <h2 className="text-[13px] font-medium">Evidence</h2>
        {!p?.retrieved?.length && <p className="mt-2 text-[13px] text-ink-2">Passages and their source pages appear here with each answer.</p>}
        <ul className="mt-4 space-y-3">{p?.citations?.map((c) => <li key={c.n} id={`cite-${c.n}`} className={cn("rounded-md border p-3.5", focus?.n === c.n && "border-accent/60 bg-surface-2")}><div className="flex items-start gap-2.5"><span className="grid size-5 shrink-0 place-items-center rounded border font-mono text-[11px] text-accent">{c.n}</span><div className="min-w-0"><Link href={`/documents/${c.document_id}?page=${c.page}&quote=${encodeURIComponent(c.quote.split("\n")[0].slice(0, 800))}`} className="text-[13px] leading-snug hover:text-accent">{c.document_title}</Link><p className="mt-0.5 text-xs text-ink-2">Page {c.page}{c.section_path.length > 1 && `, ${c.section_path.slice(1).join(" › ")}`}</p></div></div><blockquote className="mt-2.5 text-[13px] leading-relaxed text-ink-2">“{c.quote}”</blockquote><div className="mt-2.5 flex items-center gap-2"><Origin origin={c.origin} />{c.signal_id && <Link href={`/signals/${c.signal_id}`} className="text-xs text-accent hover:underline">View signal</Link>}</div></li>)}</ul>
        {p?.retrieved && p.retrieved.length > (p.citations?.length ?? 0) && <details className="mt-5"><summary className="text-xs text-ink-2">Retrieved but not cited ({p.retrieved.length - (p.citations?.length ?? 0)})</summary><ul className="mt-2 divide-y text-xs">{p.retrieved.filter((r) => !p.citations?.some((c) => c.n === r.n)).map((r) => <li key={r.n} className="py-2"><Link className="hover:text-accent" href={`/documents/${r.document_id}?page=${r.page}`}>{r.document_title}, page {r.page}</Link><p className="text-ink-2">{r.section_path.at(-1)}</p></li>)}</ul></details>}
      </aside>
    </div>
  );
}
