import type { ColumnDef } from "@tanstack/react-table";
import Link from "next/link";
import { fmtDate } from "@/lib/utils";
import type { Signal } from "@/types";
import { Confidence, Impact, ReviewBadge } from "./badges";

export const signalColumns = (labels: Record<string, string>): ColumnDef<Signal>[] => [
  { accessorKey: "title", header: "Signal", cell: ({ row: { original: s } }) => <Link href={`/signals/${s.id}`} className="block min-w-48 max-w-[24rem] leading-snug hover:text-accent">{s.title}</Link> },
  { accessorKey: "facility_name", header: "Facility", cell: ({ row: { original: s } }) => <span className="block min-w-28 leading-snug">{s.facility_name ?? <span className="text-ink-2">Not stated</span>}</span> },
  { accessorKey: "jurisdiction", header: "Jurisdiction", cell: ({ getValue }) => <span className="block min-w-24 leading-snug text-ink-2">{getValue<string>() ?? "–"}</span> },
  { accessorKey: "signal_type", header: "Category", cell: ({ getValue }) => <span className="block min-w-24 leading-snug text-ink-2">{labels[getValue<string>()] ?? getValue<string>()}</span> },
  { accessorKey: "impact_score", header: "Impact", cell: ({ row: { original: s } }) => <Impact score={s.impact_score} band={s.impact_band} provisional={s.impact_provisional} /> },
  { accessorKey: "confidence", header: "Confidence", cell: ({ getValue }) => <Confidence v={getValue<number>()} /> },
  { accessorKey: "publication_date", header: "Published", cell: ({ getValue }) => <span className="whitespace-nowrap text-ink-2">{fmtDate(getValue<string>())}</span> },
  { accessorKey: "review_status", header: "Review", cell: ({ getValue }) => <ReviewBadge status={getValue<string>()} /> },
];
