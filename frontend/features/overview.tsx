"use client";
import { useQuery } from "@tanstack/react-query";
import { FileText } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { BAND_COLOR, DocStatus, Origin } from "@/components/badges";
import { axis, BarList, tooltipStyle } from "@/components/charts";
import { DataTable } from "@/components/data-table";
import { signalColumns } from "@/components/signal-columns";
import { Button, Empty, Load, PageHeader, Panel } from "@/components/ui";
import { api, qs } from "@/lib/api";
import { ago, words } from "@/lib/utils";
import type { Overview as O } from "@/types";

function Kpi({ label, value, note, href }: { label: string; value: number; note: string; href: string }) {
  return <Link href={href} className="block bg-surface px-5 py-4 transition-colors hover:bg-surface-2"><p className="text-[13px] text-ink-2">{label}</p><p className="mt-1.5 text-[30px] leading-none font-semibold tracking-[-0.02em] tabular-nums">{value}</p><p className="mt-2 text-xs text-ink-2">{note}</p></Link>;
}
const month = (m: string) => new Date(`${m}-15`).toLocaleDateString("en-US", { month: "short" });

export function Overview() {
  const router = useRouter();
  const q = useQuery({ queryKey: ["overview"], queryFn: () => api<O>("/overview"), refetchInterval: 30_000 });
  return (
    <>
      <PageHeader title="Regulatory Intelligence" sub="Understand regulatory developments and their potential business impact."><Button asChild><Link href="/documents?upload=1">Add documents</Link></Button><Button asChild variant="primary"><Link href="/signals?review_status=pending">Review signals</Link></Button></PageHeader>
      <Load q={q} height="h-[70vh]">{(d) => {
        const total = d.impact.reduce((a, b) => a + b.count, 0);
        if (!d.kpis.documents) return <Panel><Empty icon={FileText} title="No documents yet">Upload a permit to begin, or run the seed script to load the demonstration corpus.</Empty></Panel>;
        return (
          <div className="space-y-5">
            <div className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-line xl:grid-cols-4">
              <Kpi label="Documents monitored" value={d.kpis.documents} href="/documents" note={d.kpis.documents_failed ? `${d.kpis.documents_failed} failed to process` : "All processed without failures"} />
              <Kpi label="New signals detected" value={d.kpis.new_signals} href="/signals" note={`Last 7 days, ${d.kpis.signals} in total`} />
              <Kpi label="High-impact developments" value={d.kpis.high_impact} href="/signals?sort=impact" note={d.kpis.high_impact_provisional ? `${d.kpis.high_impact_provisional} still provisional` : "Critical and high"} />
              <Kpi label="Pending analyst reviews" value={d.kpis.pending} href="/signals?review_status=pending" note={d.kpis.pending ? "Waiting for a decision" : "Review queue is clear"} />
            </div>
            <div className="grid gap-5 xl:grid-cols-3">
              <Panel className="xl:col-span-2" title="Signal activity" hint="Signals by publication month, last 12 months">
                <div className="h-56"><ResponsiveContainer width="100%" height="100%"><BarChart data={d.activity} margin={{ left: -28, top: 8, right: 4 }}><CartesianGrid vertical={false} stroke="var(--line)" /><XAxis dataKey="month" tickFormatter={month} {...axis} /><YAxis allowDecimals={false} {...axis} axisLine={false} /><Tooltip {...tooltipStyle} labelFormatter={(m) => new Date(`${m}-15`).toLocaleDateString("en-US", { month: "long", year: "numeric" })} /><Bar dataKey="signals" name="Signals" fill="var(--series-1)" radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false} /></BarChart></ResponsiveContainer></div>
              </Panel>
              <Panel title="Impact distribution" hint="Heuristic score, not a risk assessment">
                <div className="mb-5 flex h-3 gap-0.5 overflow-hidden rounded">{d.impact.filter((b) => b.count).map((b) => <div key={b.band} title={`${words(b.band)}: ${b.count}`} style={{ flex: b.count, background: BAND_COLOR[b.band] }} />)}</div>
                <ul className="divide-y text-[13px]">{d.impact.map((b) => <li key={b.band}><Link href={`/signals?impact=${b.band}`} className="flex items-center gap-3 py-2.5 hover:text-accent"><span className="size-2.5 rounded-sm" style={{ background: BAND_COLOR[b.band] }} />{words(b.band)}<span className="ml-auto font-mono text-xs tabular-nums">{b.count}</span><span className="w-10 text-right text-xs text-ink-2">{total ? Math.round((b.count / total) * 100) : 0}%</span></Link></li>)}</ul>
              </Panel>
            </div>
            <Panel flush title="Recent developments" action={<Link href="/signals" className="text-xs text-accent hover:underline">View all signals</Link>}>
              <DataTable data={d.recent_signals} columns={signalColumns(d.category_labels)} onRow={(s) => router.push(`/signals/${s.id}`)} empty={<Empty title="No signals detected yet" />} />
              {d.recent_signals.some((s) => s.impact_provisional) && <p className="border-t px-5 py-2.5 text-xs text-ink-2">* Provisional. The change is proposed or the evidence is weak.</p>}
            </Panel>
            <div className="grid gap-5 md:grid-cols-2 2xl:grid-cols-4">
              <Panel title="Signals by category"><BarList rows={d.categories.slice(0, 7).map((c) => ({ label: c.label, value: c.count, href: `/signals${qs({ signal_type: c.id })}` }))} /></Panel>
              <Panel title="Most affected facilities"><BarList rows={d.facilities.map((f) => ({ label: f.name, value: f.count, href: `/signals${qs({ facility: f.name })}` }))} /></Panel>
              <Panel title="Developments by region"><BarList rows={d.regions.map((r) => ({ label: r.name, value: r.count, href: `/signals${qs({ jurisdiction: r.name })}` }))} /></Panel>
              <Panel title="Recent ingestion">
                <ul className="divide-y">{d.recent_documents.slice(0, 5).map((x) => <li key={x.id} className="py-2.5 first:pt-0"><Link href={`/documents/${x.id}`} className="block truncate text-[13px] hover:text-accent">{x.title}</Link><div className="mt-1.5 flex flex-wrap items-center gap-1.5">{x.status !== "completed" && <DocStatus status={x.status} />}<Origin origin={x.origin} /><span className="text-xs text-ink-2">{ago(x.created_at)}</span></div></li>)}</ul>
              </Panel>
            </div>
          </div>
        );
      }}</Load>
    </>
  );
}
