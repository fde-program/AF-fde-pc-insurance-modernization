# Day 7: embedding and vector store choices for the policy documents

What I'm going with for the policy search (T10), and why. Written on Day 7, before anything was
built; the build is T9 to T12 (see `docs/policy-search-evaluation.md`). Tomás hasn't
approved the tickets, so this is the plan on paper. Several of these choices get locked once the
index is created, which is why I'm writing them down before loading anything.

## What I'm sizing against

Numbers from the Day 6 chunker (800 characters, 120 overlap) on the sample:

| | Sample (today) | Full library (estimate) |
| --- | --- | --- |
| Documents | 215 | about 141,000 (120,000 policies × 1.17 documents each, same ratio as the sample) |
| Chunks | 1,892 (8.8 per document, median 650 characters) | about 1.24 million |
| Tokens to embed | about 299,000 (158 per chunk) | about 196 million |

The full-library row is a straight scale-up of the sample. Agnes and Gareth are still checking
what the store really holds, so treat it as an order of magnitude, not a count.

## The choices

| Choice | Pick | Why |
| --- | --- | --- |
| Model | Amazon Titan Text Embeddings V2 on Bedrock | It's the model we already have access to (the Bedrock key, Tuesday to Friday). Its input limit is way above our biggest chunk (799 characters). |
| Dimensions | **512** | The lesson's figure: about 99% of full 1,024 accuracy at half the storage. Asked for with the `dimensions` parameter, not cut by hand, so the vectors stay normalized. |
| Metric | **Cosine** | Titan returns normalized vectors and cosine is the usual match for that. It's fixed when the index is made, so I'm picking it now. |
| Index, sample | **None, exact search** | 1,892 vectors × 512 is under 4 MB. Comparing against every vector takes milliseconds, and exact search can't miss, so the T12 test results reflect the embeddings, not index approximation. |
| Index, full library | **HNSW** (pgvector `vector_cosine_ops`, default m=16, ef_construction=64) | Recall matters most here: a missed passage is the failure Dana cares about. The library changes slowly (renewals, amendments), so HNSW's slower build is fine. Tune `ef_search` up if T12 shows misses, no re-embedding needed. |
| Store | Sample: a cached vector file next to the chunks. Full library: pgvector | The desk already runs on SQL, so pgvector keeps vectors next to the policy data with no extra service. 512 is well under pgvector's 2,000-dimension index limit. |
| Hybrid | Plan for it (Day 8) | Policies are full of exact terms that meaning search can blur: form numbers like `JV-HO 3 (07/19)`, endorsement codes, policy numbers. Keyword search stays the baseline anyway (T10). |

### Why not 1,024 or 256

- **1,024:** about 1% better on paper, but double the storage (about 5.1 GB of raw vectors for the
  full library, against 2.5 GB at 512) and double the work on every comparison. T12 will tell me
  if 512 misses something 1,024 would catch. If it does, I'll re-embed. The sample costs less than
  a cent to redo.
- **256:** about 97%. Policy wording is very similar from one document to the next (the same
  forms, mostly the same clauses), so I'd rather not give up the last few points where the
  differences are small.

## Metadata on every chunk

Search has to filter before it ranks: one claim's policy only, and the version in force on the
loss date (T10). So every vector carries the fields below. Today a `Chunk` only has `doc_id`,
`seq`, `section`, `sections` and `text`. The rest I'll read from each document's header or work
out (the chunker already knows each chunk's offsets, it just doesn't expose them yet):

| Field | Used for |
| --- | --- |
| `doc_id`, `seq` | The citation, and the stable id of the vector |
| `policy_number` | Filter: never return another policy's wording |
| `effective_from`, `effective_to` | Filter: the version in force on the loss date |
| `replaces`, `replaced_by` | Showing "this is the original, the amendment came after your loss" (T11) |
| `doc_type` (declarations, renewal, amended) | Display, and checking the amendment cases in T12 |
| `line` (HO or PA) | Display, and a cheap pre-filter |
| `section`, `sections` | The citation: which part of the policy |
| `char_start`, `char_end` | Opening the document at the exact passage (T11) |
| `chunker_version`, `embed_model`, `embed_dims` | Knowing when vectors are stale and need re-embedding |

No names or addresses go in the metadata or the vectors. The chunker withholds the labelled
personal fields (named insured, residence premises, garaging address, vehicle reference) before
anything is embedded, and fails if it finds one of those labels in a shape it doesn't know. It
doesn't scrub personal details that show up without a label, so the T12 questions will include a
check that no withheld value turns up in any chunk.

## Cost

Titan V2's list price is $0.02 per million input tokens (check before quoting it to Dana).

- Sample: about 299,000 tokens, so under one cent to embed the whole thing.
- Full library: about 196 million tokens, around $4 for a one-time embed. Re-embedding later costs
  the same.
- Queries are short (one sentence), so per-search cost is close to nothing. The real costs at full
  size are storage and index memory, which is why I went with 512.

The rule from the client stipulations: embed once and cache. Tests will never call Bedrock. I'll
add a small fake embedder for them so they run with no network, the same idea as T8 (still in
progress).

## What waits on Dana

A hosted embedding service counts as an outside AI service. Dana's Week 1 question 1 (may the
made-up claims go to the AI service) is still open. Policy wording isn't claim notes, and the
chunker strips the personal details first, but I'm not going to treat that as a yes. Until she
answers, I'll build and test with the local fake embedder, and only embed with Titan after she
says it's OK. I'll ask her together with the T10 approval.

## Checks I'll run once vectors exist

- Every vector is 512 long and has length 1 (normalized), or the build fails.
- Same text in, same vector out (the cache is keyed by chunk text, model and dimensions).
- A search for one claim never returns another policy's chunk (T10).
- Claim 260014 gets the original HO-20481 document, not the 28 October amendment (T10, T12).
