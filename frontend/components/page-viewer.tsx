"use client";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, ExternalLink } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { Doc } from "@/types";
import { Button } from "./ui";

type Rect = { x: number; y: number; w: number; h: number };

/** Shows one page and highlights a quotation. Scans have no text layer, so the quotation is shown above the page instead. */
export function PageViewer({ doc, page, onPage, quote, className }: { doc: Doc; page: number; onPage: (n: number) => void; quote?: string | null; className?: string }) {
  const pdf = doc.file_type === "pdf";
  const [ready, setReady] = useState("");
  const box = useRef<HTMLDivElement>(null);
  const mark = useRef<HTMLElement>(null);
  const hl = useQuery({ queryKey: ["hl", doc.id, page, quote], queryFn: () => api<Rect[]>(`/documents/${doc.id}/pages/${page}/highlights?quote=${encodeURIComponent(quote!.slice(0, 1200))}`), enabled: pdf && !!quote, staleTime: Infinity });
  const text = useQuery({ queryKey: ["page", doc.id, page], queryFn: () => api<{ text: string }>(`/documents/${doc.id}/pages/${page}`), enabled: !pdf });
  const src = `/api/v1/documents/${doc.id}/pages/${page}/image`;
  // Scroll the viewer only. scrollIntoView would move the whole page.
  useEffect(() => {
    const b = box.current, m = mark.current;
    if (b && m) b.scrollTo({ top: b.scrollTop + m.getBoundingClientRect().top - b.getBoundingClientRect().top - b.clientHeight / 3, behavior: "smooth" });
  }, [hl.data, ready, text.data, quote]);
  let body: React.ReactNode = text.data?.text;
  if (text.data && quote && text.data.text.includes(quote)) {
    const i = text.data.text.indexOf(quote);
    body = <>{text.data.text.slice(0, i)}<mark ref={mark} className="rounded-sm bg-accent/25 text-ink">{quote}</mark>{text.data.text.slice(i + quote.length)}</>;
  }
  return (
    <div className={cn("flex min-h-0 flex-col", className)}>
      <div className="flex items-center gap-1 border-b px-3 py-2">
        <Button size="sm" variant="ghost" aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)}><ChevronLeft /></Button>
        <span className="text-xs text-ink-2 tabular-nums" data-testid="page-number">Page {page} of {doc.page_count || 1}</span>
        <Button size="sm" variant="ghost" aria-label="Next page" disabled={page >= doc.page_count} onClick={() => onPage(page + 1)}><ChevronRight /></Button>
        <Button asChild size="sm" variant="ghost" className="ml-auto"><a href={`/api/v1/documents/${doc.id}/file`} target="_blank" rel="noreferrer">Original file<ExternalLink /></a></Button>
      </div>
      {pdf && quote && hl.data?.length === 0 && <p className="border-b bg-accent/5 px-4 py-2.5 text-xs"><span className="text-ink-2">{doc.ocr_pages ? "Found by OCR on this page" : "On this page"}: </span>{quote.slice(0, 300)}</p>}
      <div ref={box} className="min-h-0 flex-1 overflow-auto bg-bg/60 p-4">
        {pdf ? (
          <div className="relative mx-auto max-w-3xl bg-white shadow-lg" style={{ minHeight: ready === src ? undefined : 480 }}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={src} alt={`Page ${page} of ${doc.title}`} className="block w-full" onLoad={() => setReady(src)} />
            {ready === src && hl.data?.map((r, i) => <span key={i} ref={i === 0 ? (mark as React.RefObject<HTMLSpanElement | null>) : undefined} data-testid="highlight" className="pointer-events-none absolute rounded-[2px] bg-[#8dd8e9]/45 mix-blend-multiply" style={{ left: `${r.x * 100}%`, top: `${r.y * 100}%`, width: `${r.w * 100}%`, height: `${r.h * 100}%` }} />)}
          </div>
        ) : <div className="mx-auto max-w-3xl text-[13.5px] leading-relaxed whitespace-pre-wrap">{body}</div>}
      </div>
    </div>
  );
}
