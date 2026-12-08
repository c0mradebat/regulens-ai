"use client";
import { flexRender, getCoreRowModel, getSortedRowModel, useReactTable, type ColumnDef, type SortingState } from "@tanstack/react-table";
import { ArrowDown, ArrowUp } from "lucide-react";
import { useState } from "react";
import { cn } from "@/lib/utils";

export function DataTable<T extends { id: string }>({ data, columns, onRow, empty, sortable = true }: { data: T[]; columns: ColumnDef<T, any>[]; onRow?: (r: T) => void; empty?: React.ReactNode; sortable?: boolean }) { // eslint-disable-line @typescript-eslint/no-explicit-any
  const [sorting, setSorting] = useState<SortingState>([]);
  const table = useReactTable({ data, columns, state: { sorting }, onSortingChange: setSorting, getRowId: (r) => r.id, enableSorting: sortable, getCoreRowModel: getCoreRowModel(), getSortedRowModel: getSortedRowModel() });
  if (!data.length && empty) return <>{empty}</>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left text-[13px]">
        <thead>
          {table.getHeaderGroups().map((g) => (
            <tr key={g.id} className="border-y bg-surface-2/60 first:border-t-0">
              {g.headers.map((h) => {
                const s = h.column.getIsSorted();
                const label = flexRender(h.column.columnDef.header, h.getContext());
                return (
                  <th key={h.id} scope="col" aria-sort={s === "asc" ? "ascending" : s === "desc" ? "descending" : undefined} className="px-2.5 py-2 text-xs font-normal whitespace-nowrap text-ink-2 first:pl-5 last:pr-5">
                    {h.column.getCanSort() ? <button className="inline-flex items-center gap-1 hover:text-ink" onClick={h.column.getToggleSortingHandler()}>{label}{s === "asc" ? <ArrowUp className="size-3" /> : s === "desc" ? <ArrowDown className="size-3" /> : null}</button> : label}
                  </th>
                );
              })}
            </tr>
          ))}
        </thead>
        <tbody className="divide-y">
          {table.getRowModel().rows.map((r) => (
            <tr key={r.id} tabIndex={onRow ? 0 : undefined} className={cn(onRow && "cursor-pointer hover:bg-surface-2 focus-visible:-outline-offset-2")}
              onClick={(e) => { if (!(e.target as HTMLElement).closest("a,button,select,input")) onRow?.(r.original); }}
              onKeyDown={(e) => { if (e.key === "Enter" && e.target === e.currentTarget) onRow?.(r.original); }}>
              {r.getVisibleCells().map((c) => <td key={c.id} className="px-2.5 py-2.5 align-middle first:pl-5 last:pr-5">{flexRender(c.column.columnDef.cell, c.getContext())}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
