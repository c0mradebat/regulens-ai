import { Check, CircleDashed, FileQuestion, Flag, FlaskConical, Landmark, Loader2, Upload, X } from "lucide-react";
import { cn, pct, words } from "@/lib/utils";
import type { Band } from "@/types";
import { Badge, type Tone } from "./ui";

export const BAND_COLOR: Record<Band, string> = { critical: "var(--danger)", high: "var(--warning)", medium: "var(--series-1)", low: "#5b6b7c" };

export function Impact({ score, band, provisional }: { score: number; band: Band; provisional?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap" title={provisional ? "Provisional: the change is proposed or the evidence is weak" : undefined}>
      <span className="h-1 w-7 overflow-hidden rounded-full bg-elevated"><span className="block h-full" style={{ width: `${score}%`, background: BAND_COLOR[band] }} /></span>
      <span className="w-5 text-right font-mono text-xs tabular-nums">{score}</span>
      <span className="text-xs text-ink-2">{words(band)}{provisional && "*"}</span>
    </span>
  );
}

const REVIEW: Record<string, [Tone, string, React.ComponentType]> = {
  pending: ["neutral", "Pending review", CircleDashed], approved: ["success", "Approved", Check], rejected: ["danger", "Rejected", X],
  needs_evidence: ["warning", "Needs evidence", FileQuestion], escalated: ["accent", "Escalated", Flag],
};
export function ReviewBadge({ status }: { status: string }) {
  const [tone, label, I] = REVIEW[status] ?? REVIEW.pending;
  return <Badge tone={tone}><I />{label}</Badge>;
}

const DOC: Record<string, [Tone, string]> = {
  uploaded: ["neutral", "Uploaded"], parsing: ["accent", "Parsing"], building_tree: ["accent", "Building semantic tree"], indexing: ["accent", "Indexing"],
  extracting: ["accent", "Extracting signals"], completed: ["success", "Completed"], failed: ["danger", "Failed"],
};
export const isBusy = (s: string) => !["completed", "failed"].includes(s);
export function DocStatus({ status }: { status: string }) {
  const [tone, label] = DOC[status] ?? ["neutral", words(status)];
  return <Badge tone={tone}>{tone === "accent" && <Loader2 className="animate-spin" />}{label}</Badge>;
}

const ORIGIN = { synthetic: ["Synthetic demo", FlaskConical], official: ["Official source", Landmark], imported: ["Imported", Upload] } as const;
export function Origin({ origin }: { origin: string }) {
  const [label, I] = ORIGIN[origin as keyof typeof ORIGIN] ?? ORIGIN.imported;
  return <Badge tone={origin === "synthetic" ? "warning" : origin === "official" ? "success" : "neutral"}><I />{label}</Badge>;
}

export function RunStatus({ status }: { status: string }) {
  const tone: Tone = ({ ok: "success", completed: "success", warning: "warning", failed: "danger", error: "danger", running: "accent", queued: "accent", syncing: "accent" } as Record<string, Tone>)[status] ?? "neutral";
  return <Badge tone={tone}>{tone === "accent" && <Loader2 className="animate-spin" />}{words(status)}</Badge>;
}

export const Confidence = ({ v, className }: { v: number; className?: string }) => <span className={cn("font-mono text-xs tabular-nums", v < 0.6 ? "text-warning" : "text-ink", className)}>{pct(v)}</span>;
