# Evaluation methodology

Runs start from the Evaluation screen. Each one executes the live code against `data/evaluation_datasets/demo.json` and stores every version and parameter it used. No figures are kept in the documentation, because they would go stale. Run it to see them.

## Dataset

27 questions (13 about known categories, 9 open, 5 unanswerable) and 9 documents labelled with 27 expected signals. Labels came from reading the documents. Questions mostly avoid the documents' own wording.

## Metrics

| Group | Metric | Definition |
|---|---|---|
| Retrieval | Precision@K, Recall@K, MRR, nDCG@K | Unit: a document section. Binary relevance. |
| | Misses | Questions with nothing relevant in the top K |
| Extraction | Precision, recall | Signals matched by type, and by values where labelled |
| | Field accuracy | Labelled fields matched exactly; a missed signal fails all its fields |
| | Citation pages | Matched signals with evidence on a labelled page |
| | Quotations | Quotations found verbatim on the cited page |
| Answers | Faithfulness | Share of a claim's words found in its cited quotation. **A lexical proxy**: structured answers add template words, which lowers it. |
| | Answer relevance | Embedding similarity of question and answer |
| | Context relevance | Share of cited sections labelled relevant |
| | Abstention | Unanswerable questions correctly declined |
| Operations | Latency p50/p95, tokens, cost, failed jobs | Measured after a warm-up query |

Precision@5 cannot reach 1.0 when a question has only one or two relevant sections.

## Read the results with care

1. **The comparison is not symmetric.** The tree receives the labelled category. Vector and hybrid receive only the question. This mirrors production, where the tree is always run per category, but it flatters the tree.
2. **It is in-sample.** One author wrote the documents, labels, vocabulary and rules.
3. **It is small.** One question moves known-signal recall by up to 8 points.
4. **The corpus includes whatever you add.** Extra documents act as distractors, so compare runs on the same corpus.

What a real document showed: the first Federal Register notice imported produced a false signal, reading "emissions from 2017 to 2023" as a limit change. The benchmark had not caught it. It is now a regression test.

## Regressions

Each run is compared with the previous one on the same dataset. Changes above 0.02 in a tracked metric appear at the top of the screen.
