# Retrieval design

## Why two paths

"Did this permit raise capacity?" is asked of every document, in advance, with a known answer shape. "How long must Port Linden keep oxidizer records?" is asked once, in words nobody predicted. They need different machinery.

| | Vectorless tree | Hybrid search |
|---|---|---|
| Used for | The 15 signal categories | Open questions |
| Query | A category's vocabulary | The question |
| Same input, same output | Always | While the models stay fixed |
| Explains itself | Rule by rule | Ranks and scores |
| Fixed by | Editing vocabulary | Changing models or chunking |
| Fails when | Wording is not in the taxonomy | The meaning is near but wrong |

Neither is universally better. Tree traversal has no answer for a question outside its taxonomy, and embeddings tend to confuse an increase with a decrease.

## Vectorless traversal

`app/retrieval/vectorless.py`. No embeddings and no model call at query time. Interpretation (headings, hierarchy, section types, summaries) happens once, at indexing.

A section's score is a sum:

| Rule | Points |
|---|---|
| Term / synonym / related word | 3 / 2 / 1 |
| ...multiplied by where it appears: heading / text / summary | ×2 / ×1 / ×0.5 |
| Section type suits the category | +1.5 |
| Parent heading matches | +1 |
| A child heading matches | +0.5 |

A section needs at least one term or synonym, and a score of 3. Results are deduplicated and bounded. A category that matches nothing is recorded as a **miss** in the trace, which is the prompt to improve the taxonomy.

A node holds only its own text, never its children's, so "120,000 tons per year" belongs to exactly one heading chain.

## Hybrid search

`app/retrieval/hybrid.py`

1. Filter by workspace, document, jurisdiction and date.
2. Dense search in Qdrant and BM25 over the same chunks. Each chunk is indexed with its section path.
3. Reciprocal rank fusion: `Σ 1 / (60 + rank)`.
4. Cross-encoder reranking of the top 16.

## Research routing

`app/agents/research.py` routes with rules first:

| Question looks like | Source |
|---|---|
| "repeated violations" | Signals, counted by facility |
| "compare..." | Signals for the named facility |
| "who operates..." | Graph relationships |
| A list question that matches a category | Signals |
| Anything else, or nothing found above | Hybrid search |

A list question that matches no vocabulary is compared with category descriptions by embedding. The 0.65 threshold was chosen on questions that are not in the benchmark.

It abstains when the best passage scores below the threshold, when no passage shares a meaningful word with the question beyond entity names, or when no claim survives citation checks.
