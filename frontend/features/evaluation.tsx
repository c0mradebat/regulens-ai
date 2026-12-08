"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Play, TrendingDown, TrendingUp } from "lucide-react";
import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { RunStatus } from "@/components/badges";
import { axis, tooltipStyle } from "@/components/charts";
import { useToast } from "@/components/providers";
import { Button, Empty, ErrorNote, Facts, Load, PageHeader, Panel, Select } from "@/components/ui";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api";
import { cn, fmtMs, fmtTime, pct } from "@/lib/utils";
import type { EvalResult, EvalRun, Strategy } from "@/types";

interface Data { runs: EvalRun[]; datasets: { id: string; name: string; description: string; questions: number; documents: number }[] }
const S: [Strategy, string][] = [["vector", "Vector"], ["vectorless", "Vectorless tree"], ["hybrid", "Hybrid"]];
const num = (v: unknown) => (typeof v === "number" ? v : null);

function Stat({ label, v, note }: { label: string; v: string; note?: string }) {
  return <div className="flex items-baseline justify-between gap-4 py-2 text-[13px]"><span>{label}{note && <span className="block text-xs text-ink-2">{note}</span>}</span><span className="font-mono tabular-nums">{v}</span></div>;
}

export function Evaluation() {
  const qc = useQueryClient();
  const toast = useToast();
  const { canEdit } = useSession();
  const [id, setId] = useState<string | null>(null);
  const [cmp, setCmp] = useState("");
  const [k, setK] = useState(5);
  const [scope, setScope] = useState<"known_signals" | "all">("known_signals");
  const q = useQuery({ queryKey: ["evaluations"], queryFn: () => api<Data>("/evaluations"), refetchInterval: (x) => (x.state.data?.runs.some((r) => ["queued", "running"].includes(r.status)) ? 1500 : false) });
  const done = q.data?.runs.filter((r) => r.status === "completed") ?? [];
  const run = done.find((r) => r.id === id) ?? done[0];
  const base = done.find((r) => r.id === cmp);
  const detail = useQuery({ queryKey: ["evaluation", run?.id], queryFn: () => api<EvalRun & { results: EvalResult[] }>(`/evaluations/${run!.id}`), enabled: !!run });
  const busy = q.data?.runs.find((r) => ["queued", "running"].includes(r.status));
  const [was, setWas] = useState(false);
  useEffect(() => { if (busy) setWas(true); else if (was) { setWas(false); setId(null); toast("Evaluation finished"); } }, [busy, was, toast]);
  const start = useMutation({ mutationFn: () => api("/evaluations/run", { method: "POST", json: { dataset_id: q.data!.datasets[0].id, k } }), onSuccess: () => qc.invalidateQueries({ queryKey: ["evaluations"] }) });
  return (
    <>
      <PageHeader title="Evaluation" sub="Measured quality of retrieval, extraction and answers against a labelled dataset.">{q.data?.datasets[0] && canEdit && <><Select aria-label="K" value={k} onChange={(e) => setK(Number(e.target.value))}>{[3, 5, 10].map((x) => <option key={x} value={x}>K = {x}</option>)}</Select><Button variant="primary" loading={start.isPending || !!busy} onClick={() => start.mutate()}><Play />{busy ? "Running" : "Run evaluation"}</Button></>}</PageHeader>
      <Load q={q}>{(d) => {
        const failed = d.runs[0]?.status === "failed" ? d.runs[0] : null;
        const ds = d.datasets.find((x) => x.id === run?.dataset_id) ?? d.datasets[0];
        if (!run) return <div className="space-y-4">{failed && <ErrorNote error={new Error(failed.error ?? "The evaluation failed")} />}<Panel><Empty icon={Activity} title={busy ? "The first evaluation is running" : "No measurements yet"}>{d.datasets.length ? "Run an evaluation to measure the current configuration." : "Seed the demonstration workspace to add a labelled dataset."}</Empty></Panel></div>;
        const m = run.metrics, R = m.retrieval![scope], x = m.extraction ?? {}, g = m.generation ?? {};
        const chart = (["precision", "recall", "mrr", "ndcg"] as const).map((met) => ({ met: { precision: `Precision@${run.config.k}`, recall: `Recall@${run.config.k}`, mrr: "MRR", ndcg: `nDCG@${run.config.k}` }[met], ...Object.fromEntries(S.map(([s]) => [s, R[s]?.[met] ?? null])) }));
        const strategies = S.filter(([s]) => R[s]);
        const delta = (s: Strategy, met: "precision" | "recall" | "mrr" | "ndcg") => { const a = base?.metrics.retrieval?.[scope][s]?.[met], b = R[s]?.[met]; return a == null || b == null ? null : b - a; };
        const ex = detail.data?.results.filter((r) => r.strategy === "extraction") ?? [];
        const items = [...new Set(detail.data?.results.filter((r) => ["vector", "vectorless", "hybrid"].includes(r.strategy)).map((r) => r.item_id) ?? [])];
        return (
          <div className="space-y-5">
            {failed && <ErrorNote error={new Error(`The latest run failed: ${failed.error}`)} />}
            <div className="rounded-lg border bg-surface px-5 py-4 text-[13px]"><p><span className="font-medium">{ds?.name}.</span> <span className="text-ink-2">{ds?.description}</span></p></div>
            <div className="flex flex-wrap items-center gap-3 text-xs text-ink-2"><label className="flex items-center gap-2">Run<Select value={run.id} onChange={(e) => setId(e.target.value)}>{done.map((r, i) => <option key={r.id} value={r.id}>{fmtTime(r.created_at)}{i === 0 ? " (latest)" : ""}, K={r.config.k}</option>)}</Select></label><label className="flex items-center gap-2">Compare with<Select value={cmp} onChange={(e) => setCmp(e.target.value)}><option value="">None</option>{done.filter((r) => r.id !== run.id).map((r) => <option key={r.id} value={r.id}>{fmtTime(r.created_at)}, K={r.config.k}</option>)}</Select></label></div>
            {run.regressions.length > 0 && <Panel title="Changes since the previous run" hint="Differences above 0.02"><ul className="grid gap-x-8 sm:grid-cols-2">{run.regressions.map((r) => <li key={r.metric} className="flex items-center gap-2.5 py-1 text-[13px]">{r.regression ? <TrendingDown className="size-4 text-danger" /> : <TrendingUp className="size-4 text-success" />}<span className="flex-1">{r.metric}</span><span className="font-mono text-xs">{r.before.toFixed(3)} → {r.after.toFixed(3)}</span></li>)}</ul></Panel>}
            <Panel title="Retrieval quality" hint={scope === "known_signals" ? "Questions about known categories. The tree is given the category; the other two see only the question." : "Every answerable question. The tree does not handle open questions, so it is left out."} action={<Select aria-label="Question set" value={scope} onChange={(e) => setScope(e.target.value as typeof scope)}><option value="known_signals">Known signals ({m.retrieval!.known_signals.vector.n})</option><option value="all">All questions ({m.retrieval!.all.vector?.n})</option></Select>}>
              <div className="grid gap-6 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
                <div className="h-64"><ResponsiveContainer width="100%" height="100%"><BarChart data={chart} barGap={2} margin={{ left: -24, top: 8 }}><CartesianGrid vertical={false} stroke="var(--line)" /><XAxis dataKey="met" {...axis} /><YAxis domain={[0, 1]} ticks={[0, 0.25, 0.5, 0.75, 1]} {...axis} axisLine={false} /><Tooltip {...tooltipStyle} formatter={(v) => Number(v).toFixed(3)} /><Legend itemSorter={null} iconType="square" iconSize={10} formatter={(v) => <span style={{ color: "var(--ink-2)", fontSize: 12 }}>{v}</span>} />{S.map(([s, l], i) => R[s] && <Bar key={s} dataKey={s} name={l} fill={`var(--series-${i + 1})`} maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false} />)}</BarChart></ResponsiveContainer></div>
                <div className="overflow-x-auto"><table className="w-full text-[13px]"><thead><tr className="border-b text-left text-xs text-ink-2"><th className="py-2 font-normal">Approach</th>{[`P@${run.config.k}`, `R@${run.config.k}`, "MRR", "nDCG", "Misses", "p50", "p95"].map((h) => <th key={h} className="py-2 pl-3 text-right font-normal">{h}</th>)}</tr></thead><tbody className="divide-y">{strategies.map(([s, l]) => <tr key={s}><td className="py-2.5 whitespace-nowrap">{l}</td>{(["precision", "recall", "mrr", "ndcg"] as const).map((met) => { const dl = delta(s, met); return <td key={met} className="py-2.5 pl-3 text-right font-mono text-xs">{R[s]![met].toFixed(3)}{dl !== null && Math.abs(dl) > 0.0005 && <span className={cn("block text-[11px]", dl < 0 ? "text-danger" : "text-success")}>{dl > 0 ? "+" : "−"}{Math.abs(dl).toFixed(3)}</span>}</td>; })}<td className="py-2.5 pl-3 text-right font-mono text-xs">{R[s]!.misses}/{R[s]!.n}</td><td className="py-2.5 pl-3 text-right font-mono text-xs whitespace-nowrap">{fmtMs(R[s]!.latency_p50_ms)}</td><td className="py-2.5 pl-3 text-right font-mono text-xs whitespace-nowrap">{fmtMs(R[s]!.latency_p95_ms)}</td></tr>)}</tbody></table></div>
              </div>
            </Panel>
            <div className="grid items-start gap-5 lg:grid-cols-3">
              <Panel title="Extraction" hint={`${x.expected_signals} labelled signals in ${x.documents} documents`}><div className="divide-y"><Stat label="Signal precision" v={pct(num(x.signal_precision), 1)} /><Stat label="Signal recall" v={pct(num(x.signal_recall), 1)} /><Stat label="Field accuracy" v={pct(num(x.field_accuracy), 1)} /><Stat label="Citation page accuracy" v={pct(num(x.citation_page_accuracy), 1)} /><Stat label="Quotations found verbatim" v={pct(num(x.quotation_verification), 1)} /><Stat label="Time per document" v={fmtMs(num(x.processing_ms_per_document))} note="Excludes parsing" /></div></Panel>
              <Panel title="Answers" hint={`${g.questions} questions, ${g.unanswerable_questions} of them unanswerable`}><div className="divide-y"><Stat label="Faithfulness" note="Lexical proxy, not an LLM judge" v={pct(num(g.faithfulness), 1)} /><Stat label="Answer relevance" note="Embedding similarity" v={num(g.answer_relevance)?.toFixed(3) ?? "–"} /><Stat label="Context relevance" v={pct(num(g.context_relevance), 1)} /><Stat label="Correct abstention" v={pct(num(g.abstention_accuracy), 1)} /><Stat label="Answerable questions answered" v={pct(num(g.answer_rate), 1)} /><Stat label="Latency p50 / p95" v={`${fmtMs(num(g.latency_p50_ms))} / ${fmtMs(num(g.latency_p95_ms))}`} /></div></Panel>
              <Panel title="Configuration and cost"><Facts rows={[["Extractor", String(run.config.extractor)], ["Answer generator", String(run.config.generator)], ["Embeddings", String(run.config.embedding)], ["Reranker", String(run.config.reranker ?? "Off")], ["Taxonomy", `Version ${run.config.taxonomy_version}`], ["Tree engine", String(run.config.vectorless)], ["Tokens", `${num(x.tokens_in) ?? 0} in, ${num(x.tokens_out) ?? 0} out`], ["Estimated cost", `$${(num(x.cost_usd) ?? 0).toFixed(4)}`], ["Failed jobs", String(m.operations?.failed_jobs ?? 0)], ["Run time", fmtMs(run.duration_ms)]]} /></Panel>
            </div>
            {ex.some((r) => (r.detail.missed as string[]).length || (r.detail.unexpected as string[]).length || (r.detail.field_errors as unknown[]).length) && <Panel title="Extraction errors"><ul className="divide-y text-[13px]">{ex.map((r) => { const e = [...(r.detail.missed as string[]).map((t) => `Missed ${t}`), ...(r.detail.unexpected as string[]).map((t) => `Unexpected ${t}`), ...(r.detail.field_errors as { signal: string; field: string; expected: string; got: string | null }[]).map((f) => `${f.signal}: ${f.field} should be ${f.expected}, got ${f.got ?? "nothing"}`)]; return e.length > 0 && <li key={r.item_id} className="py-2.5"><p>{String(r.detail.document)}</p>{e.map((t) => <p key={t} className="text-xs text-warning">{t}</p>)}</li>; })}</ul></Panel>}
            <Panel flush title="Question by question" hint="Recall for each approach"><div className="overflow-x-auto"><table className="w-full text-[13px]"><thead><tr className="border-y bg-surface-2/60 text-left text-xs text-ink-2"><th className="px-5 py-2 font-normal">Question</th>{S.map(([s, l]) => <th key={s} className="px-3 py-2 text-right font-normal">{l}</th>)}</tr></thead><tbody className="divide-y">{items.map((it) => { const rs = detail.data!.results.filter((r) => r.item_id === it); return <tr key={it}><td className="px-5 py-2">{String(rs[0].detail.question)}</td>{S.map(([s]) => { const r = rs.find((y) => y.strategy === s); const v = num(r?.metrics.recall); return <td key={s} title={r ? (r.detail.ranked as string[]).join("\n") : "Not applicable"} className={cn("px-3 py-2 text-right font-mono text-xs", v === 0 && "text-danger", v === null && "text-ink-2")}>{v === null ? "n/a" : pct(v)}</td>; })}</tr>; })}</tbody></table></div></Panel>
            <Panel flush title="All runs"><ul className="divide-y border-t">{d.runs.map((r) => <li key={r.id} className="flex items-center gap-4 px-5 py-2.5 text-[13px]"><RunStatus status={r.status} /><span>{fmtTime(r.created_at)}</span><span className="text-ink-2">K={r.config.k}</span><span className="text-xs text-danger">{r.error}</span><span className="ml-auto font-mono text-xs text-ink-2">{r.id.slice(0, 8)}</span></li>)}</ul></Panel>
          </div>
        );
      }}</Load>
    </>
  );
}
