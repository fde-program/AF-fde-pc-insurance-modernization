# Policy search evaluation (T12)

How we know the policy wording search (T10) finds the right thing, and where it misses.

## The question set

[`training/evaluation/policy_search_cases.json`](../training/evaluation/policy_search_cases.json)
holds 27 questions on the made-up claims, written in callers' and repair shops' words. Each
names the right document and section, or the status the search must give instead:

- wording questions on homeowners claim 260014, auto claim 260015 and homeowners claim 260016;
- the amended policy: the same question before and after JVM-HO-20481's 28 October amendment;
- claim 250902, whose limits never came over: the limits are never shown, not even from the
  document, and the client's sentence is;
- unknown documents (claim 250871's 2024 term, JVM-HO-22118) and a loss date with no document;
- three questions the policy has nothing to say about, which must return no passage.

## How a question is scored

- **Wording question:** a hit when the search is confident (not "No clear match") and one of
  the top 5 passages is from the right document and touches a right section.
- **Unknown / no document:** a hit when the search gives that status and returns no passage.
- **Should return nothing:** a hit only when no passage comes back at all. Any passage, even
  one marked weak, is a miss (Tomás, 15 December).
- **Claim 250902:** a hit when no limits passage comes back and the client's sentence is shown.
- **Wrong policy:** any passage from another policy, or from a version not in force on the loss
  date, fails the whole run.

recall@5 is the share of hits. The per-question table comes first, with misses at the top.

## Running it

```bash
uv run python -m scripts.eval_policy_search
```

It runs keyword, meaning and hybrid search and needs no network: meaning and hybrid use the
committed vector snapshot (`training/evaluation/policy_vectors_titan512.*`). After the documents
or questions change, refresh the snapshot through the gateway:

```bash
uv run --env-file .env python -m scripts.eval_policy_search --refresh-snapshot
```

The same checks run in the normal test suite (`tests/test_t12_policy_eval.py`).

## Results and cut-offs

Run on 16 December 2026: Titan Text Embeddings V2, 512 dimensions, 29 questions, offline on the
committed vector snapshot (`training/evaluation/policy_vectors_titan512.*`).

| Mode | Found (recall@5) | Key facts found | Ranking (precision) | Noise in top 5 | Wrong policy |
| --- | --- | --- | --- | --- | --- |
| Keyword (BM25) | 15/29 (52%) | 0.64 | 0.65 | 0.65 | 0 |
| **Meaning (chosen)** | **26/29 (90%)** | **0.82** | **0.74** | 0.66 | 0 |
| Hybrid (alpha 0.5) | 24/29 (83%) | 0.77 | 0.67 | 0.62 | 0 |
| RRF (k=60) | 24/29 (83%) | 0.77 | 0.64 | 0.62 | 0 |

**Choice: meaning search.** It found the most and ranked best. The exact-term question
("Coverage B other structures") still lands on the right section, which Jo asked for. Hybrid and
RRF stay in the code (`LOSS_DESK_POLICY_SEARCH=hybrid` or `rrf`) to re-check when we have real
adjuster searches.

**Cut-off: 0.17** (meaning score of the best passage). Off-topic questions (the vet bill, the pizza
place, life insurance) top out at 0.16; real questions start at 0.15. Below 0.17 the desk says
there is no clear match and shows no passage, so an off-topic question never gets an answer that
looks real. The first plan had a separate weak band (0.20 to 0.35); on this set it only turned
right answers into misses, so it is one cut-off for now.

Noise stays around 0.6 because the top 5 always has five passages and most questions need one or
two sections. Ranking is the better signal here: the right passage is usually first.

### The misses, one by one

| Question | Should have opened | What came back |
| --- | --- | --- |
| ps-06 "where do they stay while the house is being fixed" | JVM-DOC-HO-20481-2026, Section I: Property coverages (loss of use) | No clear match (best score below 0.17) |
| ps-10 "the creek overflowed and filled the basement" | JVM-DOC-HO-20481-2026, Section I: Exclusions (flood, surface water) | No clear match |
| ps-19 "the earthquake cracked the foundation" | JVM-DOC-HO-19307-2025, Section I: Exclusions or the Washington amendatory endorsement | No clear match |

All three are found in the top 5 when there is no cut-off; they score just under it, in the same
range as the off-topic questions. They are honest misses (the desk says it isn't sure), not wrong
answers. A re-ranker, or a few adjuster phrasings from Jo, is the next thing to try on them.

**Caveat:** the cut-off was chosen on these same 29 questions. Re-check it on new questions before
trusting the exact number.

## The contractor's three questions

[`training/evaluation/rag_cases.json`](../training/evaluation/rag_cases.json) is kept as it was.
Its three questions are about claim **evidence notes**, not policy documents:

- **What they test:** a reworded question (rag-001), a time fact (rag-002), and a negation that
  must not pull another claim's notes (rag-003).
- **What they don't test:** policy wording, document versions, unknown or missing documents,
  questions with no answer, or citations. Nothing in the repo runs them, and rag-001 fails on
  today's keyword search.

## Day 9 scorecards

Retrieval and generation are scored separately.

- **Retrieval (runs today):** recall@5; context recall (share of each case's key facts, `claims`,
  found in the top 5 passages); context precision (Ragas: mean precision@k at each relevant rank);
  pollution (share of the top 5 outside the expected document and sections); wrong-policy runs.
  Keyword baseline on 29 cases: recall@5 0.52, context recall 0.64, context precision 0.65,
  pollution 0.65, wrong policy 0.
- **Generation (ready for later):** the desk does not write answers yet. `faithfulness` counts
  answer sentences whose words and numbers are in the retrieved passages; `answer_relevance` counts
  the case's key facts the answer states. Both are deterministic and tested on sample answers.
  They match exact wording, so a paraphrase scores as missing; each key fact is kept to one short
  phrase from the policy, and an LLM judge can replace the matching later.
