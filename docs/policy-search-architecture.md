# Policy search: how it works

Two pipelines. Ingestion prepares the documents; retrieval runs on every search. A passage is
embedded once, ahead of time or the first time a search needs it, and the vector is cached.
Code: `app/modernization/` (`policy_library.py`, `chunking.py`, `policy_search.py`).

## Ingestion

```mermaid
flowchart LR
    A[Policy documents<br/>fixtures/policy_documents] --> B[Load and date each version<br/>policy_library.py]
    B --> C[Withhold policyholder details<br/>redact_policy_document]
    C --> D[Split by section heading<br/>chunking.py]
    D --> E[Embed with Titan Text V2, 512 dims:<br/>scripts.embed_policies ahead of time,<br/>or on first search; then cached]
    E --> F[(Vector cache<br/>keys are SHA-256 hashes only)]
    B --> G[Library check report<br/>scripts.policy_library_check]
```

- Each document gets an in-force window: an original runs from its term start, an amendment from
  its effective date, and a version ends the day before the next one starts.
- Older 2023/2024 terms and JVM-HO-22118 are marked **unknown**, never "no policy".
- Names, addresses and contact details are removed before anything is chunked or embedded.
- Production plan (not built): pgvector in the existing Postgres, filtered by policy first.

## Retrieval

```mermaid
flowchart TD
    Q[Adjuster question<br/>POST with CSRF, never in a URL] --> W[Withhold this claim's policyholder<br/>name and address, phones,<br/>emails, AS400 refs]
    W --> V[Pick the claim's policy and the<br/>version in force on the loss date]
    V -->|no document or unknown| U[Say so plainly,<br/>show no passage]
    V --> S[Score that version's passages:<br/>meaning search, keyword fallback]
    S --> T{Best score above the cut-off?<br/>meaning 0.17, keyword its own}
    T -->|no| N[No clear match: no passage,<br/>a link to read the in-force<br/>document from the start]
    T -->|yes| R[Top 5 passages, each a citation:<br/>document id, version, section]
    R --> P[Passage page: document opened at the<br/>passage, effective dates, next version marked]
```

- Only one policy and one version is ever searched, so another policy's wording can't come back.
  Every evaluation run checks this (`docs/policy-search-evaluation.md`).
- A limit that never came over (claim 250902) is never shown, in results or on the passage page.
- If the embedding service is down, search falls back to keyword matching; the desk never stops.
- Where a re-ranker would go: between scoring and the cut-off. Not added, because the evaluation
  already meets the target (26 of 29) and a re-ranker adds cost and latency.
