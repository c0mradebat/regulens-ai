"use client";
import { useQuery } from "@tanstack/react-query";
import { Background, Controls, Handle, MarkerType, Position, ReactFlow, ReactFlowProvider, useReactFlow, type Edge, type Node, type NodeProps } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import dagre from "dagre";
import { Beaker, Building2, Factory, FileBadge, Landmark, MapPin, Network, Package, Radar, Search, ShieldAlert, Cog, Scale, X } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { Button, Empty, Input, Load, PageHeader, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { cn, words } from "@/lib/utils";
import type { GEntity, Graph } from "@/types";

const TYPES: Record<string, [string, React.ComponentType<{ className?: string; style?: React.CSSProperties }>, string]> = {
  Company: ["Companies", Building2, "#8dd8e9"], Facility: ["Facilities", Factory, "#eaf0f5"], Permit: ["Permits", FileBadge, "#9db7e8"], Agency: ["Agencies", Landmark, "#98a6b5"], GeographicRegion: ["Regions", MapPin, "#98a6b5"],
  Regulation: ["Regulations", Scale, "#9db7e8"], ProcessUnit: ["Process units", Cog, "#98a6b5"], Product: ["Products", Package, "#83bba0"], Pollutant: ["Pollutants", Beaker, "#d6aa68"], RegulatorySignal: ["Signals", Radar, "#8dd8e9"], ComplianceEvent: ["Compliance events", ShieldAlert, "#d98282"],
};
const W = 210, H = 52;
type Data = { name: string; label: string; on: boolean; dim: boolean };

function Entity({ data }: NodeProps<Node<Data>>) {
  const [, I, c] = TYPES[data.label] ?? TYPES.Regulation;
  return <div style={{ width: W, height: H }} className={cn("flex items-center gap-2.5 rounded-md border bg-surface px-3 transition-opacity", data.on && "border-accent bg-elevated", data.dim && "opacity-25")}><Handle type="target" position={Position.Left} className="!opacity-0" /><I className="size-4 shrink-0" style={{ color: c }} /><div className="min-w-0 leading-tight"><p className="truncate text-xs" title={data.name}>{data.name}</p><p className="text-[10.5px] text-ink-2">{words(data.label.replace(/([a-z])([A-Z])/g, "$1 $2"))}</p></div><Handle type="source" position={Position.Right} className="!opacity-0" /></div>;
}
const nodeTypes = { entity: Entity };

function Explorer() {
  const sp = useSearchParams();
  const flow = useReactFlow();
  const [q, setQ] = useState("");
  const [hidden, setHidden] = useState<Set<string>>(new Set(sp.get("entity") ? [] : ["ProcessUnit", "Agency", "RegulatorySignal", "Pollutant"]));
  const [rel, setRel] = useState("");
  const [sel, setSel] = useState<string | null>(sp.get("entity"));
  const [focus, setFocus] = useState<string | null>(sp.get("entity"));
  const [depth, setDepth] = useState(1);
  const whole = useQuery({ queryKey: ["graph"], queryFn: () => api<Graph>("/graph/search?limit=400") });
  const near = useQuery({ queryKey: ["graph", focus, depth], queryFn: () => api<Graph>(`/graph/neighbors/${focus}?depth=${depth}`), enabled: !!focus });
  const detail = useQuery({ queryKey: ["entity", sel], queryFn: () => api<GEntity>(`/graph/entity/${sel}`), enabled: !!sel });
  const g = focus ? near.data : whole.data;
  const { nodes, edges } = useMemo(() => {
    if (!g) return { nodes: [] as Node<Data>[], edges: [] as Edge[] };
    const E = g.edges.filter((e) => !rel || e.type === rel);
    const linked = new Set(E.flatMap((e) => [e.source, e.target]));
    const ns = g.nodes.filter((n) => (focus ? n.id === focus || !hidden.has(n.label) : !hidden.has(n.label)) && (!rel || linked.has(n.id)));
    const ok = new Set(ns.map((n) => n.id));
    const es = E.filter((e) => ok.has(e.source) && ok.has(e.target));
    const d = new dagre.graphlib.Graph().setGraph({ rankdir: "LR", nodesep: 10, ranksep: 70 }).setDefaultEdgeLabel(() => ({}));
    ns.forEach((n) => d.setNode(n.id, { width: W, height: H }));
    es.forEach((e) => d.setEdge(e.source, e.target));
    dagre.layout(d);
    const adj = new Set(sel ? es.filter((e) => e.source === sel || e.target === sel).flatMap((e) => [e.source, e.target]) : []);
    const term = q.trim().toLowerCase();
    return {
      nodes: ns.map((n) => { const p = d.node(n.id); return { id: n.id, type: "entity", position: { x: p.x - W / 2, y: p.y - H / 2 }, data: { name: n.name, label: n.label, on: n.id === sel, dim: term ? !n.name.toLowerCase().includes(term) : !!sel && ok.has(sel) && n.id !== sel && !adj.has(n.id) } }; }),
      edges: es.map((e) => { const on = e.source === sel || e.target === sel; return { id: e.id, source: e.source, target: e.target, label: on ? e.type.replace(/_/g, " ").toLowerCase() : undefined, labelStyle: { fill: "var(--ink-2)", fontSize: 10 }, labelBgStyle: { fill: "var(--bg)" }, markerEnd: { type: MarkerType.ArrowClosed, color: on ? "#8dd8e9" : "#34465a", width: 14, height: 14 }, style: { stroke: on ? "#8dd8e9" : "#34465a", strokeWidth: on ? 1.5 : 1, opacity: sel && !on ? 0.35 : 1 } }; }),
    };
  }, [g, hidden, rel, sel, q, focus]);
  const layoutKey = nodes.map((n) => n.id).join();
  useEffect(() => { const t = setTimeout(() => flow.fitView({ padding: 0.08, maxZoom: 1, duration: 250 }), 60); return () => clearTimeout(t); }, [layoutKey, flow]);
  useEffect(() => { const m = q.trim() && nodes.filter((n) => !n.data.dim); if (m && m.length) { const t = setTimeout(() => flow.fitView({ nodes: m.slice(0, 8), padding: 0.4, maxZoom: 1.1, duration: 300 }), 250); return () => clearTimeout(t); } }, [q]); // eslint-disable-line
  const expand = (x: string) => { setSel(x); setFocus(x); setHidden(new Set()); };
  const rels = [...new Set(whole.data?.edges.map((e) => e.type) ?? [])].sort();
  const counts = (whole.data?.nodes ?? []).reduce<Record<string, number>>((a, n) => ({ ...a, [n.label]: (a[n.label] ?? 0) + 1 }), {});
  return (
    <>
      <PageHeader title="Knowledge Graph" sub="Who operates what, under which permits, and what has changed. Every link keeps the passage that supports it." />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-64"><Search className="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-2" /><Input aria-label="Search the graph" placeholder="Find an entity" className="w-full pl-9" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <Select aria-label="Relationship type" value={rel} onChange={(e) => setRel(e.target.value)}><option value="">All relationships</option>{rels.map((r) => <option key={r} value={r}>{words(r)}</option>)}</Select>
        {focus && <><Select aria-label="Distance" value={depth} onChange={(e) => setDepth(Number(e.target.value))}><option value={1}>1 step away</option><option value={2}>2 steps away</option><option value={3}>3 steps away</option></Select><Button onClick={() => { setFocus(null); setSel(null); }}><Network />Show everything</Button></>}
      </div>
      <div className="mb-4 flex flex-wrap gap-1.5">{Object.entries(TYPES).filter(([k]) => counts[k]).map(([k, [label, I, c]]) => { const on = !hidden.has(k); return <button key={k} aria-pressed={on} onClick={() => setHidden((h) => { const s = new Set(h); if (on) s.add(k); else s.delete(k); return s; })} className={cn("inline-flex h-7 items-center gap-1.5 rounded-md border px-2 text-xs", on ? "bg-surface" : "text-ink-2 opacity-50")}><I className="size-3.5" style={{ color: c }} />{label}<span className="font-mono text-ink-2">{counts[k]}</span></button>; })}</div>
      <div className="relative h-[calc(100vh-20rem)] min-h-[480px] overflow-hidden rounded-lg border">
        <Load q={focus ? near : whole} height="h-full">{(d) => d.nodes.length ? <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} colorMode="dark" fitView minZoom={0.15} nodesConnectable={false} onNodeClick={(_, n) => setSel(n.id)} onNodeDoubleClick={(_, n) => expand(n.id)} onPaneClick={() => setSel(null)}><Background color="#1b2530" gap={24} /><Controls showInteractive={false} /></ReactFlow> : <Empty icon={Network} title="The graph is empty">Entities appear when documents finish processing.</Empty>}</Load>
        {sel && detail.data && (
          <aside aria-label="Entity details" className="absolute inset-y-3 right-3 w-[min(340px,calc(100%-1.5rem))] overflow-y-auto rounded-lg border bg-surface p-4 shadow-2xl">
            <div className="flex items-start justify-between gap-2"><div><p className="text-xs text-ink-2">{detail.data.label.replace(/([a-z])([A-Z])/g, "$1 $2")}</p><h2 className="mt-0.5 leading-snug font-medium">{detail.data.name}</h2></div><button aria-label="Close details" onClick={() => setSel(null)}><X className="size-4 text-ink-2" /></button></div>
            <div className="mt-3 flex flex-wrap gap-2">{focus !== sel && <Button size="sm" onClick={() => expand(sel)}><Network />Expand neighbors</Button>}{detail.data.props.signal_id && <Button asChild size="sm"><Link href={`/signals/${detail.data.props.signal_id}`}>Open signal</Link></Button>}{detail.data.props.document_id && <Button asChild size="sm"><Link href={`/documents/${detail.data.props.document_id}`}>Open document</Link></Button>}</div>
            <p className="mt-5 mb-1 text-xs text-ink-2">{detail.data.relations.length} relationships</p>
            <ul className="divide-y">{detail.data.relations.map((r) => <li key={r.id} className="py-2.5 text-[13px]"><p><span className="text-ink-2">{r.outgoing ? words(r.type).toLowerCase() : `${words(r.type).toLowerCase()} ←`}</span> <button className="text-left hover:text-accent" onClick={() => setSel(r.other.id)}>{r.other.name}</button></p>{r.evidence[0] && <Link href={`/documents/${r.evidence[0].document_id}?page=${r.evidence[0].page}${r.evidence[0].quote ? `&quote=${encodeURIComponent(r.evidence[0].quote.slice(0, 600))}` : ""}`} className="mt-1 block text-xs text-ink-2 hover:text-accent">{r.evidence[0].quote ? `“${r.evidence[0].quote.slice(0, 130)}${r.evidence[0].quote.length > 130 ? "…" : ""}”` : r.evidence[0].document_title}, page {r.evidence[0].page}</Link>}</li>)}</ul>
          </aside>
        )}
      </div>
      <p className="mt-2 text-xs text-ink-2">Select an entity to see its evidence. Double-click to expand its neighbors.</p>
    </>
  );
}
export const GraphExplorer = () => <ReactFlowProvider><Explorer /></ReactFlowProvider>;
