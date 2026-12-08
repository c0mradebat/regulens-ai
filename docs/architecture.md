# Architecture

## Services and where they live

| Service | Code |
|---|---|
| Ingestion and connectors | `backend/app/ingestion` |
| Document processing, semantic tree | `backend/app/parsing` |
| Taxonomy and retrieval | `backend/app/services/taxonomy.py`, `backend/app/retrieval` |
| Extraction and validation | `backend/app/extraction` |
| Impact scoring | `backend/app/services/scoring.py` |
| Pipeline | `backend/app/services/pipeline.py` |
| Knowledge graph | `backend/app/graph` |
| Research workflow | `backend/app/agents/research.py` |
| Evaluation | `backend/app/evaluation` |
| Review and feedback | `backend/app/api/signals.py` |
| Jobs | `backend/app/workers` |
| Traces and audit | `backend/app/observability`, `backend/app/services/audit.py` |
| API | `backend/app/api` |
| Web app | `frontend/app` (routes), `frontend/features` (screens), `frontend/components` |

## Processing

```mermaid
sequenceDiagram
    participant U as Analyst
    participant A as API
    participant Q as Job queue
    participant P as Pipeline
    U->>A: Upload
    A->>A: Validate type, hash, deduplicate
    A->>Q: Queue job
    A-->>U: 202 Accepted
    Q->>P: Claim job (atomic)
    P->>P: Parse, then store artifact
    P->>P: Tree, index
    P->>P: Retrieve, extract, validate, score
    P->>P: Update graph
    P-->>U: Status through polling
```

- **Resumable.** Each stage stores its output, so a retry starts at the stage that failed.
- **Idempotent.** A job is claimed with one conditional update. Signals are keyed by a fingerprint, so a rerun never duplicates them.
- **Conservative.** A rerun keeps existing signals. Pending signals that no longer reproduce are marked superseded, not deleted.
- **Retries.** Transient failures retry three times with backoff. A corrupt file fails once, with a message.

## Provenance

A page's canonical text is exactly the newline-joined text of its parsed blocks. A quotation's character offsets point into that text, and tests assert that `page.text[start:end] == quote`.

## Data model

```mermaid
erDiagram
    ORGANIZATION ||--o{ WORKSPACE : has
    WORKSPACE ||--o{ USER : has
    WORKSPACE ||--o{ DOCUMENT : owns
    DOCUMENT ||--o{ DOCUMENT_PAGE : has
    DOCUMENT ||--o{ DOCUMENT_NODE : has
    DOCUMENT_NODE ||--o{ DOCUMENT_CHUNK : "split into"
    DOCUMENT ||--o{ REGULATORY_SIGNAL : yields
    REGULATORY_SIGNAL ||--|{ EVIDENCE_REFERENCE : "supported by"
    REGULATORY_SIGNAL ||--o{ REVIEW : receives
    WORKSPACE ||--o{ SIGNAL_TAXONOMY : has
    SIGNAL_TAXONOMY ||--|{ TAXONOMY_VERSION : versions
    DOCUMENT ||--o{ EXECUTION_TRACE : records
    EXECUTION_TRACE ||--o{ TRACE_STAGE : has
```

Files live in blob storage (`app/core/storage.py`), never in the database. Implement that interface to move to S3.

## Security

| Risk | Control |
|---|---|
| Cross-tenant access | Rows load through `owned()`, which answers 404 for another tenant. Vector queries filter by workspace in Qdrant and again in SQL. |
| SSRF through URL import | HTTPS only, every resolved address must be public, each redirect is rechecked, and the connection is pinned to the checked address. |
| Malicious files | Extension must match content, with size, page and decompression limits. Originals are served sandboxed. |
| Prompt injection | Document text is marked untrusted, output is schema-bound, and quotations and values are verified afterwards. No tool runs on model output. |
| Session theft | httpOnly, SameSite=Lax cookies, marked Secure in production. The web app proxies the API, so no token reaches JavaScript. |
| Leaked secrets | Keys stay on the server. Traces store inputs and outputs, not prompts or keys. |

## Decisions

- **SQL holds the graph of record; Neo4j is a projection.** Evidence and tenancy stay transactional, and a Neo4j outage cannot fail a document.
- **fastembed instead of Sentence Transformers.** It runs the same models on ONNX without PyTorch.
- **PyMuPDF by default, Docling by option.** Docling is the stronger layout model, but it brings PyTorch and several gigabytes. Set `PARSER=docling`.
- **Server-rendered page images instead of React PDF.** Highlights come from the same library that extracted the text.
