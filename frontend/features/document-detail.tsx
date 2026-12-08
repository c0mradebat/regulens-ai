"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ChevronDown, ChevronRight, RefreshCw, RotateCcw, Trash2 } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { DocStatus, Impact, isBusy, Origin, ReviewBadge, RunStatus } from "@/components/badges";
import { PageViewer } from "@/components/page-viewer";
import { useToast } from "@/components/providers";
import { Badge, Button, Dialog, Empty, Facts, Load, TabBody, Tabs } from "@/components/ui";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api";
import { cn, fmtDate, fmtSize, fmtTime, words } from "@/lib/utils";
import type { Doc, Signal, SignalDetail, TreeNode } from "@/types";

const STEPS = [["uploaded", "Uploaded"], ["parsing", "Parsing"], ["building_tree", "Building semantic tree"], ["indexing", "Indexing"], ["extracting", "Extracting signals"], ["completed", "Completed"]];

function Branch({ n, by, sel, pick, marked }: { n: TreeNode; by: Map<string, TreeNode>; sel: string | null; pick: (n: TreeNode) => void; marked: Set<string> }) {
  const [open, setOpen] = useState(true);
  const kids = n.child_ids.map((c) => by.get(c)!).filter(Boolean);
  return (
    <li role="treeitem" aria-selected={sel === n.id} aria-expanded={kids.length ? open : undefined}>
      <div className={cn("flex items-start rounded-md", sel === n.id ? "bg-elevated" : "hover:bg-surface-2")}>
        <button aria-label={open ? "Collapse" : "Expand"} className={cn("mt-1.5 ml-1 text-ink-2", !kids.length && "invisible")} onClick={() => setOpen(!open)}>{open ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" />}</button>
        <button onClick={() => pick(n)} className="flex min-w-0 flex-1 items-baseline gap-2 py-1.5 pr-2 pl-1 text-left text-[13px] leading-snug"><span className={cn("min-w-0 flex-1", sel === n.id ? "text-ink" : n.level === 0 ? "font-medium" : "text-ink-2")}>{n.heading}</span>{marked.has(n.id) && <span title="Contains evidence" className="size-1.5 shrink-0 rounded-full bg-accent" />}<span className="font-mono text-[11px] text-ink-2">{n.page_start}</span></button>
      </div>
      {open && kids.length > 0 && <ul role="group" className="ml-3 border-l pl-1">{kids.map((k) => <Branch key={k.id} {...{ n: k, by, sel, pick, marked }} />)}</ul>}
    </li>
  );
}

export function DocumentDetail() {
  const { id } = useParams<{ id: string }>();
  const sp = useSearchParams();
  const router = useRouter();
  const qc = useQueryClient();
  const toast = useToast();
  const { canEdit, isAdmin } = useSession();
  const [page, setPage] = useState(Number(sp.get("page")) || 1);
  const [quote, setQuote] = useState<{ page: number; text: string } | null>(sp.get("quote") ? { page: Number(sp.get("page")) || 1, text: sp.get("quote")! } : null);
  const [node, setNode] = useState<TreeNode | null>(null);
  const [sig, setSig] = useState<string | null>(sp.get("signal"));
  const [tab, setTab] = useState("signals");
  const [del, setDel] = useState(false);
  const doc = useQuery({ queryKey: ["document", id], queryFn: () => api<Doc>(`/documents/${id}`), refetchInterval: (q) => (q.state.data && isBusy(q.state.data.status) ? 1000 : false) });
  const status = doc.data?.status;
  useEffect(() => { if (status === "completed") ["tree", "doc-signals", "activity"].forEach((k) => qc.invalidateQueries({ queryKey: [k, id] })); }, [status, id, qc]);
  const tree = useQuery({ queryKey: ["tree", id], queryFn: () => api<TreeNode[]>(`/documents/${id}/tree`) });
  const sigs = useQuery({ queryKey: ["doc-signals", id], queryFn: () => api<Signal[]>(`/documents/${id}/signals`) });
  const full = useQuery({ queryKey: ["doc-evidence", id, sigs.data?.map((s) => s.id).join()], queryFn: () => Promise.all(sigs.data!.map((s) => api<SignalDetail>(`/signals/${s.id}`))), enabled: !!sigs.data?.length });
  const activity = useQuery({ queryKey: ["activity", id], queryFn: () => api<{ jobs: { id: string; kind: string; status: string; attempts: number; error: string | null; created_at: string }[]; traces: { id: string; name: string; status: string; created_at: string }[]; obligations: { id: string; text: string; page: number; deadline: string | null }[] }>(`/documents/${id}/activity`) });
  const run = useMutation({ mutationFn: (mode: string) => api(`/documents/${id}/process?mode=${mode}`, { method: "POST" }), onSuccess: () => { toast("Processing started"); setTimeout(() => qc.invalidateQueries(), 1200); } });
  const remove = useMutation({ mutationFn: () => api(`/documents/${id}`, { method: "DELETE" }), onSuccess: () => {
    // Leave first: refetching the deleted document's own queries would only return 404.
    router.push("/documents");
    for (const k of ["documents", "overview", "signals", "facets", "graph", "notifications"]) qc.invalidateQueries({ queryKey: [k] });
  } });
  const by = new Map(tree.data?.map((n) => [n.id, n]));
  const marked = new Set(full.data?.flatMap((s) => s.evidence.map((e) => e.node_id!)) ?? []);
  const show = (p: number, text: string, nid?: string | null) => { setPage(p); setQuote({ page: p, text }); setNode(nid ? by.get(nid) ?? null : null); };
  return (
    <>
      <Link href="/documents" className="mb-4 inline-flex items-center gap-1.5 text-xs text-ink-2 hover:text-ink"><ArrowLeft className="size-3.5" />All documents</Link>
      <Load q={doc} height="h-[75vh]">{(d) => {
        const step = STEPS.findIndex((s) => s[0] === d.status);
        return (
          <>
            <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
              <div className="min-w-0"><h1 className="text-[22px] leading-tight font-semibold tracking-[-0.015em]">{d.title}</h1><div className="mt-2.5 flex flex-wrap gap-2"><DocStatus status={d.status} /><Origin origin={d.origin} />{d.document_type && <Badge>{d.document_type}</Badge>}{d.ocr_pages > 0 && <Badge>OCR on {d.ocr_pages} page{d.ocr_pages > 1 && "s"}</Badge>}</div></div>
              <div className="flex flex-wrap gap-2">
                {canEdit && d.status === "failed" && <Button variant="primary" loading={run.isPending} onClick={() => run.mutate("resume")}><RotateCcw />Retry</Button>}
                {canEdit && d.status === "completed" && <Button loading={run.isPending} title="Rerun retrieval and extraction on the stored tree with the current taxonomy" onClick={() => run.mutate("reextract")}><RefreshCw />Rerun extraction</Button>}
                {isAdmin && <Button variant="ghost" size="icon" aria-label="Delete document" onClick={() => setDel(true)}><Trash2 /></Button>}
              </div>
            </div>
            {d.error && <p role="alert" className="mb-4 rounded-md border border-danger/40 bg-danger/5 px-4 py-3 text-[13px]">{d.error}</p>}
            {isBusy(d.status) && <ol className="mb-4 flex flex-wrap gap-x-6 gap-y-2 rounded-lg border bg-surface px-5 py-3 text-xs">{STEPS.map(([k, l], i) => <li key={k} className={cn("flex items-center gap-2", i < step ? "text-success" : i === step ? "text-accent" : "text-ink-2")}><span className="size-1.5 rounded-full bg-current" />{l}</li>)}</ol>}
            <div className="grid rounded-lg border bg-surface xl:h-[calc(100vh-15rem)] xl:min-h-[560px] xl:grid-cols-[290px_minmax(0,1fr)_360px]">
              <div className="flex max-h-96 min-h-0 flex-col border-b xl:max-h-none xl:border-r xl:border-b-0">
                <p className="border-b px-4 py-3 text-[13px] font-medium">Semantic tree <span className="ml-1 font-normal text-ink-2">{tree.data?.length ?? 0} sections</span></p>
                <div className="min-h-0 flex-1 overflow-y-auto p-2">{tree.data?.length ? <ul role="tree" aria-label="Document sections"><Branch n={tree.data[0]} {...{ by, marked }} sel={node?.id ?? null} pick={(n) => { setNode(n); setPage(n.page_start); const line = n.text.split("\n")[0]; setQuote({ page: n.page_start, text: line || n.heading }); }} /></ul> : <Empty title="No tree yet" />}</div>
                {node && <div className="max-h-64 overflow-y-auto border-t p-4 text-[13px]"><p className="text-xs text-ink-2">{node.section_path.slice(1).join(" › ") || node.heading}</p><p className="mt-2 text-xs text-ink-2">{node.page_start === node.page_end ? `Page ${node.page_start}` : `Pages ${node.page_start}–${node.page_end}`}, type: {node.node_type}</p><p className="mt-2 leading-relaxed whitespace-pre-line">{node.text || "This section holds only subsections."}</p>{Object.entries(node.entities).length > 0 && <div className="mt-3 flex flex-wrap gap-1">{Object.values(node.entities).flat().map((e) => <Badge key={e}>{e}</Badge>)}</div>}</div>}
              </div>
              <PageViewer doc={d} page={page} onPage={setPage} quote={quote?.page === page ? quote.text : null} className="h-[640px] min-w-0 xl:h-auto" />
              <div className="min-h-0 overflow-y-auto border-t p-4 xl:border-t-0 xl:border-l">
                <Tabs value={tab} onChange={setTab} tabs={[{ id: "signals", label: `Signals (${sigs.data?.length ?? 0})` }, { id: "duties", label: `Duties (${activity.data?.obligations.length ?? 0})` }, { id: "meta", label: "Metadata" }, { id: "log", label: "Log" }]}>
                  <TabBody id="signals">
                    {sigs.data?.length === 0 && d.status === "completed" && <Empty title="No signals found">No statement in this document matched the taxonomy.</Empty>}
                    <ul className="space-y-2.5">{sigs.data?.map((s) => { const ev = full.data?.find((x) => x.id === s.id)?.evidence; return (
                      <li key={s.id} className={cn("rounded-md border p-3", sig === s.id ? "border-accent/50 bg-surface-2" : "")}>
                        <button className="block w-full text-left" aria-expanded={sig === s.id} onClick={() => { setSig(s.id); if (ev?.[0]) show(ev[0].page, ev[0].quote, ev[0].node_id); }}><span className="text-[13px] leading-snug">{s.title}</span><span className="mt-2 flex flex-wrap items-center gap-2"><Impact score={s.impact_score} band={s.impact_band} provisional={s.impact_provisional} /><ReviewBadge status={s.review_status} /></span></button>
                        {sig === s.id && <div className="mt-3 border-t pt-2">{ev?.map((e) => <button key={e.id} onClick={() => show(e.page, e.quote, e.node_id)} className="block w-full rounded px-1 py-1.5 text-left text-xs hover:bg-elevated"><span className="leading-relaxed">“{e.quote}”</span><span className="mt-1 block text-ink-2">Page {e.page}, {e.section_path.slice(1).join(" › ") || e.section_heading}</span></button>)}<Link href={`/signals/${s.id}`} className="mt-2 inline-block text-xs text-accent hover:underline">Open investigation</Link></div>}
                      </li>); })}</ul>
                  </TabBody>
                  <TabBody id="duties">{activity.data?.obligations.length === 0 && <Empty title="No duties found" />}<ul className="divide-y">{activity.data?.obligations.map((o) => <li key={o.id}><button className="w-full py-2.5 text-left text-[13px] hover:text-accent" onClick={() => show(o.page, o.text)}>{o.text}<span className="mt-1 block text-xs text-ink-2">Page {o.page}{o.deadline && `, due ${fmtDate(o.deadline)}`}</span></button></li>)}</ul></TabBody>
                  <TabBody id="meta"><Facts rows={[["Facility", d.facility_name], ["Company", d.company_name], ["Permit", d.permit_number], ["Agency", d.agency], ["Jurisdiction", d.jurisdiction], ["Published", d.publication_date && fmtDate(d.publication_date)], ["Language", d.language], ["Parser", d.parser], ["File", `${d.filename} (${fmtSize(d.file_size)})`], ["SHA-256", <span key="h" className="font-mono text-[11px] break-all">{d.file_hash}</span>], ["Source URL", d.source_url && <a key="u" className="break-all text-accent" href={d.source_url} target="_blank" rel="noreferrer">{d.source_url}</a>], ["Retrieved", d.retrieved_at && fmtTime(d.retrieved_at)], ["Duplicate uploads", String(d.duplicate_uploads)]]} /></TabBody>
                  <TabBody id="log"><ul className="divide-y text-[13px]">{activity.data?.traces.map((t) => <li key={t.id} className="flex items-center justify-between gap-2 py-2"><Link href={`/traces/${t.id}`} className="text-accent hover:underline">Trace, {fmtTime(t.created_at)}</Link><RunStatus status={t.status} /></li>)}{activity.data?.jobs.map((j) => <li key={j.id} className="py-2"><div className="flex items-center justify-between gap-2"><span>{words(j.kind)}<span className="ml-2 text-xs text-ink-2">{j.attempts} attempt{j.attempts === 1 ? "" : "s"}</span></span><RunStatus status={j.status} /></div>{j.error && <p className="mt-1 text-xs text-danger">{j.error}</p>}</li>)}</ul></TabBody>
                </Tabs>
              </div>
            </div>
            <Dialog open={del} onOpenChange={setDel} title="Delete this document?" description="Its signals, evidence and review history are deleted too. This cannot be undone."><div className="flex justify-end gap-2"><Button onClick={() => setDel(false)}>Keep it</Button><Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate()}>Delete document</Button></div></Dialog>
          </>
        );
      }}</Load>
    </>
  );
}
