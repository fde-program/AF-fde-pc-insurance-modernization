# Day 8: retrieval plan for the policy search

How the policy search (T10) finds passages, when it would need re-ranking, where it runs, and
the one thing I still need to learn from the client.

## Dense, sparse, hybrid

| | What it catches | What it misses | In our search |
| --- | --- | --- | --- |
| **Dense** (Titan V2, 512 dims, cosine) | The caller's words: "water came through the ceiling" finds the water wording | Exact tokens: form numbers like `JV-HO 3 (01/24)`, endorsement codes, policy numbers | Sets how sure we are: the weak and "nothing" cut-offs are on the dense score |
| **Sparse** (BM25, k1 1.2, b 0.75, word rarity across the whole library) | Exact words and codes | Paraphrases: it scored 48% on the T12 questions on its own | The fallback when the embedding service is down or out of allowance |
| **Hybrid** | Both | | The default once vectors exist |

**How the two are combined.** BM25 scores can be 8 or 40 while cosine sits between 0 and 1, so
adding them raw would make it keyword search in disguise. Two options, both built:

- **Weighted (alpha):** BM25 is scaled to 0..1 for each query (divided by its top score), then
  `0.5 · dense + 0.5 · sparse`. Policy questions mix plain words ("roof leak") with exact terms
  (form numbers), so an even split is the starting point.
- **RRF:** fuse by rank, `1 / (60 + rank)` from each list, no scaling needed.

The T12 run (16 Dec) compared keyword, meaning, weighted hybrid and RRF on 29 questions: meaning won (26/29, hybrid and RRF 24/29, keyword 15/29), so the desk uses meaning search. Results: docs/policy-search-evaluation.md.
I keep whichever has the better recall@5 and fewer misses, and write the numbers in
`docs/policy-search-evaluation.md`. If they tie, I keep the weighted one, because alpha can be
tuned per query type later (0.25 for code-heavy questions, 0.75 for plain questions).

## Re-ranking boundary

**Not now.** A search covers one claim's policy in the version in force on the loss date: about
9 chunks, and we show the top 5. Stage one already looks at every candidate, so there is no wide
pool for a re-ranker to narrow down. A cross-encoder would add a call and some latency for very
little.

**When to add it.** Any of these:

1. T12 shows the right passage is often in the top 5 but not first (recall@5 fine, the first
   result wrong). Adjusters read the first result, so that matters.
2. The search goes wider than one document: across a policy's whole history, across all of a
   customer's policies, or library-wide. Then stage one returns 50 to 100 candidates and
   re-ranking them down to 5 is worth the cost.
3. The client asks for one answer instead of five passages.

**What it would be:** a managed re-ranker as a second API call (for example Cohere Rerank on
Bedrock, if the gateway offers it) over the top 50 fused candidates, keeping the top 5. Check the
latency and cost per search against the desk's response time first (asked Wen, 15 December).

## Where it runs (AWS)

| Part | Sample (today) | Full library |
| --- | --- | --- |
| Embeddings | Titan V2 on Bedrock, through the FDE gateway | Same; batch the initial load, then embed new documents as they arrive |
| Vectors | A local cache file plus a committed snapshot for the tests | pgvector on the desk's Postgres (RDS) with an HNSW index, **or** a separate store if Wen says the database is busy or volume will grow (OpenSearch Serverless does hybrid in one place) |
| BM25 | In the app, over one document's chunks | Postgres full-text search, or the vector store's own sparse search |
| Region | us-east-1 | The same region as the desk's database, so a search doesn't cross regions |

## Storage decision (after Wen's numbers, 12/15)

**Decision: pgvector in the desk's existing Postgres. No separate vector store for now.**

Wen's numbers: about 60 staff at once, 150 new claims a day, 2,000 open, 120,000 active policies,
no growth forecast, answer ready within 2 minutes for 95 of 100 claims, and the desk app was never
built for heavy load.

Working assumption, **not measured library numbers**: the counts below scale up the sample
(about 1.5 documents a policy, about 3.5 chunks a document). Re-measure on the first full load.

| | Today | If volume doubled |
| --- | --- | --- |
| Policies | 120,000 | 240,000 |
| Chunks (vectors) | about 630,000 | about 1.26 million |
| Vector storage, 512 dims as float32 | about 1.3 GB | about 2.5 GB |
| With row overhead and index, rough | about 3 GB | about 6 GB |

Why it copes:
- A desk search is always for **one claim's policy**, so it filters by policy number first and
  scores only that policy's in-force document (a handful of chunks; about 5 a policy in the
  sample). Today the app scores them in code; in Postgres it is a lookup on an index on policy
  number, not a nearest-neighbour search over the whole library, and it stays the same speed when volume doubles. Search time is well inside
  the 2-minute budget.
- An HNSW index is only needed for a search across all policies, which the desk doesn't do yet.
  If it comes, build it outside working hours (`CREATE INDEX CONCURRENTLY`), so a rebuild doesn't
  compete with staff.
- New documents are embedded as they arrive (a few hundred a day at most), in a background job,
  not during an adjuster's search.
- Each vector row keeps `document_id`, `seq` and the passage's start, so every hit links back to
  its source document and passage (Wen's ask).

Wen's review (12/15, accepted), and how each point is handled:
- **Background job vs staff at midday.** Embedding runs as a separate job with its own small
  batches, one at a time, and a pause between batches. It writes in short transactions, so it never
  holds locks staff need. The big load (first full library, any index rebuild) runs overnight only;
  during the working day the job only embeds new or changed documents, and it can be paused.
- **Policy details arrive overnight and can be a day old.** The nightly Polaris load marks new and
  changed documents; the job embeds them right after the load, before the desk opens. A changed
  document becomes a new version (the old one is kept, never edited), so a claim still finds the
  version in force on its loss date. Until a document is embedded, search for it falls back to
  word search, and the screen says the policy details can be up to a day old.
- **Misses one by one.** The evaluation lists every miss first, each with the question, the
  expected document and section, and what came back.

What would change the decision: cross-policy search at high volume, or database load from the
desk itself. Then move vectors to a separate store (OpenSearch Serverless does hybrid in one place).

Names and addresses are withheld before anything is embedded, so nothing personal sits in the
vector store or goes to Bedrock.

## Data-comprehension question (for the client)

> **[Data comprehension]** For Jo Pellerin (senior claims adjuster): when an adjuster looks
> something up in a policy today, do they type the caller's words ("water came through the
> ceiling"), or exact terms like form numbers, endorsement codes and coverage letters
> ("Coverage B", "JV-HO 3")? Roughly what share is each?

**Why it matters:** it decides alpha. Mostly plain words: lean on meaning (0.75). Mostly codes:
lean on BM25 (0.25). A mix: keep 0.5. It also tells me whether the T12 questions should include
more code-style questions.
