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

Tonight's T12 run compares keyword, meaning, weighted hybrid and RRF on the same 27 questions.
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
