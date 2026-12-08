# API

Interactive reference: <http://localhost:8000/api/docs>. All paths start with `/api/v1`.

Sign in with a cookie (the web app) or a bearer token. Roles: **viewer** reads, **analyst** also uploads, researches and reviews, **admin** also manages settings, users and deletion.

```bash
TOKEN=$(curl -s -X POST "localhost:8000/api/v1/auth/demo?role=analyst" | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
```

### Upload

```bash
curl -H "Authorization: Bearer $TOKEN" -F "files=@permit.pdf" localhost:8000/api/v1/documents/upload
```

Returns `202` with one result per file: `document`, `duplicate` and `error`. Poll `GET /documents/{id}` until `status` is `completed` or `failed`.

### Ask

```bash
curl -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" localhost:8000/api/v1/research/query \
  -d '{"question": "Which facilities recently had a capacity increase?"}'
```

```json
{
  "sufficient": true,
  "strategy": "signals",
  "confidence": "moderate",
  "claims": [{"text": "Port Linden Polymers Plant: Capacity increase (pending review). ...", "citations": [1]}],
  "citations": [{"n": 1, "document_title": "Air Quality Permit Amendment AQ-2217-01", "page": 2,
                 "quote": "The permitted production capacity of Process Unit A is increased from 85,000 tons per year to 120,000 tons per year of polypropylene resin."}],
  "limitations": ["This answer relies on synthetic demonstration documents."]
}
```

(Abridged.) When `sufficient` is false, `claims` is empty and `limitations` says why.

### Review

```bash
curl -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" localhost:8000/api/v1/signals/$ID/review -d '{"action": "approve"}'
curl -X PATCH -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" localhost:8000/api/v1/signals/$ID \
  -d '{"impact_score": 75, "reason": "Operator confirmed the start date"}'
```

Actions: `approve`, `reject`, `needs_evidence`, `escalate`, `reopen`, `comment`, `assign`.

## Endpoints

| Area | Endpoints |
|---|---|
| Auth | `POST /auth/login`, `/auth/demo`, `/auth/logout`; `GET /auth/me` |
| Documents | `POST /documents/upload`, `/documents/import-url`; `GET /documents`, `/documents/{id}`, `/{id}/tree`, `/{id}/signals`, `/{id}/activity`, `/{id}/file`, `/{id}/pages/{n}`, `/{id}/pages/{n}/image`, `/{id}/pages/{n}/highlights`; `POST /{id}/process?mode=resume\|reextract\|full`; `DELETE /{id}` |
| Signals | `GET /signals`, `/signals/facets`, `/signals/{id}`, `/{id}/evidence`, `/{id}/audit`; `POST /{id}/review`; `PATCH /{id}` |
| Research | `POST /research/query`; `GET /research/conversations`, `/conversations/{id}`, `/research/traces/{id}` |
| Graph | `GET /graph/search`, `/graph/entity/{id}`, `/graph/neighbors/{id}` |
| Retrieval | `POST /retrieval/compare` |
| Evaluation | `GET /evaluations`, `/evaluations/{id}`; `POST /evaluations/run` |
| Sources | `GET /sources`, `/{id}/status`, `/{id}/records`; `PATCH /{id}`; `POST /{id}/sync`, `/sources/records/{id}/import` |
| Traces | `GET /traces`, `/traces/{id}` |
| Settings | `GET`/`PATCH /settings`; `GET`/`PUT /taxonomy`; `POST /taxonomy/reextract`; `/users`, `/audit`, `/feedback`, `/jobs` |

Errors are JSON: `{"detail": "..."}`. Another workspace's resource returns `404`, a missing role `403`, a conflicting state `409`, and too many requests `429`.
