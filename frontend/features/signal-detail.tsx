"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, BadgeCheck, Bot, Check, FileQuestion, Flag, GitBranch, MessageSquare, Pencil, RotateCcw, X } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { BAND_COLOR, Origin, ReviewBadge } from "@/components/badges";
import { PageViewer } from "@/components/page-viewer";
import { useToast } from "@/components/providers";
import { Badge, Button, Dialog, Facts, Field, Input, Load, Panel, Select, Textarea } from "@/components/ui";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api";
import { cn, fmtDate, fmtTime, pct, words } from "@/lib/utils";
import type { Facets, SignalDetail } from "@/types";

type Act = "approve" | "reject" | "needs_evidence" | "escalate" | "reopen" | "comment";
const ACT: Record<Act, { label: string; icon: React.ComponentType; needs: boolean; to?: string; done: string }> = {
  approve: { label: "Approve", icon: Check, needs: false, to: "approved", done: "Signal approved" }, reject: { label: "Reject", icon: X, needs: true, to: "rejected", done: "Signal rejected" },
  needs_evidence: { label: "Request evidence", icon: FileQuestion, needs: true, to: "needs_evidence", done: "Evidence requested" }, escalate: { label: "Escalate", icon: Flag, needs: true, to: "escalated", done: "Signal escalated" },
  reopen: { label: "Reopen", icon: RotateCcw, needs: false, to: "pending", done: "Signal reopened" }, comment: { label: "Comment", icon: MessageSquare, needs: true, done: "Comment added" },
};

function EditDialog({ s, close, labels }: { s: SignalDetail; close: () => void; labels: Record<string, string> }) {
  const qc = useQueryClient();
  const toast = useToast();
  const init = { title: s.title, signal_type: s.signal_type, impact_score: String(s.impact_score), summary: s.summary, facility_name: s.facility_name ?? "", company_name: s.company_name ?? "", process_unit: s.process_unit ?? "", product: s.product ?? "", previous_value: s.previous_value ?? "", new_value: s.new_value ?? "", unit: s.unit ?? "", effective_date: s.effective_date ?? "", deadline: s.deadline ?? "" };
  const [v, set] = useState<Record<string, string>>(init);
  const [reason, setReason] = useState("");
  const changed = Object.entries(v).filter(([k, x]) => x !== init[k as keyof typeof init]);
  const m = useMutation({
    mutationFn: () => api<SignalDetail>(`/signals/${s.id}`, { method: "PATCH", json: { ...Object.fromEntries(changed.map(([k, x]) => [k, k === "impact_score" ? Number(x) : x === "" ? null : x])), reason } }),
    onSuccess: (d) => { qc.setQueryData(["signal", s.id], d); qc.invalidateQueries(); toast("Correction saved"); close(); },
  });
  const f = (k: string, label: string, type = "text") => <Field label={label}><Input type={type} min={type === "number" ? 0 : undefined} max={type === "number" ? 100 : undefined} value={v[k]} onChange={(e) => set({ ...v, [k]: e.target.value })} /></Field>;
  return (
    <form onSubmit={(e) => { e.preventDefault(); m.mutate(); }} className="space-y-4">
      {f("title", "Title")}
      <Field label="Summary"><Textarea rows={3} value={v.summary} onChange={(e) => set({ ...v, summary: e.target.value })} /></Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Category"><Select value={v.signal_type} onChange={(e) => set({ ...v, signal_type: e.target.value })}>{Object.entries(labels).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select></Field>
        {f("impact_score", "Impact score (0–100)", "number")}
        {f("facility_name", "Facility")}{f("company_name", "Operating company")}{f("process_unit", "Process unit")}{f("product", "Product or activity")}{f("previous_value", "Previous value")}{f("new_value", "New value")}{f("unit", "Unit")}{f("effective_date", "Effective date", "date")}{f("deadline", "Deadline", "date")}
      </div>
      <Field label="Reason for the change (required)"><Textarea rows={2} required minLength={3} value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
      <div className="flex items-center justify-between gap-3"><p className="text-xs text-ink-2">The original extraction is kept.</p><div className="flex gap-2"><Button onClick={close}>Cancel</Button><Button type="submit" variant="primary" loading={m.isPending} disabled={!changed.length || reason.trim().length < 3}>Save correction</Button></div></div>
    </form>
  );
}

export function SignalDetailView() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const toast = useToast();
  const { canEdit } = useSession();
  const [act, setAct] = useState<Act | null>(null);
  const [reason, setReason] = useState("");
  const [edit, setEdit] = useState(false);
  const [pick, setPick] = useState<{ i: number; page?: number }>({ i: 0 });
  const q = useQuery({ queryKey: ["signal", id], queryFn: () => api<SignalDetail>(`/signals/${id}`) });
  const facets = useQuery({ queryKey: ["facets"], queryFn: () => api<Facets>("/signals/facets") });
  const review = useMutation({
    mutationFn: (b: { action: string; reason?: string; assign_to?: string }) => api<SignalDetail>(`/signals/${id}/review`, { method: "POST", json: b }),
    onSuccess: (d, b) => { qc.setQueryData(["signal", id], d); qc.invalidateQueries(); toast(b.action === "assign" ? `Assigned to ${d.assignee}` : ACT[b.action as Act].done); setAct(null); setReason(""); },
  });
  return (
    <>
      <Link href="/signals" className="mb-4 inline-flex items-center gap-1.5 text-xs text-ink-2 hover:text-ink"><ArrowLeft className="size-3.5" />All signals</Link>
      <Load q={q} height="h-[70vh]">{(s) => {
        const ev = s.evidence[pick.i];
        const page = pick.page ?? ev?.page ?? 1;
        const start = (a: Act) => (ACT[a].needs ? setAct(a) : review.mutate({ action: a }));
        return (
          <>
            <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
              <div className="min-w-0 max-w-3xl">
                <h1 className="text-[22px] leading-tight font-semibold tracking-[-0.015em]">{s.title}</h1>
                <div className="mt-3 flex flex-wrap items-center gap-2"><ReviewBadge status={s.review_status} /><Badge>{s.category_label}</Badge>{s.original_output.status === "proposed" && <Badge tone="warning">Proposed, not final</Badge>}<Origin origin={s.document.origin} />{s.superseded && <Badge tone="warning">Superseded by a later extraction</Badge>}</div>
              </div>
              {canEdit && <div className="flex flex-wrap gap-2">
                {s.review_status === "pending" || s.review_status === "needs_evidence" || s.review_status === "escalated" ? <>{(["approve", "reject", "needs_evidence", "escalate"] as Act[]).filter((a) => ACT[a].to !== s.review_status).map((a) => { const I = ACT[a].icon; return <Button key={a} variant={a === "approve" ? "primary" : a === "reject" ? "danger" : "outline"} disabled={review.isPending} onClick={() => start(a)}><I />{ACT[a].label}</Button>; })}</> : <Button onClick={() => start("reopen")}><RotateCcw />Reopen</Button>}
                <Button onClick={() => setEdit(true)}><Pencil />Edit</Button>
              </div>}
            </div>
            <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
              <div className="min-w-0 space-y-5">
                <Panel title="What the document states"><p className="max-w-[75ch] text-[15px] leading-relaxed">{s.summary}</p><p className="mt-2 max-w-[75ch] text-[13px] text-ink-2">{s.explanation}</p>
                  {s.previous_value && s.new_value && <div className="mt-5 flex flex-wrap items-center gap-6 rounded-md border bg-surface-2 px-5 py-4"><div><p className="text-xs text-ink-2">Previous</p><p className="font-mono text-lg">{s.previous_value}</p></div><span className="text-ink-2">→</span><div><p className="text-xs text-ink-2">New</p><p className="font-mono text-lg text-accent">{s.new_value}</p></div><p className="text-ink-2">{s.unit}</p></div>}
                  {s.conditions.length > 0 && <div className="mt-5"><p className="mb-1.5 text-xs text-ink-2">Related conditions</p><ul className="list-disc space-y-1 pl-4 text-[13px]">{s.conditions.map((c) => <li key={c}>{c}</li>)}</ul></div>}
                </Panel>
                <Panel flush title="Evidence" hint={`${s.evidence.length} quotation${s.evidence.length === 1 ? "" : "s"}, each checked against the source text`}>
                  <div className="grid border-t lg:grid-cols-[300px_minmax(0,1fr)]">
                    <ul className="divide-y lg:border-r">{s.evidence.map((e, i) => <li key={e.id}><button aria-pressed={i === pick.i} onClick={() => setPick({ i })} className={cn("w-full border-l-2 px-4 py-3.5 text-left", i === pick.i ? "border-accent bg-surface-2" : "border-transparent hover:bg-surface-2/60")}><p className="text-[13px] leading-relaxed">“{e.quote}”</p><p className="mt-2 text-xs text-ink-2">{e.section_path.slice(1).join(" › ") || e.section_heading}</p><p className="mt-1.5 flex items-center gap-2 text-xs text-ink-2">Page {e.page}{e.verified && <span className="inline-flex items-center gap-1 text-success"><BadgeCheck className="size-3.5" />Verified</span>}</p></button></li>)}</ul>
                    <PageViewer doc={s.document} page={page} onPage={(n) => setPick({ ...pick, page: n })} quote={ev && page === ev.page ? ev.quote : null} className="h-[620px]" />
                  </div>
                </Panel>
                <Panel title="Possible implications" hint={`Interpretation from ${s.extraction_model.startsWith("rules") ? "the category template" : s.extraction_model}. Not a statement from the document and not legal advice.`}><div className="grid gap-5 sm:grid-cols-2">{[["Business", s.commercial_implications], ["Regulatory", s.compliance_implications]].map(([k, t]) => <div key={k}><p className="mb-1 flex items-center gap-1.5 text-xs text-ink-2"><Bot className="size-3.5" />{k}</p><p className="text-[13px] leading-relaxed">{t ?? "None identified."}</p></div>)}</div></Panel>
                <Panel title="History" action={canEdit && <Button size="sm" onClick={() => setAct("comment")}><MessageSquare />Comment</Button>}>
                  {!s.reviews.length && <p className="text-[13px] text-ink-2">No review activity yet. Extracted {fmtTime(s.created_at)}.</p>}
                  <ol className="divide-y">{s.reviews.map((r) => <li key={r.id} className="py-3 text-[13px] first:pt-0"><p><span className="font-medium">{r.reviewer ?? "Removed user"}</span> <span className="text-ink-2">{words(r.action).toLowerCase()}{r.from_status !== r.to_status && `: ${words(r.from_status)} to ${words(r.to_status).toLowerCase()}`}, {fmtTime(r.created_at)}</span></p>{r.reason && <p className="mt-1">{r.reason}</p>}{Object.entries(r.changes).map(([k, c]) => <p key={k} className="mt-1 text-xs text-ink-2">{words(k)}: <span className="line-through">{String(c.from ?? "empty")}</span> → <span className="text-ink">{String(c.to ?? "empty")}</span></p>)}</li>)}</ol>
                </Panel>
              </div>
              <div className="space-y-5">
                <Panel title="Impact" hint="Demonstration heuristic, not a regulatory standard">
                  <div className="flex items-baseline gap-2"><span className="text-[34px] leading-none font-semibold tabular-nums">{s.impact_score}</span><span className="text-ink-2">of 100</span><span className="ml-auto inline-flex items-center gap-2 text-[13px]"><span className="size-2.5 rounded-sm" style={{ background: BAND_COLOR[s.impact_band] }} />{words(s.impact_band)}{s.impact_provisional && ", provisional"}</span></div>
                  {s.impact_score !== s.impact_original && <p className="mt-2 text-xs text-warning">Adjusted by a reviewer. Original score: {s.impact_original}.</p>}
                  <ul className="mt-5 space-y-3.5">{s.impact_components.map((c) => <li key={c.key}><div className="flex justify-between text-[13px]"><span>{c.label}</span><span className="font-mono text-xs text-ink-2">{c.value} × {pct(c.weight)}</span></div><div className="my-1.5 h-1 rounded-full bg-elevated"><div className="h-full rounded-full" style={{ width: `${c.value}%`, background: "var(--series-1)" }} /></div><p className="text-xs text-ink-2">{words(c.reason)}</p></li>)}</ul>
                </Panel>
                <Panel title="Evidence confidence" hint="Separate from impact" action={<span className={cn("font-mono text-lg", s.confidence < 0.6 && "text-warning")}>{pct(s.confidence)}</span>}><ul className="divide-y text-[13px]">{s.confidence_factors.map((c) => <li key={c.factor} className="flex justify-between gap-3 py-1.5"><span className="text-ink-2">{c.factor}</span><span className={cn("font-mono text-xs", c.points < 0 && "text-warning")}>{c.points > 0 ? "+" : "−"}{Math.abs(c.points).toFixed(2)}</span></li>)}</ul></Panel>
                <Panel title="Details"><Facts rows={[["Facility", s.facility_name], ["Company", s.company_name], ["Permit", s.permit_number && <span className="font-mono text-xs">{s.permit_number}</span>], ["Agency", s.agency], ["Jurisdiction", s.jurisdiction], ["Process unit", s.process_unit], ["Product", s.product], ["Published", s.publication_date && fmtDate(s.publication_date)], ["Effective", s.effective_date && fmtDate(s.effective_date)], ["Deadline", s.deadline && fmtDate(s.deadline)], ["Document", <Link key="d" href={`/documents/${s.document_id}?signal=${s.id}`} className="text-accent hover:underline">{s.document.title}</Link>]]} /></Panel>
                <Panel title="Reviewer"><Select aria-label="Assigned reviewer" className="w-full" disabled={!canEdit || review.isPending} value={s.assigned_to ?? ""} onChange={(e) => e.target.value && review.mutate({ action: "assign", assign_to: e.target.value })}><option value="">Unassigned</option>{facets.data?.users.filter((u) => u.role !== "viewer").map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</Select></Panel>
                <Panel title="Provenance" action={s.trace_id && <Link href={`/traces/${s.trace_id}`} className="inline-flex items-center gap-1.5 text-xs text-accent hover:underline"><GitBranch className="size-3.5" />Processing trace</Link>}><Facts rows={[["Extractor", <span key="a" className="font-mono text-xs">{s.extraction_model}</span>], ["Prompt or rules", <span key="b" className="font-mono text-xs">{s.prompt_version}</span>], ["Taxonomy", `Version ${s.taxonomy_version}`], ["Extracted", fmtTime(s.created_at)]]} /></Panel>
              </div>
            </div>
            <Dialog open={!!act} onOpenChange={(o) => !o && setAct(null)} title={act ? ACT[act].label : ""} description="Your reason is recorded in the audit history.">
              <form onSubmit={(e) => { e.preventDefault(); review.mutate({ action: act!, reason }); }}><Textarea autoFocus aria-label="Reason" rows={4} className="w-full" required value={reason} onChange={(e) => setReason(e.target.value)} /><div className="mt-4 flex justify-end gap-2"><Button onClick={() => setAct(null)}>Cancel</Button><Button type="submit" variant="primary" loading={review.isPending} disabled={!reason.trim()}>{act && ACT[act].label}</Button></div></form>
            </Dialog>
            <Dialog wide open={edit} onOpenChange={setEdit} title="Edit signal">{edit && <EditDialog s={s} labels={facets.data?.categories ?? {}} close={() => setEdit(false)} />}</Dialog>
          </>
        );
      }}</Load>
    </>
  );
}
