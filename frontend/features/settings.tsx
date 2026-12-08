"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useToast } from "@/components/providers";
import { Badge, Button, Dialog, Facts, Field, Input, Load, PageHeader, Panel, Select, TabBody, Tabs, Textarea } from "@/components/ui";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api";
import { cn, fmtTime, pct, words } from "@/lib/utils";
import type { AuditRow, Category, RetrievalConfig, Role, Scoring, Settings, Taxonomy, User } from "@/types";

function useSave() {
  const qc = useQueryClient();
  const toast = useToast();
  return useMutation({ mutationFn: (json: object) => api<Settings>("/settings", { method: "PATCH", json }), onSuccess: (d) => { qc.setQueryData(["settings"], d); qc.invalidateQueries({ queryKey: ["me"] }); toast("Settings saved"); } });
}

function General({ d }: { d: Settings }) {
  const { isAdmin } = useSession();
  const save = useSave();
  const [name, setName] = useState(d.workspace.name);
  return (
    <div className="grid items-start gap-5 xl:grid-cols-2">
      <Panel title="Workspace"><form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); save.mutate({ name }); }}><div className="flex-1"><Field label="Name"><Input disabled={!isAdmin} required value={name} onChange={(e) => setName(e.target.value)} /></Field></div>{isAdmin && <Button type="submit" loading={save.isPending} disabled={name === d.workspace.name}>Save</Button>}</form><div className="mt-4"><Facts rows={[["Organization", d.workspace.organization], ["Created", fmtTime(d.workspace.created_at)], ["Workspace ID", <span key="i" className="font-mono text-xs">{d.workspace.id}</span>]]} /></div></Panel>
      <Panel title="Providers and connections" hint="Set through environment variables on the server. Keys are never sent to the browser."><ul className="divide-y">{d.providers.map((p) => <li key={p.name} className="flex items-start justify-between gap-4 py-2.5 text-[13px]"><div><p>{p.name}</p><p className="text-xs text-ink-2">{p.detail}</p></div><Badge tone={p.ok ? "success" : "warning"} className="max-w-56 truncate">{p.value}</Badge></li>)}</ul></Panel>
    </div>
  );
}

function Users() {
  const { isAdmin, me } = useSession();
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["users"], queryFn: () => api<User[]>("/users") });
  const [open, setOpen] = useState(false);
  const blank = { name: "", email: "", role: "analyst", password: "" };
  const [f, setF] = useState(blank);
  const ok = () => qc.invalidateQueries({ queryKey: ["users"] });
  const add = useMutation({ mutationFn: () => api("/users", { method: "POST", json: f }), onSuccess: () => { ok(); setOpen(false); setF(blank); toast("User added"); } });
  const edit = useMutation({ mutationFn: ({ id, ...json }: { id: string; role?: Role; active?: boolean }) => api(`/users/${id}`, { method: "PATCH", json }), onSuccess: () => { ok(); toast("User updated"); } });
  return (
    <Panel title="Users and roles" hint="Viewers read. Analysts also upload, research and review. Admins also manage settings and users." action={isAdmin && <Button size="sm" onClick={() => setOpen(true)}>Add user</Button>}>
      <Load q={q}>{(us) => <ul className="divide-y">{us.map((u) => <li key={u.id} className={cn("flex flex-wrap items-center gap-3 py-2.5 text-[13px]", !u.active && "opacity-50")}><div className="min-w-0 flex-1"><p>{u.name}{u.id === me?.id && <span className="text-ink-2"> (you)</span>}</p><p className="truncate text-xs text-ink-2">{u.email}</p></div><Select aria-label={`Role of ${u.name}`} disabled={!isAdmin || u.id === me?.id} value={u.role} onChange={(e) => edit.mutate({ id: u.id, role: e.target.value as Role })}><option value="viewer">Viewer</option><option value="analyst">Analyst</option><option value="admin">Admin</option></Select>{isAdmin && <Button size="sm" variant="ghost" disabled={u.id === me?.id} onClick={() => edit.mutate({ id: u.id, active: !u.active })}>{u.active ? "Deactivate" : "Reactivate"}</Button>}</li>)}</ul>}</Load>
      <Dialog open={open} onOpenChange={setOpen} title="Add user"><form className="space-y-4" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}><Field label="Name"><Input required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field><Field label="Email"><Input type="email" required value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field><Field label="Role"><Select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}><option value="viewer">Viewer</option><option value="analyst">Analyst</option><option value="admin">Admin</option></Select></Field><Field label="Initial password" hint="At least 10 characters"><Input type="password" required minLength={10} autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field><div className="flex justify-end"><Button type="submit" variant="primary" loading={add.isPending}>Add user</Button></div></form></Dialog>
    </Panel>
  );
}

function Retrieval({ d }: { d: RetrievalConfig }) {
  const { isAdmin } = useSession();
  const save = useSave();
  const [v, set] = useState(d);
  const n = (k: keyof RetrievalConfig, label: string, hint: string, step = 1) => <Field label={label} hint={hint}><Input type="number" step={step} disabled={!isAdmin} value={String(v[k])} onChange={(e) => set({ ...v, [k]: Number(e.target.value) })} /></Field>;
  return (
    <form onSubmit={(e) => { e.preventDefault(); save.mutate({ retrieval: v }); }}><div className="grid gap-5 xl:grid-cols-2">
      <Panel title="Hybrid search" hint="Used for open questions"><div className="grid gap-4 sm:grid-cols-2">{n("top_k", "Passages returned", "1 to 20")}{n("candidates", "Candidates per index", "5 to 100")}{n("rrf_k", "Fusion constant", "Higher values flatten rank differences")}{n("min_relevance", "Abstain below", "Reranker score", 0.5)}<label className="flex items-center gap-2 text-[13px]"><input type="checkbox" className="accent-[var(--accent)]" disabled={!isAdmin} checked={v.rerank} onChange={(e) => set({ ...v, rerank: e.target.checked })} />Rerank with the cross-encoder</label></div></Panel>
      <Panel title="Vectorless tree" hint="Used for known signal categories"><div className="grid gap-4 sm:grid-cols-2">{n("vectorless_min_score", "Minimum section score", "Lower finds more and is less precise", 0.5)}{n("vectorless_top_k", "Sections per category", "1 to 20")}</div></Panel>
    </div>{isAdmin && <div className="mt-5"><Button type="submit" variant="primary" loading={save.isPending}>Save retrieval settings</Button></div>}</form>
  );
}

const W = { scale: "Scale of operational change", commercial: "Commercial significance", severity: "Regulatory severity", time: "Time sensitivity" };
function ScoringTab({ d }: { d: Scoring }) {
  const { isAdmin } = useSession();
  const save = useSave();
  const [v, set] = useState(d);
  const sum = Object.values(v.weights).reduce((a, b) => a + b, 0);
  return (
    <form onSubmit={(e) => { e.preventDefault(); save.mutate({ scoring: v }); }}>
      <p className="mb-4 max-w-[75ch] text-[13px] text-ink-2">These are demonstration thresholds, not regulatory standards. Changes apply to signals extracted from now on. Existing scores stay as they were.</p>
      <div className="grid gap-5 xl:grid-cols-2">
        <Panel title="Weights" hint="Must add up to 100%" action={<span className={cn("font-mono text-sm", Math.abs(sum - 1) > 0.01 && "text-danger")}>{pct(sum)}</span>}><div className="space-y-4">{(Object.keys(W) as (keyof typeof W)[]).map((k) => <label key={k} className="block text-[13px]"><span className="flex justify-between"><span>{W[k]}</span><span className="font-mono text-xs">{pct(v.weights[k])}</span></span><input type="range" min={0} max={1} step={0.05} disabled={!isAdmin} className="mt-1 w-full accent-[var(--accent)]" value={v.weights[k]} onChange={(e) => set({ ...v, weights: { ...v.weights, [k]: Number(e.target.value) } })} /></label>)}</div></Panel>
        <Panel title="Thresholds"><div className="grid gap-4 sm:grid-cols-2">{(["critical", "high", "medium"] as const).map((k) => <Field key={k} label={`${words(k)} from`}><Input type="number" min={1} max={100} disabled={!isAdmin} value={v.bands[k]} onChange={(e) => set({ ...v, bands: { ...v.bands, [k]: Number(e.target.value) } })} /></Field>)}<Field label="Provisional below confidence"><Input type="number" min={0} max={1} step={0.05} disabled={!isAdmin} value={v.provisional_below_confidence} onChange={(e) => set({ ...v, provisional_below_confidence: Number(e.target.value) })} /></Field></div></Panel>
      </div>{isAdmin && <div className="mt-5"><Button type="submit" variant="primary" loading={save.isPending} disabled={Math.abs(sum - 1) > 0.01}>Save scoring</Button></div>}
    </form>
  );
}

const LISTS = [["terms", "Terms", "Strongest match"], ["synonyms", "Synonyms", "Strong match"], ["related_terms", "Related terms", "Support only"], ["retrieval_keywords", "Retrieval keywords", "Support only"], ["sections", "Section types", "Adds a bonus"], ["fields", "Extraction fields", ""]] as const;
function TaxonomyTab() {
  const { isAdmin } = useSession();
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["taxonomy"], queryFn: () => api<Taxonomy>("/taxonomy") });
  const [id, setId] = useState<string | null>(null);
  const [draft, setDraft] = useState<Record<string, Category>>({});
  const [note, setNote] = useState("");
  const [open, setOpen] = useState(false);
  const save = useMutation({ mutationFn: () => api<Taxonomy>("/taxonomy", { method: "PUT", json: { note, content: { ...q.data!.content, categories: q.data!.content.categories.map((c) => draft[c.id] ?? c).map((c) => ({ ...c, ...Object.fromEntries(LISTS.map(([k]) => [k, (c[k] ?? []).map((x) => x.trim()).filter(Boolean)])) })) } } }), onSuccess: (d) => { qc.setQueryData(["taxonomy"], d); qc.invalidateQueries({ queryKey: ["facets"] }); setDraft({}); setNote(""); setOpen(false); toast(`Taxonomy version ${d.version} is active`); } });
  const rerun = useMutation({ mutationFn: () => api<{ queued: number }>("/taxonomy/reextract", { method: "POST" }), onSuccess: (r) => toast(`Extraction queued for ${r.queued} documents`) });
  return <Load q={q}>{(t) => {
    const src = t.content.categories.find((c) => c.id === id) ?? t.content.categories[0];
    const c = draft[src.id] ?? src;
    const upd = (p: Partial<Category>) => setDraft({ ...draft, [src.id]: { ...c, ...p } as Category });
    const dirty = Object.keys(draft).length;
    return (
      <>
        <div className="mb-4 flex flex-wrap items-center gap-3"><Badge tone="accent">Version {t.version} active</Badge><span className="flex-1 text-[13px] text-ink-2">{dirty ? `${dirty} ${dirty === 1 ? "category has" : "categories have"} unsaved edits` : "Each save creates a version. Signals record the version that produced them."}</span>{isAdmin && <>{dirty > 0 && <Button onClick={() => setDraft({})}>Discard</Button>}<Button loading={rerun.isPending} disabled={dirty > 0} onClick={() => rerun.mutate()}>Rerun extraction</Button><Button variant="primary" disabled={!dirty} onClick={() => setOpen(true)}>Save new version</Button></>}</div>
        <div className="grid rounded-lg border bg-surface lg:grid-cols-[250px_1fr]">
          <ul className="max-h-72 overflow-y-auto border-b p-2 lg:max-h-none lg:border-r lg:border-b-0">{t.content.categories.map((x) => <li key={x.id}><button aria-pressed={x.id === c.id} onClick={() => setId(x.id)} className={cn("flex w-full items-center justify-between rounded-md px-3 py-2 text-left text-[13px]", x.id === c.id ? "bg-elevated" : "text-ink-2 hover:bg-surface-2")}>{x.label}{draft[x.id] && <span className="size-1.5 rounded-full bg-warning" title="Unsaved" />}</button></li>)}</ul>
          <div className="space-y-4 p-5"><p className="font-mono text-xs text-ink-2">{c.id}</p><div className="grid gap-4 sm:grid-cols-[1fr_2fr]"><Field label="Label"><Input disabled={!isAdmin} value={c.label} onChange={(e) => upd({ label: e.target.value })} /></Field><Field label="Description"><Input disabled={!isAdmin} value={c.description} onChange={(e) => upd({ description: e.target.value })} /></Field></div><div className="grid gap-4 sm:grid-cols-2">{LISTS.map(([k, l, h]) => <Field key={k} label={`${l}, one per line`} hint={h}><Textarea rows={5} disabled={!isAdmin} className="font-mono text-xs" value={(c[k] ?? []).join("\n")} onChange={(e) => upd({ [k]: e.target.value.split("\n") })} /></Field>)}</div><details className="text-xs"><summary className="text-ink-2">Extraction rules and impact baselines</summary><pre className="mt-2 overflow-x-auto rounded-md border bg-bg p-3 font-mono text-[11px] leading-relaxed text-ink-2">{JSON.stringify({ extraction: c.extraction, impact: c.impact }, null, 2)}</pre></details></div>
        </div>
        <Panel className="mt-5" title="Version history"><ul className="divide-y text-[13px]">{t.versions.map((v) => <li key={v.version} className="flex items-center gap-3 py-2"><span className="font-mono text-xs">v{v.version}</span><span className="flex-1">{v.note}</span><span className="text-xs text-ink-2">{v.by ?? "System"}, {fmtTime(v.created_at)}</span>{v.active && <Badge tone="accent">Active</Badge>}</li>)}</ul></Panel>
        <Dialog open={open} onOpenChange={setOpen} title="Save new taxonomy version"><form onSubmit={(e) => { e.preventDefault(); save.mutate(); }}><Field label="What changed and why"><Textarea required minLength={3} rows={3} value={note} onChange={(e) => setNote(e.target.value)} /></Field><div className="mt-4 flex justify-end"><Button type="submit" variant="primary" loading={save.isPending}>Save version</Button></div></form></Dialog>
      </>
    );
  }}</Load>;
}

function Audit() {
  const q = useQuery({ queryKey: ["audit"], queryFn: () => api<AuditRow[]>("/audit?limit=200") });
  return <Load q={q}>{(rows) => <Panel flush><ul className="divide-y">{rows.map((r) => <li key={r.id} className="grid gap-x-4 gap-y-1 px-5 py-2.5 text-[13px] sm:grid-cols-[150px_140px_180px_1fr]"><span className="text-ink-2">{fmtTime(r.created_at)}</span><span>{r.user ?? "System"}</span><span>{words(r.action)}</span><span className="truncate font-mono text-xs text-ink-2" title={JSON.stringify(r.detail, null, 1)}>{Object.keys(r.detail).length ? JSON.stringify(r.detail) : ""}</span></li>)}</ul></Panel>}</Load>;
}

export function SettingsView() {
  const { isAdmin } = useSession();
  const [tab, setTab] = useState("general");
  const q = useQuery({ queryKey: ["settings"], queryFn: () => api<Settings>("/settings") });
  return (
    <>
      <PageHeader title="Settings" sub={isAdmin ? undefined : "Only admins can make changes."} />
      <Load q={q}>{(d) => <Tabs value={tab} onChange={setTab} tabs={[{ id: "general", label: "Workspace and providers" }, { id: "users", label: "Users" }, { id: "taxonomy", label: "Taxonomy" }, { id: "retrieval", label: "Retrieval" }, { id: "scoring", label: "Impact scoring" }, ...(isAdmin ? [{ id: "audit", label: "Audit history" }] : [])]}><TabBody id="general"><General d={d} /></TabBody><TabBody id="users"><Users /></TabBody><TabBody id="taxonomy"><TaxonomyTab /></TabBody><TabBody id="retrieval"><Retrieval d={d.retrieval} /></TabBody><TabBody id="scoring"><ScoringTab d={d.scoring} /></TabBody><TabBody id="audit"><Audit /></TabBody></Tabs>}</Load>
    </>
  );
}
