export type Role = "viewer" | "analyst" | "admin";
export interface Me { id: string; email: string; name: string; role: Role; workspace: string; organization: string }
export interface User { id: string; email: string; name: string; role: Role; active: boolean }
export interface Paged<T> { items: T[]; total: number; page: number; page_size: number }

export interface Doc {
  id: string; title: string; filename: string; file_type: string; file_size: number; file_hash: string; origin: "official" | "imported" | "synthetic";
  source_url: string | null; source_identifier: string | null; retrieved_at: string | null; agency: string | null; jurisdiction: string | null;
  publication_date: string | null; document_type: string | null; facility_name: string | null; company_name: string | null; permit_number: string | null;
  language: string | null; page_count: number; parser: string | null; ocr_pages: number; status: string; error: string | null;
  duplicate_uploads: number; near_duplicate_of: string | null; created_at: string; signal_count: number;
}
export interface UploadResult { filename: string; document: Doc | null; duplicate: boolean; error: string | null }
export interface TreeNode {
  id: string; parent_id: string | null; level: number; heading: string; text: string; summary: string; section_path: string[];
  page_start: number; page_end: number; node_type: string; entities: Record<string, string[]>; child_ids: string[];
}
export interface Evidence { id: string; document_id: string; node_id: string | null; page: number; section_heading: string; section_path: string[]; quote: string; verified: boolean }
export interface Signal {
  id: string; document_id: string; signal_type: string; title: string; summary: string; facility_name: string | null; company_name: string | null;
  permit_number: string | null; agency: string | null; jurisdiction: string | null; process_unit: string | null; product: string | null;
  previous_value: string | null; new_value: string | null; unit: string | null; effective_date: string | null; deadline: string | null;
  publication_date: string | null; impact_score: number; impact_original: number; impact_band: Band; impact_provisional: boolean; confidence: number;
  review_status: string; superseded: boolean; assigned_to: string | null; created_at: string;
}
export type Band = "critical" | "high" | "medium" | "low";
export interface Review { id: string; action: string; from_status: string; to_status: string; reason: string; changes: Record<string, { from: unknown; to: unknown }>; created_at: string; reviewer: string | null }
export interface SignalDetail extends Signal {
  explanation: string; conditions: string[]; commercial_implications: string | null; compliance_implications: string | null;
  impact_components: { key: string; label: string; value: number; weight: number; contribution: number; reason: string }[]; impact_rationale: string;
  confidence_factors: { factor: string; points: number }[]; original_output: Record<string, unknown>; extraction_model: string; prompt_version: string;
  taxonomy_version: number; trace_id: string | null; evidence: Evidence[]; document: Doc; reviews: Review[]; category_label: string; assignee: string | null;
}
export interface Facets { jurisdictions: string[]; facilities: string[]; categories: Record<string, string>; users: { id: string; name: string; role: Role }[] }
export interface Overview {
  kpis: { documents: number; documents_failed: number; new_signals: number; signals: number; high_impact: number; high_impact_provisional: number; pending: number };
  activity: { month: string; signals: number }[]; categories: { id: string; label: string; count: number }[]; impact: { band: Band; count: number }[];
  facilities: { name: string; count: number; max_impact: number }[]; regions: { name: string; count: number }[];
  recent_documents: { id: string; title: string; status: string; origin: string; created_at: string }[]; recent_signals: Signal[];
  category_labels: Record<string, string>; origins: Record<string, number>; last_sync: string | null;
}
export interface Citation { n: number; document_id: string; document_title: string; origin: string; page: number; section_path: string[]; quote: string; score: number; signal_id?: string; node_id?: string }
export interface Answer {
  sufficient: boolean; answer: string; claims: { text: string; citations: number[] }[]; citations: Citation[]; retrieved: Citation[]; strategy: string; strategy_label: string;
  categories: string[]; confidence: string; limitations: string[]; generator: string; trace_id: string | null;
}
export interface GNode { id: string; label: string; name: string; props: Record<string, string> }
export interface GEvidence { document_id: string; document_title: string; page: number; quote: string | null }
export interface GEdge { id: string; source: string; target: string; type: string; evidence: GEvidence[] }
export interface Graph { nodes: GNode[]; edges: GEdge[] }
export interface GEntity extends GNode { relations: { id: string; type: string; outgoing: boolean; other: { id: string; name: string; label: string }; evidence: GEvidence[] }[] }
export interface RetrievalHit {
  document_id: string; document_title: string; node_id: string; heading: string; section_path: string[]; page: number; score: number; text: string; explanation: string;
  ranks?: Record<string, number>; rerank?: number | null; category?: string; vocabulary?: { phrase: string; kind: string; fields: string[] }[]; breakdown?: { rule: string; points: number }[];
}
export type Strategy = "vector" | "vectorless" | "hybrid";
export type Compare = Record<Strategy, { latency_ms: number; results: RetrievalHit[]; trace: Record<string, unknown> & { categories?: string[]; miss_reason?: string | null } }>;
export interface Trace { id: string; kind: string; name: string; status: string; duration_ms: number | null; tokens_in: number; tokens_out: number; cost_usd: number; error: string | null; document_id: string | null; created_at: string }
export interface Stage { id: string; stage: string; status: string; started_at: string; duration_ms: number; provider: string | null; tokens_in: number; tokens_out: number; cost_usd: number; inputs: Record<string, unknown>; outputs: Record<string, unknown>; error: string | null }
export interface RetrievalMetrics { n: number; precision: number; recall: number; mrr: number; ndcg: number; misses: number; latency_p50_ms: number; latency_p95_ms: number }
export interface EvalRun {
  id: string; dataset_id: string; status: string; error: string | null; duration_ms: number | null; created_at: string; config: Record<string, unknown> & { k: number; note?: string };
  metrics: { retrieval?: { known_signals: Record<Strategy, RetrievalMetrics>; all: Partial<Record<Strategy, RetrievalMetrics>> }; extraction?: Record<string, number | null>; generation?: Record<string, number | string | null>; operations?: Record<string, number> };
  regressions: { metric: string; before: number; after: number; delta: number; regression: boolean }[];
}
export interface EvalResult { item_id: string; strategy: string; metrics: Record<string, number | boolean>; detail: Record<string, unknown> }
export interface Source { id: string; kind: string; name: string; description: string; config: Record<string, string | number>; status: string; last_synced_at: string | null; last_error: string | null; records_retrieved: number; freshness: string; syncable: boolean; needs_configuration: boolean }
export interface SourceRecord { id: string; identifier: string; title: string; summary: string | null; authority: string; url: string | null; publication_date: string | null; retrieved_at: string; attribution: string; document_id: string | null; importable: boolean }
export interface Category { id: string; label: string; description: string; terms: string[]; synonyms: string[]; related_terms: string[]; retrieval_keywords: string[]; sections: string[]; fields: string[]; [k: string]: unknown }
export interface Taxonomy { version: number; content: { name: string; categories: Category[]; [k: string]: unknown }; versions: { version: number; note: string; by: string | null; created_at: string; active: boolean }[] }
export interface Scoring { weights: Record<"scale" | "commercial" | "severity" | "time", number>; bands: Record<"critical" | "high" | "medium", number>; provisional_below_confidence: number }
export interface RetrievalConfig { top_k: number; candidates: number; rrf_k: number; rerank: boolean; min_relevance: number; vectorless_min_score: number; vectorless_top_k: number }
export interface Settings { workspace: { id: string; name: string; organization: string; created_at: string }; providers: { name: string; value: string; detail: string; ok: boolean }[]; scoring: Scoring; retrieval: RetrievalConfig }
export interface AuditRow { id: string; action: string; entity_type: string; entity_id: string | null; detail: Record<string, unknown>; user: string | null; created_at: string }
