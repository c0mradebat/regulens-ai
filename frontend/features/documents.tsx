"use client";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Copy, FileText, Link2, RotateCcw, Search, UploadCloud } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { DocStatus, isBusy, Origin } from "@/components/badges";
import { DataTable } from "@/components/data-table";
import { useToast } from "@/components/providers";
import { Badge, Button, Dialog, Empty, Input, Load, PageHeader, Panel, Select } from "@/components/ui";
import { useSession } from "@/hooks/use-session";
import { api, qs } from "@/lib/api";
import { cn, fmtDate } from "@/lib/utils";
import type { Doc, Paged, UploadResult } from "@/types";

function Upload({ done }: { done: () => void }) {
  const ref = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [url, setUrl] = useState("");
  const qc = useQueryClient();
  const ok = () => qc.invalidateQueries();
  const up = useMutation({ mutationFn: (files: File[]) => { const f = new FormData(); files.forEach((x) => f.append("files", x)); return api<UploadResult[]>("/documents/upload", { method: "POST", body: f }); }, onSuccess: ok });
  const imp = useMutation({ mutationFn: () => api<UploadResult>("/documents/import-url", { method: "POST", json: { url } }), onSuccess: () => { setUrl(""); ok(); } });
  const results = [...(up.data ?? []), ...(imp.data ? [imp.data] : [])];
  const send = (l: FileList | null) => l?.length && up.mutate([...l]);
  return (
    <div className="space-y-5">
      <button onClick={() => ref.current?.click()} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); send(e.dataTransfer.files); }} className={cn("flex w-full flex-col items-center gap-2 rounded-lg border border-dashed px-6 py-10 transition-colors", over ? "border-accent bg-accent/5" : "hover:border-ink-2")}>
        <UploadCloud className="size-6 text-ink-2" /><span className="font-medium">{up.isPending ? "Uploading…" : "Choose files or drop them here"}</span><span className="text-xs text-ink-2">PDF, DOCX, TXT or Markdown, up to 40 MB each</span>
      </button>
      <input ref={ref} data-testid="file-input" type="file" multiple accept=".pdf,.docx,.txt,.md" className="hidden" onChange={(e) => { send(e.target.files); e.target.value = ""; }} />
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); imp.mutate(); }}><Input type="url" required aria-label="Public document URL" placeholder="https:// link to a public document" className="min-w-0 flex-1" value={url} onChange={(e) => setUrl(e.target.value)} /><Button type="submit" loading={imp.isPending}><Link2 />Import</Button></form>
      {results.length > 0 && <ul className="divide-y rounded-md border text-[13px]">{results.map((r, i) => <li key={i} className="flex items-center justify-between gap-3 px-3 py-2"><span className="truncate">{r.filename}</span><span className={cn("text-right text-xs", r.error ? "text-danger" : r.duplicate ? "text-warning" : "text-success")}>{r.error ?? (r.duplicate ? "Already in the library" : "Processing")}</span></li>)}</ul>}
      {results.length > 0 && <div className="flex justify-end"><Button variant="primary" onClick={done}>Done</Button></div>}
    </div>
  );
}

export function Documents() {
  const router = useRouter();
  const sp = useSearchParams();
  const toast = useToast();
  const qc = useQueryClient();
  const { canEdit } = useSession();
  const [open, setOpen] = useState(sp.get("upload") === "1");
  const [f, set] = useState({ q: "", status: "", jurisdiction: "", agency: "", origin: "", file_type: "" });
  const [term, setTerm] = useState("");
  useEffect(() => { const t = setTimeout(() => set((x) => ({ ...x, q: term })), 250); return () => clearTimeout(t); }, [term]);
  const all = useQuery({ queryKey: ["documents", "all"], queryFn: () => api<Paged<Doc>>("/documents?page_size=200") });
  const q = useQuery({ queryKey: ["documents", f], queryFn: () => api<Paged<Doc>>(`/documents${qs({ ...f, page_size: 200 })}`), placeholderData: keepPreviousData, refetchInterval: (x) => (x.state.data?.items.some((d) => isBusy(d.status)) ? 1500 : false) });
  const retry = useMutation({ mutationFn: (id: string) => api(`/documents/${id}/process`, { method: "POST" }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["documents"] }); toast("Processing restarted"); } });
  const vals = (k: "jurisdiction" | "agency") => [...new Set(all.data?.items.map((d) => d[k]).filter(Boolean) as string[])].sort();
  const sel = (k: keyof typeof f, label: string, opts: [string, string][]) => <Select aria-label={label} className="max-w-52" value={f[k]} onChange={(e) => set({ ...f, [k]: e.target.value })}><option value="">{label}</option>{opts.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select>;
  const columns: ColumnDef<Doc>[] = [
    { accessorKey: "title", header: "Document", cell: ({ row: { original: d } }) => <div className="min-w-64 max-w-md"><Link href={`/documents/${d.id}`} className="leading-snug hover:text-accent">{d.title}</Link><p className="mt-0.5 truncate text-xs text-ink-2">{d.facility_name ?? d.filename}</p></div> },
    { accessorKey: "status", header: "Status", cell: ({ row: { original: d } }) => <div className="flex items-center gap-2"><DocStatus status={d.status} />{d.status === "failed" && canEdit && <Button size="sm" variant="ghost" title={d.error ?? ""} onClick={() => retry.mutate(d.id)}><RotateCcw />Retry</Button>}</div> },
    { accessorKey: "origin", header: "Source", cell: ({ row: { original: d } }) => <div className="flex gap-1.5"><Origin origin={d.origin} />{(d.duplicate_uploads > 0 || d.near_duplicate_of) && <Badge title={d.near_duplicate_of ? "Same text as another document" : `Uploaded again ${d.duplicate_uploads} time(s)`}><Copy />Duplicate</Badge>}</div> },
    { accessorKey: "agency", header: "Agency", cell: ({ getValue }) => <span className="block max-w-56 truncate text-ink-2">{getValue<string>() ?? "–"}</span> },
    { accessorKey: "jurisdiction", header: "Jurisdiction", cell: ({ getValue }) => <span className="whitespace-nowrap text-ink-2">{getValue<string>() ?? "–"}</span> },
    { accessorKey: "publication_date", header: "Published", cell: ({ getValue }) => <span className="whitespace-nowrap text-ink-2">{fmtDate(getValue<string>())}</span> },
    { accessorKey: "file_type", header: "Type", cell: ({ row: { original: d } }) => <span className="font-mono text-xs text-ink-2 uppercase">{d.file_type}{d.ocr_pages > 0 && " ocr"}</span> },
    { accessorKey: "page_count", header: "Pages", cell: ({ getValue }) => <span className="font-mono text-xs">{getValue<number>()}</span> },
    { accessorKey: "signal_count", header: "Signals", cell: ({ getValue }) => <span className="font-mono text-xs">{getValue<number>()}</span> },
  ];
  return (
    <>
      <PageHeader title="Documents" sub="Permits, amendments and notices, with their structure and page numbers preserved.">{canEdit && <Button variant="primary" onClick={() => setOpen(true)}><UploadCloud />Add documents</Button>}</PageHeader>
      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative w-full sm:w-72"><Search className="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-2" /><Input aria-label="Search documents" placeholder="Search documents" className="w-full pl-9" value={term} onChange={(e) => setTerm(e.target.value)} /></div>
        {sel("status", "Any status", [["completed", "Completed"], ["failed", "Failed"], ["uploaded", "Uploaded"]])}{sel("origin", "Any source", [["official", "Official source"], ["imported", "Imported"], ["synthetic", "Synthetic demo"]])}{sel("jurisdiction", "All jurisdictions", vals("jurisdiction").map((x) => [x, x]))}{sel("agency", "All agencies", vals("agency").map((x) => [x, x]))}{sel("file_type", "Any file type", [["pdf", "PDF"], ["docx", "DOCX"], ["txt", "Text"], ["md", "Markdown"]])}
      </div>
      <Load q={q}>{(d) => <Panel flush><DataTable data={d.items} columns={columns} onRow={(x) => router.push(`/documents/${x.id}`)} empty={<Empty icon={FileText} title="No documents found">Add a document or clear the filters.</Empty>} /><p className="border-t px-5 py-2.5 text-xs text-ink-2">{d.total} {d.total === 1 ? "document" : "documents"}</p></Panel>}</Load>
      <Dialog open={open} onOpenChange={setOpen} title="Add documents" description="Files are processed as soon as they arrive.">{open && <Upload done={() => setOpen(false)} />}</Dialog>
    </>
  );
}
