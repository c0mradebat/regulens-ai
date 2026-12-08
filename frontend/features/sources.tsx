"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { RunStatus } from "@/components/badges";
import { useToast } from "@/components/providers";
import { Badge, Button, Dialog, Empty, Field, Input, Load, PageHeader, type Tone } from "@/components/ui";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api";
import { ago, fmtDate, words } from "@/lib/utils";
import type { Source, SourceRecord } from "@/types";

const FRESH: Record<string, [Tone, string]> = { fresh: ["success", "Fresh"], aging: ["warning", "Over a day old"], stale: ["danger", "Over a week old"], never: ["neutral", "No data yet"] };

function Records({ s }: { s: Source }) {
  const { canEdit } = useSession();
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["records", s.id], queryFn: () => api<SourceRecord[]>(`/sources/${s.id}/records`) });
  const imp = useMutation({ mutationFn: (id: string) => api<{ document_id: string; duplicate: boolean }>(`/sources/records/${id}/import`, { method: "POST" }), onSuccess: (r) => { toast(r.duplicate ? "Already in the library" : "Imported. Processing has started."); qc.invalidateQueries(); } });
  return <Load q={q}>{(rows) => rows.length ? <ul className="divide-y">{rows.map((r) => <li key={r.id} className="py-3 text-[13px]"><div className="flex items-start justify-between gap-4"><div className="min-w-0"><p className="leading-snug">{r.title}</p><p className="mt-1 text-xs text-ink-2"><span className="font-mono">{r.identifier}</span>{r.publication_date && `, published ${fmtDate(r.publication_date)}`}, retrieved {ago(r.retrieved_at)}</p>{r.summary && <p className="mt-1.5 line-clamp-2 text-xs text-ink-2">{r.summary}</p>}<p className="mt-1 text-[11px] text-ink-2">{r.attribution}</p></div><div className="flex shrink-0 gap-1.5">{r.url && <Button asChild size="sm" variant="ghost"><a href={r.url} target="_blank" rel="noreferrer" aria-label="Open at source"><ExternalLink /></a></Button>}{r.document_id ? <Button asChild size="sm"><Link href={`/documents/${r.document_id}`}>Open</Link></Button> : r.importable && canEdit && <Button size="sm" loading={imp.isPending && imp.variables === r.id} disabled={imp.isPending} onClick={() => imp.mutate(r.id)}>Import</Button>}</div></div></li>)}</ul> : <Empty title="No records yet">Synchronize this source to retrieve records.</Empty>}</Load>;
}

function Card({ s }: { s: Source }) {
  const qc = useQueryClient();
  const toast = useToast();
  const { canEdit } = useSession();
  const [open, setOpen] = useState(false);
  const [cfg, setCfg] = useState<Record<string, string>>(Object.fromEntries(Object.entries(s.config).map(([k, v]) => [k, String(v)])));
  const inval = () => qc.invalidateQueries({ queryKey: ["sources"] });
  const sync = useMutation({ mutationFn: async () => { await api(`/sources/${s.id}`, { method: "PATCH", json: { config: cfg } }); return api(`/sources/${s.id}/sync`, { method: "POST" }); }, onSuccess: () => { inval(); toast(`${s.name} is synchronizing`); } });
  const [tone, label] = FRESH[s.freshness];
  return (
    <section className="flex flex-col rounded-lg border bg-surface p-5" data-testid={`source-${s.kind}`}>
      <div className="flex items-start justify-between gap-3"><h2 className="font-medium">{s.name}</h2>{s.needs_configuration ? <Badge tone="warning">Needs configuration</Badge> : s.status === "never_synced" ? <Badge>Not synced</Badge> : s.status === "ok" ? <Badge tone="success">Connected</Badge> : s.status === "ready" ? <Badge tone="success">Ready</Badge> : <RunStatus status={s.status} />}</div>
      <p className="mt-1.5 text-[13px] text-ink-2">{s.description}</p>
      <dl className="mt-4 grid grid-cols-3 gap-3 border-y py-3 text-[13px]"><div><dt className="text-xs text-ink-2">{s.syncable ? "Records" : "Documents"}</dt><dd className="font-mono">{s.records_retrieved}</dd></div><div><dt className="text-xs text-ink-2">{s.syncable ? "Last sync" : "Last import"}</dt><dd>{ago(s.last_synced_at)}</dd></div><div><dt className="text-xs text-ink-2">Freshness</dt><dd><Badge tone={tone}>{label}</Badge></dd></div></dl>
      {s.last_error && <p role="alert" className="mt-3 text-[13px] text-danger">{s.last_error}</p>}
      {s.syncable && canEdit && <div className="mt-4 grid grid-cols-2 gap-3">{Object.keys(s.config).map((k) => <Field key={k} label={k === "cik" ? "Company CIK" : words(k)}><Input value={cfg[k]} onChange={(e) => setCfg({ ...cfg, [k]: e.target.value })} /></Field>)}</div>}
      <div className="mt-auto flex gap-2 pt-4">{s.syncable ? <>{canEdit && <Button disabled={s.needs_configuration} loading={sync.isPending || s.status === "syncing"} onClick={() => sync.mutate()}><RefreshCw />Synchronize</Button>}<Button variant="ghost" disabled={!s.records_retrieved} onClick={() => setOpen(true)}>View records</Button></> : <Button asChild><Link href="/documents?upload=1">Import documents</Link></Button>}</div>
      <Dialog wide open={open} onOpenChange={setOpen} title={`${s.name} records`}>{open && <Records s={s} />}</Dialog>
    </section>
  );
}

export function Sources() {
  const q = useQuery({ queryKey: ["sources"], queryFn: () => api<Source[]>("/sources"), refetchInterval: (x) => (x.state.data?.some((s) => s.status === "syncing") ? 1500 : false) });
  return <><PageHeader title="Data Sources" sub="Official connectors and manual imports. Records keep their publisher, link and retrieval time." /><Load q={q}>{(d) => <div className="grid gap-5 md:grid-cols-2 2xl:grid-cols-3">{d.map((s) => <Card key={s.id} s={s} />)}</div>}</Load></>;
}
