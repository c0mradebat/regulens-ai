"use client";
import Link from "next/link";

export const tooltipStyle = { contentStyle: { background: "var(--elevated)", border: "1px solid var(--line)", borderRadius: 6, fontSize: 12, color: "var(--ink)" }, itemStyle: { color: "var(--ink)" }, labelStyle: { color: "var(--ink-2)" }, cursor: { fill: "var(--elevated)", opacity: 0.5 } };
export const axis = { stroke: "var(--line)", tick: { fill: "var(--ink-2)", fontSize: 11 }, tickLine: false };

/** Horizontal magnitude list: one hue, value at the tip. */
export function BarList({ rows, max }: { rows: { label: string; value: number; href?: string; note?: string }[]; max?: number }) {
  const top = max ?? Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="space-y-2.5">
      {rows.map((r) => (
        <li key={r.label} className="group text-[13px]" title={`${r.label}: ${r.value}${r.note ? `, ${r.note}` : ""}`}>
          <div className="mb-1 flex justify-between gap-3">
            {r.href ? <Link href={r.href} className="truncate hover:text-accent">{r.label}</Link> : <span className="truncate">{r.label}</span>}
            <span className="shrink-0 font-mono text-xs tabular-nums">{r.value}{r.note && <span className="ml-2 font-sans text-ink-2">{r.note}</span>}</span>
          </div>
          <div className="h-1.5 rounded-r bg-elevated/60"><div className="h-full rounded-r-[3px] transition-opacity group-hover:opacity-80" style={{ width: `${(r.value / top) * 100}%`, background: "var(--series-1)" }} /></div>
        </li>
      ))}
    </ul>
  );
}
