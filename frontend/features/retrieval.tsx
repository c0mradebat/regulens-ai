"use client";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Badge, Button, Empty, Field, Input, PageHeader, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { cn, fmtMs } from "@/lib/utils";
import type { Compare, Doc, Facets, Paged, RetrievalHit, Strategy } from "@/types";

const COLS: [Strategy, string, string][] = [["vector", "Vector", "Embedding similarity only"], ["vectorless", "Vectorless semantic tree", "Versioned vocabulary against document structure"], ["hybrid", "Hybrid", "Vector and BM25, fused and reranked"]];
const EX = ["Where was permitted production capacity increased?", "Which wastewater limits got stricter?", "How many drums of spent solvent were found?"];
const key = (h: RetrievalHit) => h.node_id;

function Hit({ h, i, shared, hot, setHot }: { h: RetrievalHit; i: number; shared: number; hot: string | null; setHot: (s: string | null) => void }) {
  return (
    <li onMouseEnter={() => setHot(key(h))} onMouseLeave={() => setHot(null)} className={cn("px-4 py-3.5 transition-colors", hot === key(h) && "bg-elevated/60")}>
      <div className="flex items-baseline gap-2.5"><span className="font-mono text-xs text-ink-2">{i + 1}</span><Link href={`/documents/${h.document_id}?page=${h.page}&quote=${encodeURIComponent(h.text.split("\n")[0].slice(0, 500))}`} className="min-w-0 flex-1 text-[13px] leading-snug hover:text-accent">{h.heading}</Link><span className="font-mono text-xs tabular-nums">{h.score.toFixed(h.score < 1 && h.score > 0 ? 3 : 2)}</span></div>
      <p className="mt-1 pl-5 text-xs text-ink-2">{h.document_title}, page {h.page}</p>
      <p className="mt-1.5 line-clamp-3 pl-5 text-[13px] leading-relaxed text-ink-2">{h.text}</p>
      <details className="mt-2 pl-5 text-xs"><summary className="text-accent">Why this section</summary><div className="mt-2 space-y-1.5 text-ink-2"><p>{h.explanation}</p><p>Path: {h.section_path.join(" › ")}</p>{h.breakdown?.map((b) => <p key={b.rule} className="flex justify-between gap-3"><span>{b.rule}</span><span className="font-mono">+{b.points}</span></p>)}{h.vocabulary && <div className="flex flex-wrap gap-1 pt-1">{h.vocabulary.map((v) => <Badge key={v.phrase + v.kind} tone={v.kind === "term" ? "accent" : "neutral"}>{v.phrase}</Badge>)}</div>}{h.ranks && <p className="font-mono">{Object.entries(h.ranks).map(([k, v]) => `${k}=${v}`).join("  ")}</p>}</div></details>
      {shared > 1 && <p className="mt-2 pl-5 text-xs text-success">Found by {shared} of 3 approaches</p>}
    </li>
  );
}

export function RetrievalLab() {
  const [query, setQuery] = useState(EX[0]);
  const [doc, setDoc] = useState("");
  const [cat, setCat] = useState("");
  const [k, setK] = useState(5);
  const [hot, setHot] = useState<string | null>(null);
  const docs = useQuery({ queryKey: ["documents", "all"], queryFn: () => api<Paged<Doc>>("/documents?page_size=200") });
  const facets = useQuery({ queryKey: ["facets"], queryFn: () => api<Facets>("/signals/facets") });
  const m = useMutation({ mutationFn: (q: string) => api<Compare>("/retrieval/compare", { method: "POST", json: { query: q, document_id: doc || null, category: cat || null, top_k: k } }) });
  const seen: Record<string, number> = {};
  if (m.data) for (const [s] of COLS) for (const x of new Set(m.data[s].results.map(key))) seen[x] = (seen[x] ?? 0) + 1;
  return (
    <>
      <PageHeader title="Retrieval Lab" sub="Run one question through three retrieval approaches. The tree suits known signal categories, and hybrid search suits open questions. Neither wins everywhere." />
      <form className="mb-5 rounded-lg border bg-surface p-5" onSubmit={(e) => { e.preventDefault(); m.mutate(query); }}>
        <div className="flex gap-2"><div className="relative flex-1"><Search className="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-2" /><Input aria-label="Query" required minLength={2} className="h-10 w-full pl-9" value={query} onChange={(e) => setQuery(e.target.value)} /></div><Button type="submit" variant="primary" className="h-10" loading={m.isPending}>Compare</Button></div>
        <div className="mt-4 grid gap-4 sm:grid-cols-[1fr_1fr_120px]"><Field label="Document"><Select value={doc} onChange={(e) => setDoc(e.target.value)}><option value="">All documents</option>{docs.data?.items.map((d) => <option key={d.id} value={d.id}>{d.title}</option>)}</Select></Field><Field label="Signal category for the tree"><Select value={cat} onChange={(e) => setCat(e.target.value)}><option value="">Choose from the question wording</option>{Object.entries(facets.data?.categories ?? {}).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select></Field><Field label="Results"><Select value={k} onChange={(e) => setK(Number(e.target.value))}>{[3, 5, 8, 12].map((x) => <option key={x}>{x}</option>)}</Select></Field></div>
        <p className="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2">Try:{EX.map((x) => <button type="button" key={x} className="hover:text-accent" onClick={() => { setQuery(x); m.mutate(x); }}>{x}</button>)}</p>
      </form>
      <div className="grid items-start gap-5 xl:grid-cols-3">
        {COLS.map(([s, name, hint], i) => { const r = m.data?.[s]; return (
          <section key={s} data-testid={`col-${s}`} className="min-w-0 rounded-lg border bg-surface">
            <header className="border-b px-4 py-3"><div className="flex items-center gap-2"><span className="size-2.5 rounded-sm" style={{ background: `var(--series-${i + 1})` }} /><h2 className="text-[13px] font-medium">{name}</h2>{r && <span className="ml-auto font-mono text-xs text-ink-2">{fmtMs(r.latency_ms)}</span>}</div><p className="mt-0.5 text-xs text-ink-2">{hint}</p>{s === "vectorless" && !!r?.trace.categories?.length && <p className="mt-2 flex flex-wrap gap-1">{r.trace.categories.map((c) => <Badge key={c} tone="accent">{facets.data?.categories[c] ?? c}</Badge>)}</p>}</header>
            {!r ? <Empty title={m.isPending ? "Searching…" : "No query yet"} /> : !r.results.length ? <Empty title="Retrieval miss">{r.trace.miss_reason ?? "No sections were found."}</Empty> : <ol className="divide-y">{r.results.map((h, j) => <Hit key={j} {...{ h, hot, setHot }} i={j} shared={seen[key(h)]} />)}</ol>}
            {r && <details className="border-t px-4 py-2.5 text-xs"><summary className="text-ink-2">Retrieval trace</summary><pre className="mt-2 overflow-x-auto font-mono text-[11px] leading-relaxed text-ink-2">{JSON.stringify(r.trace, null, 2)}</pre></details>}
          </section>); })}
      </div>
    </>
  );
}
