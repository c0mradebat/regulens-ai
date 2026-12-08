"use client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Radar, Search } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { DataTable } from "@/components/data-table";
import { signalColumns } from "@/components/signal-columns";
import { Button, Empty, Input, Load, PageHeader, Panel, Select } from "@/components/ui";
import { api, qs } from "@/lib/api";
import type { Facets, Paged, Signal } from "@/types";

const KEYS = ["q", "signal_type", "jurisdiction", "facility", "impact", "min_confidence", "review_status", "sort", "page"] as const;

export function Signals() {
  const router = useRouter();
  const sp = useSearchParams();
  const f = Object.fromEntries(KEYS.map((k) => [k, sp.get(k) ?? ""])) as Record<(typeof KEYS)[number], string>;
  const set = (patch: Partial<typeof f>) => router.replace(`/signals${qs({ ...f, page: "", ...patch })}`, { scroll: false });
  const [text, setText] = useState(f.q);
  useEffect(() => setText(f.q), [f.q]);
  useEffect(() => { if (text === f.q) return; const t = setTimeout(() => set({ q: text }), 300); return () => clearTimeout(t); }); // eslint-disable-line
  const facets = useQuery({ queryKey: ["facets"], queryFn: () => api<Facets>("/signals/facets") });
  const q = useQuery({ queryKey: ["signals", f], queryFn: () => api<Paged<Signal>>(`/signals${qs({ ...f, page_size: 25 })}`), placeholderData: keepPreviousData });
  const page = Number(f.page || 1);
  const filtered = KEYS.some((k) => k !== "sort" && k !== "page" && f[k]);
  const sel = (k: keyof typeof f, label: string, opts: [string, string][]) => <Select key={k} aria-label={label} value={f[k]} onChange={(e) => set({ [k]: e.target.value })} className="max-w-52"><option value="">{label}</option>{opts.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select>;
  return (
    <>
      <PageHeader title="Signal Intelligence" sub="Investigate what changed, how strong the evidence is, and what needs a decision." />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-72"><Search className="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-2" /><Input aria-label="Search signals" placeholder="Search signals" className="w-full pl-9" value={text} onChange={(e) => setText(e.target.value)} /></div>
        {sel("signal_type", "All categories", Object.entries(facets.data?.categories ?? {}))}
        {sel("jurisdiction", "All jurisdictions", (facets.data?.jurisdictions ?? []).map((x) => [x, x]))}
        {sel("facility", "All facilities", (facets.data?.facilities ?? []).map((x) => [x, x]))}
        {sel("impact", "Any impact", [["critical", "Critical"], ["high", "High"], ["medium", "Medium"], ["low", "Low"]])}
        {sel("min_confidence", "Any confidence", [["0.9", "90% or more"], ["0.75", "75% or more"], ["0.6", "60% or more"]])}
        {sel("review_status", "Any review status", [["pending", "Pending review"], ["approved", "Approved"], ["rejected", "Rejected"], ["needs_evidence", "Needs evidence"], ["escalated", "Escalated"]])}
        {filtered && <Button variant="ghost" onClick={() => router.replace("/signals")}>Clear filters</Button>}
        <label className="ml-auto flex items-center gap-2 text-xs text-ink-2">Sort by<Select value={f.sort || "latest"} onChange={(e) => set({ sort: e.target.value })}><option value="latest">Latest</option><option value="impact">Impact</option><option value="confidence">Confidence</option></Select></label>
      </div>
      <Load q={q}>{(d) => (
        <Panel flush>
          <DataTable data={d.items} columns={signalColumns(facets.data?.categories ?? {})} sortable={false} onRow={(s) => router.push(`/signals/${s.id}`)} empty={<Empty icon={Radar} title={filtered ? "No signals match these filters" : "No signals yet"}>{filtered ? "Clear a filter to widen the search." : "Signals appear here when documents finish processing."}</Empty>} />
          <div className="flex items-center justify-between border-t px-5 py-2.5 text-xs text-ink-2"><span>{d.total} {d.total === 1 ? "signal" : "signals"}. * marks a provisional impact score.</span>{d.total > 25 && <span className="flex items-center gap-2"><Button size="sm" disabled={page < 2} onClick={() => set({ page: String(page - 1) })}>Previous</Button>Page {page} of {Math.ceil(d.total / 25)}<Button size="sm" disabled={page * 25 >= d.total} onClick={() => set({ page: String(page + 1) })}>Next</Button></span>}</div>
        </Panel>
      )}</Load>
    </>
  );
}
