# REGULENS AI

**Enterprise Regulatory Intelligence & Decision Platform.** From regulatory documents to actionable business intelligence.

REGULENS reads environmental permits, amendments and enforcement notices, and turns them into reviewable signals: capacity changes, new limits, violations, suspended permits. Every signal carries a quotation that has been checked against the page it came from.

![Executive overview](docs/screenshots/overview.png)

> An independent project informed by publicly described semantic-tree ("vectorless") retrieval research. It is not affiliated with or endorsed by Nablon or any agency, and it does not give legal advice. The bundled companies, agencies and permits are fictional.

## The problem

Industrial operators answer to many agencies, and the changes that matter sit inside long documents. An analyst needs to know that a plant's permitted capacity rose 41%, which page says so, and whether the statement is final or only proposed. A chatbot over PDFs gives a fluent answer. It does not give a reviewable one.

## What to look at first

| | |
|---|---|
| **Two retrieval paths, chosen on purpose** | Known signal categories use deterministic tree traversal. Open questions use hybrid search. [Why](docs/retrieval_design.md) |
| **Nothing unverified becomes a signal** | Quotations must match the source text, and values must appear in the quotation. This applies to LLM output too. |
| **Measured, with its weaknesses shown** | The evaluation lab runs the live code. [Method and limits](docs/evaluation_methodology.md) |
| **History is never rewritten** | Reruns keep reviewed signals, and corrections keep the original output. |

| Investigation | Document and semantic tree |
|---|---|
| ![Signal](docs/screenshots/signal-detail.png) | ![Document](docs/screenshots/document-detail.png) |
| **Retrieval lab** | **Evaluation** |
| ![Retrieval lab](docs/screenshots/retrieval.png) | ![Evaluation](docs/screenshots/evaluation.png) |
| **Research** | **Decision trace** |
| ![Research](docs/screenshots/research.png) | ![Trace](docs/screenshots/trace-detail.png) |

## Quick start

### Local, no Docker and no API keys

Needs Python 3.12, Node 22 and Tesseract (`brew install tesseract`).

```bash
# 1. Backend (port 8000)
cd backend
python3.12 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt -c constraints.txt
.venv/bin/alembic upgrade head
.venv/bin/python -m app.seed
.venv/bin/uvicorn app.main:app --port 8000

# 2. Frontend (port 3000), in a second terminal
cd frontend
npm ci
npm run dev
```

Open <http://localhost:3000> and choose **Open the demo workspace**. The first run downloads about 150 MB of embedding and reranking models. Stop the API before you re-run the seed script: embedded Qdrant allows one process at a time.

### Full stack with Docker

```bash
docker compose up --build -d      # add WEB_PORT=3100 API_PORT=8100 if those ports are busy
```

This starts Postgres, Redis, a Celery worker, Qdrant, Neo4j, the API and the web app, then migrates and seeds. It needs about 1.5 GB of memory.

### Two profiles, one codebase

| Concern | Local default | Docker Compose |
|---|---|---|
| Database | SQLite | PostgreSQL |
| Jobs | One in-process thread | Celery + Redis |
| Vectors | Embedded Qdrant | Qdrant server |
| Graph | SQL tables | SQL tables projected into Neo4j |
| Extraction | Rules from the taxonomy | Same, or an LLM when configured |

### Adding a language model

Any OpenAI-compatible endpoint works. In `.env`:

```bash
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=your-model
```

All settings are listed in [.env.example](.env.example).

## Architecture

```mermaid
flowchart TD
    A[Upload, URL or official API] --> B[Validate, hash, deduplicate]
    B --> C[Parse, with OCR for scans]
    C --> D[Semantic tree<br/>headings, pages, tables, summaries]
    D --> E[Vectorless traversal<br/>versioned taxonomy]
    D --> F[Chunks: Qdrant + BM25]
    E --> G[Extraction<br/>LLM or rules]
    G --> H{Quotation found<br/>in source text?}
    H -- no --> X[Discard and log]
    H -- yes --> I[Impact and confidence,<br/>scored separately]
    I --> J[Knowledge graph]
    I --> K[Analyst review]
    F --> L[Research workflow<br/>LangGraph]
    K --> L
    J --> L
    L --> M{Citations valid?}
    M -- yes --> N[Cited answer]
    M -- no --> O[Abstain]
```

More detail: [architecture](docs/architecture.md), [retrieval design](docs/retrieval_design.md), [evaluation](docs/evaluation_methodology.md), [API](docs/api_documentation.md).

**Stack:** Next.js, TypeScript, Tailwind, Radix (shadcn-style), TanStack Query and Table, Recharts, React Flow. FastAPI, Pydantic, SQLAlchemy, Alembic, LangGraph, Celery. PyMuPDF, Tesseract, optional Docling. fastembed (ONNX), Qdrant, BM25, Neo4j.

## A five-minute demo

1. **Overview.** Open the critical signal: a suspended hazardous waste permit.
2. **Signal Intelligence → "85,000 to 120,000".** See the highlighted sentence on page 2, the score breakdown, and confidence kept apart from impact. Approve it.
3. **Documents → Annual Compliance Report 2025.** It says "no violations were recorded", so it has no signals. The word is there; the event is not.
4. **Regulatory Research.** Ask *Which facilities have recorded repeated violations?*, then *Who is the chief executive of Corvane Chemical?* The second has no answer in the corpus, and it says so.
5. **Fix a miss.** The consent order's filtration deadline is not extracted, because no taxonomy term matches that section. In **Settings → Taxonomy → Obligation change**, add the term `complete installation`, save, choose **Rerun extraction**, and open the consent order. The signal now exists, under taxonomy version 2. No re-parsing and no model call.
6. **Evaluation.** Run it again and compare the two runs.

## Testing

```bash
cd backend  && .venv/bin/python -m pytest       # unit and integration
cd frontend && npx playwright test              # end to end; needs both servers and Chrome
BASE_URL=http://localhost:3100 npx playwright test    # against Docker
```

Set `TEST_DATABASE_URL` to an empty Postgres database to run the backend suite there.

## Limitations

- **The rule extractor is narrow.** It is precise on the wording it knows and silent otherwise. Real permits vary far more than the demo corpus, so treat it as a baseline for an LLM.
- **The benchmark is small and in-sample.** One author wrote the corpus, the labels and the rules. The scores do not predict performance on real permits.
- **The LLM path is tested with a stubbed provider**, not a live model. The Langfuse export is also untested.
- **RAGAS is not integrated.** It needs an LLM judge. Faithfulness here is a lexical proxy and is labelled that way.
- **Table cells without clear "previous" and "new" columns** are not read as changes.
- **Complex layouts** such as multi-column Federal Register notices parse, but their heading hierarchy is approximate.
- **Model providers are set by environment variable.** The Settings screen shows them but does not edit them.
- **Before sharing a deployment:** set `DEMO_MODE=false`, `APP_ENV=production` and `SECRET_KEY`, put it behind HTTPS, and add a gateway rate limit. The built-in limit is per process.

## Next steps

Evaluate with a live LLM on real permits labelled by someone else. Add LLM-judged metrics, S3 storage, SSO, and scheduled connector syncs.
