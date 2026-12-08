"use client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { GitBranch } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { RunStatus } from "@/components/badges";
import { DataTable } from "@/components/data-table";
import { Empty, Load, PageHeader, Panel, Select } from "@/components/ui";
import { api, qs } from "@/lib/api";
import { fmtMs, fmtTime, words } from "@/lib/utils";
import type { Paged, Trace } from "@/types";

const columns: ColumnDef<Trace>[] = [
  { accessorKey: "name", header: "Execution", cell: ({ row: { original: t } }) => <Link href={`/traces/${t.id}`} className="block max-w-xl min-w-60 truncate hover:text-accent">{t.name}</Link> },
  { accessorKey: "kind", header: "Kind", cell: ({ getValue }) => <span className="text-ink-2">{words(getValue<string>())}</span> },
  { accessorKey: "status", header: "Status", cell: ({ getValue }) => <RunStatus status={getValue<string>()} /> },
  { accessorKey: "duration_ms", header: "Duration", cell: ({ getValue }) => <span className="font-mono text-xs whitespace-nowrap">{fmtMs(getValue<number>())}</span> },
  { id: "tokens", header: "Tokens", accessorFn: (t) => t.tokens_in + t.tokens_out, cell: ({ getValue }) => <span className="font-mono text-xs">{getValue<number>()}</span> },
  { accessorKey: "cost_usd", header: "Cost", cell: ({ getValue }) => <span className="font-mono text-xs">${getValue<number>().toFixed(4)}</span> },
  { accessorKey: "created_at", header: "Started", cell: ({ getValue }) => <span className="whitespace-nowrap text-ink-2">{fmtTime(getValue<string>())}</span> },
  { accessorKey: "id", header: "ID", cell: ({ getValue }) => <span className="font-mono text-xs text-ink-2">{getValue<string>().slice(0, 8)}</span> },
];
export function Traces() {
  const router = useRouter();
  const [kind, setKind] = useState("");
  const [status, setStatus] = useState("");
  const q = useQuery({ queryKey: ["traces", kind, status], queryFn: () => api<Paged<Trace>>(`/traces${qs({ kind, status, page_size: 100 })}`), placeholderData: keepPreviousData });
  return (
    <>
      <PageHeader title="Decision Traces" sub="Every processing run and research answer, stage by stage." />
      <div className="mb-4 flex gap-2"><Select aria-label="Kind" value={kind} onChange={(e) => setKind(e.target.value)}><option value="">All kinds</option><option value="document">Document</option><option value="research">Research</option></Select><Select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">Any status</option><option value="ok">OK</option><option value="warning">Warning</option><option value="failed">Failed</option></Select></div>
      <Load q={q}>{(d) => <Panel flush><DataTable data={d.items} columns={columns} onRow={(t) => router.push(`/traces/${t.id}`)} empty={<Empty icon={GitBranch} title="No traces found" />} /><p className="border-t px-5 py-2.5 text-xs text-ink-2">{d.total} executions{d.total > 100 && ", latest 100 shown"}</p></Panel>}</Load>
    </>
  );
}
